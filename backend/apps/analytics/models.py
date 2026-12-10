import uuid

from django.db import models


class ViewEvent(models.Model):
    """A song play. Anonymous visitors are allowed (``viewed_by`` is NULL)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    track = models.ForeignKey(
        "catalog.Track", on_delete=models.CASCADE, related_name="view_events"
    )
    viewed_by = models.ForeignKey(
        "accounts.Account",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="view_events",
    )
    session_id = models.CharField(max_length=64, db_index=True)
    ip_hash = models.CharField(max_length=64)
    user_agent = models.CharField(max_length=512, blank=True, default="")
    viewed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-viewed_at"]
        indexes = [
            models.Index(fields=["track", "viewed_at"], name="viewevent_song_time_idx"),
        ]

    def __str__(self) -> str:
        return f"view of {self.track_id} at {self.viewed_at}"


class Recommendation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(
        "accounts.Account", on_delete=models.CASCADE, related_name="recommendations"
    )
    track = models.ForeignKey(
        "catalog.Track", on_delete=models.CASCADE, related_name="recommendations"
    )
    score = models.FloatField()
    reason = models.CharField(max_length=255, blank=True, default="")
    generated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-score", "-generated_at"]
        indexes = [
            models.Index(fields=["account", "-score"], name="recommendation_acct_score_idx"),
        ]

    def __str__(self) -> str:
        return f"recommendation {self.track_id} for {self.account_id} ({self.score:.2f})"
