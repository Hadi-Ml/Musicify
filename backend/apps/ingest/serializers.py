from rest_framework import serializers

from .models import ImportJob
from .services import ImportFailure, normalize_spotify_url


class ImportJobSerializer(serializers.ModelSerializer):
    processed = serializers.SerializerMethodField()
    progress = serializers.SerializerMethodField()

    class Meta:
        model = ImportJob
        fields = (
            "id",
            "spotify_url",
            "status",
            "total",
            "landed",
            "skipped",
            "failed",
            "processed",
            "progress",
            "failed_titles",
            "error_code",
            "error_message",
            "created_at",
            "started_at",
            "finished_at",
        )
        read_only_fields = fields

    def get_processed(self, obj: ImportJob) -> int:
        return obj.landed + obj.skipped + obj.failed

    def get_progress(self, obj: ImportJob) -> int:
        if obj.total > 0:
            return min(100, int(round(self.get_processed(obj) / obj.total * 100)))
        return 100 if obj.status not in ImportJob.ACTIVE_STATUSES else 0


class ImportCreateSerializer(serializers.Serializer):
    spotify_url = serializers.CharField(max_length=500)

    def validate_spotify_url(self, value):
        try:
            return normalize_spotify_url(value)
        except ImportFailure as exc:
            raise serializers.ValidationError(str(exc)) from exc
