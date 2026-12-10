import uuid

import pytest
from django.core.exceptions import FieldDoesNotExist, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import Account, Admin, RefreshToken, RegisteredUser
from apps.analytics.models import Recommendation, ViewEvent
from apps.catalog.models import (
    Artist,
    AudioBlob,
    AudioFile,
    FileScanResult,
    ShareLink,
    Track,
    TrackArtist,
)
from apps.catalog.services import remove_song
from apps.core.models import AuditLog, Notification
from apps.lyrics.models import Lyrics, TranscriptionJob
from apps.lyrics.services import create_lyrics_version
from apps.moderation.models import ModerationAction, Report
from apps.moderation.services import create_report


def make_blob(sha="0" * 64, *, fmt=AudioBlob.Format.MP3, size=1024):
    return AudioBlob.objects.create(
        sha256=sha,
        storage_path=f"audio/{sha[:2]}/{sha}.mp3",
        format=fmt,
        size_bytes=size,
        duration_ms=0,
    )


def test_all_primary_keys_are_uuid_v4(user, song, admin_user):
    for obj in (user, admin_user, song):
        assert isinstance(obj.pk, uuid.UUID)

    share = ShareLink.objects.create(track=song, created_by=user)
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


def test_track_source_type_spotify_constraint(user):
    with pytest.raises(IntegrityError), transaction.atomic():
        Track.objects.create(
            created_by=user,
            title="No URL",
            source_type=Track.SourceType.SPOTIFY_LINK,
        )

    with pytest.raises(IntegrityError), transaction.atomic():
        Track.objects.create(
            created_by=user,
            title="Unexpected URL",
            source_type=Track.SourceType.UPLOADED_FILE,
            spotify_track_url="https://open.spotify.com/track/abc",
        )

    # A downloaded track carries its provenance URL.
    with pytest.raises(IntegrityError), transaction.atomic():
        Track.objects.create(
            created_by=user,
            title="Download without URL",
            source_type=Track.SourceType.SPOTIFY_DOWNLOAD,
        )


def test_downloaded_spotify_track_can_have_audio(user):
    track = Track.objects.create(
        created_by=user,
        title="Downloaded",
        source_type=Track.SourceType.SPOTIFY_DOWNLOAD,
        spotify_track_url="https://open.spotify.com/track/downloaded",
    )
    audio = AudioFile(track=track, blob=make_blob("c" * 64))
    audio.full_clean()
    audio.save()
    assert track.audio_file == audio


def test_audio_file_cannot_attach_to_spotify_track(user):
    spotify_track = Track.objects.create(
        created_by=user,
        title="Spotify",
        source_type=Track.SourceType.SPOTIFY_LINK,
        spotify_track_url="https://open.spotify.com/track/xyz",
    )
    audio = AudioFile(track=spotify_track, blob=make_blob("a" * 64))
    with pytest.raises(ValidationError):
        audio.full_clean()

    # The upload path accepts an audio file and a OneToOne relation.
    track = Track.objects.create(
        created_by=user,
        title="Uploaded",
        source_type=Track.SourceType.UPLOADED_FILE,
    )
    audio.track = track
    audio.full_clean()
    audio.save()
    assert track.audio_file == audio


def test_audio_file_track_is_nullable(user):
    audio = AudioFile.objects.create(blob=make_blob("b" * 64, fmt=AudioBlob.Format.WAV))
    assert audio.track is None


def test_lyrics_active_version_is_unique(song):
    Lyrics.objects.create(
        track=song,
        version_number=1,
        lrc_text="[00:01]a",
        source="provider",
        is_active=True,
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        Lyrics.objects.create(
            track=song,
            version_number=2,
            lrc_text="[00:02]b",
            source="manual",
            is_active=True,
        )


def test_lyrics_versions_are_append_only(song):
    v1 = create_lyrics_version(track=song, lrc_text="[00:01]one", source="manual")
    v2 = create_lyrics_version(track=song, lrc_text="[00:02]two", source="manual")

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
        track=song, session_id="s1", ip_hash="hash", user_agent="agent"
    )
    ViewEvent.objects.create(
        track=song,
        viewed_by=user,
        session_id="s2",
        ip_hash="hash",
        user_agent="agent",
    )

    assert song.view_count == 2
    annotated = Track.objects.with_view_count().get(pk=song.pk)
    assert annotated.view_count == 2

    with pytest.raises(FieldDoesNotExist):
        Track._meta.get_field("view_count")


def test_share_link_validity_expiry(user, song):
    link = ShareLink.objects.create(track=song, created_by=user)
    assert link.is_valid

    link.expires_at = timezone.now() - timezone.timedelta(seconds=1)
    link.save(update_fields=["expires_at"])
    assert not link.is_valid

    link.revoked = True
    link.save(update_fields=["revoked"])
    assert not link.is_valid


def test_removing_song_revokes_links_and_notifies_owner(user, song, admin_user):
    share = ShareLink.objects.create(track=song, created_by=user)

    remove_song(song=song, admin=admin_user, reason="copyright")

    song.refresh_from_db()
    share.refresh_from_db()
    assert song.moderation_status == Track.ModerationStatus.REMOVED
    assert share.revoked
    assert ModerationAction.objects.filter(track=song, admin=admin_user).exists()
    assert AuditLog.objects.filter(target_id=song.id, action_type="track.removed").exists()
    assert Notification.objects.filter(
        account=user, type=Notification.Type.CONTENT_REMOVED
    ).exists()


def test_song_removal_signal_is_a_safety_net(user, song):
    share = ShareLink.objects.create(track=song, created_by=user)
    song.moderation_status = Track.ModerationStatus.REMOVED
    song.save(update_fields=["moderation_status"])

    share.refresh_from_db()
    assert share.revoked


def test_user_cannot_report_own_song(user, song):
    with pytest.raises(ValidationError):
        create_report(reporter=user, track=song, reason=Report.Reason.SPAM)


def test_create_report_increments_report_count(user, other_user, song):
    report = create_report(
        reporter=other_user, track=song, reason=Report.Reason.INAPPROPRIATE_LYRICS
    )
    song.refresh_from_db()

    assert isinstance(report.pk, uuid.UUID)
    assert song.report_count == 1
    assert report.status == Report.Status.PENDING


def test_related_entities_and_choices(user, song):
    artist = Artist.objects.create(name="Artist", spotify_artist_id="spotify-1")
    TrackArtist.objects.create(track=song, artist=artist, role=TrackArtist.Role.PRIMARY)

    audio = AudioFile.objects.create(track=song, blob=make_blob("c" * 64, size=100))
    scan = FileScanResult.objects.create(
        audio_file=audio,
        scanner_name="clamav",
        result=FileScanResult.Result.CLEAN,
    )
    job = TranscriptionJob.objects.create(audio_file=audio)
    recommendation = Recommendation.objects.create(
        account=user, track=song, score=0.9, reason="similar"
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
