import uuid

from django.db import models


class UUIDModel(models.Model):
    """Abstract base model: every table in the canonical schema uses a UUIDv4 PK."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        abstract = True


class Notification(UUIDModel):
    """A user-facing notification. ``payload`` is stored as JSONB on PostgreSQL."""

    class Type(models.TextChoices):
        UPLOAD_REJECTED = "upload_rejected", "Upload rejected"
        REPORT_RESOLVED = "report_resolved", "Report resolved"
        CONTENT_REMOVED = "content_removed", "Content removed"
        SHARE_REVOKED = "share_revoked", "Share revoked"
        VERIFICATION_EMAIL = "verification_email", "Verification email"

    account = models.ForeignKey(
        "accounts.Account",
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    type = models.CharField(max_length=32, choices=Type.choices, db_index=True)
    payload = models.JSONField(default=dict, blank=True)
    sent_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-sent_at"]
        indexes = [
            models.Index(fields=["account", "read_at"], name="notification_acct_read_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.get_type_display()} -> {self.account_id}"


class AuditLog(UUIDModel):
    """Append-only trail of significant actions (uploads, moderation, auth)."""

    account = models.ForeignKey(
        "accounts.Account",
        on_delete=models.PROTECT,
        related_name="audit_logs",
    )
    action_type = models.CharField(max_length=100, db_index=True)
    target_entity = models.CharField(max_length=100)
    target_id = models.UUIDField()
    metadata_json = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["target_entity", "target_id"],
                name="auditlog_target_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.action_type} on {self.target_entity}:{self.target_id}"
