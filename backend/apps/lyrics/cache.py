"""Provider response cache.

Lyric lookups are slow and rate-limited upstream, so both hits and misses are
cached in Redis. Keys are versioned: bump ``CACHE_VERSION`` to invalidate every
entry after a normalisation or ranking change.

A provider may answer with zero, one or several candidates, so the cached value
is always a list.
"""

from __future__ import annotations

from django.conf import settings
from django.core.cache import cache

from .providers.base import LyricsCandidate, LyricsProvider, LyricsQuery

CACHE_VERSION = "v1"
KEY_PREFIX = f"musicify:lyrics:{CACHE_VERSION}"


def _keys(provider_id: str, query: LyricsQuery) -> tuple[str, str]:
    base = f"{KEY_PREFIX}:{provider_id}:{query.cache_fragment()}"
    return f"{base}:hit", f"{base}:miss"


def _ttl(name: str, default: int) -> int:
    return int(getattr(settings, name, default))


def get(provider_id: str, query: LyricsQuery) -> list[LyricsCandidate] | None:
    hit_key, _ = _keys(provider_id, query)
    payload = cache.get(hit_key)
    if not payload:
        return None
    try:
        return [LyricsCandidate.from_dict(item) for item in payload]
    except (TypeError, KeyError):
        return None


def put(
    provider_id: str, query: LyricsQuery, candidates: list[LyricsCandidate]
) -> None:
    if not candidates:
        mark_miss(provider_id, query)
        return
    hit_key, _ = _keys(provider_id, query)
    cache.set(
        hit_key,
        [candidate.to_dict() for candidate in candidates],
        _ttl("LYRICS_CACHE_TTL", 7 * 24 * 3600),
    )


def mark_miss(provider_id: str, query: LyricsQuery) -> None:
    _, miss_key = _keys(provider_id, query)
    cache.set(miss_key, True, _ttl("LYRICS_NEGATIVE_TTL", 3600))


def is_miss(provider_id: str, query: LyricsQuery) -> bool:
    _, miss_key = _keys(provider_id, query)
    return bool(cache.get(miss_key))


def clear_provider(provider_id: str, query: LyricsQuery) -> None:
    hit_key, miss_key = _keys(provider_id, query)
    cache.delete_many([hit_key, miss_key])


def clear_query(query: LyricsQuery, providers: list[LyricsProvider] | None = None) -> None:
    from .providers.registry import build_providers

    for provider in providers or build_providers():
        clear_provider(provider.id, query)
