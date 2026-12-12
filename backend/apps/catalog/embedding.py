"""Write collected lyrics and metadata into an audio file's ID3 tags.

No standard ID3 frame carries word-level timings, so the file gets two views of
the same lyric:

* ``SYLT`` — line-level synchronised lyrics, understood by most players;
* ``TXXX:LYRICS`` — the exact canonical text, including ``<mm:ss.xx>`` word
  tags, so a re-import can reconstruct exactly what the database holds;
* ``USLT`` — plain text for players with no sync support;
* ``APIC`` — cover art when one is available.

The write is atomic: tags are applied to a temporary copy in the same directory
and moved over the original with :func:`os.replace`, so a crash can never leave
a truncated MP3 behind.
"""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from mutagen.id3 import APIC, ID3, SYLT, TIT2, TPE1, TALB, TXXX, USLT, Encoding
from mutagen.mp3 import MP3

from apps.lyrics.lrc import detect_format, parse_sync_lines, strip_word_tags

LINE_STAMP = re.compile(r"\[\d{1,3}:\d{2}(?:[.:]\d{1,3})?\]")
WORD_STAMP = re.compile(r"<\d{1,3}:\d{2}(?:[.:]\d{1,3})?>")
# Only real LRC header tags are removed from the visible lyric. A broad
# ``[word:`` rule would also delete bracket-style lyric lines.
METADATA_LINE = re.compile(
    r"^\s*\[(?:al|ar|au|by|id|length|offset|re|ti|tool|ve):", re.IGNORECASE
)

SYNC_FORMAT_MILLISECONDS = 2
SYNC_TYPE_LYRICS = 1
UTF8 = Encoding.UTF8


class EmbedError(Exception):
    def __init__(self, message: str, *, code: str = "embed_error") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass(frozen=True)
class EmbedResult:
    path: Path
    size_bytes: int
    checksum_sha256: str
    format: str
    sylt_lines: int = 0


def plain_text(lrc_text: str) -> str:
    """Visible lyric text with every timestamp and metadata tag removed."""
    stripped = strip_word_tags(lrc_text)
    stripped = WORD_STAMP.sub("", stripped)
    stripped = LINE_STAMP.sub("", stripped)
    lines = []
    for line in stripped.splitlines():
        if METADATA_LINE.match(line):
            continue
        text = line.strip()
        if text:
            lines.append(text)
    return "\n".join(lines)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _build_tags(
    *,
    lrc_text: str,
    title: str,
    artist: str,
    album: str,
    artwork: bytes | None,
    artwork_mime: str,
) -> ID3:
    tags = ID3()
    fmt = detect_format(lrc_text)

    if title:
        tags.add(TIT2(encoding=UTF8, text=[title]))
    if artist:
        tags.add(TPE1(encoding=UTF8, text=[artist]))
    if album:
        tags.add(TALB(encoding=UTF8, text=[album]))

    tags.add(TXXX(encoding=UTF8, desc="LYRICS", text=[lrc_text]))
    tags.add(TXXX(encoding=UTF8, desc="LYRICS_FORMAT", text=[fmt]))

    text = plain_text(lrc_text)
    if text:
        tags.add(USLT(encoding=UTF8, lang="eng", desc="", text=text))

    if fmt != "plain":
        lines = parse_sync_lines(lrc_text, include_untimed=True)
        if lines:
            tags.add(
                SYLT(
                    encoding=UTF8,
                    lang="eng",
                    format=SYNC_FORMAT_MILLISECONDS,
                    type=SYNC_TYPE_LYRICS,
                    desc="",
                    text=[(line.text, line.time_ms) for line in lines],
                )
            )

    if artwork:
        tags.add(
            APIC(
                encoding=UTF8,
                mime=artwork_mime,
                type=3,
                desc="Cover",
                data=artwork,
            )
        )

    return tags


def embed_lyrics(
    path: str | Path,
    lrc_text: str,
    *,
    title: str = "",
    artist: str = "",
    album: str = "",
    artwork: bytes | None = None,
    artwork_mime: str = "image/jpeg",
) -> EmbedResult:
    """Atomically embed lyrics into ``path`` (an MP3)."""
    path = Path(path)
    if not path.is_file():
        raise EmbedError(f"audio file not found: {path}", code="file_not_found")
    if path.suffix.lower() != ".mp3":
        raise EmbedError(
            f"only MP3 files support lyric embedding (got {path.suffix or 'none'})",
            code="unsupported_format",
        )
    if not lrc_text.strip():
        raise EmbedError("lyric text is empty", code="empty_lyrics")

    # Fail early on a corrupt file instead of half-writing a copy.
    try:
        MP3(path)
    except Exception as exc:  # noqa: BLE001 - mutagen raises several types
        raise EmbedError(f"not a readable MP3: {exc}", code="invalid_audio") from exc

    tags = _build_tags(
        lrc_text=lrc_text,
        title=title,
        artist=artist,
        album=album,
        artwork=artwork,
        artwork_mime=artwork_mime,
    )

    file_descriptor, temp_name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.stem}-", suffix=".mp3"
    )
    os.close(file_descriptor)
    temp_path = Path(temp_name)
    original_mode = path.stat().st_mode

    try:
        # Copy the audio payload, then attach our tags to the copy.
        temp_path.write_bytes(path.read_bytes())
        existing = ID3(temp_path)
        # Replace stale lyric frames instead of accumulating duplicates: many
        # downloads already carry an unsynchronised USLT.
        for key in ("USLT", "SYLT"):
            existing.delall(key)
        for key in ("TXXX:LYRICS", "TXXX:LYRICS_FORMAT"):
            if key in existing:
                del existing[key]
        if artwork:
            existing.delall("APIC")
        existing.update(tags)
        existing.save(temp_path)
        # mkstemp creates 0600; keep the original file's permissions.
        os.chmod(temp_path, original_mode)
        # fsync needs a writable descriptor on Windows.
        with temp_path.open("rb+") as handle:
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    finally:
        if temp_path.exists():
            temp_path.unlink(missing_ok=True)

    return EmbedResult(
        path=path,
        size_bytes=path.stat().st_size,
        checksum_sha256=_sha256(path),
        format=detect_format(lrc_text),
        sylt_lines=len(tags.getall("SYLT")[0].text) if tags.getall("SYLT") else 0,
    )


def read_embedded_lyrics(path: str | Path) -> dict:
    """Inspection helper used by tests and admin tooling."""
    tags = ID3(str(path))
    sylt = tags.getall("SYLT")
    txxx = tags.get("TXXX:LYRICS")
    uslt = tags.getall("USLT")
    return {
        "synced": [(text, timestamp) for text, timestamp in sylt[0].text] if sylt else [],
        "lyrics": str(txxx) if txxx else "",
        "plain": uslt[0].text if uslt else "",
        "has_artwork": bool(tags.getall("APIC")),
        "title": str(tags.get("TIT2", "")),
        "artist": str(tags.get("TPE1", "")),
    }
