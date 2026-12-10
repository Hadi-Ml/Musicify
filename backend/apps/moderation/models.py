import uuid

from django.db import models


class Report(models.Model):
    class Reason(models.TextChoices):
        COPYRIGHT = "copyright", "Copyright"
        INAPPROPRIATE_LYRICS = "inappropriate_lyrics", "Inappropriate lyrics"
        SPAM = "spam", "Spam"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        DISMISSED = "dismissed", "Dismissed"
        RESOLVED = "resolved", "Resolved"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reporter = models.ForeignKey(
        "accounts.Account", on_delete=models.PROTECT, related_name="reports_made"
    )
    track = models.ForeignKey(
        "catalog.Track", on_delete=models.CASCADE, related_name="reports"
    )
    reason = models.CharField(max_length=32, choices=Reason.choices)
    comment = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        "accounts.Admin",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="resolved_reports",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["track", "status"], name="report_song_status_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.get_reason_display()} report on {self.track_id}"


class ModerationAction(models.Model):
    class ActionType(models.TextChoices):
        DISMISS = "dismiss", "Dismiss"
        EDIT_LYRICS = "edit_lyrics", "Edit lyrics"
        REMOVE_SONG = "remove_song", "Remove song"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    admin = models.ForeignKey(
        "accounts.Admin", on_delete=models.PROTECT, related_name="moderation_actions"
    )
    track = models.ForeignKey(
        "catalog.Track", on_delete=models.CASCADE, related_name="moderation_actions"
    )
    triggered_by_report = models.ForeignKey(
        Report,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="moderation_actions",
    )
    action_type = models.CharField(max_length=20, choices=ActionType.choices)
    reason = models.TextField()
    performed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-performed_at"]

    def __str__(self) -> str:
        return f"{self.get_action_type_display()} on {self.track_id}"
