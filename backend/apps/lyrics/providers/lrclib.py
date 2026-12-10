"""LRCLIB provider.

LRCLIB is the primary source: no key, no account, CORS-open, and the only free
catalogue that regularly returns word-tagged enhanced LRC.
"""

from __future__ import annotations

from . import http
from .base import LyricsCandidate, LyricsProvider as LyricsProviderProtocol, LyricsQuery, ProviderError

BASE_URL = "https://lrclib.net/api"
PROVIDER_ID = "lrclib"
PROVIDER_LABEL = "LRCLIB"
#: Reject a /search hit whose duration is further away than this.
SEARCH_DURATION_TOLERANCE_MS = 5000


def _candidate_from(data: dict) -> LyricsCandidate | None:
    if data.get("instrumental"):
        return LyricsCandidate(
            content="",
            format="plain",
            provider=PROVIDER_ID,
            provider_label=PROVIDER_LABEL,
            sync_level="plain",
            instrumental=True,
        )

    synced = (data.get("syncedLyrics") or "").strip()
    if synced:
        from ..lrc import detect_format, normalize_lrc, strip_word_tags

        content = normalize_lrc(synced)
        fmt = detect_format(content)
        # Mixed word-tagged/line-tagged files are downgraded to line level.
        if fmt == "lrc" and "<" in content:
            content = normalize_lrc(strip_word_tags(content))
            fmt = detect_format(content)
        return LyricsCandidate(
            content=content,
            format=fmt,
            provider=PROVIDER_ID,
            provider_label=PROVIDER_LABEL,
            sync_level="word" if fmt == "enhanced-lrc" else "line",
        )

    plain = (data.get("plainLyrics") or "").strip()
    if plain:
        return LyricsCandidate(
            content=plain,
            format="plain",
            provider=PROVIDER_ID,
            provider_label=PROVIDER_LABEL,
            sync_level="plain",
        )

    return None


def _search_results(query: LyricsQuery, *, include_album: bool) -> list[dict]:
    params = {"track_name": query.track_name, "artist_name": query.artist_name}
    if include_album and query.album_name:
        params["album_name"] = query.album_name
    try:
        results = http.fetch_json(f"{BASE_URL}/search", params)
    except http.HttpError as exc:
        raise ProviderError(f"search failed: {exc.message}", provider=PROVIDER_ID) from exc
    return results if isinstance(results, list) else []


def _search(query: LyricsQuery) -> list[LyricsCandidate]:
    results = _search_results(query, include_album=True)
    # Release/compilation albums differ from the recording's original album, so
    # retry without the album filter before declaring the track missing.
    if not results and query.album_name:
        results = _search_results(query, include_album=False)

    if not results:
        return []

    wanted = query.duration_ms
    if wanted:
        results = sorted(
            results,
            key=lambda item: abs(int(item.get("duration") or 0) * 1000 - wanted),
        )
        best = results[0]
        delta = abs(int(best.get("duration") or 0) * 1000 - wanted)
        if delta > SEARCH_DURATION_TOLERANCE_MS:
            return []
    else:
        best = results[0]

    candidate = _candidate_from(best)
    return [candidate] if candidate else []


def fetch(query: LyricsQuery) -> list[LyricsCandidate]:
    params = {"track_name": query.track_name, "artist_name": query.artist_name}
    if query.album_name:
        params["album_name"] = query.album_name
    if query.duration_seconds:
        params["duration"] = int(round(query.duration_seconds))

    try:
        data = http.fetch_json(f"{BASE_URL}/get", params)
    except http.HttpError as exc:
        if exc.status_code == 404:
            return _search(query)
        raise ProviderError(f"lookup failed: {exc.message}", provider=PROVIDER_ID) from exc

    if not isinstance(data, dict):
        return []

    candidate = _candidate_from(data)
    return [candidate] if candidate else []


lrclib_provider: LyricsProviderProtocol = type(
    "LrclibProvider",
    (),
    {
        "id": PROVIDER_ID,
        "label": PROVIDER_LABEL,
        "fetch": staticmethod(fetch),
    },
)()
