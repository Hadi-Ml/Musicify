import secrets
import uuid

from django.core.exceptions import ValidationError
from django.db import models


def generate_share_token() -> str:
    return secrets.token_urlsafe(32)


class SongQuerySet(models.QuerySet):
    def with_view_count(self):
        """Annotate the derived view count (no denormalised column exists)."""
        return self.annotate(views_count=models.Count("view_events"))


class Song(models.Model):
    """An uploaded track or a Spotify-linked track."""

    class SourceType(models.TextChoices):
        SPOTIFY_LINK = "spotify_link", "Spotify link"
        UPLOADED_FILE = "uploaded_file", "Uploaded file"

    class ModerationStatus(models.TextChoices):
        ACTIVE = "active", "Active"
        UNDER_REVIEW = "under_review", "Under review"
        REMOVED = "removed", "Removed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        "accounts.Account", on_delete=models.PROTECT, related_name="songs"
    )
    title = models.CharField(max_length=255)
    album = models.CharField(max_length=255, blank=True, default="")
    duration_sec = models.PositiveIntegerField(default=0)
    artwork_url = models.URLField(max_length=500, blank=True, default="")
    source_type = models.CharField(
        max_length=20,
        choices=SourceType.choices,
        default=SourceType.UPLOADED_FILE,
        db_index=True,
    )
    spotify_track_url = models.URLField(
        max_length=500, unique=True, null=True, blank=True
    )
    moderation_status = models.CharField(
        max_length=20,
        choices=ModerationStatus.choices,
        default=ModerationStatus.ACTIVE,
        db_index=True,
    )
    report_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = SongQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["owner", "created_at"], name="song_owner_created_idx"),
            models.Index(
                fields=["moderation_status", "created_at"],
                name="song_mod_created_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(
                        source_type="spotify_link", spotify_track_url__isnull=False
                    )
                    | models.Q(
                        source_type="uploaded_file", spotify_track_url__isnull=True
                    )
                ),
                name="song_source_type_matches_spotify_url",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    @property
    def view_count(self) -> int:
        annotated = getattr(self, "views_count", None)
        if annotated is not None:
            return annotated
        return self.view_events.count()


class Artist(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255, db_index=True)
    spotify_artist_id = models.CharField(
        max_length=255, unique=True, null=True, blank=True
    )
    country = models.CharField(max_length=56, blank=True, default="")

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class SongArtist(models.Model):
    class Role(models.TextChoices):
        PRIMARY = "primary", "Primary"
        FEATURED = "featured", "Featured"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    song = models.ForeignKey(
        Song, on_delete=models.CASCADE, related_name="song_artists"
    )
    artist = models.ForeignKey(
        Artist, on_delete=models.PROTECT, related_name="song_artists"
    )
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.PRIMARY)

    class Meta:
        ordering = ["song", "role"]
        constraints = [
            models.UniqueConstraint(
                fields=["song", "artist"], name="unique_artist_per_song"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.artist} ({self.role}) on {self.song}"


class AudioFile(models.Model):
    """1 : 0..1 with Song; Spotify-link songs have no audio file."""

    class Format(models.TextChoices):
        MP3 = "mp3", "MP3"
        WAV = "wav", "WAV"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    song = models.OneToOneField(
        Song,
        on_delete=models.CASCADE,
        related_name="audio_file",
        null=True,
        blank=True,
    )
    format = models.CharField(max_length=8, choices=Format.choices)
    size_bytes = models.PositiveBigIntegerField()
    storage_path = models.CharField(max_length=1024)
    checksum_sha256 = models.CharField(max_length=64, db_index=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self) -> str:
        return f"{self.format} file for {self.song_id}"

    def clean(self):
        super().clean()
        if (
            self.song_id
            and self.song.source_type == Song.SourceType.SPOTIFY_LINK
        ):
            raise ValidationError(
                {"song": "A Spotify-link song cannot have an audio file."}
            )


class FileScanResult(models.Model):
    class Result(models.TextChoices):
        CLEAN = "clean", "Clean"
        MALICIOUS = "malicious", "Malicious"
        ERROR = "error", "Error"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    audio_file = models.ForeignKey(
        AudioFile, on_delete=models.CASCADE, related_name="scan_results"
    )
    scanner_name = models.CharField(max_length=100)
    result = models.CharField(max_length=16, choices=Result.choices, db_index=True)
    signature = models.CharField(max_length=255, null=True, blank=True)
    scanned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-scanned_at"]

    def __str__(self) -> str:
        return f"{self.scanner_name}: {self.result}"


class ShareLink(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    song = models.ForeignKey(
        Song, on_delete=models.CASCADE, related_name="share_links"
    )
    created_by = models.ForeignKey(
        "accounts.Account", on_delete=models.PROTECT, related_name="share_links"
    )
    token = models.CharField(
        max_length=64, unique=True, db_index=True, default=generate_share_token
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    revoked = models.BooleanField(default=False)
    access_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["song", "revoked"], name="sharelink_song_revoked_idx"),
        ]

    def __str__(self) -> str:
        return f"share link for {self.song_id}"

    @property
    def is_valid(self) -> bool:
        from django.utils import timezone

        if self.revoked:
            return False
        return self.expires_at is None or self.expires_at > timezone.now()
