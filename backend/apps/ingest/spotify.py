"""Thin adapter around the Sunnify downloader CLI.

Sunnify (https://github.com/sunnypatell/sunnify-spotify-downloader) is a
PyQt6 application whose core carries a non-commercial educational licence, so
we never import it. We shell out to its headless ``download`` command and parse
the NDJSON stream it writes to stdout.

Contract we rely on::

    sunnify download <url> --out DIR --format mp3 --quality 320 \
        --no-lyrics --json

``--no-lyrics`` is mandatory: Sunnify would otherwise write plain LRCLIB text
next to the file without creating a ``Lyrics`` row, which desynchronises the
editor. Our provider chain owns lyrics.

All parsing is deliberately tolerant about field names. Anything that cannot be
understood is ignored rather than crashing a running import.
"""

from __future__ import annotations

import json
import logging
import shutil
import tempfile
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Callable

from django.conf import settings

logger = logging.getLogger(__name__)

#: Event kinds documented by Sunnify's ``--json`` mode.
EVENT_RUN_STARTED = "run_started"
EVENT_TRACK_DONE = "track_done"
EVENT_TRACK_SKIPPED = "track_skipped"
EVENT_WARNING = "warning"
EVENT_RUN_SUMMARY = "run_summary"
EVENT_ERROR = "error"


class SunnifyError(Exception):
    """A failure that should be surfaced to the user, not retried blindly."""

    def __init__(self, message: str, *, code: str = "sunnify_error") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


def is_available() -> bool:
    return shutil.which(settings.SUNNIFY_BIN) is not None


def build_command(url: str, out_dir: Path) -> list[str]:
    command = [
        settings.SUNNIFY_BIN,
        "download",
        url,
        "--out",
        str(out_dir),
        "--format",
        "mp3",
        "--quality",
        "320",
        "--no-lyrics",
        "--json",
    ]
    cookies_file = getattr(settings, "SUNNIFY_COOKIES_FILE", "")
    if cookies_file:
        command.extend(["--cookies", cookies_file])
    return command


def parse_event(line: str) -> dict[str, Any] | None:
    """Decode one NDJSON line. Returns ``None`` for blank or malformed lines."""
    line = line.strip()
    if not line:
        return None
    try:
        payload = json.loads(line)
    except ValueError:
        # Sunnify sometimes prints a plain subtitle before the JSON starts.
        logger.debug("sunnify: ignoring non-JSON line: %.120s", line)
        return None
    if not isinstance(payload, dict):
        return None
    event = payload.get("event") or payload.get("type")
    if not event:
        return None
    return {**payload, "event": str(event)}


def iter_events(
    stream: Iterator[str],
) -> Iterator[dict[str, Any]]:
    for line in stream:
        event = parse_event(line)
        if event is not None:
            yield event


def fetch_info(url: str) -> dict[str, Any] | None:
    """Return `sunnify info` metadata for a track/album/playlist.

    ``download`` events only carry a title, artists and a file path, so the
    importer needs this metadata pass to recover Spotify IDs, durations and
    album names. Metadata is advisory: any failure returns ``None`` and the
    caller falls back to the audio file's own tags.
    """
    import subprocess  # local import keeps the module importable in tests

    command = [settings.SUNNIFY_BIN, "info", url, "--json"]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=getattr(settings, "SUNNIFY_INFO_TIMEOUT", 60),
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("sunnify info failed for %s: %s", url, exc)
        return None

    if completed.returncode != 0:
        logger.warning(
            "sunnify info exited %s for %s: %s",
            completed.returncode,
            url,
            (completed.stderr or "").strip()[-500:],
        )
        return None

    try:
        payload = json.loads(completed.stdout)
    except ValueError:
        logger.warning("sunnify info returned non-JSON for %s", url)
        return None
    return payload if isinstance(payload, dict) else None


def metadata_entries(info: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Flatten an ``info`` payload into per-track metadata records."""
    if not info:
        return []
    if info.get("type") == "track":
        return [info]
    tracks = info.get("tracks")
    return [track for track in tracks if isinstance(track, dict)] if isinstance(tracks, list) else []


def _normalise(value: str) -> str:
    return " ".join(str(value or "").casefold().split())


def _spotify_url(track_id: str) -> str:
    return f"https://open.spotify.com/track/{track_id}" if track_id else ""


def match_metadata(
    event: dict[str, Any],
    entries: list[dict[str, Any]],
    *,
    used: set[int],
) -> tuple[int, dict[str, Any]] | None:
    """Find the ``info`` record for a downloaded file.

    Events and metadata both carry the title and artist line, so an exact
    (case/whitespace-insensitive) match is preferred. A title-only match is
    accepted when it is unambiguous; anything else is left unmatched.
    """
    title = _normalise(event.get("title") or event.get("track_name") or "")
    artists = event.get("artists") or event.get("artist") or ""
    artist = _normalise(artists[0] if isinstance(artists, list) and artists else artists)
    if not title:
        return None

    available = [(index, entry) for index, entry in enumerate(entries) if index not in used]

    def entry_title(entry: dict[str, Any]) -> str:
        return _normalise(entry.get("title") or entry.get("track_name") or entry.get("name") or "")

    def entry_artist(entry: dict[str, Any]) -> str:
        value = entry.get("artists") or entry.get("artist") or ""
        if isinstance(value, list):
            value = value[0] if value else ""
        return _normalise(value)

    exact = [
        (index, entry)
        for index, entry in available
        if entry_title(entry) == title and (not artist or not entry_artist(entry) or entry_artist(entry) == artist)
    ]
    if len(exact) == 1:
        return exact[0]

    title_only = [(index, entry) for index, entry in available if entry_title(entry) == title]
    if len(title_only) == 1:
        return title_only[0]
    return None


def track_from_event(event: dict[str, Any]) -> dict[str, Any]:
    """Normalise a ``track_done`` payload into a stable dict.

    Unknown shapes produce an empty ``spotify_url``; the caller records that as
    a failed track instead of creating an unidentifiable ``Song``.
    """
    artists = event.get("artists") or event.get("artist") or []
    if isinstance(artists, str):
        artists = [part.strip() for part in artists.split(",") if part.strip()]
    if not isinstance(artists, list):
        artists = [str(artists)]

    duration = event.get("duration") or event.get("duration_sec") or 0
    try:
        duration_sec = int(round(float(duration)))
    except (TypeError, ValueError):
        duration_sec = 0

    return {
        "spotify_url": str(
            event.get("spotify_url") or event.get("url") or event.get("track_url") or ""
        ).strip(),
        "title": str(event.get("title") or event.get("track_name") or "").strip(),
        "artists": [str(name).strip() for name in artists if str(name).strip()],
        "album": str(event.get("album") or event.get("album_name") or "").strip(),
        "duration_sec": max(0, duration_sec),
        "artwork_url": str(event.get("artwork_url") or event.get("cover") or "").strip(),
        "path": str(event.get("path") or event.get("file") or event.get("filepath") or ""),
        "track_id": str(event.get("id") or event.get("track_id") or "").strip(),
    }


def run_download(
    url: str,
    out_dir: Path,
    *,
    popen: Callable[..., Any] | None = None,
    timeout: float | None = None,
) -> Iterator[dict[str, Any]]:
    """Run Sunnify and yield its NDJSON events.

    The subprocess is stopped at the end of the generator; callers must consume
    it fully (``for event in run_download(...)``). A watchdog kills a stuck
    downloader after ``SUNNIFY_DOWNLOAD_TIMEOUT`` seconds so one bad upstream
    request cannot occupy a Celery worker forever.
    """
    import subprocess  # local import keeps the module importable in tests

    popen = popen or subprocess.Popen
    command = build_command(url, out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    timeout = timeout or getattr(settings, "SUNNIFY_DOWNLOAD_TIMEOUT", 1800)

    with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as stderr_file:
        try:
            process = popen(
                command,
                stdout=subprocess.PIPE,
                stderr=stderr_file,
                text=True,
                bufsize=1,
            )
        except FileNotFoundError as exc:
            raise SunnifyError(
                f"`{settings.SUNNIFY_BIN}` is not installed or not on PATH.",
                code="sunnify_not_installed",
            ) from exc

        timed_out = threading.Event()

        def stop_on_timeout() -> None:
            timed_out.set()
            if process.poll() is None:
                process.kill()

        watchdog = threading.Timer(max(0.1, float(timeout)), stop_on_timeout)
        watchdog.daemon = True
        watchdog.start()

        last_error: SunnifyError | None = None
        saw_summary = False
        try:
            for event in iter_events(process.stdout or ()):
                if event["event"] == EVENT_ERROR:
                    last_error = SunnifyError(
                        str(event.get("message") or event.get("error") or "download failed"),
                        code=str(event.get("code") or "sunnify_error"),
                    )
                if event["event"] == EVENT_RUN_SUMMARY:
                    saw_summary = True
                yield event
        finally:
            watchdog.cancel()
            if process.poll() is None:
                process.kill()
            returncode = process.wait()
        stderr_file.seek(0)
        stderr = stderr_file.read().strip()

    if timed_out.is_set() and returncode != 0:
        raise SunnifyError(
            f"Sunnify download timed out after {timeout} seconds.",
            code="sunnify_timeout",
        )
    if last_error is not None and (returncode != 0 or not saw_summary):
        raise last_error
    if returncode != 0 and not saw_summary:
        raise SunnifyError(
            f"Sunnify exited with status {returncode}: {stderr[-500:]}",
            code="sunnify_failed",
        )
    if stderr:
        logger.debug("sunnify stderr: %s", stderr[-1000:])
