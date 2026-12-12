"""Discovery feed for the public home page.

The feed is deliberately global and cacheable. It contains no per-user state
(library memberships or lyric edits), so one Redis entry can serve every
visitor. A Celery beat task refreshes it in the background; mutations clear it
so a fresh upload or a new library save becomes visible promptly.
"""

from __future__ import annotations

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, Q
from django.utils import timezone

from .genres import clean_genre
from .models import Genre, Track, TrackArtist
from .serializers import (
    HomeArtistSerializer,
    HomeGenreSerializer,
    HomeTrackSerializer,
)

HOME_FEED_CACHE_KEY = "catalog:home:v4"
SECTION_LIMIT = 12
GENRE_LIMIT = 8
ARTIST_LIMIT = 8


def _public_tracks():
    return Track.objects.filter(
        visibility=Track.Visibility.PUBLIC,
        moderation_status=Track.ModerationStatus.ACTIVE,
    )


def _decorated_tracks():
    return _public_tracks().select_related("artwork", "audio_file__blob").prefetch_related(
        "track_artists__artist", "genres"
    )


def _poster_url(track: Track | None) -> str | None:
    if track is None:
        return None
    if track.artwork_id and track.artwork is not None:
        return f"/api/artwork/{track.artwork.sha256}/"
    return track.artwork_url or None


def _build_genres() -> tuple[list[dict], int]:
    rows = list(
        Genre.objects.filter(
            tracks__visibility=Track.Visibility.PUBLIC,
            tracks__moderation_status=Track.ModerationStatus.ACTIVE,
        )
        .annotate(track_count=Count("tracks", distinct=True))
        .order_by("-track_count", "name")
    )

    # Group case-insensitively so "Metal" and "metal" do not become two tiles.
    grouped: dict[str, dict] = {}
    for row in rows:
        name = clean_genre(row.name)
        if name is None:
            continue
        key = name.casefold()
        current = grouped.get(key)
        if current is None:
            grouped[key] = {
                "name": name,
                "track_count": int(row.track_count),
            }
        else:
            current["track_count"] += int(row.track_count)

    total = len(grouped)
    ordered = sorted(grouped.values(), key=lambda item: (-item["track_count"], item["name"]))
    genres: list[dict] = []
    for item in ordered[:GENRE_LIMIT]:
        base = _public_tracks().filter(genres__name__iexact=item["name"])
        latest = (
            base.filter(Q(artwork__isnull=False) | ~Q(artwork_url=""))
            .select_related("artwork")
            .order_by("-created_at")
            .first()
        )
        if latest is None:
            latest = base.select_related("artwork").order_by("-created_at").first()
        if latest is None:
            continue
        genres.append(
            {
                "name": item["name"],
                "trackCount": item["track_count"],
                "posterUrl": _poster_url(latest),
                "sampleTrackId": str(latest.id),
            }
        )
    return HomeGenreSerializer(genres, many=True).data, total


def _build_artists() -> tuple[list[dict], int]:
    artist_links = TrackArtist.objects.filter(
        track__visibility=Track.Visibility.PUBLIC,
        track__moderation_status=Track.ModerationStatus.ACTIVE,
    )
    total = artist_links.values("artist_id").distinct().count()
    rows = list(
        artist_links.values("artist_id", "artist__name")
        .annotate(track_count=Count("track", distinct=True))
        .order_by("-track_count", "artist__name")[:ARTIST_LIMIT]
    )

    artists: list[dict] = []
    for row in rows:
        base = _public_tracks().filter(track_artists__artist_id=row["artist_id"]).distinct()
        latest = (
            base.filter(Q(artwork__isnull=False) | ~Q(artwork_url=""))
            .select_related("artwork")
            .order_by("-created_at")
            .first()
        )
        if latest is None:
            latest = base.select_related("artwork").order_by("-created_at").first()
        artists.append(
            {
                "id": str(row["artist_id"]),
                "name": row["artist__name"],
                "trackCount": int(row["track_count"]),
                "posterUrl": _poster_url(latest),
                "sampleTrackId": str(latest.id) if latest else None,
            }
        )
    return HomeArtistSerializer(artists, many=True).data, total


def build_home_feed() -> dict:
    """Build the whole payload with a bounded number of queries."""
    new_releases = list(_decorated_tracks().order_by("-created_at")[:SECTION_LIMIT])
    popular = list(
        _decorated_tracks()
        .annotate(library_count=Count("user_songs", distinct=True))
        .order_by("-library_count", "-created_at")[:SECTION_LIMIT]
    )
    genres, genre_total = _build_genres()
    artists, artist_total = _build_artists()

    return {
        "generatedAt": timezone.now().isoformat(),
        "newReleases": HomeTrackSerializer(new_releases, many=True).data,
        "popular": HomeTrackSerializer(popular, many=True).data,
        "genres": genres,
        "artists": artists,
        "stats": {
            "tracks": _public_tracks().count(),
            "artists": artist_total,
            "genres": genre_total,
        },
    }


def get_home_feed() -> dict:
    payload = cache.get(HOME_FEED_CACHE_KEY)
    if payload is None:
        payload = build_home_feed()
        cache.set(
            HOME_FEED_CACHE_KEY,
            payload,
            timeout=getattr(settings, "HOME_FEED_CACHE_SECONDS", 600),
        )
    return payload


def invalidate_home_feed() -> None:
    cache.delete(HOME_FEED_CACHE_KEY)
