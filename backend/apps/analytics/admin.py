from django.contrib import admin

from .models import Recommendation, ViewEvent


@admin.register(ViewEvent)
class ViewEventAdmin(admin.ModelAdmin):
    list_display = ("id", "track", "viewed_by", "session_id", "viewed_at")
    search_fields = ("track__title", "session_id", "viewed_by__email")
    readonly_fields = ("id", "track", "viewed_by", "session_id", "ip_hash", "user_agent", "viewed_at")
    list_select_related = ("track", "viewed_by")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Recommendation)
class RecommendationAdmin(admin.ModelAdmin):
    list_display = ("id", "account", "track", "score", "generated_at")
    search_fields = ("account__email", "track__title")
    readonly_fields = ("id", "generated_at")
    list_select_related = ("account", "track")
