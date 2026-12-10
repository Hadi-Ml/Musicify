import pytest

from apps.lyrics import cache
from apps.lyrics.providers.base import LyricsCandidate, LyricsQuery

QUERY = LyricsQuery(track_name="Song", artist_name="Artist", duration_seconds=10)


def candidate(provider="lrclib"):
    return LyricsCandidate(
        content="[00:01.00]Hello",
        format="lrc",
        provider=provider,
        provider_label=provider.title(),
        sync_level="line",
    )


def test_cache_round_trip():
    cache.put("lrclib", QUERY, [candidate()])
    cached = cache.get("lrclib", QUERY)

    assert cached is not None
    assert cached[0].content == "[00:01.00]Hello"
    assert cached[0].format == "lrc"


def test_negative_cache():
    cache.put("lrclib", QUERY, [])
    assert cache.get("lrclib", QUERY) is None
    assert cache.is_miss("lrclib", QUERY)


def test_clear_query_removes_hits_and_misses():
    cache.put("lrclib", QUERY, [candidate()])
    cache.mark_miss("kugou", QUERY)

    cache.clear_provider("lrclib", QUERY)
    cache.clear_provider("kugou", QUERY)

    assert cache.get("lrclib", QUERY) is None
    assert not cache.is_miss("kugou", QUERY)


def test_cache_key_is_versioned():
    assert cache.CACHE_VERSION in cache._keys("lrclib", QUERY)[0]


def test_multiple_candidates_survive_the_round_trip():
    chain = [candidate("lrclib"), candidate("kugou")]
    cache.put("lrclib", QUERY, chain)

    cached = cache.get("lrclib", QUERY)
    assert [item.provider for item in cached] == ["lrclib", "kugou"]


@pytest.mark.parametrize("provider", ["lrclib", "kugou"])
def test_cache_is_per_provider(provider):
    cache.put(provider, QUERY, [candidate(provider)])
    other = "kugou" if provider == "lrclib" else "lrclib"
    assert cache.get(other, QUERY) is None
