"""Derived, cached audio exports with lyrics embedded.

Stored audio blobs are immutable: user edits must never rewrite a file another
user is streaming. A download with embedded tags is generated into
``MEDIA_ROOT/exports`` and cached by the hash of all inputs.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import tempfile
from pathlib import Path

from django.conf import settings

from apps.lyrics.models import Lyrics, UserLyrics

from .embedding import EmbedError, embed_lyrics
from .models import AudioFile, Track, TrackArtist


def resolve_storage_path(storage_path: str) -> Path:
    path = Path(storage_path)
    if path.is_absolute():
        return path
    return Path(settings.MEDIA_ROOT) / path


def artist_string(track: Track) -> str:
    links = list(
        track.track_artists.select_related("artist").order_by("role", "artist__name")
    )
    if not links:
        return ""
    primary = [
        link.artist.name
        for link in links
        if link.role == TrackArtist.Role.PRIMARY
    ]
    featured = [
        link.artist.name
        for link in links
        if link.role != TrackArtist.Role.PRIMARY
    ]
    return ", ".join(primary + featured)


_UNSAFE_FILENAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')


def download_basename(track: Track) -> str:
    """Shared filename stem for the MP3 and LRC downloads.

    Both exports must arrive under the same name so players can pair a track
    with its lyrics without renaming either file. Path separators and the
    characters Windows refuses are collapsed into spaces.
    """
    artist = artist_string(track)
    raw = f"{artist} - {track.title}" if artist else track.title
    cleaned = _UNSAFE_FILENAME.sub(" ", raw)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    return (cleaned or f"Musicify - {track.pk}")[:180]


#: Header tags written by Musicify. Existing copies are replaced so an upload
#: that already carries metadata cannot produce duplicate ``[ar:...]`` lines.
_LRC_HEADER_LINE = re.compile(
    r"^\s*\[(?:id|ar|al|ti|length|re|ve):[^\]]*\]\s*$", re.IGNORECASE
)
_LRC_HEADER_UNSAFE = re.compile(r"[\[\]\r\n]+")

LRC_EDITOR = "Musicify"
LRC_EDITOR_VERSION = "v0.1.0"


def _lrc_header_value(value: str) -> str:
    cleaned = _LRC_HEADER_UNSAFE.sub(" ", value or "")
    return re.sub(r"\s+", " ", cleaned).strip()


def _format_length(duration_sec: int) -> str:
    total = max(0, int(duration_sec or 0))
    minutes, seconds = divmod(total, 60)
    return f"{minutes:02d}:{seconds:02d}.00"


def lrc_header(track: Track) -> str:
    """The tag block consumed by desktop and mobile LRC players."""
    track_id = str(track.pk).replace("-", "")[:8]
    return "\n".join(
        [
            f"[id: {track_id}]",
            f"[ar:{_lrc_header_value(artist_string(track))}]",
            f"[al:{_lrc_header_value(track.album)}]",
            f"[ti:{_lrc_header_value(track.title)}]",
            f"[length:{_format_length(track.duration_sec)}]",
            f"[re:{LRC_EDITOR}]",
            f"[ve:{LRC_EDITOR_VERSION}]",
        ]
    )


def render_lrc_export(track: Track, lrc_text: str) -> str:
    """Prepend the Musicify header to the lyric body used by both downloads."""
    normalized = lrc_text.replace("\r\n", "\n").replace("\r", "\n")
    body = "\n".join(
        line for line in normalized.split("\n") if not _LRC_HEADER_LINE.match(line)
    ).strip("\n")
    if body:
        return f"{lrc_header(track)}\n{body}\n"
    return f"{lrc_header(track)}\n"


def effective_lyrics(track: Track, account=None) -> tuple[Lyrics | UserLyrics | None, str]:
    if account is not None:
        overlay = UserLyrics.objects.filter(track=track, account=account).first()
        if overlay is not None:
            return overlay, "user"
    canonical = Lyrics.objects.filter(track=track, is_active=True).first()
    return canonical, "canonical"


def export_lyrics_audio(
    track: Track,
    *,
    account=None,
    version: str = "canonical",
) -> Path:
    """Return a cached MP3 with the selected lyrics embedded."""
    audio = AudioFile.objects.filter(track=track).select_related("blob").first()
    if audio is None:
        raise EmbedError("This track has no audio file.", code="audio_missing")

    lyrics, source = effective_lyrics(track, account if version == "mine" else None)
    if lyrics is None:
        raise EmbedError("No lyrics are available for this track.", code="no_lyrics")
    text = render_lrc_export(track, lyrics.lrc_text)

    artwork_bytes = b""
    artwork_mime = "image/jpeg"
    if track.artwork_id:
        artwork_path = resolve_storage_path(track.artwork.storage_path)
        if artwork_path.is_file():
            artwork_bytes = artwork_path.read_bytes()
            artwork_mime = track.artwork.mime or artwork_mime

    digest = hashlib.sha256(
        "|".join(
            [
                audio.blob.sha256,
                hashlib.sha256(text.encode("utf-8")).hexdigest(),
                hashlib.sha256(artwork_bytes).hexdigest(),
                source,
                "embed-v1",
            ]
        ).encode("utf-8")
    ).hexdigest()

    target = Path(settings.MEDIA_ROOT) / "exports" / f"{digest}.mp3"
    if target.is_file():
        return target

    source_path = resolve_storage_path(audio.blob.storage_path)
    if not source_path.is_file():
        raise EmbedError("The stored audio file is missing.", code="file_missing")

    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_name = tempfile.mkstemp(
        dir=target.parent, prefix=f".{digest[:12]}-", suffix=".mp3"
    )
    os.close(descriptor)
    temp_path = Path(temp_name)
    try:
        shutil.copy2(source_path, temp_path)
        embed_lyrics(
            temp_path,
            text,
            title=track.title,
            artist=artist_string(track),
            album=track.album,
            artwork=artwork_bytes or None,
            artwork_mime=artwork_mime,
        )
        os.replace(temp_path, target)
    finally:
        temp_path.unlink(missing_ok=True)
    return target
