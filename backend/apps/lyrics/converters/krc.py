"""KRC → enhanced LRC conversion.

KRC line format::

    [line_start_ms,line_duration_ms]<word_offset_ms,word_duration_ms,0>text...

Word offsets are relative to the line start. The output uses the enhanced LRC
subset Lyrica understands::

    [mm:ss.xx]<mm:ss.xx>text...

Every non-empty timed line gets at least one word tag. That is a hard
requirement: the frontend downgrades the whole file to line level if a single
timed line is missing one.
"""

from __future__ import annotations

import re

from ..lrc import format_timestamp, format_word_timestamp

LINE = re.compile(r"^\[(\d+),(\d+)\](.*)$")
WORD = re.compile(r"<(\d+),(\d+),(-?\d+)>")
METADATA = re.compile(r"^\[([a-zA-Z]+):(.*)\]$")

#: Metadata keys worth carrying over into the LRC header.
KEPT_METADATA = {"ti", "ar", "al", "by", "offset"}


def _segments(body: str) -> list[tuple[int, str]]:
    """Split a KRC line body into ``(offset_ms, text)`` fragments."""
    matches = list(WORD.finditer(body))
    if not matches:
        return [(0, body)]

    segments: list[tuple[int, str]] = []
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        text = body[start:end]
        if text:
            segments.append((int(match.group(1)), text))
    return segments


def krc_to_lrc(content: str) -> str:
    """Convert KRC text to enhanced LRC. Invalid lines are skipped, not fatal."""
    output: list[str] = []

    for raw_line in content.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw_line.strip()
        if not line:
            continue

        metadata = METADATA.match(line)
        if metadata and metadata.group(1).lower() in KEPT_METADATA:
            output.append(f"[{metadata.group(1).lower()}:{metadata.group(2)}]")
            continue

        match = LINE.match(line)
        if not match:
            continue

        line_start = int(match.group(1))
        body = match.group(3)
        segments = _segments(body)
        if not segments:
            continue

        rendered = "".join(
            f"{format_word_timestamp(line_start + offset)}{text}"
            for offset, text in segments
        )
        # Guarantee a word tag even when the provider emitted none.
        if "<" not in rendered:
            rendered = f"{format_word_timestamp(line_start)}{body}"

        output.append(f"[{format_timestamp(line_start)}]{rendered}")

    return "\n".join(output)
