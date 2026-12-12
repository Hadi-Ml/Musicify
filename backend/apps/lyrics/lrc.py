"""LRC normalisation, format detection and validation.

This is the Python counterpart of ``frontend/src/utils/lyricsFormat.ts``. The
rules must stay identical: the backend decides which lyric file is stored and
the browser decides how it renders, so a disagreement here would silently
downgrade karaoke lyrics to line-level text.

Only detection/normalisation lives here. Parsing into display lines is still
done by Lyrica in the browser.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

LINE_TIMESTAMP = re.compile(r"\[(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?\]")
WORD_TIMESTAMP = re.compile(r"<(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?>")
WORD_TIMESTAMP_GLOBAL = re.compile(r"<(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?>")
METADATA_LINE = re.compile(r"^\s*\[[a-zA-Z]+:")
#: The standard LRC header tags. Used by the text/SYLT extractors so a lyric
#: line such as ``[Chorus: everybody]`` is not mistaken for a header.
TAG_LINE = re.compile(
    r"^\s*\[(?:al|ar|au|by|id|length|offset|re|ti|tool|ve):", re.IGNORECASE
)
OFFSET_TAG = re.compile(r"^\s*\[offset:\s*([+-]?\d+)\s*\]\s*$", re.IGNORECASE)

#: Preference order used when picking between candidates.
FORMAT_SCORE = {"enhanced-lrc": 3, "lrc": 2, "plain": 1}
SYNC_SCORE = {"syllable": 4, "word": 3, "line": 2, "plain": 1}

MAX_LRC_BYTES = 256 * 1024
MAX_LRC_LINES = 4000


class LrcValidationError(ValueError):
    """Raised when submitted or collected lyric text is not usable."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _fraction_ms(fraction: str | None) -> int:
    """Interpret the fractional part of an LRC timestamp.

    ``[00:01.5]`` is 500 ms, ``[00:01.50]`` is 500 ms and ``[00:01.500]`` is
    500 ms too, matching how Lyrica and every LRC parser in the wild read it.
    """
    if not fraction:
        return 0
    digits = fraction[:3]
    if len(digits) == 1:
        return int(digits) * 100
    if len(digits) == 2:
        return int(digits) * 10
    return int(digits)


def timestamp_ms(minutes: str, seconds: str, fraction: str | None) -> int:
    return (int(minutes) * 60 + int(seconds)) * 1000 + _fraction_ms(fraction)


def format_timestamp(ms: int) -> str:
    """Format milliseconds as a two-digit-minute, centisecond LRC timestamp."""
    ms = max(0, int(ms))
    minutes, remainder = divmod(ms, 60_000)
    seconds, millis = divmod(remainder, 1000)
    return f"{minutes:02d}:{seconds:02d}.{millis // 10:02d}"


def format_word_timestamp(ms: int) -> str:
    return f"<{format_timestamp(ms)}>"


def text_after_last_timestamp(line: str) -> str:
    matches = list(LINE_TIMESTAMP.finditer(line))
    if not matches:
        return line
    last = matches[-1]
    return line[last.end() :]


def is_fully_word_timed(content: str) -> bool:
    """Enhanced LRC is only usable when *every* timed lyric line is word-tagged.

    Lyrica's advanced parser assumes a uniform file, so a single untagged line
    would break word mode for the whole song. Mixed files are treated as
    line-level on purpose.
    """
    saw_timed_line = False

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or METADATA_LINE.match(line):
            continue

        if not LINE_TIMESTAMP.search(line):
            return False

        text = text_after_last_timestamp(line)
        if not text.strip():
            continue

        saw_timed_line = True
        if not WORD_TIMESTAMP.search(text):
            return False

    return saw_timed_line


def detect_format(content: str) -> str:
    if not content.strip():
        return "plain"
    if not LINE_TIMESTAMP.search(content):
        return "plain"
    return "enhanced-lrc" if is_fully_word_timed(content) else "lrc"


def normalize_lrc(content: str) -> str:
    """Remove the space providers insert after timestamps and trailing blanks."""
    lines = []
    for line in content.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = re.sub(r"^(\[[^\]]*\])[ \t]+", r"\1", line)
        line = re.sub(r"[ \t]+$", "", line)
        lines.append(line)
    return "\n".join(lines).strip()


def strip_word_tags(content: str) -> str:
    """Fallback for mixed files: keep line timestamps, drop word tags."""
    stripped = WORD_TIMESTAMP_GLOBAL.sub("", content)
    stripped = re.sub(r"[ \t]{2,}", " ", stripped)
    stripped = re.sub(r"[ \t]+$", "", stripped, flags=re.MULTILINE)
    return stripped


def _offset_ms(content: str) -> int:
    for line in content.splitlines():
        match = OFFSET_TAG.match(line)
        if match:
            try:
                return int(match.group(1))
            except ValueError:  # pragma: no cover - regex guarantees digits
                return 0
    return 0


@dataclass(frozen=True)
class SyncLine:
    time_ms: int
    text: str
    #: Absolute word timings when the line carries enhanced tags.
    words: tuple[tuple[int, str], ...] = ()


def parse_sync_lines(content: str, *, include_untimed: bool = False) -> list[SyncLine]:
    """Split LRC into timestamped lines, dropping word tags from the display text.

    Used by the MP3 embedder: ID3 ``SYLT`` only supports line-level sync points,
    so word tags are removed from the embedded text while the full enhanced LRC
    is preserved separately in ``TXXX:LYRICS``.

    With ``include_untimed``, lyric lines that appear before the first timestamp
    are kept at the track start. Providers occasionally put the first line above
    the first ``[mm:ss.xx]`` stamp; that line must still reach the embedded
    ``USLT``/``SYLT`` frames instead of silently disappearing.
    """
    offset = _offset_ms(content)
    lines: list[SyncLine] = []
    leading: list[str] = []
    seen_timestamp = False

    for raw_line in normalize_lrc(content).splitlines():
        stamps = list(LINE_TIMESTAMP.finditer(raw_line))
        if not stamps:
            stripped = raw_line.strip()
            if (
                include_untimed
                and not seen_timestamp
                and stripped
                and not TAG_LINE.match(stripped)
                and not OFFSET_TAG.match(stripped)
            ):
                text = strip_word_tags(stripped).strip()
                if text:
                    leading.append(text)
            continue

        seen_timestamp = True
        if leading:
            for text in leading:
                lines.append(SyncLine(time_ms=max(0, offset), text=text))
            leading.clear()

        body = text_after_last_timestamp(raw_line)
        text = strip_word_tags(body).strip()
        if not text:
            continue

        words = tuple(
            (max(0, timestamp_ms(m.group(1), m.group(2), m.group(3)) + offset), m.group(0))
            for m in WORD_TIMESTAMP_GLOBAL.finditer(body)
        )

        for stamp in stamps:
            time_ms = max(0, timestamp_ms(stamp.group(1), stamp.group(2), stamp.group(3)) + offset)
            lines.append(SyncLine(time_ms=time_ms, text=text, words=words))

    lines.sort(key=lambda line: line.time_ms)
    return lines


def validate_lrc(content: str) -> str:
    """Validate text before it is stored. Returns the normalised text.

    Deliberately permissive: plain lyrics, line LRC and enhanced LRC are all
    acceptable. It only rejects input that cannot be rendered or stored.
    """
    if not isinstance(content, str):
        raise LrcValidationError("Lyric text must be a string.")
    if "\x00" in content:
        raise LrcValidationError("Lyric text contains a null byte.")

    normalized = normalize_lrc(content)
    if not normalized.strip():
        raise LrcValidationError("Lyric text is empty.")
    if len(normalized.encode("utf-8")) > MAX_LRC_BYTES:
        raise LrcValidationError("Lyric text is too large.")
    if len(normalized.splitlines()) > MAX_LRC_LINES:
        raise LrcValidationError("Lyric text has too many lines.")

    if detect_format(normalized) in {"lrc", "enhanced-lrc"}:
        timestamps = [
            timestamp_ms(m.group(1), m.group(2), m.group(3))
            for m in LINE_TIMESTAMP.finditer(normalized)
        ]
        if timestamps != sorted(timestamps):
            raise LrcValidationError("Timestamps are not in ascending order.")

    return normalized


def rank_candidates(candidates):
    """Stable preference order: format, then sync level, then chain order."""
    return sorted(
        enumerate(candidates),
        key=lambda pair: (
            -FORMAT_SCORE.get(pair[1].format, 0),
            -SYNC_SCORE.get(pair[1].sync_level, 0),
            pair[0],
        ),
    )


def pick_best(candidates):
    ranked = rank_candidates([c for c in candidates if not c.instrumental and c.content.strip()])
    return ranked[0][1] if ranked else None
