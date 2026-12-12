import secrets
import uuid

from django.core.exceptions import ValidationError
from django.db import models


def generate_share_token() -> str:
    return secrets.token_urlsafe(32)


class TrackQuerySet(models.QuerySet):
    def with_view_count(self):
        """Annotate the derived view count (no denormalised column exists)."""
        return self.annotate(views_count=models.Count("view_events"))

    def public(self):
        return self.filter(visibility=Track.Visibility.PUBLIC)


class Artwork(models.Model):
    """Content-addressed cover art, shared by every track using it."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sha256 = models.CharField(max_length=64, unique=True, db_index=True)
    storage_path = models.CharField(max_length=1024)
    mime = models.CharField(max_length=80, default="image/jpeg")
    size_bytes = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"artwork {self.sha256[:12]}"


class Genre(models.Model):
    """A normalised genre that can belong to many tracks.

    ``Track.genre`` remains the primary display genre for compatibility with
    older clients, while this relation lets one recording appear under several
    categories (for example ``Metal`` and ``Alternative``).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=80, unique=True, db_index=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Track(models.Model):
    """A canonical, shared recording.

    The old ``Song`` table becomes the public catalogue. A user's library is
    expressed with :class:`UserSong` memberships so two people can reference
    the same recording, audio blob and canonical lyrics without duplication.
    """

    class SourceType(models.TextChoices):
        SPOTIFY_LINK = "spotify_link", "Spotify link"
        SPOTIFY_DOWNLOAD = "spotify_download", "Spotify download"
        UPLOADED_FILE = "uploaded_file", "Uploaded file"

    class ModerationStatus(models.TextChoices):
        ACTIVE = "active", "Active"
        UNDER_REVIEW = "under_review", "Under review"
        REMOVED = "removed", "Removed"

    class Visibility(models.TextChoices):
        PUBLIC = "public", "Public"
        UNLISTED = "unlisted", "Unlisted"
        PRIVATE = "private", "Private"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_by = models.ForeignKey(
        "accounts.Account",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_tracks",
    )
    title = models.CharField(max_length=255)
    album = models.CharField(max_length=255, blank=True, default="")
    #: Free-form genre used by the public catalogue's category chips.
    genre = models.CharField(max_length=80, blank=True, default="", db_index=True)
    #: Full N:N genre set. ``genre`` mirrors the primary name for legacy clients.
    genres = models.ManyToManyField(
        Genre, related_name="tracks", blank=True
    )
    duration_sec = models.PositiveIntegerField(default=0)
    artwork = models.ForeignKey(
        Artwork,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tracks",
    )
    artwork_url = models.URLField(max_length=500, blank=True, default="")
    source_type = models.CharField(
        max_length=20,
        choices=SourceType.choices,
        default=SourceType.UPLOADED_FILE,
        db_index=True,
    )
    visibility = models.CharField(
        max_length=16,
        choices=Visibility.choices,
        default=Visibility.UNLISTED,
        db_index=True,
    )
    spotify_track_url = models.URLField(
        max_length=500, unique=True, null=True, blank=True
    )
    isrc = models.CharField(max_length=32, blank=True, default="", db_index=True)
    #: Stable canonical fingerprint used for shared lyric lookups.
    track_key = models.CharField(
        max_length=160, unique=True, null=True, blank=True, db_index=True
    )
    #: Human-readable permalink and migration aid for Phase 1 slug URLs.
    slug = models.SlugField(max_length=180, unique=True, null=True, blank=True)
    moderation_status = models.CharField(
        max_length=20,
        choices=ModerationStatus.choices,
        default=ModerationStatus.ACTIVE,
        db_index=True,
    )
    report_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = TrackQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["created_by", "created_at"], name="song_owner_created_idx"
            ),
            models.Index(
                fields=["moderation_status", "created_at"],
                name="song_mod_created_idx",
            ),
            models.Index(
                fields=["visibility", "created_at"], name="track_vis_created_idx"
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(
                        source_type="spotify_link", spotify_track_url__isnull=False
                    )
                    | models.Q(
                        source_type="spotify_download",
                        spotify_track_url__isnull=False,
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


class UserSong(models.Model):
    """A user's library membership for a canonical track."""

    class Source(models.TextChoices):
        UPLOAD = "upload", "Upload"
        IMPORT = "import", "Import"
        SAVED = "saved", "Saved"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(
        "accounts.Account", on_delete=models.CASCADE, related_name="library_songs"
    )
    track = models.ForeignKey(
        Track, on_delete=models.CASCADE, related_name="user_songs"
    )
    source = models.CharField(
        max_length=16, choices=Source.choices, default=Source.SAVED
    )
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-added_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["account", "track"], name="unique_track_per_library"
            ),
        ]
        indexes = [
            models.Index(
                fields=["account", "added_at"], name="usersong_acct_added_idx"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.account_id} -> {self.track_id}"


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


class TrackArtist(models.Model):
    class Role(models.TextChoices):
        PRIMARY = "primary", "Primary"
        FEATURED = "featured", "Featured"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    track = models.ForeignKey(
        Track, on_delete=models.CASCADE, related_name="track_artists"
    )
    artist = models.ForeignKey(
        Artist, on_delete=models.PROTECT, related_name="track_artists"
    )
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.PRIMARY)

    class Meta:
        ordering = ["track", "role"]
        constraints = [
            models.UniqueConstraint(
                fields=["track", "artist"], name="unique_artist_per_song"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.artist} ({self.role}) on {self.track}"


class AudioBlob(models.Model):
    """Immutable, content-addressed audio payload.

    The hash covers the MP3 frame payload rather than ID3 tags, so the same
    recording stored with different metadata still deduplicates.
    """

    class Format(models.TextChoices):
        MP3 = "mp3", "MP3"
        WAV = "wav", "WAV"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sha256 = models.CharField(max_length=64, unique=True, db_index=True)
    storage_path = models.CharField(max_length=1024)
    format = models.CharField(max_length=8, choices=Format.choices)
    size_bytes = models.PositiveBigIntegerField()
    duration_ms = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.format} blob {self.sha256[:12]}"


class AudioFile(models.Model):
    """Link between a canonical track and its immutable audio blob."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    track = models.OneToOneField(
        Track,
        on_delete=models.CASCADE,
        related_name="audio_file",
        null=True,
        blank=True,
    )
    blob = models.ForeignKey(
        AudioBlob, on_delete=models.PROTECT, related_name="audio_files"
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self) -> str:
        return f"{self.blob.format} file for {self.track_id}"

    def clean(self):
        super().clean()
        # Only a *linked* Spotify song is guaranteed to have no local audio.
        if (
            self.track_id
            and self.track.source_type == Track.SourceType.SPOTIFY_LINK
        ):
            raise ValidationError(
                {"track": "A Spotify-link track cannot have an audio file."}
            )

    # Convenience passthroughs; callers should still prefer ``audio.blob``.
    @property
    def format(self) -> str:
        return self.blob.format

    @property
    def size_bytes(self) -> int:
        return self.blob.size_bytes

    @property
    def storage_path(self) -> str:
        return self.blob.storage_path

    @property
    def checksum_sha256(self) -> str:
        return self.blob.sha256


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
    track = models.ForeignKey(
        Track, on_delete=models.CASCADE, related_name="share_links"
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
            models.Index(fields=["track", "revoked"], name="sharelink_song_revoked_idx"),
        ]

    def __str__(self) -> str:
        return f"share link for {self.track_id}"

    @property
    def is_valid(self) -> bool:
        from django.utils import timezone

        if self.revoked:
            return False
        return self.expires_at is None or self.expires_at > timezone.now()
