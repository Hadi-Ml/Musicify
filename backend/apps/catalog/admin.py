from django.contrib import admin

from .models import (
    Artist,
    Artwork,
    AudioBlob,
    AudioFile,
    FileScanResult,
    Genre,
    ShareLink,
    Track,
    TrackArtist,
    UserSong,
)


class TrackArtistInline(admin.TabularInline):
    model = TrackArtist
    extra = 1
    autocomplete_fields = ("artist",)


class AudioFileInline(admin.StackedInline):
    model = AudioFile
    extra = 0
    max_num = 1
    readonly_fields = ("id", "uploaded_at")


class FileScanResultInline(admin.TabularInline):
    model = FileScanResult
    extra = 0
    readonly_fields = ("id", "scanned_at")


@admin.register(Track)
class TrackAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "created_by",
        "genre",
        "visibility",
        "source_type",
        "moderation_status",
        "report_count",
        "created_at",
    )
    list_filter = ("visibility", "source_type", "moderation_status")
    search_fields = (
        "title",
        "album",
        "genre",
        "created_by__email",
        "spotify_track_url",
        "track_key",
    )
    readonly_fields = ("id", "created_at", "report_count", "track_key", "slug")
    inlines = (TrackArtistInline, AudioFileInline)
    filter_horizontal = ("genres",)
    list_select_related = ("created_by",)


@admin.register(Genre)
class GenreAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)


@admin.register(UserSong)
class UserSongAdmin(admin.ModelAdmin):
    list_display = ("account", "track", "source", "added_at")
    list_filter = ("source",)
    search_fields = ("account__email", "track__title")
    readonly_fields = ("id", "added_at")


@admin.register(Artwork)
class ArtworkAdmin(admin.ModelAdmin):
    list_display = ("sha256", "mime", "size_bytes", "created_at")
    search_fields = ("sha256",)
    readonly_fields = ("id", "created_at")


@admin.register(AudioBlob)
class AudioBlobAdmin(admin.ModelAdmin):
    list_display = ("sha256", "format", "size_bytes", "duration_ms", "created_at")
    list_filter = ("format",)
    search_fields = ("sha256",)
    readonly_fields = ("id", "created_at")


@admin.register(Artist)
class ArtistAdmin(admin.ModelAdmin):
    list_display = ("name", "spotify_artist_id", "country")
    search_fields = ("name", "spotify_artist_id")
    readonly_fields = ("id",)


@admin.register(TrackArtist)
class TrackArtistAdmin(admin.ModelAdmin):
    list_display = ("track", "artist", "role")
    list_filter = ("role",)
    search_fields = ("track__title", "artist__name")
    readonly_fields = ("id",)


@admin.register(AudioFile)
class AudioFileAdmin(admin.ModelAdmin):
    list_display = ("id", "track", "blob", "uploaded_at")
    search_fields = ("track__title", "blob__sha256")
    readonly_fields = ("id", "uploaded_at")
    inlines = (FileScanResultInline,)


@admin.register(FileScanResult)
class FileScanResultAdmin(admin.ModelAdmin):
    list_display = ("id", "audio_file", "scanner_name", "result", "scanned_at")
    list_filter = ("result", "scanner_name")
    readonly_fields = ("id", "scanned_at")


@admin.register(ShareLink)
class ShareLinkAdmin(admin.ModelAdmin):
    list_display = ("id", "track", "created_by", "revoked", "access_count", "created_at")
    list_filter = ("revoked",)
    search_fields = ("track__title", "token", "created_by__email")
    readonly_fields = ("id", "token", "created_at", "access_count")
