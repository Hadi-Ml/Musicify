from datetime import timedelta

import pytest
from django.test import override_settings
from django.utils import timezone

from apps.catalog.models import AudioFile, Track, UserSong
from apps.ingest import services
from apps.ingest.models import ImportJob
from apps.ingest.services import (
    ImportAlreadyRunning,
    ImportDisabled,
    ImportLimitReached,
    InvalidSpotifyUrl,
    normalize_spotify_url,
    process_job,
    start_import,
)
from apps.ingest.spotify import SunnifyError
from apps.ingest.tasks import import_spotify

TRACK_URL = "https://open.spotify.com/track/abcdefghij"


@pytest.mark.parametrize(
    "raw",
    [
        "https://open.spotify.com/track/abcdefghij?si=tracking",
        "https://open.spotify.com/intl-de/album/abcdefghij/",
        "spotify:playlist:abcdefghij",
    ],
)
def test_normalize_spotify_url_accepts_supported_shapes(raw):
    assert normalize_spotify_url(raw).startswith("https://open.spotify.com/")


@pytest.mark.parametrize(
    "raw",
    ["https://example.com/track/abc", "spotify:user:abc", "not a url", ""],
)
def test_normalize_spotify_url_rejects_others(raw):
    with pytest.raises(InvalidSpotifyUrl):
        normalize_spotify_url(raw)


@pytest.fixture
def queued(monkeypatch):
    monkeypatch.setattr(services, "is_available", lambda: True)
    monkeypatch.setattr(import_spotify, "delay", lambda *args, **kwargs: None)
    return None


@override_settings(SPOTIFY_IMPORT_ENABLED=False)
def test_start_import_refuses_when_disabled(user, queued):
    with pytest.raises(ImportDisabled):
        start_import(user, TRACK_URL)


def test_start_import_refuses_second_active_job(user, queued):
    ImportJob.objects.create(
        requested_by=user, spotify_url=TRACK_URL, status=ImportJob.Status.RUNNING
    )
    with pytest.raises(ImportAlreadyRunning):
        start_import(user, TRACK_URL)


@override_settings(SPOTIFY_IMPORT_DAILY_LIMIT=1)
def test_start_import_enforces_daily_limit(user, queued):
    ImportJob.objects.create(
        requested_by=user, spotify_url=TRACK_URL, status=ImportJob.Status.SUCCEEDED
    )
    with pytest.raises(ImportLimitReached):
        start_import(user, TRACK_URL)


def test_start_import_ignores_jobs_older_than_a_day(user, queued):
    old = ImportJob.objects.create(
        requested_by=user, spotify_url=TRACK_URL, status=ImportJob.Status.SUCCEEDED
    )
    ImportJob.objects.filter(pk=old.pk).update(
        created_at=timezone.now() - timedelta(days=2)
    )
    job = start_import(user, TRACK_URL)
    assert job.status == ImportJob.Status.QUEUED


def test_start_import_creates_and_queues_job(user, queued):
    job = start_import(user, TRACK_URL + "?si=x")
    job.refresh_from_db()
    assert job.status == ImportJob.Status.QUEUED
    assert job.spotify_url == TRACK_URL
    assert job.requested_by == user


def _fake_run(tmp_path, *, size=1024):
    """Build a fake run_download that writes one mp3 and reports it."""
    def runner(url, out_dir):
        out_dir.mkdir(parents=True, exist_ok=True)
        audio = out_dir / "track.mp3"
        audio.write_bytes(b"\0" * size)
        yield {"event": "run_started", "total": 1}
        yield {
            "event": "track_done",
            "spotify_url": TRACK_URL,
            "title": "Imported Song",
            "artists": ["Primary Artist", "Featured Artist"],
            "album": "Imported Album",
            "duration": 180,
            "path": str(audio),
        }
        yield {"event": "run_summary", "landed": 1}

    return runner


@override_settings(SPOTIFY_IMPORT_REQUIRE_QUOTA=False)
def test_process_job_creates_song_and_audio(user, tmp_path, monkeypatch):
    monkeypatch.setattr(services, "output_root", lambda: tmp_path)
    monkeypatch.setattr(services, "run_download", _fake_run(tmp_path))
    job = ImportJob.objects.create(requested_by=user, spotify_url=TRACK_URL)

    process_job(job, enqueue_followups=False)
    job.refresh_from_db()

    assert job.status == ImportJob.Status.SUCCEEDED
    assert (job.landed, job.skipped, job.failed) == (1, 0, 0)

    song = Track.objects.get(spotify_track_url=TRACK_URL)
    assert song.source_type == Track.SourceType.SPOTIFY_DOWNLOAD
    assert song.title == "Imported Song"
    assert song.created_by.email == services.SYSTEM_ACCOUNT_EMAIL
    assert song.track_artists.count() == 2
    assert song.track_artists.get(role="primary").artist.name == "Primary Artist"

    audio = AudioFile.objects.get(track=song)
    assert audio.size_bytes == 1024
    assert len(audio.checksum_sha256) == 64


@override_settings(SPOTIFY_IMPORT_REQUIRE_QUOTA=False)
def test_process_job_is_resume_safe(user, tmp_path, monkeypatch):
    monkeypatch.setattr(services, "output_root", lambda: tmp_path)
    monkeypatch.setattr(services, "run_download", _fake_run(tmp_path))
    job = ImportJob.objects.create(requested_by=user, spotify_url=TRACK_URL)

    process_job(job, enqueue_followups=False)
    process_job(job, enqueue_followups=False)
    job.refresh_from_db()

    assert Track.objects.count() == 1
    assert (job.landed, job.skipped, job.failed) == (0, 1, 0)


@override_settings(SPOTIFY_IMPORT_REQUIRE_QUOTA=False)
def test_process_job_skips_present_tracks_before_downloading(user, tmp_path, monkeypatch):
    monkeypatch.setattr(services, "output_root", lambda: tmp_path)
    monkeypatch.setattr(
        services,
        "fetch_info",
        lambda url: {
            "type": "track",
            "id": "abcdefghij",
            "title": "Imported Song",
            "artists": ["Primary Artist"],
            "album": "Imported Album",
            "duration_ms": 180_000,
        },
    )
    monkeypatch.setattr(services, "run_download", _fake_run(tmp_path))
    first = ImportJob.objects.create(requested_by=user, spotify_url=TRACK_URL)
    process_job(first, enqueue_followups=False)
    existing = Track.objects.get(spotify_track_url=TRACK_URL)

    def must_not_download(*args, **kwargs):
        raise AssertionError("already-present track must not be downloaded again")

    monkeypatch.setattr(services, "run_download", must_not_download)
    monkeypatch.setattr(
        services,
        "fetch_info",
        lambda url: {
            "type": "album",
            "tracks": [
                {
                    "id": "abcdefghij",
                    "title": "Imported Song",
                    "artists": ["Primary Artist"],
                    "album": "Imported Album",
                }
            ],
        },
    )
    second = ImportJob.objects.create(
        requested_by=user, spotify_url="https://open.spotify.com/album/abcdefghij"
    )

    process_job(second, enqueue_followups=False)
    second.refresh_from_db()

    assert second.status == ImportJob.Status.SUCCEEDED
    assert (second.total, second.landed, second.skipped, second.failed) == (1, 0, 1, 0)
    assert Track.objects.count() == 1
    assert UserSong.objects.filter(account=user, track=existing).exists()


def test_process_job_downloads_only_missing_album_tracks(user, tmp_path, monkeypatch):
    monkeypatch.setattr(services, "output_root", lambda: tmp_path)

    # Seed the first track through a normal single-track import.
    monkeypatch.setattr(
        services,
        "fetch_info",
        lambda url: {
            "type": "track",
            "id": "abcdefghij",
            "title": "First",
            "artists": ["A"],
            "album": "Album",
            "duration_ms": 120_000,
        },
    )
    monkeypatch.setattr(services, "run_download", _fake_run(tmp_path))
    seed = ImportJob.objects.create(requested_by=user, spotify_url=TRACK_URL)
    process_job(seed, enqueue_followups=False)

    second_url = "https://open.spotify.com/track/zzzzzzzzzz"
    requested: list[str] = []

    def missing_runner(url, out_dir):
        requested.append(url)
        out_dir.mkdir(parents=True, exist_ok=True)
        audio = out_dir / "second.mp3"
        audio.write_bytes(b"\0" * 16)
        yield {"event": "run_started", "total": 1}
        yield {
            "event": "track_done",
            "title": "Second",
            "artists": "B",
            "file": str(audio),
        }
        yield {"event": "run_summary", "landed": 1}

    monkeypatch.setattr(services, "run_download", missing_runner)
    monkeypatch.setattr(
        services,
        "fetch_info",
        lambda url: {
            "type": "album",
            "tracks": [
                {"id": "abcdefghij", "title": "First", "artists": ["A"]},
                {"id": "zzzzzzzzzz", "title": "Second", "artists": ["B"]},
            ],
        },
    )
    job = ImportJob.objects.create(
        requested_by=user, spotify_url="https://open.spotify.com/album/abcdefghij"
    )

    process_job(job, enqueue_followups=False)
    job.refresh_from_db()

    assert requested == [second_url]
    assert (job.total, job.landed, job.skipped, job.failed) == (2, 1, 1, 0)
    assert Track.objects.filter(spotify_track_url=second_url).exists()


@override_settings(SPOTIFY_IMPORT_REQUIRE_QUOTA=True)
def test_process_job_enforces_quota(user, tmp_path, monkeypatch):
    user.upload_quota_mb = 1
    user.save(update_fields=["upload_quota_mb"])
    monkeypatch.setattr(services, "output_root", lambda: tmp_path)
    monkeypatch.setattr(
        services, "run_download", _fake_run(tmp_path, size=2 * 1024 * 1024)
    )
    job = ImportJob.objects.create(requested_by=user, spotify_url=TRACK_URL)

    process_job(job, enqueue_followups=False)
    job.refresh_from_db()

    assert job.status == ImportJob.Status.FAILED
    assert job.landed == 0
    assert "quota" in job.failed_titles[0]
    assert not Track.objects.exists()


def test_process_job_does_not_resurrect_removed_song(user, tmp_path, monkeypatch):
    removed = Track.objects.create(
        created_by=user,
        title="Removed",
        spotify_track_url=TRACK_URL,
        source_type=Track.SourceType.SPOTIFY_DOWNLOAD,
        moderation_status=Track.ModerationStatus.REMOVED,
    )
    monkeypatch.setattr(services, "output_root", lambda: tmp_path)
    monkeypatch.setattr(services, "run_download", _fake_run(tmp_path))
    job = ImportJob.objects.create(requested_by=user, spotify_url=TRACK_URL)

    process_job(job, enqueue_followups=False)
    job.refresh_from_db()
    removed.refresh_from_db()

    assert job.status == ImportJob.Status.FAILED
    assert job.failed == 1
    assert removed.moderation_status == Track.ModerationStatus.REMOVED
    assert not AudioFile.objects.filter(track=removed).exists()


def test_process_job_records_sunnify_failure(user, tmp_path, monkeypatch):
    def boom(url, out_dir):
        raise SunnifyError("region blocked", code="geo_blocked")

    monkeypatch.setattr(services, "output_root", lambda: tmp_path)
    monkeypatch.setattr(services, "run_download", boom)
    job = ImportJob.objects.create(requested_by=user, spotify_url=TRACK_URL)

    process_job(job, enqueue_followups=False)
    job.refresh_from_db()

    assert job.status == ImportJob.Status.FAILED
    assert job.error_code == "geo_blocked"
    assert job.error_message == "region blocked"


def test_process_job_marks_partial_when_some_tracks_fail(user, tmp_path, monkeypatch):
    def runner(url, out_dir):
        out_dir.mkdir(parents=True, exist_ok=True)
        audio = out_dir / "track.mp3"
        audio.write_bytes(b"\0" * 10)
        yield {
            "event": "track_done",
            "spotify_url": TRACK_URL,
            "title": "Good",
            "artists": ["A"],
            "path": str(audio),
        }
        yield {
            "event": "track_done",
            "spotify_url": "https://open.spotify.com/track/zzzzzzzzzz",
            "title": "Bad",
            "artists": ["B"],
            "path": str(out_dir / "missing.mp3"),
        }

    monkeypatch.setattr(services, "output_root", lambda: tmp_path)
    monkeypatch.setattr(services, "run_download", runner)
    job = ImportJob.objects.create(requested_by=user, spotify_url=TRACK_URL)

    process_job(job, enqueue_followups=False)
    job.refresh_from_db()

    assert job.status == ImportJob.Status.PARTIAL
    assert (job.landed, job.failed) == (1, 1)


@override_settings(SPOTIFY_IMPORT_REQUIRE_QUOTA=False)
def test_process_job_enriches_sparse_sunnify_events_from_info(user, tmp_path, monkeypatch):
    """Real ``sunnify download --json`` events omit the Spotify URL, album and duration."""
    demo = (
        __import__("pathlib").Path(__file__).resolve().parents[4]
        / "samples"
        / "demo"
        / "word-sync.mp3"
    )
    monkeypatch.setattr(services, "output_root", lambda: tmp_path)
    monkeypatch.setattr(
        services,
        "fetch_info",
        lambda url: {
            "type": "track",
            "id": "abcdefghij",
            "title": "Imported Song",
            "artists": "Primary Artist",
            "album": "Imported Album",
            "duration_ms": 180_000,
        },
    )

    def runner(url, out_dir):
        out_dir.mkdir(parents=True, exist_ok=True)
        audio = out_dir / "Imported Song - Primary Artist.mp3"
        audio.write_bytes(demo.read_bytes())
        yield {"event": "run_started"}
        yield {
            "event": "track_done",
            "title": "Imported Song",
            "artists": "Primary Artist",
            "file": str(audio),
        }
        yield {"event": "run_summary", "landed": 1}

    monkeypatch.setattr(services, "run_download", runner)
    job = ImportJob.objects.create(requested_by=user, spotify_url=TRACK_URL)

    process_job(job, enqueue_followups=False)
    job.refresh_from_db()

    assert job.status == ImportJob.Status.SUCCEEDED
    assert job.total == 1
    song = Track.objects.get()
    assert song.spotify_track_url == TRACK_URL
    assert song.title == "Imported Song"
    assert song.album == "Imported Album"
    assert song.duration_sec == 180
    assert song.artwork_url == ""
