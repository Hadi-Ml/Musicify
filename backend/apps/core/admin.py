from django.contrib import admin

from .models import AuditLog, Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("id", "account", "type", "sent_at", "read_at")
    list_filter = ("type", "read_at")
    search_fields = ("account__email",)
    readonly_fields = ("id", "sent_at")
    list_select_related = ("account",)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("id", "account", "action_type", "target_entity", "created_at")
    list_filter = ("action_type", "target_entity")
    search_fields = ("account__email", "action_type", "target_entity")
    readonly_fields = (
        "id",
        "account",
        "action_type",
        "target_entity",
        "target_id",
        "metadata_json",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
