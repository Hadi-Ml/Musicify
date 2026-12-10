from pathlib import Path

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from apps.catalog.models import AudioBlob, AudioFile, Track, UserSong
from apps.catalog.services import add_to_library, attach_audio


@pytest.fixture
def media_root(tmp_path):
    root = tmp_path / "media"
    root.mkdir()
    return root


@pytest.fixture
def client_for():
    def build(account):
        client = APIClient()
        client.force_authenticate(user=account)
        return client

    return build


def _attach_fake_audio(track: Track, media_root: Path) -> AudioBlob:
    path = media_root / "audio" / "demo.mp3"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"0123456789abcdef")
    blob = AudioBlob.objects.create(
        sha256="b" * 64,
        storage_path="audio/demo.mp3",
        format=AudioBlob.Format.MP3,
        size_bytes=16,
        duration_ms=0,
    )
    AudioFile.objects.create(track=track, blob=blob)
    return blob


def test_removing_from_library_never_deletes_the_canonical_track(
    user, other_user, client_for
):
    track = Track.objects.create(
        created_by=user,
        title="Shared",
        source_type=Track.SourceType.UPLOADED_FILE,
        visibility=Track.Visibility.UNLISTED,
    )
    UserSong.objects.create(account=user, track=track)
    UserSong.objects.create(account=other_user, track=track)

    response = client_for(user).delete(f"/api/songs/{track.id}/")

    assert response.status_code == 204
    assert Track.objects.filter(pk=track.pk).exists()
    assert not UserSong.objects.filter(account=user, track=track).exists()
    # The other account keeps its membership and can still stream/use the track.
    assert UserSong.objects.filter(account=other_user, track=track).exists()


def test_visibility_is_editable_only_by_the_creator(user, other_user, client_for):
    track = Track.objects.create(
        created_by=user,
        title="Mine",
        source_type=Track.SourceType.UPLOADED_FILE,
        visibility=Track.Visibility.UNLISTED,
    )
    add_to_library(other_user, track)

    # A library member may read the track but cannot republish/hide it.
    forbidden = client_for(other_user).patch(
        f"/api/songs/{track.id}/", {"visibility": "public"}, format="json"
    )
    assert forbidden.status_code == 403
    track.refresh_from_db()
    assert track.visibility == Track.Visibility.UNLISTED

    response = client_for(user).patch(
        f"/api/songs/{track.id}/", {"visibility": "private"}, format="json"
    )
    assert response.status_code == 200, response.data
    assert response.data["visibility"] == "private"
    assert response.data["canEditVisibility"] is True


def test_private_share_link_is_publicly_readable_and_media_token_scoped(
    user, other_user, client_for, media_root
):
    track = Track.objects.create(
        created_by=user,
        title="Private Share",
        source_type=Track.SourceType.UPLOADED_FILE,
        visibility=Track.Visibility.PRIVATE,
    )
    blob = _attach_fake_audio(track, media_root)

    with override_settings(MEDIA_ROOT=media_root):
        created = client_for(user).post(f"/api/songs/{track.id}/share/")
        assert created.status_code == 201, created.data
        token = created.data["share"]["token"]
        assert created.data["share"]["path"] == f"/share/{token}"

        # Another signed-in account cannot mint a link.
        other = client_for(other_user).post(f"/api/songs/{track.id}/share/")
        assert other.status_code in (403, 404)

        anonymous = APIClient()
        shared = anonymous.get(f"/api/share/{token}/")
        assert shared.status_code == 200, shared.data
        assert shared.data["id"] == str(track.id)
        assert f"share={token}" in shared.data["audioUrl"]
        assert shared.data["share"]["token"] == token

        audio = anonymous.get(f"/api/audio/{blob.sha256}/?share={token}")
        assert audio.status_code == 200
        assert b"".join(audio.streaming_content) == b"0123456789abcdef"

        # The same blob is not readable without the share token.
        denied = anonymous.get(f"/api/audio/{blob.sha256}/")
        assert denied.status_code == 404

        revoked = client_for(user).delete(f"/api/songs/{track.id}/share/")
        assert revoked.status_code == 200

        expired_read = anonymous.get(f"/api/share/{token}/")
        assert expired_read.status_code == 404
        expired_audio = anonymous.get(f"/api/audio/{blob.sha256}/?share={token}")
        assert expired_audio.status_code == 404


def test_share_requires_authentication(api_client, user, track):
    assert api_client.post(f"/api/songs/{track.id}/share/").status_code in (401, 403)


def test_public_track_can_be_shared_by_any_signed_in_account(
    user, other_user, client_for, track
):
    track.created_by = user
    track.visibility = Track.Visibility.PUBLIC
    track.save(update_fields=["created_by", "visibility"])

    created = client_for(other_user).post(f"/api/songs/{track.id}/share/")

    assert created.status_code == 201, created.data
    assert created.data["share"]["token"]


def test_library_member_cannot_share_a_private_track(
    user, other_user, client_for, track
):
    track.created_by = user
    track.visibility = Track.Visibility.PRIVATE
    track.save(update_fields=["created_by", "visibility"])
    add_to_library(other_user, track)

    response = client_for(other_user).post(f"/api/songs/{track.id}/share/")

    assert response.status_code == 403
    assert response.data["detail"] == "Only the uploader or an admin can share this track."


def test_share_get_reuses_an_active_link(user, client_for, track):
    client = client_for(user)
    first = client.post(f"/api/songs/{track.id}/share/")
    second = client.post(f"/api/songs/{track.id}/share/")

    assert first.status_code == 201
    assert second.status_code == 200
    assert first.data["share"]["token"] == second.data["share"]["token"]
