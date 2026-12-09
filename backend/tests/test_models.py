import uuid

import pytest
from django.core.exceptions import FieldDoesNotExist, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.constants import AccountStatus
from apps.accounts.models import Account, Admin, RefreshToken, RegisteredUser
from apps.analytics.models import Recommendation, ViewEvent
from apps.catalog.models import (
    Artist,
    AudioFile,
    FileScanResult,
    ShareLink,
    Song,
    SongArtist,
)
from apps.catalog.services import remove_song
from apps.core.models import AuditLog, Notification
from apps.lyrics.models import Lyrics, TranscriptionJob
from apps.lyrics.services import create_lyrics_version
from apps.moderation.models import ModerationAction, Report
from apps.moderation.services import create_report


def test_all_primary_keys_are_uuid_v4(user, song, admin_user):
    for obj in (user, admin_user, song):
        assert isinstance(obj.pk, uuid.UUID)

    share = ShareLink.objects.create(song=song, created_by=user)
    assert isinstance(share.pk, uuid.UUID)


def test_proxy_managers_are_role_scoped(user, admin_user):
    assert list(RegisteredUser.objects.values_list("pk", flat=True)) == [user.pk]
    assert list(Admin.objects.values_list("pk", flat=True)) == [admin_user.pk]
    assert Account.objects.count() == 2

    # Creating through a proxy applies the role defaults.
    proxy_user = RegisteredUser.objects.create_user(
        email="proxy@example.com", password="Passw0rd!123"
    )
    assert proxy_user.role == "registered_user"


def test_song_source_type_spotify_constraint(user):
    with pytest.raises(IntegrityError), transaction.atomic():
        Song.objects.create(
            owner=user,
            title="No URL",
            source_type=Song.SourceType.SPOTIFY_LINK,
        )

    with pytest.raises(IntegrityError), transaction.atomic():
        Song.objects.create(
            owner=user,
            title="Unexpected URL",
            source_type=Song.SourceType.UPLOADED_FILE,
            spotify_track_url="https://open.spotify.com/track/abc",
        )


def test_audio_file_cannot_attach_to_spotify_song(user):
    spotify_song = Song.objects.create(
        owner=user,
        title="Spotify",
        source_type=Song.SourceType.SPOTIFY_LINK,
        spotify_track_url="https://open.spotify.com/track/xyz",
    )
    audio = AudioFile(
        song=spotify_song,
        format=AudioFile.Format.MP3,
        size_bytes=1024,
        storage_path="songs/xyz.mp3",
        checksum_sha256="a" * 64,
    )
    with pytest.raises(ValidationError):
        audio.full_clean()

    # The upload path accepts an audio file and a OneToOne relation.
    song = Song.objects.create(
        owner=user,
        title="Uploaded",
        source_type=Song.SourceType.UPLOADED_FILE,
    )
    audio.song = song
    audio.full_clean()
    audio.save()
    assert song.audio_file == audio


def test_audio_file_song_is_nullable(user):
    audio = AudioFile.objects.create(
        format=AudioFile.Format.WAV,
        size_bytes=2048,
        storage_path="staging/audio.wav",
        checksum_sha256="b" * 64,
    )
    assert audio.song is None


def test_lyrics_active_version_is_unique(song):
    Lyrics.objects.create(
        song=song, version_number=1, lrc_text="[00:01]a", source="provider", is_active=True
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        Lyrics.objects.create(
            song=song,
            version_number=2,
            lrc_text="[00:02]b",
            source="manual",
            is_active=True,
        )


def test_lyrics_versions_are_append_only(song):
    v1 = create_lyrics_version(song=song, lrc_text="[00:01]one", source="manual")
    v2 = create_lyrics_version(song=song, lrc_text="[00:02]two", source="manual")

    assert (v1.version_number, v2.version_number) == (1, 2)
    v1.refresh_from_db()
    v2.refresh_from_db()
    assert not v1.is_active
    assert v2.is_active

    v2.lrc_text = "[00:02]edited"
    with pytest.raises(ValidationError):
        v2.save()


def test_derived_view_count_has_no_column(user, song):
    ViewEvent.objects.create(
        song=song, session_id="s1", ip_hash="hash", user_agent="agent"
    )
    ViewEvent.objects.create(
        song=song,
        viewed_by=user,
        session_id="s2",
        ip_hash="hash",
        user_agent="agent",
    )

    assert song.view_count == 2
    annotated = Song.objects.with_view_count().get(pk=song.pk)
    assert annotated.view_count == 2

    with pytest.raises(FieldDoesNotExist):
        Song._meta.get_field("view_count")


def test_share_link_validity_expiry(user, song):
    link = ShareLink.objects.create(song=song, created_by=user)
    assert link.is_valid

    link.expires_at = timezone.now() - timezone.timedelta(seconds=1)
    link.save(update_fields=["expires_at"])
    assert not link.is_valid

    link.revoked = True
    link.save(update_fields=["revoked"])
    assert not link.is_valid


def test_removing_song_revokes_links_and_notifies_owner(user, song, admin_user):
    share = ShareLink.objects.create(song=song, created_by=user)

    remove_song(song=song, admin=admin_user, reason="copyright")

    song.refresh_from_db()
    share.refresh_from_db()
    assert song.moderation_status == Song.ModerationStatus.REMOVED
    assert share.revoked
    assert ModerationAction.objects.filter(song=song, admin=admin_user).exists()
    assert AuditLog.objects.filter(target_id=song.id, action_type="song.removed").exists()
    assert Notification.objects.filter(
        account=user, type=Notification.Type.CONTENT_REMOVED
    ).exists()


def test_song_removal_signal_is_a_safety_net(user, song):
    share = ShareLink.objects.create(song=song, created_by=user)
    song.moderation_status = Song.ModerationStatus.REMOVED
    song.save(update_fields=["moderation_status"])

    share.refresh_from_db()
    assert share.revoked


def test_user_cannot_report_own_song(user, song):
    with pytest.raises(ValidationError):
        create_report(reporter=user, song=song, reason=Report.Reason.SPAM)


def test_create_report_increments_report_count(user, other_user, song):
    report = create_report(
        reporter=other_user, song=song, reason=Report.Reason.INAPPROPRIATE_LYRICS
    )
    song.refresh_from_db()

    assert isinstance(report.pk, uuid.UUID)
    assert song.report_count == 1
    assert report.status == Report.Status.PENDING


def test_related_entities_and_choices(user, song):
    artist = Artist.objects.create(name="Artist", spotify_artist_id="spotify-1")
    SongArtist.objects.create(song=song, artist=artist, role=SongArtist.Role.PRIMARY)

    audio = AudioFile.objects.create(
        song=song,
        format=AudioFile.Format.MP3,
        size_bytes=100,
        storage_path="songs/test.mp3",
        checksum_sha256="c" * 64,
    )
    scan = FileScanResult.objects.create(
        audio_file=audio,
        scanner_name="clamav",
        result=FileScanResult.Result.CLEAN,
    )
    job = TranscriptionJob.objects.create(audio_file=audio)
    recommendation = Recommendation.objects.create(
        account=user, song=song, score=0.9, reason="similar"
    )
    token = RefreshToken.objects.create(
        account=user,
        token_hash="d" * 64,
        expires_at=timezone.now() + timezone.timedelta(days=1),
    )

    assert scan.result == "clean"
    assert job.status == "queued"
    assert recommendation.score == pytest.approx(0.9)
    assert token.revoked is False
