import uuid

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class Lyrics(models.Model):
    """Append-only canonical lyrics versions; one active version per track."""

    class Source(models.TextChoices):
        PROVIDER = "provider", "Provider"
        WHISPER = "whisper", "Whisper"
        MANUAL = "manual", "Manual"
        EMBEDDED = "embedded", "Embedded in audio"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    track = models.ForeignKey(
        "catalog.Track", on_delete=models.CASCADE, related_name="lyrics_versions"
    )
    version_number = models.PositiveIntegerField()
    lrc_text = models.TextField()
    source = models.CharField(max_length=16, choices=Source.choices)
    provider_name = models.CharField(max_length=40, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=False)

    class Meta:
        ordering = ["track", "-version_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["track"],
                condition=Q(is_active=True),
                name="unique_active_lyrics_per_song",
            ),
            models.UniqueConstraint(
                fields=["track", "version_number"],
                name="unique_lyrics_version_per_song",
            ),
        ]

    def __str__(self) -> str:
        return f"Lyrics v{self.version_number} for {self.track_id}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            original = (
                Lyrics.objects.filter(pk=self.pk)
                .values("track_id", "version_number", "lrc_text", "source")
                .first()
            )
            if original is not None and (
                original["track_id"] != self.track_id
                or original["version_number"] != self.version_number
                or original["lrc_text"] != self.lrc_text
                or original["source"] != self.source
            ):
                raise ValidationError(
                    "Lyrics versions are append-only. Create a new version instead "
                    "of editing an existing one."
                )
        super().save(*args, **kwargs)


class UserLyrics(models.Model):
    """A user's private edit/upload layered over the canonical track lyrics.

    This is intentionally separate from :class:`Lyrics`: canonical versions are
    append-only and shared, while a user may rewrite or re-time the same track
    for themselves without touching anybody else's copy.
    """

    class Origin(models.TextChoices):
        EDITED = "edited", "Edited in the player"
        UPLOADED = "uploaded", "Uploaded file"
        RESTORED = "restored", "Restored"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    track = models.ForeignKey(
        "catalog.Track", on_delete=models.CASCADE, related_name="user_lyrics"
    )
    account = models.ForeignKey(
        "accounts.Account", on_delete=models.CASCADE, related_name="lyrics_overlays"
    )
    lrc_text = models.TextField()
    format = models.CharField(max_length=16, default="lrc")
    origin = models.CharField(
        max_length=16, choices=Origin.choices, default=Origin.EDITED
    )
    base_version = models.ForeignKey(
        Lyrics,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="overlays",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["track", "account"], name="unique_user_lyrics_per_track"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.account_id} lyrics for {self.track_id}"


class LyricsCacheEntry(models.Model):
    """Persistent cross-user lyric cache keyed by canonical track identity.

    Redis caches raw provider answers for a short time; this table stores the
    winning result indefinitely (with a freshness hint) so a second user who
    uploads the same recording never triggers another provider request.
    """

    class Status(models.TextChoices):
        HIT = "hit", "Hit"
        MISS = "miss", "Miss"
        INSTRUMENTAL = "instrumental", "Instrumental"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    track_key = models.CharField(max_length=160, db_index=True)
    cache_version = models.CharField(max_length=32, default="v1")
    status = models.CharField(max_length=16, choices=Status.choices)
    content = models.TextField(blank=True, default="")
    format = models.CharField(max_length=16, blank=True, default="")
    provider_name = models.CharField(max_length=40, blank=True, default="")
    fetched_at = models.DateTimeField(auto_now_add=True)
    stale_after = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-fetched_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["track_key", "cache_version"],
                name="unique_lyrics_cache_entry",
            ),
        ]
        indexes = [
            models.Index(fields=["track_key", "status"], name="lyricscache_key_status_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.track_key} ({self.status})"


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
