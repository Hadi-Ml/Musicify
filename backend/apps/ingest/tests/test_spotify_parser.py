import json
import threading

import pytest
from django.test import override_settings

from apps.ingest import spotify
from apps.ingest.spotify import (
    SunnifyError,
    build_command,
    parse_event,
    run_download,
    track_from_event,
)


class FakeProcess:
    def __init__(self, lines, returncode=0):
        self.stdout = iter(lines)
        self.returncode = returncode
        self.killed = False

    def poll(self):
        return self.returncode

    def wait(self):
        return self.returncode

    def kill(self):
        self.killed = True


def test_parse_event_accepts_type_alias():
    assert parse_event('{"type": "run_started", "total": 2}')["event"] == "run_started"


def test_parse_event_ignores_noise():
    assert parse_event("") is None
    assert parse_event("Downloading track 1...") is None
    assert parse_event("[1, 2]") is None
    assert parse_event('{"no": "event"}') is None


def test_track_from_event_normalises_fields():
    track = track_from_event(
        {
            "event": "track_done",
            "url": "https://open.spotify.com/track/abcdefghij",
            "title": "Song",
            "artist": "A, B",
            "album_name": "Album",
            "duration": "181.4",
            "file": "/tmp/x.mp3",
        }
    )
    assert track["spotify_url"].endswith("abcdefghij")
    assert track["artists"] == ["A", "B"]
    assert track["album"] == "Album"
    assert track["duration_sec"] == 181
    assert track["path"] == "/tmp/x.mp3"


@override_settings(SUNNIFY_BIN="sunnify", SUNNIFY_COOKIES_FILE="")
def test_build_command_disables_sunnify_lyrics(tmp_path):
    command = build_command("https://open.spotify.com/track/x", tmp_path)
    assert "--no-lyrics" in command
    assert "--json" in command
    assert command[command.index("--format") + 1] == "mp3"


@override_settings(SUNNIFY_BIN="sunnify", SUNNIFY_COOKIES_FILE="/run/cookies.txt")
def test_build_command_passes_cookies(tmp_path):
    command = build_command("https://open.spotify.com/track/x", tmp_path)
    assert command[-2:] == ["--cookies", "/run/cookies.txt"]


def test_run_download_streams_events_and_builds_command(tmp_path):
    events = [
        {"event": "run_started", "total": 1},
        {"event": "track_done", "title": "Song"},
        {"event": "run_summary", "landed": 1},
    ]
    lines = [json.dumps(event) + "\n" for event in events]
    captured = {}

    def fake_popen(command, **kwargs):
        captured["command"] = command
        return FakeProcess(lines)

    with override_settings(SUNNIFY_BIN="sunnify", SUNNIFY_COOKIES_FILE=""):
        received = list(
            run_download("https://open.spotify.com/track/x", tmp_path, popen=fake_popen)
        )

    assert [event["event"] for event in received] == [
        "run_started",
        "track_done",
        "run_summary",
    ]
    assert captured["command"][1] == "download"


def test_run_download_raises_typed_error(tmp_path):
    lines = [json.dumps({"event": "error", "code": "geo_blocked", "message": "nope"})]

    def fake_popen(command, **kwargs):
        return FakeProcess(lines, returncode=1)

    with override_settings(SUNNIFY_BIN="sunnify"):
        with pytest.raises(SunnifyError) as excinfo:
            list(run_download("https://open.spotify.com/track/x", tmp_path, popen=fake_popen))

    assert excinfo.value.code == "geo_blocked"


def test_run_download_reports_missing_binary(tmp_path, monkeypatch):
    def fake_popen(command, **kwargs):
        raise FileNotFoundError

    with override_settings(SUNNIFY_BIN="sunnify"):
        with pytest.raises(SunnifyError) as excinfo:
            list(run_download("https://open.spotify.com/track/x", tmp_path, popen=fake_popen))

    assert excinfo.value.code == "sunnify_not_installed"


def test_run_download_kills_a_hung_process(tmp_path):
    class BlockingProcess:
        def __init__(self):
            self.returncode = None
            self.killed = False
            self.released = threading.Event()

        def poll(self):
            return self.returncode

        def wait(self):
            return self.returncode

        def kill(self):
            self.killed = True
            self.returncode = -9
            self.released.set()

        @property
        def stdout(self):
            released = self.released

            def lines():
                released.wait(5)
                return
                yield  # pragma: no cover - makes this a generator

            return lines()

    process = BlockingProcess()

    def fake_popen(command, **kwargs):
        return process

    with override_settings(SUNNIFY_BIN="sunnify"):
        with pytest.raises(SunnifyError) as excinfo:
            list(
                run_download(
                    "https://open.spotify.com/track/x",
                    tmp_path,
                    popen=fake_popen,
                    timeout=0.05,
                )
            )

    assert process.killed
    assert excinfo.value.code == "sunnify_timeout"


def test_is_available_checks_path(monkeypatch):
    monkeypatch.setattr(spotify.shutil, "which", lambda name: "/usr/bin/sunnify")
    assert spotify.is_available()


def test_metadata_entries_flattens_collections():
    assert spotify.metadata_entries({"type": "track", "id": "one"}) == [
        {"type": "track", "id": "one"}
    ]
    entries = spotify.metadata_entries(
        {"type": "album", "tracks": [{"id": "one"}, "junk", {"id": "two"}]}
    )
    assert [entry["id"] for entry in entries] == ["one", "two"]
    assert spotify.metadata_entries(None) == []


def test_match_metadata_prefers_title_and_artist_and_tracks_usage():
    entries = [
        {"id": "a", "title": "Intro", "artists": "Artist A"},
        {"id": "b", "title": "Intro", "artists": "Artist B"},
        {"id": "c", "title": "Only", "artists": "Artist C"},
    ]
    used: set[int] = set()

    match = spotify.match_metadata({"title": "intro", "artists": "Artist B"}, entries, used=used)
    assert match is not None and match[0] == 1
    used.add(match[0])

    # The same title for a different artist is still reachable.
    match = spotify.match_metadata({"title": "Intro", "artists": "Artist A"}, entries, used=used)
    assert match is not None and match[0] == 0

    # A unique title-only match is accepted.
    match = spotify.match_metadata({"title": "Only"}, entries, used=used)
    assert match is not None and match[0] == 2

    # Duplicate titles cannot be resolved from the title alone when both remain.
    assert spotify.match_metadata({"title": "Intro"}, entries, used={2}) is None
