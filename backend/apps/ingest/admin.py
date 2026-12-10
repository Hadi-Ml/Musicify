from django.contrib import admin

from .models import ImportJob


@admin.register(ImportJob)
class ImportJobAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "requested_by",
        "spotify_url",
        "status",
        "landed",
        "skipped",
        "failed",
        "created_at",
    )
    list_filter = ("status",)
    search_fields = ("spotify_url", "requested_by__email")
    readonly_fields = (
        "id",
        "requested_by",
        "spotify_url",
        "status",
        "folder",
        "total",
        "landed",
        "skipped",
        "failed",
        "failed_titles",
        "error_code",
        "error_message",
        "created_at",
        "started_at",
        "finished_at",
    )
    list_select_related = ("requested_by",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
