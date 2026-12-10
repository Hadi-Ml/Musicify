from django.contrib import admin

from .models import Lyrics, LyricsCacheEntry, TranscriptionJob, UserLyrics


@admin.register(Lyrics)
class LyricsAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "track",
        "version_number",
        "source",
        "provider_name",
        "is_active",
        "updated_at",
    )
    list_filter = ("source", "provider_name", "is_active")
    search_fields = ("track__title", "lrc_text")
    readonly_fields = ("id", "updated_at")
    list_select_related = ("track",)


@admin.register(TranscriptionJob)
class TranscriptionJobAdmin(admin.ModelAdmin):
    list_display = ("id", "audio_file", "engine", "status", "started_at", "finished_at")
    list_filter = ("status", "engine")
    readonly_fields = ("id",)


@admin.register(UserLyrics)
class UserLyricsAdmin(admin.ModelAdmin):
    list_display = ("track", "account", "origin", "format", "updated_at")
    list_filter = ("origin", "format")
    search_fields = ("track__title", "account__email")
    readonly_fields = ("id", "created_at", "updated_at")
    list_select_related = ("track", "account")


@admin.register(LyricsCacheEntry)
class LyricsCacheEntryAdmin(admin.ModelAdmin):
    list_display = ("track_key", "status", "provider_name", "fetched_at", "stale_after")
    list_filter = ("status", "provider_name")
    search_fields = ("track_key", "content")
    readonly_fields = ("id", "fetched_at")
