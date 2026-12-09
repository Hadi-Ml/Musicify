from django.contrib import admin

from .models import Lyrics, TranscriptionJob


@admin.register(Lyrics)
class LyricsAdmin(admin.ModelAdmin):
    list_display = ("id", "song", "version_number", "source", "is_active", "updated_at")
    list_filter = ("source", "is_active")
    search_fields = ("song__title", "lrc_text")
    readonly_fields = ("id", "updated_at")
    list_select_related = ("song",)


@admin.register(TranscriptionJob)
class TranscriptionJobAdmin(admin.ModelAdmin):
    list_display = ("id", "audio_file", "engine", "status", "started_at", "finished_at")
    list_filter = ("status", "engine")
    readonly_fields = ("id",)
