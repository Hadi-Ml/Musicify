import uuid

from django.db import models


class ImportJob(models.Model):
    """One Spotify import request and its outcome.

    A public feature needs a durable job record: a Celery task id alone cannot
    tell the client how many tracks landed, which ones failed, or why.
    """

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        SUCCEEDED = "succeeded", "Succeeded"
        PARTIAL = "partial", "Partially succeeded"
        FAILED = "failed", "Failed"

    #: Statuses that block a second concurrent import for the same account.
    ACTIVE_STATUSES = (Status.QUEUED, Status.RUNNING)

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    requested_by = models.ForeignKey(
        "accounts.Account", on_delete=models.CASCADE, related_name="import_jobs"
    )
    spotify_url = models.URLField(max_length=500)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.QUEUED, db_index=True
    )
    #: Absolute path of the folder Sunnify writes into (kept for diagnostics).
    folder = models.CharField(max_length=1024, blank=True, default="")

    total = models.PositiveIntegerField(default=0)
    landed = models.PositiveIntegerField(default=0)
    skipped = models.PositiveIntegerField(default=0)
    failed = models.PositiveIntegerField(default=0)
    #: Titles that could not be imported, for the caller's progress screen.
    failed_titles = models.JSONField(default=list, blank=True)

    #: Machine-readable failure reason (``sunnify_not_installed``, ...).
    error_code = models.CharField(max_length=64, blank=True, default="")
    error_message = models.TextField(blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["requested_by", "created_at"],
                name="importjob_owner_created_idx",
            ),
            models.Index(
                fields=["status", "created_at"],
                name="importjob_status_created_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"Import {self.id} ({self.status})"

    @property
    def is_active(self) -> bool:
        return self.status in self.ACTIVE_STATUSES
