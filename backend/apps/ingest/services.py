"""Spotify import orchestration.

The flow is: validate the URL, create an :class:`ImportJob`, run Sunnify,
translate its ``track_done`` events into canonical :class:`Track` rows plus
``UserSong`` memberships, then hand each track to the lyric pipeline.
"""

from __future__ import annotations

import logging
import re
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from apps.accounts.constants import AccountRole, AccountStatus
from apps.catalog.models import Track, UserSong
from apps.catalog.services import (
    add_to_library,
    attach_audio,
    create_track,
    get_system_account,
    quota_allows,
    read_audio_metadata,
)

from .models import ImportJob
from .spotify import (
    EVENT_RUN_STARTED,
    EVENT_RUN_SUMMARY,
    EVENT_TRACK_DONE,
    EVENT_TRACK_SKIPPED,
    SunnifyError,
    fetch_info,
    is_available,
    match_metadata,
    metadata_entries,
    run_download,
    track_from_event,
)

logger = logging.getLogger(__name__)

SYSTEM_ACCOUNT_EMAIL = "system@musicify.local"

SPOTIFY_URL_RE = re.compile(
    r"^https://open\.spotify\.com/(?:intl-[a-z-]+/)?(?:track|album|playlist)/[A-Za-z0-9]{10,}$"
)

BYTES_PER_MB = 1024 * 1024


class ImportFailure(Exception):
    """Base class for import failures that map to an HTTP status."""

    code = "import_error"
    status_code = 400


class ImportDisabled(ImportFailure):
    code = "import_disabled"
    status_code = 403


class ImportAlreadyRunning(ImportFailure):
    code = "import_already_running"
    status_code = 409


class ImportLimitReached(ImportFailure):
    code = "import_limit_reached"
    status_code = 429


class InvalidSpotifyUrl(ImportFailure):
    code = "invalid_spotify_url"
    status_code = 400


def normalize_spotify_url(raw: str) -> str:
    """Validate and canonicalise a Spotify collection or track URL.

    Only Spotify URLs are accepted: the value is handed to a downloader, so an
    arbitrary URL would turn the endpoint into a generic fetch proxy.
    """
    candidate = (raw or "").strip().split("?", 1)[0].rstrip("/")
    if candidate.startswith("spotify:"):
        parts = candidate.split(":")
        if len(parts) >= 3 and parts[1] in {"track", "album", "playlist"}:
            candidate = f"https://open.spotify.com/{parts[1]}/{parts[2]}"
    if not SPOTIFY_URL_RE.match(candidate):
        raise InvalidSpotifyUrl("Only open.spotify.com track, album or playlist URLs are supported.")
    return candidate


def output_root() -> Path:
    configured = getattr(settings, "SUNNIFY_OUTPUT_ROOT", "")
    if configured:
        return Path(configured)
    return Path(settings.MEDIA_ROOT) / "imports"


def _recent_job_count(account) -> int:
    since = timezone.now() - timedelta(days=1)
    return ImportJob.objects.filter(
        requested_by=account, created_at__gte=since
    ).count()


def start_import(account, spotify_url: str) -> ImportJob:
    """Create a job and queue it. Raises a typed error when gated."""
    if not getattr(settings, "SPOTIFY_IMPORT_ENABLED", False):
        raise ImportDisabled("Spotify import is disabled on this instance.")

    url = normalize_spotify_url(spotify_url)

    if ImportJob.objects.filter(
        requested_by=account, status__in=ImportJob.ACTIVE_STATUSES
    ).exists():
        raise ImportAlreadyRunning("You already have an import in progress.")

    limit = int(getattr(settings, "SPOTIFY_IMPORT_DAILY_LIMIT", 3))
    if limit > 0 and _recent_job_count(account) >= limit:
        raise ImportLimitReached(
            f"Daily import limit reached ({limit} per 24 hours)."
        )

    if not is_available():
        raise ImportDisabled(
            "The Sunnify downloader is not installed on this instance."
        )

    job = ImportJob.objects.create(requested_by=account, spotify_url=url)

    from .tasks import import_spotify

    try:
        import_spotify.delay(str(job.id))
    except Exception as exc:  # noqa: BLE001 - broker unavailable
        logger.exception("could not queue import %s", job.id)
        job.status = ImportJob.Status.FAILED
        job.error_code = "queue_unavailable"
        job.error_message = str(exc)
        job.finished_at = timezone.now()
        job.save(update_fields=["status", "error_code", "error_message", "finished_at"])
        raise ImportDisabled("The import queue is unavailable right now.") from exc

    return job


def _resolve_track_path(job: ImportJob, raw_path: str) -> Path | None:
    if not raw_path:
        return None
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        roots = [Path(job.folder)] if job.folder else []
        roots.append(output_root() / str(job.id))
        for root in roots:
            joined = root / candidate
            if joined.is_file():
                return joined
        candidate = (Path(job.folder) / candidate) if job.folder else candidate
    return candidate if candidate.is_file() else None


def _record_track(
    job: ImportJob,
    event: dict,
    entries: list[dict],
    used: set[int],
    *,
    single_track_url: str = "",
    meta_entry: dict | None = None,
) -> tuple[str, str | None, str | None]:
    """Create/update one canonical track, its audio and library membership.

    Returns ``(outcome, track_id, audio_file_id)`` where outcome is one of
    ``landed``/``skipped``/``failed``.
    """
    payload = track_from_event(event)

    # ``sunnify download`` events only carry title/artists/file, so enrich from
    # the metadata pass (tracked by index so repeated titles map in order).
    meta: dict | None = None
    if meta_entry is not None:
        meta = meta_entry
    else:
        entry = match_metadata(event, entries, used=used)
        if entry is not None:
            index, meta = entry
            used.add(index)
    if meta is not None:
        if not payload["spotify_url"] and meta.get("id"):
            payload["spotify_url"] = f"https://open.spotify.com/track/{meta['id']}"
        payload["title"] = payload["title"] or str(meta.get("title") or "")
        if not payload["album"]:
            payload["album"] = str(meta.get("album") or "")
        if not payload["duration_sec"]:
            try:
                payload["duration_sec"] = int(round(float(meta.get("duration_ms") or 0) / 1000))
            except (TypeError, ValueError):
                payload["duration_sec"] = 0
        artists = meta.get("artists")
        if not payload["artists"] and artists:
            payload["artists"] = (
                [part.strip() for part in artists.split(",") if part.strip()]
                if isinstance(artists, str)
                else [str(name).strip() for name in artists if str(name).strip()]
            )

    if not payload["spotify_url"] and single_track_url:
        payload["spotify_url"] = single_track_url

    path = _resolve_track_path(job, payload["path"])
    if path is None:
        job.failed_titles.append(payload["title"] or "Unknown track")
        return "failed", None, None

    file_meta = None
    try:
        file_meta = read_audio_metadata(path)
    except Exception:  # noqa: BLE001 - tag metadata is advisory
        file_meta = None

    if not payload["title"]:
        payload["title"] = file_meta.title if file_meta else path.stem
    if not payload["artists"]:
        payload["artists"] = (
            [file_meta.artist] if file_meta and file_meta.artist else []
        )
    if not payload["album"]:
        payload["album"] = file_meta.album if file_meta else ""
    if not payload["duration_sec"]:
        payload["duration_sec"] = file_meta.duration_sec if file_meta else 0

    if not payload["title"]:
        job.failed_titles.append("Unknown track")
        return "failed", None, None

    size_bytes = path.stat().st_size
    account = job.requested_by
    if not quota_allows(account, size_bytes):
        job.failed_titles.append(f"{payload['title']} (quota)")
        return "failed", None, None

    existing = Track.objects.filter(spotify_track_url=payload["spotify_url"]).first()
    if existing is not None and existing.moderation_status == Track.ModerationStatus.REMOVED:
        # Never resurrect moderated content by re-importing it.
        job.failed_titles.append(f"{payload['title']} (removed)")
        return "failed", None, None

    system = get_system_account()
    track, _ = create_track(
        title=payload["title"],
        artists=payload["artists"],
        album=payload["album"],
        genre=file_meta.genre if file_meta else "",
        duration_sec=payload["duration_sec"],
        spotify_url=payload["spotify_url"],
        spotify_id=payload.get("track_id", ""),
        source_type=Track.SourceType.SPOTIFY_DOWNLOAD,
        visibility=Track.Visibility.PUBLIC,
        created_by=system,
        artwork=file_meta.artwork if file_meta else None,
        artwork_url=payload["artwork_url"],
    )

    existing_audio = track.audio_file if hasattr(track, "audio_file") else None
    if existing_audio is not None:
        audio = existing_audio
        add_to_library(account, track, source=UserSong.Source.IMPORT)
        add_to_library(system, track, source=UserSong.Source.IMPORT)
        return "skipped", str(track.id), str(audio.id)

    audio = attach_audio(track, path, move=False)
    add_to_library(account, track, source=UserSong.Source.IMPORT)
    add_to_library(system, track, source=UserSong.Source.IMPORT)
    return "landed", str(track.id), str(audio.id)


def _entry_url(entry: dict) -> str:
    """Return the canonical Spotify track URL for one ``info`` record."""
    track_id = str(entry.get("id") or entry.get("track_id") or "").strip()
    if not track_id:
        return ""
    return f"https://open.spotify.com/track/{track_id}"


def _plan_downloads(
    job: ImportJob, entries: list[dict]
) -> tuple[list[tuple[str, dict | None]], list[str]]:
    """Split a collection into tracks that still need downloading.

    Sunnify can only download a whole album/playlist URL, so a partially
    existing collection is downloaded track by track. Tracks already stored on
    this instance are added to the requester's library without touching the
    network (``skipped``), and their ids are returned for follow-up tasks.

    Returns ``(sections, skipped_track_ids)`` where each section is a
    ``(download_url, metadata_entry)`` pair.
    """
    urls = [url for url in (_entry_url(entry) for entry in entries) if url]
    existing = {
        track.spotify_track_url: track
        for track in Track.objects.filter(spotify_track_url__in=urls).select_related(
            "audio_file"
        )
    }
    account = job.requested_by
    system = get_system_account()

    sections: list[tuple[str, dict | None]] = []
    skipped_ids: list[str] = []
    queued: set[str] = set()
    for entry in entries:
        url = _entry_url(entry)
        track = existing.get(url) if url else None
        if track is not None and hasattr(track, "audio_file"):
            title = str(entry.get("title") or track.title or "Unknown track")
            if track.moderation_status == Track.ModerationStatus.REMOVED:
                job.failed += 1
                job.failed_titles.append(f"{title} (removed)")
                continue
            add_to_library(account, track, source=UserSong.Source.IMPORT)
            add_to_library(system, track, source=UserSong.Source.IMPORT)
            job.skipped += 1
            skipped_ids.append(str(track.id))
            continue
        if url:
            if url in queued:
                # The same track appears twice in a playlist; the first
                # download will cover it.
                job.skipped += 1
                continue
            queued.add(url)
        # A record without an id cannot be selected individually; fall back to
        # the original collection URL so Sunnify can still resolve it.
        sections.append((url or job.spotify_url, entry if url else None))
    return sections, skipped_ids


def _finish(job: ImportJob, *, error_code: str = "", message: str = "") -> None:
    job.finished_at = timezone.now()
    job.error_code = error_code
    job.error_message = message
    if error_code:
        job.status = (
            ImportJob.Status.PARTIAL if job.landed else ImportJob.Status.FAILED
        )
    elif job.failed and not job.landed:
        job.status = ImportJob.Status.FAILED
    elif job.failed:
        job.status = ImportJob.Status.PARTIAL
    else:
        job.status = ImportJob.Status.SUCCEEDED
    job.save(
        update_fields=[
            "status",
            "landed",
            "skipped",
            "failed",
            "failed_titles",
            "error_code",
            "error_message",
            "finished_at",
            "folder",
        ]
    )


def process_job(job: ImportJob, *, enqueue_followups: bool = True) -> ImportJob:
    """Run one import to completion. Safe to re-run: rows are upserted."""
    job.status = ImportJob.Status.RUNNING
    job.started_at = timezone.now()
    job.total = 0
    job.landed = 0
    job.skipped = 0
    job.failed = 0
    job.failed_titles = []
    job.save(
        update_fields=[
            "status",
            "started_at",
            "total",
            "landed",
            "skipped",
            "failed",
            "failed_titles",
        ]
    )

    folder = output_root() / str(job.id)
    job.folder = str(folder)
    job.save(update_fields=["folder"])

    track_ids: list[str] = []
    audio_ids: list[str] = []

    info = fetch_info(job.spotify_url)
    entries = metadata_entries(info)
    used: set[int] = set()
    single_track_url = job.spotify_url if "/track/" in job.spotify_url else ""
    sections: list[tuple[str, dict | None]] = [(job.spotify_url, None)]
    if entries:
        # ``run_started`` from Sunnify no longer reports a total; the metadata
        # pass gives us the real collection size for a useful progress bar.
        job.total = len(entries)
        if any(not _entry_url(entry) for entry in entries):
            # Without per-track ids there is no way to select missing tracks.
            # Fall back to one collection run; the DB-level duplicate check
            # still prevents a second Track row.
            sections = [(job.spotify_url, None)]
            job.save(update_fields=["total"])
        else:
            try:
                sections, already_present = _plan_downloads(job, entries)
            except Exception as exc:  # noqa: BLE001 - keep the job record truthful
                logger.exception("import %s could not check existing tracks", job.id)
                _finish(job, error_code="import_crashed", message=str(exc))
                return job
            track_ids.extend(already_present)
            job.save(update_fields=["total", "skipped", "failed", "failed_titles"])
            if not sections:
                # Every track is already on the server: finish without invoking
                # Sunnify at all. This is the common "re-import the same album" case.
                _finish(job)
                if enqueue_followups:
                    _enqueue_followups(track_ids, audio_ids)
                return job

    try:
        for download_url, meta_entry in sections:
            for event in run_download(download_url, folder):
                kind = event["event"]
                if kind == EVENT_RUN_STARTED:
                    total = event.get("total") or event.get("track_count")
                    if total is not None and not entries:
                        try:
                            job.total = int(total)
                        except (TypeError, ValueError):
                            pass
                elif kind == EVENT_TRACK_DONE:
                    outcome, track_id, audio_id = _record_track(
                        job,
                        event,
                        entries,
                        used,
                        single_track_url=single_track_url,
                        meta_entry=meta_entry,
                    )
                    if outcome == "landed":
                        job.landed += 1
                        if track_id:
                            track_ids.append(track_id)
                        if audio_id:
                            audio_ids.append(audio_id)
                    elif outcome == "skipped":
                        job.skipped += 1
                    else:
                        job.failed += 1
                elif kind == EVENT_TRACK_SKIPPED:
                    job.skipped += 1
                elif kind == EVENT_RUN_SUMMARY:
                    # Per-track downloads report a summary each; only a single
                    # collection run can reconcile the job total.
                    landed = event.get("landed") or event.get("downloaded")
                    if landed is not None and not entries:
                        try:
                            job.total = max(job.total, int(landed) + job.failed + job.skipped)
                        except (TypeError, ValueError):
                            pass

                job.save(
                    update_fields=[
                        "total",
                        "landed",
                        "skipped",
                        "failed",
                        "failed_titles",
                    ]
                )
    except SunnifyError as exc:
        logger.warning("import %s failed: %s", job.id, exc.message)
        _finish(job, error_code=exc.code, message=exc.message)
        return job
    except Exception as exc:  # noqa: BLE001 - keep the job record truthful
        logger.exception("import %s crashed", job.id)
        _finish(job, error_code="import_crashed", message=str(exc))
        return job

    _finish(job)

    if enqueue_followups:
        _enqueue_followups(track_ids, audio_ids)
    return job


def _enqueue_followups(track_ids: list[str], audio_ids: list[str]) -> None:
    """Chain lyric collection and genre enrichment for every track that landed.

    Audio exports are generated on demand now; stored blobs stay immutable.
    """
    from apps.catalog.tasks import enrich_track_genres
    from apps.lyrics.tasks import collect_lyrics

    for track_id in track_ids:
        collect_lyrics.delay(track_id)
        enrich_track_genres.delay(track_id)
