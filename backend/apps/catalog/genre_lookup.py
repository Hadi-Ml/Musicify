"""Free metadata-based genre lookup for imported and uploaded tracks.

Spotify does not expose a track's genre in the downloader metadata (and the
Sunnify CLI returns only title, artists, album and duration). Deezer's public
API does expose album genres and does not need an API key, so it is used as a
best-effort enrichment source.

Every lookup is cached, including negative answers, because an album import
asks the same question once per track. A failed lookup never blocks an upload
or an import: the track simply keeps its existing/manual genre.
"""

from __future__ import annotations

import hashlib
import logging
import re
import unicodedata
from typing import Any

import requests
from django.conf import settings
from django.core.cache import cache

from .models import Track, TrackArtist

logger = logging.getLogger(__name__)

DEEZER_API = "https://api.deezer.com"
DEFAULT_TIMEOUT = 5
DEFAULT_CACHE_SECONDS = 60 * 60 * 24 * 30
DEFAULT_NEGATIVE_CACHE_SECONDS = 60 * 60 * 24
UNKNOWN_GENRE = "__musicify_genre_miss__"

_session: requests.Session | None = None


def _get_session() -> requests.Session:
    global _session
    if _session is None:
        session = requests.Session()
        session.headers.update(
            {
                "User-Agent": getattr(
                    settings,
                    "GENRE_LOOKUP_USER_AGENT",
                    "Musicify/0.1 (+https://musicify.local)",
                ),
                "Accept": "application/json",
            }
        )
        _session = session
    return _session


def reset_session() -> None:
    """Drop the cached HTTP session; used by tests that change settings."""
    global _session
    _session = None


def _normalise(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "").casefold()
    value = re.sub(r"\([^)]*\)|\[[^]]*\]", " ", value)
    value = re.sub(r"\b(feat|ft|featuring)\.?\b", " ", value)
    value = re.sub(r"[^\w\s]", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def _query_text(value: str) -> str:
    """Escape quotes so a title cannot break Deezer's field query."""
    return " ".join((value or "").replace('"', " ").split())


def _cache_key(title: str, artist: str, album: str, duration_sec: int) -> str:
    payload = "|".join(
        [
            _normalise(title),
            _normalise(artist),
            _normalise(album),
            str(round(max(0, duration_sec) / 5) * 5),
        ]
    )
    return f"catalog:genre:{hashlib.sha256(payload.encode()).hexdigest()[:32]}"


def _get_json(url: str, params: dict[str, Any] | None = None) -> Any:
    timeout = getattr(settings, "GENRE_LOOKUP_TIMEOUT", DEFAULT_TIMEOUT)
    response = _get_session().get(url, params=params, timeout=timeout)
    response.raise_for_status()
    return response.json()


def _artist_matches(wanted: str, candidate: str) -> bool:
    wanted_norm = _normalise(wanted)
    candidate_norm = _normalise(candidate)
    if not wanted_norm or not candidate_norm:
        return True
    if wanted_norm == candidate_norm:
        return True
    parts = {_normalise(part) for part in re.split(r"[,&]", wanted)}
    return candidate_norm in parts or any(
        part and part in candidate_norm for part in parts
    )


def _duration(entry: dict[str, Any]) -> int:
    try:
        return max(0, int(entry.get("duration") or 0))
    except (TypeError, ValueError):
        return 0


def _pick_candidate(
    results: list[dict[str, Any]],
    *,
    title: str,
    artist: str,
    album: str,
    duration_sec: int,
) -> dict[str, Any] | None:
    wanted_title = _normalise(title)
    wanted_album = _normalise(album)
    best: tuple[int, dict[str, Any]] | None = None

    for entry in results:
        if not isinstance(entry, dict):
            continue
        if _normalise(str(entry.get("title") or "")) != wanted_title:
            continue
        candidate_artist = str((entry.get("artist") or {}).get("name") or "")
        if not _artist_matches(artist, candidate_artist):
            continue

        score = 0
        candidate_album = str((entry.get("album") or {}).get("title") or "")
        if wanted_album and _normalise(candidate_album) == wanted_album:
            score += 2
        candidate_duration = _duration(entry)
        if duration_sec and candidate_duration:
            if abs(candidate_duration - duration_sec) <= 3:
                score += 2
            elif abs(candidate_duration - duration_sec) <= 10:
                score += 1

        if best is None or score > best[0]:
            best = (score, entry)

    return best[1] if best else None


def lookup_genres(
    *,
    title: str,
    artist: str,
    album: str = "",
    duration_sec: int = 0,
) -> list[str]:
    """Return Deezer album genres, or ``[]`` when no exact match is found."""
    if not getattr(settings, "GENRE_LOOKUP_ENABLED", True):
        return []
    if not (title or "").strip():
        return []

    key = _cache_key(title, artist, album, duration_sec)
    cached = cache.get(key)
    if cached == UNKNOWN_GENRE:
        return []
    if isinstance(cached, list):
        return [str(name) for name in cached]

    query_parts = [f'track:"{_query_text(title)}"']
    if artist:
        query_parts.append(f'artist:"{_query_text(artist)}"')

    try:
        payload = _get_json(
            f"{DEEZER_API}/search",
            {"q": " ".join(query_parts), "limit": 10},
        )
    except (requests.RequestException, ValueError) as exc:
        logger.debug("genre lookup search failed for %s: %s", title, exc)
        return []

    results = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(results, list):
        return []

    candidate = _pick_candidate(
        results,
        title=title,
        artist=artist,
        album=album,
        duration_sec=duration_sec,
    )
    if candidate is None:
        cache.set(
            key,
            UNKNOWN_GENRE,
            timeout=getattr(
                settings, "GENRE_LOOKUP_NEGATIVE_CACHE_SECONDS", DEFAULT_NEGATIVE_CACHE_SECONDS
            ),
        )
        return []

    album_id = (candidate.get("album") or {}).get("id")
    if not album_id:
        return []

    try:
        album_payload = _get_json(f"{DEEZER_API}/album/{album_id}")
    except (requests.RequestException, ValueError) as exc:
        logger.debug("genre lookup album failed for %s: %s", title, exc)
        return []

    names: list[str] = []
    genres = album_payload.get("genres") if isinstance(album_payload, dict) else None
    if isinstance(genres, dict):
        for genre in genres.get("data") or []:
            name = str((genre or {}).get("name") or "").strip()
            if name:
                names.append(name)

    cache.set(
        key,
        names,
        timeout=getattr(settings, "GENRE_LOOKUP_CACHE_SECONDS", DEFAULT_CACHE_SECONDS),
    )
    return names


def lookup_track_genres(track: Track) -> list[str]:
    links = list(track.track_artists.select_related("artist").all())
    primary = next(
        (link for link in links if link.role == TrackArtist.Role.PRIMARY),
        links[0] if links else None,
    )
    artist = primary.artist.name if primary else ""
    return lookup_genres(
        title=track.title,
        artist=artist,
        album=track.album,
        duration_sec=track.duration_sec,
    )
