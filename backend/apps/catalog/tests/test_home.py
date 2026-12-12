import pytest
from rest_framework.test import APIClient

from apps.catalog.models import Track, TrackArtist, Artist, UserSong
from apps.catalog.services import assign_genres


def _public_track(user, title, genre="", album="", artist=""):
    track = Track.objects.create(
        created_by=user,
        title=title,
        genre=genre,
        album=album,
        source_type=Track.SourceType.UPLOADED_FILE,
        visibility=Track.Visibility.PUBLIC,
    )
    if genre:
        assign_genres(track, [genre])
    if artist:
        person = Artist.objects.create(name=artist)
        TrackArtist.objects.create(
            track=track,
            artist=person,
            role=TrackArtist.Role.PRIMARY,
        )
    return track


def test_home_feed_builds_sections_and_ignores_placeholder_genres(user, other_user):
    metal = _public_track(user, "Metal Song", genre="Metal", artist="Bad Omens")
    jazz = _public_track(user, "Jazz Song", genre="Jazz", artist="Miles Davis")
    _public_track(user, "Empty Genre")
    _public_track(user, "Numeric Genre", genre="0")
    private = Track.objects.create(
        created_by=user,
        title="Private Song",
        genre="Metal",
        source_type=Track.SourceType.UPLOADED_FILE,
        visibility=Track.Visibility.PRIVATE,
    )
    UserSong.objects.create(account=user, track=metal, source=UserSong.Source.SAVED)
    UserSong.objects.create(account=other_user, track=metal, source=UserSong.Source.SAVED)

    response = APIClient().get("/api/home/")

    assert response.status_code == 200, response.data
    payload = response.data
    assert payload["stats"]["tracks"] == 4
    assert [row["title"] for row in payload["newReleases"][0:2]] == [
        "Numeric Genre",
        "Empty Genre",
    ]
    assert payload["popular"][0]["title"] == "Metal Song"
    assert payload["popular"][0]["libraryCount"] == 2
    assert private.id not in {row["id"] for row in payload["newReleases"]}
    assert {row["name"] for row in payload["genres"]} == {"Metal", "Jazz"}
    assert {row["name"] for row in payload["artists"]} == {"Bad Omens", "Miles Davis"}
    assert all(row["name"] != "0" for row in payload["genres"])
    assert all(row["genre"] != "0" for row in payload["newReleases"])


def test_home_feed_is_served_from_cache(user):
    track = _public_track(user, "Cached", genre="Metal", artist="Artist")

    first = APIClient().get("/api/home/")
    assert first.status_code == 200

    # Bypass the invalidation hooks and prove the second response comes from
    # the cached payload rather than the database.
    Track.objects.all().delete()
    second = APIClient().get("/api/home/")

    assert second.status_code == 200
    assert second.data["newReleases"][0]["id"] == str(track.id)
    assert first.data["generatedAt"] == second.data["generatedAt"]
