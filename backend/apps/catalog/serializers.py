from rest_framework import serializers

from apps.lyrics.services import (
    get_effective_lyrics,
    lyrics_etag,
    serialize_lyrics,
)

from .access import can_manage_track, can_share_track, in_library
from .genres import clean_genre
from .models import ShareLink, Track, TrackArtist


def _artist_names(track: Track) -> list[str]:
    return [
        link.artist.name
        for link in track.track_artists.all()
    ]


def _primary_artist(track: Track) -> str:
    links = list(track.track_artists.all())
    primary = next(
        (link for link in links if link.role == TrackArtist.Role.PRIMARY),
        links[0] if links else None,
    )
    return primary.artist.name if primary else ""


class TrackSummarySerializer(serializers.ModelSerializer):
    artist = serializers.SerializerMethodField()
    artists = serializers.SerializerMethodField()
    genre = serializers.SerializerMethodField()
    genres = serializers.SerializerMethodField()
    durationSeconds = serializers.IntegerField(source="duration_sec", read_only=True)
    audioUrl = serializers.SerializerMethodField()
    posterUrl = serializers.SerializerMethodField()
    sourceType = serializers.CharField(source="source_type", read_only=True)
    inLibrary = serializers.SerializerMethodField()
    lyricsStatus = serializers.SerializerMethodField()
    canEditVisibility = serializers.SerializerMethodField()
    canShare = serializers.SerializerMethodField()

    class Meta:
        model = Track
        fields = (
            "id",
            "slug",
            "title",
            "artist",
            "artists",
            "album",
            "genre",
            "genres",
            "durationSeconds",
            "audioUrl",
            "posterUrl",
            "sourceType",
            "visibility",
            "inLibrary",
            "lyricsStatus",
            "canEditVisibility",
            "canShare",
            "created_at",
        )

    def get_artist(self, obj: Track) -> str:
        return _primary_artist(obj)

    def get_artists(self, obj: Track) -> list[str]:
        return _artist_names(obj)

    def get_genre(self, obj: Track) -> str:
        return clean_genre(obj.genre) or ""

    def get_genres(self, obj: Track) -> list[str]:
        names = [
            clean_genre(genre.name)
            for genre in obj.genres.all()
        ]
        cleaned = [name for name in names if name]
        if cleaned:
            return cleaned
        primary = clean_genre(obj.genre)
        return [primary] if primary else []

    def _media_url(self, path: str) -> str:
        share_token = self.context.get("share_token")
        if share_token:
            path = f"{path}?share={share_token}"
        request = self.context.get("request")
        return request.build_absolute_uri(path) if request else path

    def get_audioUrl(self, obj: Track) -> str | None:
        audio = getattr(obj, "audio_file", None)
        if audio is None:
            return None
        return self._media_url(f"/api/audio/{audio.blob.sha256}/")

    def get_posterUrl(self, obj: Track) -> str | None:
        if obj.artwork_id:
            return self._media_url(f"/api/artwork/{obj.artwork.sha256}/")
        return obj.artwork_url or None

    def get_inLibrary(self, obj: Track) -> bool:
        request = self.context.get("request")
        account = getattr(request, "user", None)
        if account is None or not account.is_authenticated:
            return False
        return in_library(obj, account)

    def get_lyricsStatus(self, obj: Track) -> str:
        request = self.context.get("request")
        account = getattr(request, "user", None)
        if account is not None and account.is_authenticated:
            lyrics, _ = get_effective_lyrics(obj, account)
        else:
            lyrics, _ = get_effective_lyrics(obj)
        return "ready" if lyrics is not None else "missing"

    def get_canEditVisibility(self, obj: Track) -> bool:
        request = self.context.get("request")
        account = getattr(request, "user", None)
        return bool(account and account.is_authenticated and can_manage_track(obj, account))

    def get_canShare(self, obj: Track) -> bool:
        request = self.context.get("request")
        account = getattr(request, "user", None)
        return bool(account and account.is_authenticated and can_share_track(obj, account))


class TrackDetailSerializer(TrackSummarySerializer):
    lyrics = serializers.SerializerMethodField()
    lyricsSource = serializers.SerializerMethodField()
    lyricsVersion = serializers.SerializerMethodField()
    lyricsEtag = serializers.SerializerMethodField()
    canEditLyrics = serializers.SerializerMethodField()

    class Meta(TrackSummarySerializer.Meta):
        fields = TrackSummarySerializer.Meta.fields + (
            "lyrics",
            "lyricsSource",
            "lyricsVersion",
            "lyricsEtag",
            "canEditLyrics",
        )

    def _effective(self, obj: Track):
        request = self.context.get("request")
        account = getattr(request, "user", None)
        if account is not None and account.is_authenticated:
            return get_effective_lyrics(obj, account)
        return get_effective_lyrics(obj)

    def get_lyrics(self, obj: Track) -> dict | None:
        lyrics, source = self._effective(obj)
        if lyrics is None:
            return None
        return serialize_lyrics(lyrics, source=source)

    def get_lyricsSource(self, obj: Track) -> str | None:
        lyrics, source = self._effective(obj)
        return source if lyrics is not None else None

    def get_lyricsVersion(self, obj: Track) -> int | None:
        lyrics, _ = self._effective(obj)
        return getattr(lyrics, "version_number", None)

    def get_lyricsEtag(self, obj: Track) -> str | None:
        lyrics, _ = self._effective(obj)
        return lyrics_etag(lyrics) if lyrics is not None else None

    def get_canEditLyrics(self, obj: Track) -> bool:
        request = self.context.get("request")
        account = getattr(request, "user", None)
        return bool(account and account.is_authenticated)


class HomeTrackSerializer(serializers.ModelSerializer):
    """Lightweight, cacheable card payload for the discovery home page.

    Unlike :class:`TrackSummarySerializer` this never resolves per-user state
    (library membership or lyric edits), so the same JSON can be cached in
    Redis and served to every visitor.
    """

    artist = serializers.SerializerMethodField()
    artists = serializers.SerializerMethodField()
    genre = serializers.SerializerMethodField()
    genres = serializers.SerializerMethodField()
    durationSeconds = serializers.IntegerField(source="duration_sec", read_only=True)
    audioUrl = serializers.SerializerMethodField()
    posterUrl = serializers.SerializerMethodField()
    libraryCount = serializers.SerializerMethodField()

    class Meta:
        model = Track
        fields = (
            "id",
            "slug",
            "title",
            "artist",
            "artists",
            "album",
            "genre",
            "genres",
            "durationSeconds",
            "audioUrl",
            "posterUrl",
            "libraryCount",
            "created_at",
        )

    def get_artist(self, obj: Track) -> str:
        return _primary_artist(obj)

    def get_artists(self, obj: Track) -> list[str]:
        return _artist_names(obj)

    def get_genre(self, obj: Track) -> str:
        return clean_genre(obj.genre) or ""

    def get_genres(self, obj: Track) -> list[str]:
        names = [
            clean_genre(genre.name)
            for genre in obj.genres.all()
        ]
        cleaned = [name for name in names if name]
        if cleaned:
            return cleaned
        primary = clean_genre(obj.genre)
        return [primary] if primary else []

    def get_audioUrl(self, obj: Track) -> str | None:
        audio = getattr(obj, "audio_file", None)
        if audio is None:
            return None
        return f"/api/audio/{audio.blob.sha256}/"

    def get_posterUrl(self, obj: Track) -> str | None:
        if obj.artwork_id and obj.artwork is not None:
            return f"/api/artwork/{obj.artwork.sha256}/"
        return obj.artwork_url or None

    def get_libraryCount(self, obj: Track) -> int:
        return int(getattr(obj, "library_count", 0) or 0)


class HomeGenreSerializer(serializers.Serializer):
    name = serializers.CharField()
    trackCount = serializers.IntegerField()
    posterUrl = serializers.CharField(allow_null=True)
    sampleTrackId = serializers.CharField(allow_null=True)


class HomeArtistSerializer(serializers.Serializer):
    id = serializers.CharField()
    name = serializers.CharField()
    trackCount = serializers.IntegerField()
    posterUrl = serializers.CharField(allow_null=True)
    sampleTrackId = serializers.CharField(allow_null=True)


class UploadSerializer(serializers.Serializer):
    file = serializers.FileField()
    title = serializers.CharField(required=False, allow_blank=True, max_length=255)
    artist = serializers.CharField(required=False, allow_blank=True, max_length=255)
    album = serializers.CharField(required=False, allow_blank=True, max_length=255)
    genre = serializers.CharField(required=False, allow_blank=True, max_length=80)
    visibility = serializers.ChoiceField(
        choices=Track.Visibility.choices, required=False, default=Track.Visibility.UNLISTED
    )


class LyricsWriteSerializer(serializers.Serializer):
    content = serializers.CharField()
    base_version = serializers.IntegerField(required=False, allow_null=True)
    origin = serializers.ChoiceField(
        choices=(("edited", "edited"), ("uploaded", "uploaded")),
        required=False,
        default="edited",
    )


class VisibilityUpdateSerializer(serializers.Serializer):
    visibility = serializers.ChoiceField(choices=Track.Visibility.choices)


class ShareLinkSerializer(serializers.ModelSerializer):
    path = serializers.SerializerMethodField()

    class Meta:
        model = ShareLink
        fields = ("token", "path", "created_at", "expires_at")
        read_only_fields = fields

    def get_path(self, obj: ShareLink) -> str:
        return f"/share/{obj.token}"
