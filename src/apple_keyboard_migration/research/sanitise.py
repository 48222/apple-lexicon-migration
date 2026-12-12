"""Structural sanitisation helpers for private diagnostics.

Everything here returns aggregate counts and structural statistics only. Real
vocabulary, personal paths, raw hashes of real artefacts and hex dumps must
never reach a public report through these helpers.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from typing import Any


def word_statistics(words: Iterable[str]) -> dict[str, Any]:
    """Aggregate statistics over recovered words without exposing any word."""
    items = list(words)
    char_lengths = [len(word) for word in items]
    return {
        "count": len(items),
        "min_chars": min(char_lengths) if char_lengths else None,
        "max_chars": max(char_lengths) if char_lengths else None,
        "contains_ascii_digits": sum(1 for w in items if any(c.isdigit() for c in w)),
        "contains_uppercase": sum(1 for w in items if any(c.isupper() for c in w)),
        "contains_non_ascii": sum(1 for w in items if any(ord(c) > 127 for c in w)),
        "contains_punctuation": sum(
            1 for w in items if any(not (c.isalnum()) and c.isprintable() for c in w)
        ),
        "unique_count": len(set(items)),
    }


def byte_statistics(data: bytes) -> dict[str, Any]:
    """Aggregate byte statistics (no hex dumps, no printable runs)."""
    counter = Counter(data)
    return {
        "size": len(data),
        "distinct_byte_values": len(counter),
        "nul_count": counter[0x00],
        "first_nul_offset": data.find(b"\x00"),
        "last_nul_offset": data.rfind(b"\x00"),
        "top_byte_values": [
            {"value": value, "count": count} for value, count in counter.most_common(16)
        ],
    }


def printable_run_statistics(data: bytes) -> dict[str, Any]:
    """Statistics over runs of printable ASCII bytes (no run contents)."""
    run_lengths: list[int] = []
    current = 0
    for byte in data:
        if 0x20 <= byte <= 0x7E:
            current += 1
        else:
            if current:
                run_lengths.append(current)
            current = 0
    if current:
        run_lengths.append(current)
    return {
        "run_count": len(run_lengths),
        "min_run": min(run_lengths) if run_lengths else None,
        "max_run": max(run_lengths) if run_lengths else None,
        "total_printable_bytes": sum(run_lengths),
    }
