import shutil
from pathlib import Path

import pytest

from apps.catalog.embedding import (
    EmbedError,
    embed_lyrics,
    plain_text,
    read_embedded_lyrics,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
DEMO_MP3 = REPO_ROOT / "samples" / "demo" / "word-sync.mp3"

WORD_LRC = """[ti:Word Sync]
[00:01.20]<00:01.20>Musicify <00:02.71>brings
[00:03.00]<00:03.00>the <00:04.00>lyrics"""


@pytest.fixture
def mp3(tmp_path):
    target = tmp_path / "track.mp3"
    shutil.copyfile(DEMO_MP3, target)
    return target


def test_plain_text_drops_all_timestamps():
    assert plain_text(WORD_LRC) == "Musicify brings\nthe lyrics"


def test_embed_round_trip(mp3):
    result = embed_lyrics(
        mp3,
        WORD_LRC,
        title="Word Sync",
        artist="Musicify",
        album="Demo",
        artwork=b"\xff\xd8\xff\xe0fake-jpeg",
    )

    assert result.format == "enhanced-lrc"
    assert result.sylt_lines == 2
    assert result.checksum_sha256
    assert result.size_bytes == mp3.stat().st_size

    tags = read_embedded_lyrics(mp3)
    assert tags["lyrics"] == WORD_LRC
    assert tags["synced"] == [
        ("Musicify brings", 1200),
        ("the lyrics", 3000),
    ]
    assert tags["plain"] == "Musicify brings\nthe lyrics"
    assert tags["title"] == "Word Sync"
    assert tags["artist"] == "Musicify"
    assert tags["has_artwork"] is True


def test_embed_line_level_still_writes_sylt(mp3):
    line_lrc = "[00:01.00]Hello\n[00:02.00]world"
    embed_lyrics(mp3, line_lrc)

    tags = read_embedded_lyrics(mp3)
    assert tags["lyrics"] == line_lrc
    assert [text for text, _ in tags["synced"]] == ["Hello", "world"]


def test_embed_keeps_an_untimed_first_lyric_line(mp3):
    lrc = "First line without a timestamp\n[00:01.00]Second line\n[00:02.00]Third line"
    embed_lyrics(mp3, lrc)

    tags = read_embedded_lyrics(mp3)
    assert tags["lyrics"] == lrc
    assert tags["plain"] == "First line without a timestamp\nSecond line\nThird line"
    assert tags["synced"] == [
        ("First line without a timestamp", 0),
        ("Second line", 1000),
        ("Third line", 2000),
    ]


def test_embed_keeps_a_bracketed_first_lyric_line(mp3):
    lrc = "[Chorus: everybody]\n[00:01.00]Second line"
    embed_lyrics(mp3, lrc)

    tags = read_embedded_lyrics(mp3)
    assert tags["plain"] == "[Chorus: everybody]\nSecond line"
    assert tags["synced"] == [("[Chorus: everybody]", 0), ("Second line", 1000)]


def test_embed_plain_text_skips_sylt(mp3):
    embed_lyrics(mp3, "just some words")
    tags = read_embedded_lyrics(mp3)
    assert tags["synced"] == []
    assert tags["plain"] == "just some words"


def test_embed_leaves_file_valid_when_input_is_not_mp3(tmp_path):
    target = tmp_path / "not-a-song.mp3"
    target.write_bytes(b"not audio")
    with pytest.raises(EmbedError) as excinfo:
        embed_lyrics(target, WORD_LRC)
    assert excinfo.value.code == "invalid_audio"
    assert target.read_bytes() == b"not audio"


def test_embed_replaces_stale_lyric_frames(mp3):
    from mutagen.id3 import ID3, USLT

    stale = ID3(mp3)
    stale.add(USLT(encoding=3, lang="eng", desc="old", text="old words"))
    stale.save(mp3)

    embed_lyrics(mp3, WORD_LRC)
    tags = ID3(mp3)
    frames = tags.getall("USLT")
    assert len(frames) == 1
    assert frames[0].text == "Musicify brings\nthe lyrics"


def test_embed_rejects_non_mp3_extension(tmp_path):
    target = tmp_path / "song.wav"
    target.write_bytes(b"RIFF")
    with pytest.raises(EmbedError) as excinfo:
        embed_lyrics(target, WORD_LRC)
    assert excinfo.value.code == "unsupported_format"


def test_embed_rejects_empty_lyrics(mp3):
    with pytest.raises(EmbedError) as excinfo:
        embed_lyrics(mp3, "   ")
    assert excinfo.value.code == "empty_lyrics"
