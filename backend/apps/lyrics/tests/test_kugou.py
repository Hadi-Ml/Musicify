import base64
import zlib

import pytest

from apps.lyrics.providers import kugou
from apps.lyrics.providers.base import LyricsQuery

QUERY = LyricsQuery(
    track_name="WONDERLAND", artist_name="Neoni", duration_seconds=197
)

KRC_TEXT = "[0,2000]<0,500,0>Hello <500,500,0>world\n[2000,1000]<0,900,0>again"


def encode_krc(text: str) -> str:
    compressed = zlib.compress(text.encode("utf-8"))
    obfuscated = kugou._xor(compressed)
    return base64.b64encode(kugou.KRC_MAGIC + obfuscated).decode("ascii")


SEARCH = {
    "candidates": [
        {
            "id": 42,
            "accesskey": "key",
            "song": "WONDERLAND",
            "singer": "Neoni",
            "duration": 197000,
        }
    ]
}


def test_decode_krc_round_trip():
    assert kugou.decode_krc(encode_krc(KRC_TEXT)) == KRC_TEXT


def test_decode_krc_rejects_garbage():
    with pytest.raises(kugou.KrcDecodeError):
        kugou.decode_krc("###")


def test_fetch_returns_word_timed_candidate(monkeypatch):
    responses = [SEARCH, {"content": encode_krc(KRC_TEXT)}]
    calls = []

    def handler(url, params=None, *, timeout=None):
        calls.append((url, dict(params or {})))
        return responses.pop(0)

    monkeypatch.setattr(kugou.http, "fetch_json", handler)
    candidates = kugou.fetch(QUERY)

    assert calls[0][0] == "https://krcs.kugou.com/search"
    assert calls[0][1]["keyword"] == "Neoni - WONDERLAND"
    assert calls[1][1]["fmt"] == "krc"
    assert calls[1][1]["accesskey"] == "key"
    assert candidates[0].format == "enhanced-lrc"
    assert candidates[0].sync_level == "word"
    assert candidates[0].provider == "kugou"


def test_fetch_falls_back_to_plain_lrc(monkeypatch):
    plain = base64.b64encode("[00:01.00]Hello".encode()).decode()
    responses = [SEARCH, {"content": "###"}, {"content": plain}]

    def handler(url, params=None, *, timeout=None):
        if url.endswith("/download"):
            assert responses
        return responses.pop(0)

    monkeypatch.setattr(kugou.http, "fetch_json", handler)
    candidates = kugou.fetch(QUERY)

    assert candidates[0].format == "lrc"
    assert candidates[0].content == "[00:01.00]Hello"
    assert candidates[0].sync_level == "line"


def test_fetch_rejects_distant_duration(monkeypatch):
    search = {
        "candidates": [
            {
                "id": 1,
                "accesskey": "k",
                "song": "WONDERLAND",
                "singer": "Neoni",
                "duration": 400000,
            }
        ]
    }
    monkeypatch.setattr(
        kugou.http, "fetch_json", lambda *args, **kwargs: search
    )
    assert kugou.fetch(QUERY) == []
