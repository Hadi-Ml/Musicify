"""Genre normalisation, N:N assignment and Deezer enrichment."""

import shutil
from pathlib import Path

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.test import override_settings
from mutagen import File as MutagenFile
from mutagen.id3 import TCON

from apps.catalog import genre_lookup
from apps.catalog.models import Genre, Track
from apps.catalog.services import assign_genres, create_track, read_audio_metadata
from apps.catalog.tasks import enrich_track_genres

REPO_ROOT = Path(__file__).resolve().parents[4]
DEMO_MP3 = REPO_ROOT / "samples" / "demo" / "word-sync.mp3"


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


def test_assign_genres_splits_composites_and_mirrors_primary(user):
    track, _ = create_track(
        title="Song",
        artist="Artist",
        created_by=user,
        source_type=Track.SourceType.UPLOADED_FILE,
    )

    names = assign_genres(track, ["Metal & Alternative", "Rock/Pop"])

    assert names == ["Metal", "Alternative", "Rock", "Pop"]
    assert set(track.genres.values_list("name", flat=True)) == {
        "Metal",
        "Alternative",
        "Rock",
        "Pop",
    }
    assert track.genre == "Metal"


def test_assign_genres_ignores_placeholders_and_duplicates(user):
    track, _ = create_track(
        title="Song",
        artist="Artist",
        created_by=user,
        source_type=Track.SourceType.UPLOADED_FILE,
    )

    assign_genres(track, ["0", "metal", "Metal", "  "])

    assert list(track.genres.values_list("name", flat=True)) == ["metal"]
    # The first cleaned value wins even when casing differs.
    assert track.genre == "metal"


def test_create_track_links_embedded_genre_tags(user):
    track, _ = create_track(
        title="Tagged",
        artist="Artist",
        genre="Classical",
        created_by=user,
        source_type=Track.SourceType.UPLOADED_FILE,
    )

    assert track.genre == "Classical"
    assert list(track.genres.values_list("name", flat=True)) == ["Classical"]


def test_read_audio_metadata_reads_the_id3_genre(tmp_path):
    target = tmp_path / "tagged.mp3"
    shutil.copyfile(DEMO_MP3, target)
    audio = MutagenFile(target)
    if audio.tags is None:
        audio.add_tags()
    audio.tags.add(TCON(encoding=3, text="Metal & Alternative"))
    audio.save()

    meta = read_audio_metadata(target)

    assert meta.genre == "Metal & Alternative"


@override_settings(GENRE_LOOKUP_ENABLED=True)
def test_lookup_genres_uses_the_album_genres(user, monkeypatch):
    calls: list[str] = []

    def fake_json(url, params=None):
        calls.append(url)
        if url.endswith("/search"):
            return {
                "data": [
                    {
                        "title": "Mercy",
                        "artist": {"name": "Bad Omens"},
                        "album": {"id": 764759051, "title": "Finding God"},
                        "duration": 317,
                    }
                ]
            }
        return {"genres": {"data": [{"name": "Metal"}, {"name": "Alternative"}]}}

    monkeypatch.setattr(genre_lookup, "_get_json", fake_json)

    names = genre_lookup.lookup_genres(
        title="Mercy",
        artist="Bad Omens",
        album="Finding God",
        duration_sec=317,
    )

    assert names == ["Metal", "Alternative"]
    assert calls[0].endswith("/search")
    assert calls[1].endswith("/album/764759051")

    # The second call is served from cache, including the album lookup.
    assert (
        genre_lookup.lookup_genres(
            title="Mercy", artist="Bad Omens", album="Finding God", duration_sec=317
        )
        == names
    )
    assert len(calls) == 2


@override_settings(GENRE_LOOKUP_ENABLED=True)
def test_lookup_genres_rejects_mismatched_results(user, monkeypatch):
    monkeypatch.setattr(
        genre_lookup,
        "_get_json",
        lambda url, params=None: {
            "data": [
                {
                    "title": "Mercy",
                    "artist": {"name": "Somebody Else"},
                    "album": {"id": 1, "title": "Other"},
                    "duration": 120,
                }
            ]
        },
    )

    assert (
        genre_lookup.lookup_genres(
            title="Mercy", artist="Bad Omens", album="Finding God", duration_sec=317
        )
        == []
    )


@override_settings(GENRE_LOOKUP_ENABLED=True)
def test_enrich_task_attaches_genres_to_an_import(db, monkeypatch):
    track, _ = create_track(
        title="Mercy",
        artist="Bad Omens",
        album="Finding God",
        created_by=None,
        source_type=Track.SourceType.SPOTIFY_DOWNLOAD,
        spotify_url="https://open.spotify.com/track/abcdefghij",
    )
    monkeypatch.setattr(
        genre_lookup,
        "lookup_track_genres",
        lambda track: ["Metal", "Alternative"],
    )

    result = enrich_track_genres(str(track.id))

    track.refresh_from_db()
    assert result["status"] == "enriched"
    assert track.genre == "Metal"
    assert set(track.genres.values_list("name", flat=True)) == {"Metal", "Alternative"}
    assert Genre.objects.count() == 2


def test_backfill_genres_command_enriches_blank_tracks(user, monkeypatch):
    track, _ = create_track(
        title="Mercy",
        artist="Bad Omens",
        album="Finding God",
        created_by=user,
        source_type=Track.SourceType.UPLOADED_FILE,
    )
    monkeypatch.setattr(
        "apps.catalog.management.commands.backfill_genres.lookup_track_genres",
        lambda track: ["Metal"],
    )

    call_command("backfill_genres", verbosity=0)

    track.refresh_from_db()
    assert track.genre == "Metal"
    assert list(track.genres.values_list("name", flat=True)) == ["Metal"]
