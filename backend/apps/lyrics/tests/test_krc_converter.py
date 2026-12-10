from apps.lyrics.converters.krc import krc_to_lrc
from apps.lyrics.lrc import detect_format, is_fully_word_timed

KRC = """[ti:Demo]
[ar:Musicify]
[0,2000]<0,500,0>Hello <500,500,0>world
[2000,1500]<0,700,0>Second <700,800,0>line
"""


def test_krc_metadata_is_carried_over():
    result = krc_to_lrc(KRC)
    assert "[ti:Demo]" in result
    assert "[ar:Musicify]" in result


def test_krc_converts_to_uniformly_word_tagged_lrc():
    result = krc_to_lrc(KRC)
    assert "[00:00.00]<00:00.00>Hello <00:00.50>world" in result
    assert "[00:02.00]<00:02.00>Second <00:02.70>line" in result
    # The frontend demotes a file to line level if a single timed line lacks a
    # word tag, so this assertion protects karaoke rendering.
    assert is_fully_word_timed(result)
    assert detect_format(result) == "enhanced-lrc"


def test_krc_line_without_word_tags_still_gets_one():
    result = krc_to_lrc("[0,1000]untimed words")
    assert result == "[00:00.00]<00:00.00>untimed words"
    assert is_fully_word_timed(result)


def test_krc_invalid_lines_are_skipped():
    assert krc_to_lrc("garbage\n[0,1000]<0,500,0>ok") == (
        "[00:00.00]<00:00.00>ok"
    )
