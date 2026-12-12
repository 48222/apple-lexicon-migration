"""Strict experimental parser for Apple's ``DynamicDictionary-9`` lexicon.

Status: EXPERIMENTAL (layout cross-validated against 11 local samples; field
semantics largely unverified). See docs/formats/dynamic_dictionary_9.md for
the evidence table.

Validated record layout
=======================

============================  ==============================================
Bytes                         Interpretation (status)
============================  ==============================================
0..19                         ``DynamicDictionary-9`` + NUL (confirmed)
20..23                        big-endian uint32; equals the number of records
                              in all 11 local samples (entry count now
                              consistently matches, still checked rather than
                              trusted)
record prefix                 if first byte == 0xC0: 4-byte prefix
                              ``[c0][b1][b2][b3]``; otherwise 2-byte prefix
                              ``[b0][b1]`` (b0 in 0x83..0xBF observed)
count                         1 byte, or 2 bytes when the first byte has its
                              high bit set (boundary rule confirmed; numeric
                              interpretation UNVERIFIED: could be LE-u16
                              padded or 7-bit continuation)
3 bytes                       always zero in every validated record
                              (interpretation UNKNOWN)
4 bytes                       big-endian uint32; 0 = absent. Non-zero values
                              decode as Unix-like seconds in a narrow 2011
                              window (epoch UNVERIFIED). byte1 == 0xC0
                              correlates with presence (1395/1401 records)
word bytes .. NUL             exact UTF-8 word + NUL terminator (confirmed)
============================  ==============================================

The parser never skips bytes, validates the zero gap, requires strict UTF-8
and a full consuming parse, and reports every stop precisely. Words are not
globally sorted; ordering is reported as an observation only.
"""

from __future__ import annotations

import base64
import struct
from dataclasses import dataclass, field
from typing import Any

HEADER_SIGNATURE = b"DynamicDictionary-9\x00"
HEADER_LEN = len(HEADER_SIGNATURE)  # 20 bytes
HEADER_U32BE_LEN = 4
RECORDS_START = HEADER_LEN + HEADER_U32BE_LEN  # 24

STATUS_COMPLETE = "complete"
STATUS_AMBIGUOUS = "ambiguous"
STATUS_TRUNCATED = "truncated"
STATUS_SIGNATURE_MISMATCH = "signature_mismatch"
STATUS_SHORT_HEADER = "short_header"


@dataclass(slots=True)
class DynamicRecord:
    """One strictly parsed record.

    ``prefix``, ``count_bytes``, ``zero_gap`` and ``timestamp`` are raw
    metadata preserved verbatim for private local outputs only. None of them
    may appear in public summaries.
    """

    offset: int
    prefix: bytes
    count_bytes: bytes
    count_value: int
    zero_gap: bytes
    timestamp: int
    word: str
    word_bytes: bytes
    terminator_offset: int
    next_offset: int

    @property
    def prefix_class(self) -> str:
        return "c0" if self.prefix[0] == 0xC0 else "other"

    def to_private_dict(self) -> dict[str, Any]:
        """Private research representation. Contains raw metadata bytes."""
        return {
            "offset": self.offset,
            "prefix_hex": self.prefix.hex(),
            "prefix_base64": base64.b64encode(self.prefix).decode("ascii"),
            "count_bytes_hex": self.count_bytes.hex(),
            "count_value": self.count_value,
            "count_notes": (
                "1-2 byte little-endian value with zero padding; numeric "
                "interpretation unverified (frequency hypothesis)"
            ),
            "zero_gap_hex": self.zero_gap.hex(),
            "zero_gap_notes": "always zero in validated samples; meaning unknown",
            "timestamp": self.timestamp,
            "timestamp_notes": (
                "big-endian uint32; 0 = absent; nonzero values look like "
                "Unix seconds (epoch unverified)"
            ),
            "word": self.word,
            "terminator_offset": self.terminator_offset,
            "next_offset": self.next_offset,
        }


@dataclass(slots=True)
class ParseIssue:
    offset: int
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {"offset": self.offset, "reason": self.reason}


@dataclass(slots=True)
class DynamicLexiconResult:
    """Strict parse result with structural diagnostics only."""

    size: int
    status: str = STATUS_SIGNATURE_MISMATCH
    signature_ok: bool = False
    header_u32be: int | None = None
    header_interpretation: str = "uninterpreted"
    records: list[DynamicRecord] = field(default_factory=list)
    issues: list[ParseIssue] = field(default_factory=list)
    prefix_classes: dict[str, int] = field(default_factory=dict)
    consumed_bytes: int = RECORDS_START
    trailing_bytes: int = 0
    word_order_monotonic: bool | None = None

    @property
    def record_count(self) -> int:
        return len(self.records)

    @property
    def complete(self) -> bool:
        return (
            self.status == STATUS_COMPLETE
            and self.signature_ok
            and not self.issues
            and self.trailing_bytes == 0
        )

    @property
    def header_equals_record_count(self) -> bool:
        return (
            self.header_u32be is not None
            and self.header_u32be == self.record_count
            and self.complete
        )

    def to_summary_dict(self) -> dict[str, Any]:
        """Sanitised structural summary. Never contains words or metadata bytes."""
        char_lengths = [len(record.word) for record in self.records]
        byte_lengths = [len(record.word_bytes) for record in self.records]
        timestamps = [record.timestamp for record in self.records]
        nonzero_timestamps = [ts for ts in timestamps if ts]
        counts = [record.count_value for record in self.records]
        return {
            "size": self.size,
            "status": self.status,
            "complete": self.complete,
            "signature_ok": self.signature_ok,
            "header_u32be": self.header_u32be,
            "header_interpretation": self.header_interpretation,
            "header_equals_record_count": self.header_equals_record_count,
            "record_count": self.record_count,
            "consumed_bytes": self.consumed_bytes,
            "trailing_bytes": self.trailing_bytes,
            "prefix_classes": dict(self.prefix_classes),
            "issues": [issue.to_dict() for issue in self.issues],
            "word_order_monotonic": self.word_order_monotonic,
            "word_stats": {
                "min_chars": min(char_lengths) if char_lengths else None,
                "max_chars": max(char_lengths) if char_lengths else None,
                "min_utf8_bytes": min(byte_lengths) if byte_lengths else None,
                "max_utf8_bytes": max(byte_lengths) if byte_lengths else None,
                "non_ascii_words": sum(
                    1 for raw in (r.word_bytes for r in self.records) if any(b > 127 for b in raw)
                ),
            },
            "count_stats": {
                "min": min(counts) if counts else None,
                "max": max(counts) if counts else None,
                "two_byte_count_records": sum(1 for r in self.records if len(r.count_bytes) == 2),
            },
            "timestamp_stats": {
                "present": len(nonzero_timestamps),
                "absent": len(timestamps) - len(nonzero_timestamps),
                "min": min(nonzero_timestamps) if nonzero_timestamps else None,
                "max": max(nonzero_timestamps) if nonzero_timestamps else None,
            },
        }


def _decode_count(count_bytes: bytes) -> int:
    """Decode the 1-2 byte count as a little-endian value with zero padding.

    The exact numeric semantics are unverified; this reading is documented as
    a hypothesis only.
    """
    return struct.unpack("<I", count_bytes + b"\x00" * (4 - len(count_bytes)))[0]


def parse_dynamic_lexicon(data: bytes) -> DynamicLexiconResult:
    """Parse a DynamicDictionary-9 buffer strictly and sequentially.

    The header integer is compared with the observed record count only as a
    consistency check. The parser stops at the first structural anomaly and
    reports its offset; it never skips bytes or guesses boundaries.
    """
    result = DynamicLexiconResult(size=len(data))

    if len(data) < HEADER_LEN or data[:HEADER_LEN] != HEADER_SIGNATURE:
        result.issues.append(ParseIssue(0, "missing or mismatched DynamicDictionary-9 signature"))
        return result

    result.signature_ok = True
    if len(data) < RECORDS_START:
        result.status = STATUS_SHORT_HEADER
        result.issues.append(ParseIssue(len(data), "truncated header: no uint32 after signature"))
        return result

    result.header_u32be = struct.unpack_from(">I", data, HEADER_LEN)[0]
    result.header_interpretation = (
        "matches the record count in all local samples; still used as a "
        "consistency check rather than trusted"
    )
    result.status = STATUS_COMPLETE  # replaced on the first failure below

    pos = RECORDS_START
    while pos < len(data):
        if len(data) - pos < 2:
            result.issues.append(
                ParseIssue(pos, "truncated record: fewer than 2 bytes for record prefix")
            )
            result.status = STATUS_TRUNCATED
            break

        first_byte = data[pos]
        # Every validated record starts with a byte in 0x80..0xC0; anything
        # else is a boundary error, never silently skipped.
        if first_byte < 0x80 or first_byte > 0xC0:
            result.issues.append(
                ParseIssue(
                    pos,
                    f"record prefix byte 0x{first_byte:02x} outside the validated 0x80..0xC0 range",
                )
            )
            result.status = STATUS_AMBIGUOUS
            break
        prefix_len = 4 if first_byte == 0xC0 else 2
        if len(data) - pos < prefix_len + 1:
            result.issues.append(
                ParseIssue(
                    pos,
                    f"truncated record: prefix needs {prefix_len} bytes plus a count",
                )
            )
            result.status = STATUS_TRUNCATED
            break

        prefix = data[pos : pos + prefix_len]
        count_pos = pos + prefix_len
        count_first = data[count_pos]
        count_len = 2 if count_first & 0x80 else 1
        if len(data) - count_pos < count_len + 7 + 1:
            result.issues.append(
                ParseIssue(
                    pos,
                    "truncated record: count/gap/timestamp need "
                    f"{count_len + 7} bytes plus a word terminator",
                )
            )
            result.status = STATUS_TRUNCATED
            break

        count_bytes = data[count_pos : count_pos + count_len]
        gap_pos = count_pos + count_len
        zero_gap = data[gap_pos : gap_pos + 3]
        if zero_gap != b"\x00\x00\x00":
            result.issues.append(
                ParseIssue(
                    gap_pos,
                    "non-zero bytes in the fixed gap field; layout not understood",
                )
            )
            result.status = STATUS_AMBIGUOUS
            break

        timestamp = struct.unpack_from(">I", data, gap_pos + 3)[0]
        word_start = gap_pos + 7
        terminator = data.find(b"\x00", word_start)
        if terminator == -1:
            result.issues.append(ParseIssue(word_start, "unterminated word before end of file"))
            result.status = STATUS_TRUNCATED
            break

        word_bytes = data[word_start:terminator]
        if not word_bytes:
            result.issues.append(ParseIssue(word_start, "empty word before terminator"))
            result.status = STATUS_AMBIGUOUS
            break

        try:
            word = word_bytes.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            result.issues.append(
                ParseIssue(word_start, f"word bytes are not valid UTF-8: {exc.reason}")
            )
            result.status = STATUS_AMBIGUOUS
            break

        next_offset = terminator + 1
        record = DynamicRecord(
            offset=pos,
            prefix=prefix,
            count_bytes=count_bytes,
            count_value=_decode_count(count_bytes),
            zero_gap=zero_gap,
            timestamp=timestamp,
            word=word,
            word_bytes=word_bytes,
            terminator_offset=terminator,
            next_offset=next_offset,
        )
        result.records.append(record)
        result.prefix_classes[record.prefix_class] = (
            result.prefix_classes.get(record.prefix_class, 0) + 1
        )
        pos = next_offset

    if pos > len(data):
        result.issues.append(ParseIssue(len(data), "record boundary beyond end of file"))
        result.status = STATUS_TRUNCATED
    else:
        result.consumed_bytes = pos
        result.trailing_bytes = len(data) - pos
        if result.status not in (STATUS_AMBIGUOUS, STATUS_TRUNCATED) and result.trailing_bytes:
            result.issues.append(
                ParseIssue(pos, f"{result.trailing_bytes} unexplained trailing bytes")
            )
            result.status = STATUS_AMBIGUOUS
        result.word_order_monotonic = _check_word_order(result)

    if result.header_u32be is not None and result.complete:
        if result.header_u32be == result.record_count:
            result.header_interpretation = (
                "header value matches record count (consistent with all local samples)"
            )
        else:
            result.header_interpretation = (
                "header value does NOT match record count; entry-count "
                "interpretation contradicted for this sample"
            )
    return result


def _check_word_order(result: DynamicLexiconResult) -> bool | None:
    """Report whether words appear in non-decreasing byte order.

    Observation only: validated samples are not globally sorted, so the flag
    never changes the parse status.
    """
    words = [record.word for record in result.records]
    if not words:
        return None
    return all(prev <= current for prev, current in zip(words, words[1:], strict=False))


def parse_dynamic_lexicon_file(path: object) -> DynamicLexiconResult:
    """Read a file fully and parse it. Raises OSError if unreadable."""
    import os

    with open(os.fspath(path), "rb") as handle:
        data = handle.read()
    return parse_dynamic_lexicon(data)
