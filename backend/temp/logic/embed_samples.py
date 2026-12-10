#!/usr/bin/env python
"""Local validation: collect provider lyrics and embed them into sample MP3s.

Run from ``backend/`` with the project virtualenv::

    ./.env/bin/python temp/logic/embed_samples.py

Outputs ``samples/embedded/<original name>.mp3`` plus a ``manifest.json``.
Nothing here talks to the database; the provider chain is called directly so
the script works with Redis and Postgres stopped.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.test")
# The script lives in temp/logic/; make the Django project importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import django  # noqa: E402

django.setup()

from mutagen import File  # noqa: E402

from apps.catalog.embedding import (  # noqa: E402
    embed_lyrics,
    plain_text,
    read_embedded_lyrics,
)
from apps.lyrics.lrc import detect_format, parse_sync_lines, pick_best  # noqa: E402
from apps.lyrics.providers.base import LyricsQuery  # noqa: E402
from apps.lyrics.providers.kugou import kugou_provider  # noqa: E402
from apps.lyrics.providers.lrclib import lrclib_provider  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
SAMPLES = REPO / "samples"
OUT_DIR = SAMPLES / "embedded"

#: Provider order for this check. Kugou is only called when LRCLIB has no
#: answer, because the sandbox network resets connections to kugou.com.
PROVIDERS = (lrclib_provider, kugou_provider)


def read_metadata(path: Path) -> dict:
    audio = File(path)
    tags = audio.tags or {}

    def value(key: str) -> str:
        frame = tags.get(key)
        return str(frame) if frame is not None else ""

    artwork = None
    artwork_mime = "image/jpeg"
    if hasattr(tags, "getall"):
        pictures = tags.getall("APIC")
        if pictures:
            artwork = pictures[0].data
            artwork_mime = pictures[0].mime or "image/jpeg"

    return {
        "title": value("TIT2"),
        "artist": value("TPE1"),
        "album": value("TALB"),
        "duration": round(float(audio.info.length), 2),
        "artwork": artwork,
        "artwork_mime": artwork_mime,
    }


def resolve(query: LyricsQuery) -> tuple[object | None, list[str]]:
    errors: list[str] = []
    for provider in PROVIDERS:
        try:
            candidates = provider.fetch(query) or []
        except Exception as exc:  # noqa: BLE001 - report, then try the next one
            errors.append(f"{provider.id}: {type(exc).__name__}: {exc}")
            continue

        best = pick_best([c for c in candidates if c.usable])
        if best is not None:
            return best, errors
        errors.append(f"{provider.id}: no usable lyrics")

    return None, errors


def lrc_metadata(content: str) -> dict[str, str]:
    """Read ``[ti:]``/``[ar:]``/``[al:]`` so a tag-less file still gets metadata."""
    found: dict[str, str] = {}
    for line in content.splitlines():
        line = line.strip()
        if len(line) > 5 and line[0] == "[" and line[3] == ":" and line.endswith("]"):
            key = line[1:3]
            if key in {"ti", "ar", "al"}:
                found[key] = line[4:-1].strip()
    return found


def process(source: Path, *, local_lrc: Path | None = None) -> dict:
    meta = read_metadata(source)
    query = LyricsQuery(
        track_name=meta["title"] or source.stem,
        artist_name=meta["artist"],
        album_name=meta["album"],
        duration_seconds=meta["duration"],
    )

    entry: dict = {
        "source": source.name,
        "query": {
            "track": query.track_name,
            "artist": query.artist_name,
            "album": query.album_name,
            "duration": query.duration_seconds,
        },
        "provider": None,
        "format": None,
        "lrc_lines": 0,
        "sylt_lines": 0,
        "errors": [],
        "verified": False,
    }

    if local_lrc is not None and local_lrc.is_file():
        content = local_lrc.read_text(encoding="utf-8")
        label = f"local:{local_lrc.name}"
    else:
        candidate, errors = resolve(query)
        entry["errors"] = errors
        if candidate is None:
            entry["error"] = "no provider returned usable lyrics"
            return entry
        content = candidate.content
        label = candidate.provider_label

    # A tag-less file (the demo) still gets title/artist/album from the LRC
    # header when one is present.
    from_lrc = lrc_metadata(content)
    meta["title"] = meta["title"] or from_lrc.get("ti", "")
    meta["artist"] = meta["artist"] or from_lrc.get("ar", "")
    meta["album"] = meta["album"] or from_lrc.get("al", "")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    target = OUT_DIR / source.name
    shutil.copy2(source, target)

    result = embed_lyrics(
        target,
        content,
        title=meta["title"],
        artist=meta["artist"],
        album=meta["album"],
        artwork=meta["artwork"],
        artwork_mime=meta["artwork_mime"],
    )

    embedded = read_embedded_lyrics(target)
    expected = parse_sync_lines(content)
    entry.update(
        {
            "output": str(target.relative_to(REPO)),
            "provider": label,
            "format": detect_format(content),
            "lrc_lines": len([line for line in content.splitlines() if line.strip()]),
            "expected_sylt_lines": len(expected),
            "sylt_lines": len(embedded["synced"]),
            "txxx_matches": embedded["lyrics"] == content,
            "plain_matches": embedded["plain"] == plain_text(content),
            "has_artwork": embedded["has_artwork"],
            "size_bytes": result.size_bytes,
            "checksum_sha256": result.checksum_sha256,
        }
    )
    entry["verified"] = (
        entry["txxx_matches"]
        and entry["plain_matches"]
        and entry["sylt_lines"] == entry["expected_sylt_lines"]
        and entry["has_artwork"] == bool(meta["artwork"])
    )
    return entry


def main() -> int:
    sources = sorted(SAMPLES.glob("*.mp3"))
    if not sources:
        print("No sample MP3s found.", file=sys.stderr)
        return 1

    manifest = []
    for source in sources:
        print(f"\n=== {source.name}")
        entry = process(source)
        manifest.append(entry)
        if entry.get("error"):
            print(f"  FAILED: {entry['error']}")
            for error in entry["errors"]:
                print(f"    - {error}")
            continue
        print(
            f"  {entry['provider']} | {entry['format']} | "
            f"SYLT {entry['sylt_lines']}/{entry['expected_sylt_lines']} | "
            f"TXXX match {entry['txxx_matches']} | artwork {entry['has_artwork']} | "
            f"verified {entry['verified']}"
        )
        for error in entry["errors"]:
            print(f"    note: {error}")

    local_lrc = SAMPLES / "demo" / "word-sync.lrc"
    demo = SAMPLES / "demo" / "word-sync.mp3"
    if demo.is_file() and local_lrc.is_file():
        print(f"\n=== {demo.name} (local word-sync lyrics)")
        entry = process(demo, local_lrc=local_lrc)
        manifest.append(entry)
        print(
            f"  {entry['provider']} | {entry['format']} | "
            f"SYLT {entry['sylt_lines']}/{entry['expected_sylt_lines']} | "
            f"verified {entry['verified']}"
        )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"\nManifest: {(OUT_DIR / 'manifest.json').relative_to(REPO)}")

    failed = [item for item in manifest if not item.get("verified")]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
