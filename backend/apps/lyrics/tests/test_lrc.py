import pytest

from apps.lyrics.lrc import (
    LrcValidationError,
    detect_format,
    format_timestamp,
    is_fully_word_timed,
    normalize_lrc,
    parse_sync_lines,
    strip_word_tags,
    validate_lrc,
)

WORD_LRC = """[ti:Word Sync]
[00:01.20]<00:01.20>Hello <00:02.00>world
[00:03.00]<00:03.00>Second <00:04.00>line"""

LINE_LRC = """[00:01.20]Hello world
[00:03.00]Second line"""

MIXED_LRC = """[00:01.20]<00:01.20>Hello <00:02.00>world
[00:03.00]Second line"""


def test_format_timestamp_is_centiseconds():
    assert format_timestamp(0) == "00:00.00"
    assert format_timestamp(61_230) == "01:01.23"
    assert format_timestamp(-5) == "00:00.00"


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (WORD_LRC, "enhanced-lrc"),
        (LINE_LRC, "lrc"),
        (MIXED_LRC, "lrc"),
        ("just words\nno timing", "plain"),
        ("", "plain"),
    ],
)
def test_detect_format(content, expected):
    assert detect_format(content) == expected


def test_mixed_file_is_not_fully_word_timed():
    assert not is_fully_word_timed(MIXED_LRC)
    assert is_fully_word_timed(WORD_LRC)


def test_normalize_collapses_provider_spacing():
    content = "[00:01.20]  Hello   \r\n[00:02.00] world  \r\n"
    assert normalize_lrc(content) == "[00:01.20]Hello\n[00:02.00]world"


def test_strip_word_tags_keeps_line_timestamps():
    assert strip_word_tags(WORD_LRC) == (
        "[ti:Word Sync]\n"
        "[00:01.20]Hello world\n"
        "[00:03.00]Second line"
    )


def test_parse_sync_lines_uses_offset_and_drops_word_tags():
    content = "[offset:+500]\n[00:01.00]<00:01.00>Hello <00:01.75>world"
    lines = parse_sync_lines(content)
    assert len(lines) == 1
    assert lines[0].time_ms == 1500
    assert lines[0].text == "Hello world"
    assert lines[0].words


def test_parse_sync_lines_splits_duplicate_timestamps():
    content = "[00:05.00]a\n[00:05.00]b\n[00:01.00]c"
    assert [line.text for line in parse_sync_lines(content)] == ["c", "a", "b"]


def test_parse_sync_lines_can_keep_leading_untimed_line():
    content = "Intro\n[00:01.00]Hello"
    assert [line.text for line in parse_sync_lines(content)] == ["Hello"]
    assert [(line.time_ms, line.text) for line in parse_sync_lines(content, include_untimed=True)] == [
        (0, "Intro"),
        (1000, "Hello"),
    ]


def test_validate_accepts_all_three_formats():
    assert validate_lrc(WORD_LRC).startswith("[ti:")
    assert validate_lrc(LINE_LRC)
    assert validate_lrc("plain words")


def test_validate_rejects_empty_and_unsorted():
    with pytest.raises(LrcValidationError):
        validate_lrc("   \n ")
    with pytest.raises(LrcValidationError):
        validate_lrc("[00:02.00]later\n[00:01.00]earlier")


def test_validate_rejects_null_bytes():
    with pytest.raises(LrcValidationError):
        validate_lrc("a\x00b")
