import pytest

from apps.catalog.models import Artist, TrackArtist
from apps.lyrics.models import Lyrics
from apps.lyrics.providers.base import (
    LyricsCandidate,
    ProviderError,
    ResolveResult,
)
from apps.lyrics.providers.registry import resolve_lyrics
from apps.lyrics.services import (
    create_lyrics_version,
    get_active_lyrics,
    resolve_and_store,
)

WORD_LRC = "[00:01.00]<00:01.00>Hello <00:02.00>world\n[00:03.00]<00:03.00>again"
LINE_LRC = "[00:01.00]Hello world\n[00:03.00]again"


class StaticProvider:
    def __init__(self, provider_id, candidates=None, error=None):
        self.id = provider_id
        self.label = provider_id.title()
        self._candidates = candidates or []
        self._error = error

    def fetch(self, query):
        if self._error:
            raise self._error
        return self._candidates


def candidate(content, provider="test", fmt=None, sync_level="line"):
    from apps.lyrics.lrc import detect_format

    fmt = fmt or detect_format(content)
    return LyricsCandidate(
        content=content,
        format=fmt,
        provider=provider,
        provider_label=provider.title(),
        sync_level="word" if fmt == "enhanced-lrc" else sync_level,
    )


def test_resolve_prefers_enhanced_over_line():
    chain = [
        StaticProvider("line", [candidate(LINE_LRC, "line")]),
        StaticProvider("word", [candidate(WORD_LRC, "word")]),
    ]
    result = resolve_lyrics(query=None, providers=chain)

    assert result.candidate is not None
    assert result.candidate.provider == "word"
    assert result.providers_tried == ["line", "word"]


def test_resolve_isolates_provider_errors():
    chain = [
        StaticProvider("broken", error=ProviderError("boom", provider="broken")),
        StaticProvider("good", [candidate(LINE_LRC, "good")]),
    ]
    result = resolve_lyrics(query=None, providers=chain)

    assert result.candidate.provider == "good"
    assert result.errors == [("broken", "boom")]


def test_resolve_ignores_instrumental_candidates():
    chain = [
        StaticProvider(
            "lrclib",
            [
                LyricsCandidate(
                    content="",
                    format="plain",
                    provider="lrclib",
                    provider_label="LRCLIB",
                    instrumental=True,
                )
            ],
        )
    ]
    result = resolve_lyrics(query=None, providers=chain)

    assert result.candidate is None
    assert result.instrumental is True


@pytest.fixture
def song_with_artist(song):
    artist = Artist.objects.create(name="Neoni")
    TrackArtist.objects.create(track=song, artist=artist)
    return song


def test_resolve_and_store_appends_once(song_with_artist):
    chain = [StaticProvider("lrclib", [candidate(WORD_LRC, "lrclib")])]

    first = resolve_and_store(song_with_artist, providers=chain)
    second = resolve_and_store(song_with_artist, providers=chain)

    assert first.created is True
    assert second.created is False
    assert Lyrics.objects.filter(track=song_with_artist).count() == 1
    active = get_active_lyrics(song_with_artist)
    assert active.lrc_text == first.candidate.content
    assert active.provider_name == "lrclib"
    assert active.source == Lyrics.Source.PROVIDER


def test_resolve_and_store_force_creates_new_version(song_with_artist):
    chain = [StaticProvider("lrclib", [candidate(WORD_LRC, "lrclib")])]

    resolve_and_store(song_with_artist, providers=chain)
    forced = resolve_and_store(song_with_artist, providers=chain, force=True)

    assert forced.created is True
    assert forced.lyrics.version_number == 2
    assert Lyrics.objects.filter(track=song_with_artist, is_active=True).count() == 1


def test_resolve_and_store_reports_no_match(song_with_artist):
    result = resolve_and_store(song_with_artist, providers=[])

    assert result.lyrics is None
    assert result.candidate is None
    assert not result.created


def test_resolve_and_store_keeps_manual_version(song_with_artist):
    manual = create_lyrics_version(
        track=song_with_artist, lrc_text=LINE_LRC, source=Lyrics.Source.MANUAL
    )
    chain = [StaticProvider("lrclib", [candidate(WORD_LRC, "lrclib")])]

    result = resolve_and_store(song_with_artist, providers=chain)

    manual.refresh_from_db()
    assert manual.is_active
    assert result.created is False
    assert result.lyrics == manual
    assert Lyrics.objects.filter(track=song_with_artist).count() == 1
