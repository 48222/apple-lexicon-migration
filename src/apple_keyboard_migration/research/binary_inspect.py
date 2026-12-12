"""Bounded binary inspection diagnostics.

This is the explicitly requested diagnostic path. ``carve_utf8_words`` is a
best-effort string carver: its results are labelled low confidence and must
never enter a verified export. All CLI output stays structural.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .sanitise import byte_statistics, printable_run_statistics

MAX_CARVE_LENGTH = 512
MIN_CARVE_LENGTH = 2


@dataclass(slots=True)
class CarvedCandidate:
    offset: int
    text: str
    confidence: str = "carved"

    def to_private_dict(self) -> dict[str, Any]:
        return {"offset": self.offset, "text": self.text, "confidence": self.confidence}


def describe_bytes(data: bytes) -> dict[str, Any]:
    """Structural summary of a binary buffer (no hex dumps)."""
    return {
        "bytes": byte_statistics(data),
        "printable_runs": printable_run_statistics(data),
    }


def carve_utf8_words(
    data: bytes,
    min_length: int = MIN_CARVE_LENGTH,
    max_length: int = MAX_CARVE_LENGTH,
    limit: int = 1000,
) -> list[CarvedCandidate]:
    """Best-effort carve of NUL-terminated UTF-8 words. LOW CONFIDENCE.

    Boundaries found by carving are not a verified parse. The result is only
    for private local diagnostics.
    """
    candidates: list[CarvedCandidate] = []
    pos = 0
    size = len(data)
    while pos < size and len(candidates) < limit:
        nul = data.find(b"\x00", pos)
        if nul == -1:
            break
        segment = data[pos:nul]
        if min_length <= len(segment) <= max_length:
            try:
                text = segment.decode("utf-8", errors="strict")
            except UnicodeDecodeError:
                text = ""
            if text and all(ch.isprintable() for ch in text):
                candidates.append(CarvedCandidate(offset=pos, text=text))
        pos = nul + 1
    return candidates
