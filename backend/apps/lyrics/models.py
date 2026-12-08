import uuid

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class Lyrics(models.Model):
    """Append-only lyrics versions; exactly one active version per song."""

    class Source(models.TextChoices):
        PROVIDER = "provider", "Provider"
        WHISPER = "whisper", "Whisper"
        MANUAL = "manual", "Manual"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    song = models.ForeignKey(
        "catalog.Song", on_delete=models.CASCADE, related_name="lyrics_versions"
    )
    version_number = models.PositiveIntegerField()
    lrc_text = models.TextField()
    source = models.CharField(max_length=16, choices=Source.choices)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=False)

    class Meta:
        ordering = ["song", "-version_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["song"],
                condition=Q(is_active=True),
                name="unique_active_lyrics_per_song",
            ),
            models.UniqueConstraint(
                fields=["song", "version_number"],
                name="unique_lyrics_version_per_song",
            ),
        ]

    def __str__(self) -> str:
        return f"Lyrics v{self.version_number} for {self.song_id}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            original = (
                Lyrics.objects.filter(pk=self.pk)
                .values("song_id", "version_number", "lrc_text", "source")
                .first()
            )
            if original is not None and (
                original["song_id"] != self.song_id
                or original["version_number"] != self.version_number
                or original["lrc_text"] != self.lrc_text
                or original["source"] != self.source
            ):
                raise ValidationError(
                    "Lyrics versions are append-only. Create a new version instead "
                    "of editing an existing one."
                )
        super().save(*args, **kwargs)


class TranscriptionJob(models.Model):
    class Engine(models.TextChoices):
        WHISPER = "whisper", "Whisper"

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    audio_file = models.ForeignKey(
        "catalog.AudioFile",
        on_delete=models.CASCADE,
        related_name="transcription_jobs",
    )
    engine = models.CharField(
        max_length=16, choices=Engine.choices, default=Engine.WHISPER
    )
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.QUEUED, db_index=True
    )
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    output_lrc_ref = models.CharField(max_length=1024, null=True, blank=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self) -> str:
        return f"Transcription {self.id} ({self.status})"
