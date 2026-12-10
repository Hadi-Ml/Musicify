"""Lyric provider package."""

from .base import (
    LyricsCandidate,
    LyricsProvider,
    LyricsQuery,
    ProviderError,
    ProviderUnavailable,
    ResolveResult,
)

__all__ = [
    "LyricsCandidate",
    "LyricsProvider",
    "LyricsQuery",
    "ProviderError",
    "ProviderUnavailable",
    "ResolveResult",
]
