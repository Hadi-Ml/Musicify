import pytest

from apps.lyrics.providers import lrclib
from apps.lyrics.providers.base import LyricsQuery

QUERY = LyricsQuery(
    track_name="WONDERLAND", artist_name="Neoni", duration_seconds=197
)


@pytest.fixture
def fake_http(monkeypatch):
    calls = []

    def handler(url, params=None, *, timeout=None):
        calls.append((url, dict(params or {})))
        return handler.response

    handler.calls = calls
    handler.response = None
    monkeypatch.setattr(lrclib.http, "fetch_json", handler)
    return handler


def test_get_returns_word_timed_candidate(fake_http):
    fake_http.response = {
        "instrumental": False,
        "syncedLyrics": "[00:01.00]<00:01.00>Hello <00:01.50>world",
        "plainLyrics": "Hello world",
    }
    candidates = lrclib.fetch(QUERY)

    assert len(candidates) == 1
    assert candidates[0].format == "enhanced-lrc"
    assert candidates[0].sync_level == "word"
    assert candidates[0].provider == "lrclib"
    assert fake_http.calls[0][0].endswith("/get")
    assert fake_http.calls[0][1]["duration"] == 197


def test_mixed_synced_lyrics_are_downgraded_to_line_level(fake_http):
    fake_http.response = {
        "syncedLyrics": "[00:01.00]<00:01.00>Hello\n[00:02.00]plain line",
        "plainLyrics": "",
    }
    candidate = lrclib.fetch(QUERY)[0]
    assert candidate.format == "lrc"
    assert "<" not in candidate.content
    assert candidate.sync_level == "line"


def test_instrumental_is_reported(fake_http):
    fake_http.response = {"instrumental": True, "syncedLyrics": None, "plainLyrics": None}
    candidate = lrclib.fetch(QUERY)[0]
    assert candidate.instrumental
    assert not candidate.usable


def test_plain_only_answer_is_plain(fake_http):
    fake_http.response = {"syncedLyrics": None, "plainLyrics": "just words"}
    candidate = lrclib.fetch(QUERY)[0]
    assert candidate.format == "plain"
    assert candidate.sync_level == "plain"


def test_not_found_falls_back_to_search(monkeypatch):
    urls = []

    def handler(url, params=None, *, timeout=None):
        urls.append(url)
        if url.endswith("/get"):
            raise lrclib.http.HttpError("missing", status_code=404)
        return [
            {
                "duration": 197,
                "syncedLyrics": "[00:01.00]<00:01.00>Hello",
                "plainLyrics": "Hello",
            }
        ]

    monkeypatch.setattr(lrclib.http, "fetch_json", handler)
    candidates = lrclib.fetch(QUERY)

    assert urls == [
        "https://lrclib.net/api/get",
        "https://lrclib.net/api/search",
    ]
    assert candidates[0].format == "enhanced-lrc"


def test_search_skips_distant_duration(monkeypatch):
    def handler(url, params=None, *, timeout=None):
        if url.endswith("/get"):
            raise lrclib.http.HttpError("missing", status_code=404)
        return [
            {"duration": 400, "syncedLyrics": "[00:01.00]x", "plainLyrics": ""}
        ]

    monkeypatch.setattr(lrclib.http, "fetch_json", handler)
    assert lrclib.fetch(QUERY) == []
