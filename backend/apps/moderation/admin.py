from django.contrib import admin

from .models import ModerationAction, Report


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "track",
        "reporter",
        "reason",
        "status",
        "created_at",
        "resolved_by",
    )
    list_filter = ("status", "reason")
    search_fields = ("track__title", "reporter__email", "comment")
    readonly_fields = ("id", "created_at", "resolved_at")
    list_select_related = ("track", "reporter", "resolved_by")


@admin.register(ModerationAction)
class ModerationActionAdmin(admin.ModelAdmin):
    list_display = ("id", "track", "admin", "action_type", "performed_at")
    list_filter = ("action_type",)
    search_fields = ("track__title", "admin__email", "reason")
    readonly_fields = ("id", "performed_at")
    list_select_related = ("track", "admin", "triggered_by_report")
