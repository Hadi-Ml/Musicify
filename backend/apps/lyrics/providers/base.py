"""Provider-agnostic types for lyric collection."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class LyricsQuery:
    track_name: str
    artist_name: str
    album_name: str = ""
    duration_seconds: float | None = None
    #: Reserved for providers keyed by a YouTube video id (Unison, YT Music).
    video_id: str = ""

    @property
    def duration_ms(self) -> int | None:
        if self.duration_seconds is None:
            return None
        return int(round(self.duration_seconds * 1000))

    def cache_fragment(self) -> str:
        duration = int(round(self.duration_seconds or 0))
        return "::".join(
            part.strip().lower()
            for part in (self.artist_name, self.track_name, self.album_name, str(duration))
        )


@dataclass(frozen=True)
class LyricsCandidate:
    """One provider's answer. Persisting is the service layer's job."""

    content: str
    format: str  # 'enhanced-lrc' | 'lrc' | 'plain'
    provider: str
    provider_label: str
    #: 'syllable' | 'word' | 'line' | 'plain'
    sync_level: str = "line"
    instrumental: bool = False

    @property
    def usable(self) -> bool:
        return not self.instrumental and bool(self.content.strip())

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "LyricsCandidate":
        return cls(**{key: data[key] for key in data if key in cls.__dataclass_fields__})


class ProviderError(Exception):
    """A provider failed in a way the caller should report but not crash on."""

    code = "provider_error"

    def __init__(self, message: str, *, provider: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.provider = provider


class ProviderUnavailable(ProviderError):
    """The provider is intentionally disabled (captcha, dead endpoint, ...)."""

    code = "unavailable"


@runtime_checkable
class LyricsProvider(Protocol):
    id: str
    label: str

    def fetch(self, query: LyricsQuery) -> list[LyricsCandidate]:
        """Return zero or more candidates. Raise ProviderError on failure."""


@dataclass
class ResolveResult:
    candidate: LyricsCandidate | None = None
    errors: list[tuple[str, str]] = field(default_factory=list)
    instrumental: bool = False
    providers_tried: list[str] = field(default_factory=list)

    @property
    def error_message(self) -> str:
        return "; ".join(f"{provider}: {message}" for provider, message in self.errors)
