"""Lyrics service layer: shared versions, cross-user cache and user overlays."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.catalog.models import Track

from .lrc import detect_format, validate_lrc
from .models import Lyrics, LyricsCacheEntry, UserLyrics
from .providers.base import LyricsCandidate, LyricsProvider, LyricsQuery, ResolveResult
from .providers.registry import resolve_lyrics

CACHE_VERSION = "v1"


def _cache_version() -> str:
    return str(getattr(settings, "LYRICS_CACHE_VERSION", CACHE_VERSION))


@transaction.atomic
def create_lyrics_version(
    *, track, lrc_text, source, activate=True, provider_name=""
) -> Lyrics:
    """Append a new canonical lyrics version, optionally activating it."""
    Track.objects.select_for_update().get(pk=track.pk)

    if activate:
        Lyrics.objects.filter(track=track, is_active=True).update(is_active=False)

    next_version = (
        Lyrics.objects.filter(track=track).aggregate(Max("version_number"))[
            "version_number__max"
        ]
        or 0
    ) + 1

    return Lyrics.objects.create(
        track=track,
        version_number=next_version,
        lrc_text=lrc_text,
        source=source,
        provider_name=provider_name,
        is_active=activate,
    )


def get_active_lyrics(track) -> Lyrics | None:
    return Lyrics.objects.filter(track=track, is_active=True).first()


def get_effective_lyrics(track, account=None) -> tuple[Lyrics | UserLyrics | None, str]:
    """Resolve what a user should see: private overlay wins over canonical."""
    if account is not None:
        overlay = UserLyrics.objects.filter(track=track, account=account).first()
        if overlay is not None:
            return overlay, "user"
    canonical = get_active_lyrics(track)
    return canonical, "canonical"


def query_for_track(track) -> LyricsQuery:
    """Build a provider query from canonical rows, never user input."""
    links = list(track.track_artists.select_related("artist").all())
    primary = next(
        (link for link in links if link.role == link.Role.PRIMARY),
        links[0] if links else None,
    )
    artist_name = primary.artist.name if primary else ""

    return LyricsQuery(
        track_name=track.title,
        artist_name=artist_name,
        album_name=track.album,
        duration_seconds=float(track.duration_sec) if track.duration_sec else None,
    )


@dataclass
class StoredLyricsResult:
    lyrics: Lyrics | None
    candidate: LyricsCandidate | None
    created: bool = False
    instrumental: bool = False
    errors: list[tuple[str, str]] = field(default_factory=list)
    cache_hit: bool = False

    @property
    def error_message(self) -> str:
        return "; ".join(f"{provider}: {message}" for provider, message in self.errors)


def _cache_lookup(track) -> tuple[LyricsCacheEntry | None, bool]:
    if not track.track_key:
        return None, False
    entry = LyricsCacheEntry.objects.filter(
        track_key=track.track_key, cache_version=_cache_version()
    ).first()
    if entry is None:
        return None, False
    if entry.stale_after is not None and entry.stale_after <= timezone.now():
        # Serve stale data now but let the caller decide to refresh in the
        # background; Phase 2.5 keeps the request synchronous for simplicity.
        return entry, True
    return entry, False


def _store_cache(track, candidate: LyricsCandidate | None, *, instrumental: bool) -> None:
    if not track.track_key:
        return
    ttl_days = int(getattr(settings, "LYRICS_DB_CACHE_TTL_DAYS", 30))
    stale_after = timezone.now() + timedelta(days=ttl_days) if ttl_days > 0 else None
    if candidate is not None:
        LyricsCacheEntry.objects.update_or_create(
            track_key=track.track_key,
            cache_version=_cache_version(),
            defaults={
                "status": LyricsCacheEntry.Status.HIT,
                "content": candidate.content,
                "format": candidate.format,
                "provider_name": candidate.provider,
                "stale_after": stale_after,
            },
        )
    else:
        LyricsCacheEntry.objects.update_or_create(
            track_key=track.track_key,
            cache_version=_cache_version(),
            defaults={
                "status": (
                    LyricsCacheEntry.Status.INSTRUMENTAL
                    if instrumental
                    else LyricsCacheEntry.Status.MISS
                ),
                "content": "",
                "format": "",
                "provider_name": "",
                "stale_after": stale_after,
            },
        )


def _candidate_from_cache(entry: LyricsCacheEntry) -> LyricsCandidate | None:
    if entry.status != LyricsCacheEntry.Status.HIT or not entry.content:
        return None
    fmt = entry.format or detect_format(entry.content)
    return LyricsCandidate(
        content=entry.content,
        format=fmt,
        provider=entry.provider_name or "cache",
        provider_label=(entry.provider_name or "cache").upper(),
        sync_level="word" if fmt == "enhanced-lrc" else "line",
    )


@transaction.atomic
def resolve_and_store(
    track,
    *,
    providers: list[LyricsProvider] | None = None,
    force: bool = False,
) -> StoredLyricsResult:
    """Resolve lyrics once per canonical track and persist the winner.

    A persistent cache hit means a second user who adds the same recording
    never reaches the network. ``force`` bypasses both caches.
    """
    active = get_active_lyrics(track)

    if not force:
        entry, stale = _cache_lookup(track)
        if entry is not None and entry.status != LyricsCacheEntry.Status.HIT:
            return StoredLyricsResult(
                lyrics=active,
                candidate=None,
                instrumental=entry.status
                == LyricsCacheEntry.Status.INSTRUMENTAL,
                cache_hit=True,
            )
        if entry is not None and entry.status == LyricsCacheEntry.Status.HIT:
            candidate = _candidate_from_cache(entry)
            if candidate is not None:
                # Keep the per-track active version in sync with the shared
                # cache without creating a duplicate on every request.
                if (
                    active is None
                    or active.lrc_text != candidate.content
                    or active.provider_name != candidate.provider
                ):
                    if not (active is not None and active.source == Lyrics.Source.MANUAL):
                        lyrics = create_lyrics_version(
                            track=track,
                            lrc_text=candidate.content,
                            source=Lyrics.Source.PROVIDER,
                            provider_name=candidate.provider,
                        )
                        return StoredLyricsResult(
                            lyrics=lyrics,
                            candidate=candidate,
                            created=True,
                            cache_hit=True,
                        )
                return StoredLyricsResult(
                    lyrics=active,
                    candidate=candidate,
                    cache_hit=True,
                    # ``stale`` is intentionally not surfaced as an error; a
                    # caller may enqueue a refresh later.
                )

    query = query_for_track(track)
    result: ResolveResult = resolve_lyrics(query, providers=providers)
    candidate = result.candidate
    _store_cache(track, candidate, instrumental=result.instrumental)

    if candidate is None:
        return StoredLyricsResult(
            lyrics=active,
            candidate=None,
            instrumental=result.instrumental,
            errors=result.errors,
        )

    # A manual version is a human decision; background collection never
    # silently replaces it. Explicit refresh may still override.
    if not force and active is not None and active.source == Lyrics.Source.MANUAL:
        return StoredLyricsResult(
            lyrics=active,
            candidate=candidate,
            created=False,
            errors=result.errors,
        )

    if (
        not force
        and active is not None
        and active.lrc_text == candidate.content
        and active.provider_name == candidate.provider
    ):
        return StoredLyricsResult(
            lyrics=active,
            candidate=candidate,
            created=False,
            errors=result.errors,
        )

    lyrics = create_lyrics_version(
        track=track,
        lrc_text=candidate.content,
        source=Lyrics.Source.PROVIDER,
        provider_name=candidate.provider,
    )
    return StoredLyricsResult(
        lyrics=lyrics,
        candidate=candidate,
        created=True,
        errors=result.errors,
    )


def save_user_lyrics(
    *,
    track,
    account,
    content: str,
    origin: str = UserLyrics.Origin.EDITED,
    base_version: Lyrics | None = None,
) -> UserLyrics:
    text = validate_lrc(content)
    overlay, _ = UserLyrics.objects.update_or_create(
        track=track,
        account=account,
        defaults={
            "lrc_text": text,
            "format": detect_format(text),
            "origin": origin,
            "base_version": base_version or get_active_lyrics(track),
        },
    )
    return overlay


def delete_user_lyrics(*, track, account) -> bool:
    deleted, _ = UserLyrics.objects.filter(track=track, account=account).delete()
    return bool(deleted)


def serialize_lyrics(lyrics, *, source: str) -> dict:
    """Shape shared by the lyrics API and the frontend's ResolvedLyrics."""
    content = lyrics.lrc_text
    fmt = detect_format(content)
    provider_name = getattr(lyrics, "provider_name", "") or ""
    if source == "user":
        provider = "user"
        provider_label = "Your lyrics"
    else:
        provider = provider_name or getattr(lyrics, "source", "provider")
        provider_label = provider_name.upper() if provider_name else "Musicify"
    return {
        "content": content,
        "format": fmt,
        "provider": provider,
        "providerLabel": provider_label,
        "wordTimed": fmt == "enhanced-lrc",
        "source": source,
        "version": getattr(lyrics, "version_number", None),
        "updatedAt": lyrics.updated_at.isoformat() if lyrics.updated_at else None,
    }


def lyrics_etag(lyrics) -> str:
    import hashlib

    payload = f"{lyrics.lrc_text}|{getattr(lyrics, 'updated_at', '')}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
