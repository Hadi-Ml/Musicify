from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.catalog.models import AudioBlob, AudioFile, Track, UserSong
from apps.lyrics.models import Lyrics, UserLyrics
from apps.lyrics.services import create_lyrics_version

REPO_ROOT = Path(__file__).resolve().parents[4]
DEMO_MP3 = REPO_ROOT / "samples" / "demo" / "word-sync.mp3"
WORD_LRC = "[00:01.20]<00:01.20>Musicify <00:02.71>brings\n[00:03.00]<00:03.00>lyrics"


@pytest.fixture(autouse=True)
def no_broker(monkeypatch):
    from apps.lyrics.tasks import collect_lyrics

    monkeypatch.setattr(collect_lyrics, "delay", lambda *args, **kwargs: None)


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


def _upload(name="word-sync.mp3"):
    data = DEMO_MP3.read_bytes()
    return SimpleUploadedFile(name, data, content_type="audio/mpeg")


def test_upload_creates_shared_track_blob_and_membership(user, client_for, media_root):
    client = client_for(user)
    with override_settings(MEDIA_ROOT=media_root):
        response = client.post(
            "/api/songs/",
            {
                "file": _upload(),
                "title": "Uploaded Track",
                "artist": "Uploader",
                "album": "Album",
                "genre": "Rock",
                "visibility": "unlisted",
            },
            format="multipart",
        )

    assert response.status_code == 201, response.data
    track = Track.objects.get()
    blob = AudioBlob.objects.get()
    assert track.title == "Uploaded Track"
    assert track.genre == "Rock"
    assert list(track.genres.values_list("name", flat=True)) == ["Rock"]
    assert response.data["genres"] == ["Rock"]
    assert track.created_by == user
    assert track.source_type == Track.SourceType.UPLOADED_FILE
    assert track.audio_file.blob == blob
    assert UserSong.objects.filter(account=user, track=track).exists()
    assert response.data["audioUrl"].endswith(f"/api/audio/{blob.sha256}/")
    assert response.data["inLibrary"] is True


def test_same_payload_from_two_users_reuses_track_and_blob(
    user, other_user, client_for, media_root
):
    with override_settings(MEDIA_ROOT=media_root):
        first = client_for(user).post(
            "/api/songs/",
            {"file": _upload(), "title": "Same", "artist": "Artist"},
            format="multipart",
        )
        second = client_for(other_user).post(
            "/api/songs/",
            {"file": _upload("copy.mp3"), "title": "Same", "artist": "Artist"},
            format="multipart",
        )

    assert first.status_code == 201, first.data
    assert second.status_code == 201, second.data
    assert Track.objects.count() == 1
    assert AudioBlob.objects.count() == 1
    assert UserSong.objects.count() == 2
    assert first.data["id"] == second.data["id"]


def test_list_is_scoped_to_public_and_own_tracks(user, other_user, client_for):
    public = Track.objects.create(
        created_by=other_user,
        title="Public",
        source_type=Track.SourceType.UPLOADED_FILE,
        visibility=Track.Visibility.PUBLIC,
    )
    private = Track.objects.create(
        created_by=other_user,
        title="Private",
        source_type=Track.SourceType.UPLOADED_FILE,
        visibility=Track.Visibility.PRIVATE,
    )
    mine = Track.objects.create(
        created_by=user,
        title="Mine",
        source_type=Track.SourceType.UPLOADED_FILE,
        visibility=Track.Visibility.UNLISTED,
    )

    response = client_for(user).get("/api/songs/")

    assert response.status_code == 200, response.data
    ids = {row["id"] for row in response.data["results"]}
    assert str(public.id) in ids
    assert str(mine.id) in ids
    assert str(private.id) not in ids


def test_add_track_to_library(user, other_user, client_for):
    track = Track.objects.create(
        created_by=other_user,
        title="Add me",
        source_type=Track.SourceType.UPLOADED_FILE,
        visibility=Track.Visibility.PUBLIC,
    )
    response = client_for(user).post(f"/api/songs/{track.id}/")
    assert response.status_code == 200, response.data
    assert response.data["inLibrary"] is True
    assert UserSong.objects.filter(account=user, track=track).exists()


def test_lyrics_overlay_roundtrip_and_etag_conflict(user, song, client_for):
    canonical = create_lyrics_version(
        track=song, lrc_text="[00:01.00]canonical", source=Lyrics.Source.PROVIDER
    )
    client = client_for(user)

    response = client.get(f"/api/songs/{song.id}/lyrics/")
    assert response.status_code == 200, response.data
    assert response.data["source"] == "canonical"
    etag = response.data["etag"]
    assert etag

    saved = client.put(
        f"/api/songs/{song.id}/lyrics/",
        {"content": WORD_LRC, "origin": "edited"},
        format="json",
        HTTP_IF_MATCH=etag,
    )
    assert saved.status_code == 200, saved.data
    assert saved.data["source"] == "user"
    assert UserLyrics.objects.filter(track=song, account=user).exists()

    current = client.get(f"/api/songs/{song.id}/lyrics/")
    assert current.data["source"] == "user"
    assert current.data["lyrics"]["content"] == WORD_LRC

    conflict = client.put(
        f"/api/songs/{song.id}/lyrics/",
        {"content": "[00:02.00]stale"},
        format="json",
        HTTP_IF_MATCH=etag,
    )
    assert conflict.status_code == 409
    assert conflict.data["code"] == "lyrics_conflict"
    assert conflict.data["etag"] == current.data["etag"]

    # The canonical version is untouched by a private overlay.
    canonical.refresh_from_db()
    assert canonical.is_active
    assert canonical.lrc_text == "[00:01.00]canonical"

    restored = client.delete(f"/api/songs/{song.id}/lyrics/")
    assert restored.status_code == 200, restored.data
    assert restored.data["source"] == "canonical"


def test_lyrics_upload_accepts_utf8_lrc(user, song, client_for):
    upload = SimpleUploadedFile("track.lrc", WORD_LRC.encode("utf-8"), content_type="text/plain")
    response = client_for(user).post(
        f"/api/songs/{song.id}/lyrics/upload/",
        {"file": upload},
        format="multipart",
    )
    assert response.status_code == 201, response.data
    assert response.data["source"] == "user"
    overlay = UserLyrics.objects.get(track=song, account=user)
    assert overlay.origin == UserLyrics.Origin.UPLOADED
    assert overlay.lrc_text == WORD_LRC


def test_audio_stream_allows_public_range_and_query_token(user, media_root):
    path = media_root / "audio" / "demo.mp3"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"0123456789abcdef")
    blob = AudioBlob.objects.create(
        sha256="a" * 64,
        storage_path="audio/demo.mp3",
        format=AudioBlob.Format.MP3,
        size_bytes=16,
        duration_ms=0,
    )
    track = Track.objects.create(
        created_by=user,
        title="Stream",
        source_type=Track.SourceType.UPLOADED_FILE,
        visibility=Track.Visibility.PUBLIC,
    )
    AudioFile.objects.create(track=track, blob=blob)
    token = str(AccessToken.for_user(user))

    with override_settings(MEDIA_ROOT=media_root):
        # Public catalogue audio is streamable without a session.
        anonymous = APIClient().get(f"/api/audio/{blob.sha256}/", HTTP_RANGE="bytes=0-9")
        response = APIClient().get(
            f"/api/audio/{blob.sha256}/?token={token}", HTTP_RANGE="bytes=0-9"
        )

    assert anonymous.status_code == 206
    assert b"".join(anonymous.streaming_content) == b"0123456789"
    assert response.status_code == 206
    assert response["Content-Range"] == "bytes 0-9/16"
    assert b"".join(response.streaming_content) == b"0123456789"


def test_audio_stream_hides_private_blobs_from_guests(user, media_root):
    path = media_root / "audio" / "private.mp3"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"private")
    blob = AudioBlob.objects.create(
        sha256="b" * 64,
        storage_path="audio/private.mp3",
        format=AudioBlob.Format.MP3,
        size_bytes=7,
        duration_ms=0,
    )
    track = Track.objects.create(
        created_by=user,
        title="Private",
        source_type=Track.SourceType.UPLOADED_FILE,
        visibility=Track.Visibility.PRIVATE,
    )
    AudioFile.objects.create(track=track, blob=blob)

    with override_settings(MEDIA_ROOT=media_root):
        response = APIClient().get(f"/api/audio/{blob.sha256}/")

    assert response.status_code == 404


def test_query_token_is_not_accepted_as_authentication(user):
    private = Track.objects.create(
        created_by=user,
        title="Only for me",
        source_type=Track.SourceType.UPLOADED_FILE,
        visibility=Track.Visibility.UNLISTED,
    )
    token = str(AccessToken.for_user(user))

    # ``?token=`` is only honoured by media endpoints; the catalogue ignores it
    # and continues to treat the caller as a signed-out visitor.
    response = APIClient().get(f"/api/songs/?token={token}")

    assert response.status_code == 200
    ids = {row["id"] for row in response.data["results"]}
    assert str(private.id) not in ids


def test_anonymous_catalogue_listing_and_search(user, other_user):
    public = Track.objects.create(
        created_by=other_user,
        title="Public Metal",
        genre="Metal",
        source_type=Track.SourceType.UPLOADED_FILE,
        visibility=Track.Visibility.PUBLIC,
    )
    private = Track.objects.create(
        created_by=other_user,
        title="Private Metal",
        genre="Metal",
        source_type=Track.SourceType.UPLOADED_FILE,
        visibility=Track.Visibility.PRIVATE,
    )

    anonymous = APIClient()
    listing = anonymous.get("/api/songs/?scope=catalogue")
    assert listing.status_code == 200, listing.data
    ids = {row["id"] for row in listing.data["results"]}
    assert str(public.id) in ids
    assert str(private.id) not in ids

    search = anonymous.get("/api/songs/?q=metal")
    assert search.status_code == 200, search.data
    assert {row["id"] for row in search.data["results"]} == {str(public.id)}

    by_genre = anonymous.get("/api/songs/?genre=Metal")
    assert by_genre.status_code == 200, by_genre.data
    assert {row["id"] for row in by_genre.data["results"]} == {str(public.id)}


def test_anonymous_can_open_public_track_detail(user):
    public = Track.objects.create(
        created_by=user,
        title="Open",
        source_type=Track.SourceType.UPLOADED_FILE,
        visibility=Track.Visibility.PUBLIC,
    )
    private = Track.objects.create(
        created_by=user,
        title="Closed",
        source_type=Track.SourceType.UPLOADED_FILE,
        visibility=Track.Visibility.PRIVATE,
    )

    anonymous = APIClient()
    assert anonymous.get(f"/api/songs/{public.id}/").status_code == 200
    assert anonymous.get(f"/api/songs/{private.id}/").status_code == 404


def test_genre_is_exposed_in_the_track_summary(user):
    Track.objects.create(
        created_by=user,
        title="Genre",
        genre="Jazz",
        source_type=Track.SourceType.UPLOADED_FILE,
        visibility=Track.Visibility.PUBLIC,
    )

    response = APIClient().get("/api/songs/?scope=catalogue")
    assert response.status_code == 200, response.data
    assert response.data["results"][0]["genre"] == "Jazz"


def test_import_links_an_existing_upload_instead_of_duplicating(user, media_root):
    from apps.catalog.services import create_track, import_uploaded_file

    source = media_root / "source.mp3"
    source.write_bytes(DEMO_MP3.read_bytes())
    with override_settings(MEDIA_ROOT=media_root):
        track, _audio, _membership = import_uploaded_file(
            account=user,
            source=source,
            title="How",
            artist="The Neighbourhood",
            album="I Love You.",
        )
        merged, created = create_track(
            title=track.title,
            artist="The Neighbourhood",
            album=track.album,
            duration_sec=track.duration_sec,
            spotify_url="https://open.spotify.com/track/6mAuw7R6u4vlNneuBgnC8K",
            source_type=Track.SourceType.SPOTIFY_DOWNLOAD,
            visibility=Track.Visibility.PUBLIC,
            created_by=user,
        )

    assert created is False
    assert merged.id == track.id
    assert Track.objects.count() == 1
    assert merged.source_type == Track.SourceType.SPOTIFY_DOWNLOAD
    assert merged.spotify_track_url.endswith("6mAuw7R6u4vlNneuBgnC8K")
