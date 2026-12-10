"""Kugou provider (word-level KRC).

Kugou exposes a keyless search + download pair. ``fmt=krc`` returns
synchronised word timings, ``fmt=lrc`` returns plain line-level LRC as a
fallback. KRC payloads are base64 of ``"krc1"`` + XOR-obfuscated zlib data.
"""

from __future__ import annotations

import base64
import binascii
import zlib

from . import http
from .base import LyricsCandidate, LyricsProvider as LyricsProviderProtocol, LyricsQuery, ProviderError

SEARCH_URL = "https://krcs.kugou.com/search"
DOWNLOAD_URL = "https://lyrics.kugou.com/download"
PROVIDER_ID = "kugou"
PROVIDER_LABEL = "Kugou"

#: Obfuscation key used by every KRC decoder in the wild.
KRC_KEY = bytes([64, 71, 97, 119, 94, 113, 50, 79, 33, 83, 102, 89, 87, 75, 51, 80])
KRC_MAGIC = b"krc1"
DURATION_TOLERANCE_MS = 5000


class KrcDecodeError(ValueError):
    pass


def _xor(data: bytes) -> bytes:
    return bytes(byte ^ KRC_KEY[index % len(KRC_KEY)] for index, byte in enumerate(data))


def decode_krc(payload: str) -> str:
    """Decode a downloaded KRC payload (already base64) into KRC text."""
    try:
        raw = base64.b64decode(payload)
    except (binascii.Error, ValueError) as exc:
        raise KrcDecodeError("payload is not valid base64") from exc

    if raw.startswith(KRC_MAGIC):
        raw = raw[len(KRC_MAGIC) :]

    # XOR-then-inflate is the documented order; some mirrors invert it, so try
    # both before giving up.
    for candidate in (_xor(raw), raw):
        try:
            return zlib.decompress(candidate).decode("utf-8", errors="replace")
        except zlib.error:
            continue

    raise KrcDecodeError("KRC payload could not be inflated")


def _pick(candidates: list[dict], query: LyricsQuery) -> dict | None:
    if not candidates:
        return None

    def matches(item: dict) -> bool:
        song = (item.get("song") or "").strip().lower()
        singer = (item.get("singer") or "").strip().lower()
        wanted_title = query.track_name.strip().lower()
        wanted_artist = query.artist_name.strip().lower()
        title_ok = not wanted_title or wanted_title in song or song in wanted_title
        artist_ok = not wanted_artist or any(
            part and part in singer for part in wanted_artist.replace("&", ",").split(",")
        )
        return title_ok and artist_ok

    filtered = [item for item in candidates if matches(item)] or candidates

    wanted = query.duration_ms
    if wanted:
        filtered = sorted(
            filtered,
            key=lambda item: abs(int(item.get("duration") or 0) - wanted),
        )
        best = filtered[0]
        if abs(int(best.get("duration") or 0) - wanted) > DURATION_TOLERANCE_MS:
            return None
        return best

    return filtered[0]


def _download(entry: dict, fmt: str) -> str | None:
    params = {
        "ver": 1,
        "client": "pc",
        "id": entry.get("id"),
        "accesskey": entry.get("accesskey"),
        "fmt": fmt,
        "charset": "utf8",
    }
    data = http.fetch_json(DOWNLOAD_URL, params)
    content = (data or {}).get("content")
    return content or None


def fetch(query: LyricsQuery) -> list[LyricsCandidate]:
    keyword = " - ".join(part for part in (query.artist_name, query.track_name) if part)
    if not keyword.strip():
        return []

    params: dict[str, object] = {"ver": 1, "man": "yes", "client": "mobi", "keyword": keyword}
    if query.duration_ms:
        params["duration"] = query.duration_ms
        params["hash"] = ""

    try:
        search = http.fetch_json(SEARCH_URL, params)
    except http.HttpError as exc:
        raise ProviderError(f"search failed: {exc.message}", provider=PROVIDER_ID) from exc

    entry = _pick((search or {}).get("candidates") or [], query)
    if entry is None:
        return []

    # The access key expires within seconds, so search and download stay
    # back-to-back and nothing about the credential is cached.
    try:
        payload = _download(entry, "krc")
    except http.HttpError as exc:
        raise ProviderError(f"download failed: {exc.message}", provider=PROVIDER_ID) from exc

    from ..converters.krc import krc_to_lrc
    from ..lrc import detect_format, normalize_lrc

    if payload:
        try:
            text = krc_to_lrc(decode_krc(payload))
        except KrcDecodeError:
            text = ""
        if text.strip():
            content = normalize_lrc(text)
            fmt = detect_format(content)
            return [
                LyricsCandidate(
                    content=content,
                    format=fmt,
                    provider=PROVIDER_ID,
                    provider_label=PROVIDER_LABEL,
                    sync_level="word" if fmt == "enhanced-lrc" else "line",
                )
            ]

    # Fallback: plain line-level LRC, no obfuscation.
    try:
        fallback = _download(entry, "lrc")
    except http.HttpError as exc:
        raise ProviderError(f"download failed: {exc.message}", provider=PROVIDER_ID) from exc

    if fallback:
        try:
            text = base64.b64decode(fallback).decode("utf-8", errors="replace")
        except (binascii.Error, ValueError):
            text = fallback
        content = normalize_lrc(text)
        if content.strip():
            return [
                LyricsCandidate(
                    content=content,
                    format=detect_format(content),
                    provider=PROVIDER_ID,
                    provider_label=PROVIDER_LABEL,
                    sync_level="line",
                )
            ]

    return []


kugou_provider: LyricsProviderProtocol = type(
    "KugouProvider",
    (),
    {
        "id": PROVIDER_ID,
        "label": PROVIDER_LABEL,
        "fetch": staticmethod(fetch),
    },
)()
