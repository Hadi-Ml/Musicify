"""Celery tasks for derived audio exports.

The canonical audio blob is immutable. This task builds (or reuses) an export
copy with lyrics embedded, keyed by the audio blob, lyrics text and artwork.
"""

from __future__ import annotations

import logging

from celery import shared_task

from .embedding import EmbedError
from .exports import export_lyrics_audio
from .models import AudioFile

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=2, default_retry_delay=60)
def embed_audio_file(self, audio_file_id):
    """Backwards-compatible task: ensure a canonical lyric export exists."""
    audio = AudioFile.objects.select_related("track").filter(pk=audio_file_id).first()
    if audio is None:
        return {"audio_file_id": str(audio_file_id), "status": "missing"}
    if audio.track_id is None:
        return {"audio_file_id": str(audio.id), "status": "unattached"}

    try:
        path = export_lyrics_audio(audio.track, version="canonical")
    except EmbedError as exc:
        if exc.code in {"invalid_audio", "audio_missing", "no_lyrics", "file_missing"}:
            logger.warning("export skipped for %s: %s", audio.id, exc.message)
            return {
                "audio_file_id": str(audio.id),
                "status": "failed",
                "error": exc.message,
                "code": exc.code,
            }
        raise self.retry(exc=exc)

    return {
        "audio_file_id": str(audio.id),
        "status": "exported",
        "path": str(path),
        "size_bytes": path.stat().st_size,
    }


@shared_task
def enrich_track_genres(track_id):
    """Best-effort genre lookup for one canonical track.

    Deezer metadata is free and keyless, but it is still optional: a timeout or
    miss must never fail the upload/import that queued this task.
    """
    from .genre_lookup import lookup_track_genres
    from .models import Track
    from .services import assign_genres

    track = (
        Track.objects.filter(pk=track_id)
        .prefetch_related("track_artists__artist")
        .first()
    )
    if track is None:
        return {"track_id": str(track_id), "status": "missing"}

    try:
        names = lookup_track_genres(track)
    except Exception as exc:  # noqa: BLE001 - enrichment is best-effort
        logger.warning("genre lookup crashed for %s: %s", track_id, exc)
        return {"track_id": str(track_id), "status": "failed"}

    if not names:
        return {"track_id": str(track_id), "status": "missed"}

    added = assign_genres(track, names)
    return {
        "track_id": str(track_id),
        "status": "enriched",
        "genres": added,
    }


@shared_task
def warm_home_feed():
    """Refresh the public discovery feed before a visitor ever misses it."""
    from django.conf import settings
    from django.core.cache import cache

    from .home import HOME_FEED_CACHE_KEY, build_home_feed

    payload = build_home_feed()
    cache.set(
        HOME_FEED_CACHE_KEY,
        payload,
        timeout=getattr(settings, "HOME_FEED_CACHE_SECONDS", 600),
    )
    return {
        "tracks": payload["stats"]["tracks"],
        "genres": payload["stats"]["genres"],
        "artists": payload["stats"]["artists"],
    }
