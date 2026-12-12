"""Normalisation for the free-form ``Track.genre`` column.

Some imports fill the field with a placeholder such as ``"0"`` when the
provider has no genre. Those values are not categories and must never reach a
chip, card or filter.
"""

from __future__ import annotations

import re

#: Values that clients send when the field was never filled in.
BLOCKED_GENRES = frozenset(
    {
        "0",
        "none",
        "null",
        "undefined",
        "n/a",
        "na",
        "-",
    }
)


def clean_genre(value: str | None) -> str | None:
    """Return a display-ready genre, or ``None`` for placeholders."""
    name = " ".join((value or "").split())
    # ID3v2.3 TCON may use "(17)Rock" or "(17)" numeric genre references.
    name = re.sub(r"^\(\d+\)\s*", "", name).strip()
    if not name or name.isdigit():
        return None
    if name.casefold() in BLOCKED_GENRES:
        return None
    return name
