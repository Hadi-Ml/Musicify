from django.contrib import admin

from .models import Artist, AudioFile, FileScanResult, ShareLink, Song, SongArtist


class SongArtistInline(admin.TabularInline):
    model = SongArtist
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


@admin.register(Song)
class SongAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "owner",
        "source_type",
        "moderation_status",
        "report_count",
        "created_at",
    )
    list_filter = ("source_type", "moderation_status")
    search_fields = ("title", "album", "owner__email", "spotify_track_url")
    readonly_fields = ("id", "created_at", "report_count")
    inlines = (SongArtistInline, AudioFileInline)
    list_select_related = ("owner",)


@admin.register(Artist)
class ArtistAdmin(admin.ModelAdmin):
    list_display = ("name", "spotify_artist_id", "country")
    search_fields = ("name", "spotify_artist_id")
    readonly_fields = ("id",)


@admin.register(SongArtist)
class SongArtistAdmin(admin.ModelAdmin):
    list_display = ("song", "artist", "role")
    list_filter = ("role",)
    search_fields = ("song__title", "artist__name")
    readonly_fields = ("id",)


@admin.register(AudioFile)
class AudioFileAdmin(admin.ModelAdmin):
    list_display = ("id", "song", "format", "size_bytes", "uploaded_at")
    list_filter = ("format",)
    search_fields = ("song__title", "checksum_sha256")
    readonly_fields = ("id", "uploaded_at")
    inlines = (FileScanResultInline,)


@admin.register(FileScanResult)
class FileScanResultAdmin(admin.ModelAdmin):
    list_display = ("id", "audio_file", "scanner_name", "result", "scanned_at")
    list_filter = ("result", "scanner_name")
    readonly_fields = ("id", "scanned_at")


@admin.register(ShareLink)
class ShareLinkAdmin(admin.ModelAdmin):
    list_display = ("id", "song", "created_by", "revoked", "access_count", "created_at")
    list_filter = ("revoked",)
    search_fields = ("song__title", "token", "created_by__email")
    readonly_fields = ("id", "token", "created_at", "access_count")
