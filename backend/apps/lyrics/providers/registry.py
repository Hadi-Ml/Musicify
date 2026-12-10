"""Ordered lyric-provider chain.

Adding a source is meant to be a one-file change: implement
``id``/``label``/``fetch`` and append it to :data:`KNOWN_PROVIDERS`.
"""

from __future__ import annotations

from django.conf import settings

from .. import cache as lyric_cache
from ..lrc import pick_best
from .base import LyricsCandidate, LyricsProvider, LyricsQuery, ProviderError, ResolveResult
from .kugou import kugou_provider
from .lrclib import lrclib_provider
from .stubs import betterlyrics_provider, lyricsplus_provider

#: Registry order is the tie-breaker when two candidates look equally good.
KNOWN_PROVIDERS: dict[str, LyricsProvider] = {
    lrclib_provider.id: lrclib_provider,
    kugou_provider.id: kugou_provider,
    lyricsplus_provider.id: lyricsplus_provider,
    betterlyrics_provider.id: betterlyrics_provider,
}

DEFAULT_ORDER = ("lrclib", "kugou")


class CachedProvider:
    """Cache wrapper: hits, misses and instrumental answers are all remembered."""

    def __init__(self, inner: LyricsProvider) -> None:
        self._inner = inner

    @property
    def id(self) -> str:
        return self._inner.id

    @property
    def label(self) -> str:
        return self._inner.label

    def fetch(self, query: LyricsQuery) -> list[LyricsCandidate]:
        cached = lyric_cache.get(self.id, query)
        if cached is not None:
            return cached
        if lyric_cache.is_miss(self.id, query):
            return []

        candidates = self._inner.fetch(query) or []
        # ``put`` records a negative entry for an empty answer.
        lyric_cache.put(self.id, query, candidates)
        return candidates


def build_providers(
    ids: list[str] | tuple[str, ...] | None = None,
    *,
    cached: bool = True,
) -> list[LyricsProvider]:
    configured = ids if ids is not None else getattr(settings, "LYRICS_PROVIDER_ORDER", DEFAULT_ORDER)
    providers: list[LyricsProvider] = []
    for provider_id in configured:
        key = str(provider_id).strip().lower()
        if key == "kugou" and not getattr(settings, "KUGOU_ENABLED", True):
            continue
        provider = KNOWN_PROVIDERS.get(key)
        if provider is not None:
            providers.append(CachedProvider(provider) if cached else provider)
    return providers


def resolve_lyrics(
    query: LyricsQuery,
    providers: list[LyricsProvider] | None = None,
) -> ResolveResult:
    """Ask every provider, isolate failures, then pick the best candidate."""
    chain = providers if providers is not None else build_providers()
    collected: list[LyricsCandidate] = []
    errors: list[tuple[str, str]] = []
    tried: list[str] = []
    instrumental = False

    for provider in chain:
        tried.append(provider.id)
        try:
            candidates = provider.fetch(query) or []
        except ProviderError as exc:
            errors.append((provider.id, exc.message))
            continue
        except Exception as exc:  # noqa: BLE001 - one provider must not kill the chain
            errors.append((provider.id, str(exc)))
            continue

        if any(candidate.instrumental for candidate in candidates):
            instrumental = True
        collected.extend(candidate for candidate in candidates if candidate.usable)

    return ResolveResult(
        candidate=pick_best(collected),
        errors=errors,
        instrumental=instrumental,
        providers_tried=tried,
    )
