"""Celery tasks for lyric collection."""

from __future__ import annotations

import logging

from celery import shared_task
from django.db import transaction

from apps.catalog.models import Track

from .cache import clear_query
from .services import query_for_track, resolve_and_store

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=2, default_retry_delay=30)
def collect_lyrics(self, track_id):
    """Resolve and store lyrics for one canonical track."""
    try:
        track = Track.objects.get(pk=track_id)
    except Track.DoesNotExist:
        logger.warning("collect_lyrics: track %s no longer exists", track_id)
        return {"track_id": str(track_id), "status": "missing"}

    if track.moderation_status == Track.ModerationStatus.REMOVED:
        return {"track_id": str(track.id), "status": "removed"}

    try:
        with transaction.atomic():
            result = resolve_and_store(track)
    except Exception as exc:  # noqa: BLE001 - retry transient upstream trouble
        logger.exception("collect_lyrics failed for %s", track_id)
        raise self.retry(exc=exc)

    return {
        "track_id": str(track.id),
        "status": "stored" if result.created else ("found" if result.lyrics else "empty"),
        "provider": result.candidate.provider if result.candidate else None,
        "format": result.candidate.format if result.candidate else None,
        "version": result.lyrics.version_number if result.lyrics else None,
        "instrumental": result.instrumental,
        "cache_hit": result.cache_hit,
        "errors": result.error_message,
    }


@shared_task
def refresh_lyrics(track_id):
    """Drop provider caches for this track, then collect again."""
    try:
        track = Track.objects.get(pk=track_id)
    except Track.DoesNotExist:
        return {"track_id": str(track_id), "status": "missing"}

    clear_query(query_for_track(track))

    try:
        with transaction.atomic():
            result = resolve_and_store(track, force=True)
    except Exception as exc:  # noqa: BLE001
        logger.exception("refresh_lyrics failed for %s", track_id)
        raise exc

    return {
        "track_id": str(track.id),
        "status": "stored" if result.created else ("found" if result.lyrics else "empty"),
        "provider": result.candidate.provider if result.candidate else None,
        "version": result.lyrics.version_number if result.lyrics else None,
        "errors": result.error_message,
    }
