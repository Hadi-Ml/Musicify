from rest_framework.test import APIClient

from apps.catalog.exports import download_basename
from apps.catalog.models import Artist, Track, TrackArtist
from apps.lyrics.models import Lyrics, UserLyrics


def _lyrics(track: Track, text: str, version: int = 1) -> Lyrics:
    return Lyrics.objects.create(
        track=track,
        version_number=version,
        lrc_text=text,
        source=Lyrics.Source.MANUAL,
        is_active=True,
    )


def _client(account) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=account)
    return client


def test_lrc_download_uses_the_same_filename_stem_as_the_mp3(user, track):
    _lyrics(track, "[00:01.00]Hello\n[00:02.00]World")

    response = _client(user).get(f"/api/songs/{track.id}/download/?kind=lrc")

    assert response.status_code == 200
    assert response.content.decode("utf-8") == "[00:01.00]Hello\n[00:02.00]World\n"
    assert 'filename="Test Track.lrc"' in response["Content-Disposition"]
    assert download_basename(track) == "Test Track"


def test_lrc_download_prefers_the_users_final_lyrics(user, track):
    _lyrics(track, "[00:01.00]Canonical")
    UserLyrics.objects.create(
        track=track,
        account=user,
        lrc_text="[00:03.00]My final edit",
        format="lrc",
        origin=UserLyrics.Origin.EDITED,
    )

    mine = _client(user).get(f"/api/songs/{track.id}/download/?kind=lrc&lyrics=mine")
    canonical = _client(user).get(f"/api/songs/{track.id}/download/?kind=lrc&lyrics=canonical")

    assert mine.content.decode("utf-8") == "[00:03.00]My final edit\n"
    assert canonical.content.decode("utf-8") == "[00:01.00]Canonical\n"


def test_lrc_download_through_a_share_link_is_canonical(user, track):
    _lyrics(track, "[00:01.00]Canonical")
    UserLyrics.objects.create(
        track=track,
        account=user,
        lrc_text="[00:03.00]Private edit",
        format="lrc",
        origin=UserLyrics.Origin.EDITED,
    )
    token = _client(user).post(f"/api/songs/{track.id}/share/").data["share"]["token"]

    response = APIClient().get(
        f"/api/songs/{track.id}/download/?kind=lrc&lyrics=mine&share={token}"
    )

    assert response.status_code == 200
    assert response.content.decode("utf-8") == "[00:01.00]Canonical\n"


def test_lrc_download_without_lyrics_returns_a_clear_conflict(user, track):
    response = _client(user).get(f"/api/songs/{track.id}/download/?kind=lrc")

    assert response.status_code == 409
    assert response.data["code"] == "no_lyrics"


def test_download_rejects_an_unknown_format(user, track):
    response = _client(user).get(f"/api/songs/{track.id}/download/?kind=zip")

    assert response.status_code == 400
    assert response.data["code"] == "invalid_format"


def test_download_basename_includes_the_artist_and_is_filesystem_safe(user):
    track = Track.objects.create(
        created_by=user,
        title="AC/DC: Live?",
        source_type=Track.SourceType.UPLOADED_FILE,
    )
    artist = Artist.objects.create(name="The Band")
    TrackArtist.objects.create(track=track, artist=artist)

    assert download_basename(track) == "The Band - AC DC Live"
