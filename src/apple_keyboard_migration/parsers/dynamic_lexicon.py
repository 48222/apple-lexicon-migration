"""Strict parser for Apple's ``DynamicDictionary-9`` lexicon.

Status: layout and several field encodings are **confirmed** against 11 local
samples; some *meanings* remain inferred. See
``docs/formats/metadata_semantics.md`` for the evidence table.

Record layout
=============

============================  =================================================
Bytes                         Interpretation (status)
============================  =================================================
0..19                         ``DynamicDictionary-9`` + NUL            (confirmed)
20..23                        big-endian uint32 entry count            (confirmed:
                              equals parsed record count in all samples; still
                              checked, never used to bound the parse)
prefix                        first byte == 0xC0 -> 4 bytes
                              ``[c0][flag][b2][b3]``;
                              else 2 bytes ``[b0][b1]`` (b0 in 0x83..0xBF)
                                                                            (confirmed)
count                         1 or 2 bytes, variable-length little-endian:
                              the high bit of the first byte marks a 2nd
                              byte; value = (b0 & 0x7F) | (b1 << 7)
                                                                            (confirmed encoding;
                                                                             meaning inferred:
                                                                             cumulative frequency)
reserved                      3-byte reserved field:
                              bytes 0-1 always zero                    (confirmed)
                              byte 2 = record flag, observed 0x00/0x01 (allowed set
                                                                         confirmed; meaning unknown)
4 bytes                       big-endian uint32 "dated" timestamp; 0 = absent.
                              Read as UNIX seconds (1970 epoch) — local samples
                              -> 2011-07-31..2011-08-10. Reading it as
                              CFAbsoluteTime would give ~2042 and is REJECTED.
                              (meta.dat, separately, IS CFAbsoluteTime.)
                                                                            (parsing confirmed;
                                                                             epoch inferred; meaning
                                                                             unverified)
word bytes .. NUL             exact UTF-8 word + NUL                    (confirmed)
============================  =================================================

Epoch distinction (important): ``meta.dat`` stores ``CFAbsoluteTime`` doubles
(2001 epoch). The lexicon u32 is a **different** field and is most plausibly
plain Unix seconds; do not add the 2001 offset to it.

Timestamp-presence flag (confirmed): for ``c0``-prefixed records, byte 1 of the
prefix (``prefix[1]``) gates whether the timestamp field is non-zero. Values
0..9 appear as small flag/level codes (meaning inferred); the special value
0xC0 marks a dated record (timestamp present in every dated local record,
including 1404/1404 in the current ``en`` sample).

The parser never skips bytes, validates the reserved prefix bytes and the
currently observed record-flag set, requires strict UTF-8 and a full consuming
parse, and reports every stop precisely. It is lossless:
``serialise_dynamic_lexicon`` reproduces the input byte-for-byte.

Record-flag history: the field was previously documented as a fixed 3-byte zero
gap. The 2026-12-16 English sample contains 28 records whose third byte is
``0x01`` while bytes 0-1 remain zero, so the parser now models the field as
``[00 00][flag]``. Flags outside the observed set ``{0x00, 0x01}`` still fail
safely as ambiguous.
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

# Apple CFAbsoluteTime epoch is 2001-01-01T00:00:00Z.
CFABSOLUTETIME_EPOCH_OFFSET = 978307200  # seconds between 1970-01-01 and 2001-01-01

# prefix[1] value that marks a record whose timestamp field is present.
DATED_FLAG_BYTE = 0xC0

# The 3-byte reserved field is [00 00][flag]. Both leading bytes are confirmed
# zero in every real sample; byte 2 is currently observed only as 0x00 or 0x01.
RESERVED_ZERO_PREFIX = b"\x00\x00"
ALLOWED_RESERVED_FLAGS = (0x00, 0x01)

STATUS_COMPLETE = "complete"
STATUS_AMBIGUOUS = "ambiguous"
STATUS_TRUNCATED = "truncated"
STATUS_SIGNATURE_MISMATCH = "signature_mismatch"
STATUS_SHORT_HEADER = "short_header"

# Field-meaning status tags, surfaced in private metadata.
CONFIRMED = "confirmed"
INFERRED = "inferred"
UNKNOWN = "unknown"


@dataclass(slots=True)
class DynamicRecord:
    """One strictly parsed record.

    Raw bytes (``prefix``, ``count_bytes``, ``reserved``, and the raw
    timestamp) are preserved verbatim for lossless re-serialisation and
    private local outputs. Public summaries never include them.
    """

    offset: int
    prefix: bytes
    count_bytes: bytes
    count_value: int
    reserved: bytes
    timestamp: int
    word: str
    word_bytes: bytes
    terminator_offset: int
    next_offset: int

    @property
    def prefix_class(self) -> str:
        return "c0" if self.prefix[0] == 0xC0 else "other"

    @property
    def reserved_flag(self) -> int:
        """Third byte of the reserved field; observed values 0x00 and 0x01."""
        return self.reserved[2]

    @property
    def zero_gap(self) -> bytes:
        """Deprecated alias for ``reserved`` (kept for older private outputs)."""
        return self.reserved

    @property
    def dated_flag(self) -> bool:
        """Confirmed: ``c0`` records with prefix[1]==0xC0 are "dated"."""
        return len(self.prefix) == 4 and self.prefix[1] == DATED_FLAG_BYTE

    @property
    def flag_code(self) -> int | None:
        """The prefix[1] byte, or None for 2-byte prefixes (meaning inferred)."""
        return self.prefix[1] if len(self.prefix) == 4 else None

    @property
    def has_timestamp(self) -> bool:
        return self.timestamp != 0

    def timestamp_unix(self) -> int | None:
        """Raw timestamp read as Unix seconds since 1970 (inferred).

        The established interpretation: the raw u32 value *is* Unix-epoch
        seconds (local samples → 2011-07-31..2011-08-10). The *meaning*
        (first-learned vs last-used vs import time) is unverified.
        """
        if self.timestamp == 0:
            return None
        return self.timestamp

    def timestamp_as_cfabsolute(self) -> int | None:
        """Alternative: raw value read as CFAbsoluteTime (2001 epoch).

        Kept only to make the distinction explicit and for research. This is
        the **contradicted** reading for lexicon records: it yields 2042 for
        the local samples, which is implausible. It is NOT the source of
        ``timestamp_unix``. (CFAbsoluteTime *is* correct for ``meta.dat``.)
        """
        if self.timestamp == 0:
            return None
        return self.timestamp + CFABSOLUTETIME_EPOCH_OFFSET

    def to_private_dict(self) -> dict[str, Any]:
        """Private research representation. Contains raw metadata bytes."""
        return {
            "offset": self.offset,
            "prefix_hex": self.prefix.hex(),
            "prefix_base64": base64.b64encode(self.prefix).decode("ascii"),
            "prefix_flag_code": self.flag_code,
            "prefix_dated_flag": self.dated_flag,
            "count_bytes_hex": self.count_bytes.hex(),
            "count_value": self.count_value,
            "count_notes": {
                "encoding": CONFIRMED,
                "meaning": INFERRED,
                "detail": (
                    "1-2 byte variable-length LE integer; high bit of byte0 "
                    "adds a byte; value=(b0&0x7F)|(b1<<7). Meaning inferred: "
                    "cumulative usage frequency."
                ),
            },
            "reserved_hex": self.reserved.hex(),
            "reserved_prefix_hex": self.reserved[:2].hex(),
            "reserved_flag": self.reserved_flag,
            "reserved_notes": {
                "prefix_zero_bytes": CONFIRMED,
                "allowed_flags": [f"0x{flag:02x}" for flag in ALLOWED_RESERVED_FLAGS],
                "flag_meaning": UNKNOWN,
            },
            # Backward-compatible key for older private review outputs.
            "zero_gap_hex": self.reserved.hex(),
            "timestamp_raw_u32be": self.timestamp,
            "timestamp_unix_seconds": self.timestamp_unix(),
            "timestamp_as_cfabsolute_seconds": self.timestamp_as_cfabsolute(),
            "timestamp_notes": {
                "epoch": INFERRED,
                "epoch_applied": "unix (seconds since 1970)",
                "contradicted_alternative": (
                    "CFAbsoluteTime (2001-01-01) would give ~2042 for local "
                    "samples; rejected. (meta.dat, by contrast, IS "
                    "CFAbsoluteTime.)"
                ),
                "presence": CONFIRMED,
                "detail": (
                    "Raw big-endian u32; 0 = absent; presence gated by "
                    "prefix[1]==0xC0 (confirmed). Interpreted as Unix seconds "
                    "(inferred); meaning (learned/last-used/import) unverified."
                ),
            },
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
    flag_codes: dict[str, int] = field(default_factory=dict)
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
        dated = sum(1 for r in self.records if r.dated_flag)
        dated_with_ts = sum(1 for r in self.records if r.dated_flag and r.has_timestamp)
        reserved_flags: dict[str, int] = {}
        for record in self.records:
            key = f"0x{record.reserved_flag:02x}"
            reserved_flags[key] = reserved_flags.get(key, 0) + 1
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
            "flag_codes": dict(self.flag_codes),
            "reserved_flags": reserved_flags,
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
                "encoding": CONFIRMED,
                "meaning": INFERRED,
            },
            "timestamp_stats": {
                "present": len(nonzero_timestamps),
                "absent": len(timestamps) - len(nonzero_timestamps),
                "min_u32be": min(nonzero_timestamps) if nonzero_timestamps else None,
                "max_u32be": max(nonzero_timestamps) if nonzero_timestamps else None,
                "dated_flag_records": dated,
                "dated_flag_with_timestamp": dated_with_ts,
                "presence": CONFIRMED,
                "epoch": INFERRED,
                "epoch_applied": "unix",
                "predicted_year_range": _year_range(nonzero_timestamps),
            },
        }


def decode_count(count_bytes: bytes) -> int:
    """Decode the variable-length count (encoding confirmed).

    1 byte when the first byte's high bit is clear; otherwise 2 bytes with
    value = ``(b0 & 0x7F) | (b1 << 7)``. The high bit of byte 0 is the length
    marker, not part of the value.
    """
    if not count_bytes:
        raise ValueError("empty count bytes")
    if len(count_bytes) == 1:
        return count_bytes[0]
    if len(count_bytes) != 2:
        raise ValueError(f"count must be 1 or 2 bytes, got {len(count_bytes)}")
    return (count_bytes[0] & 0x7F) | (count_bytes[1] << 7)


def count_length(first_byte: int) -> int:
    """Return 1 or 2 for the count's byte length given its first byte."""
    return 2 if first_byte & 0x80 else 1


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
        "entry count; matches parsed records in all local samples (checked, "
        "not trusted to bound the parse)"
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
        count_len = count_length(data[count_pos])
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
        reserved = data[gap_pos : gap_pos + 3]
        if reserved[:2] != RESERVED_ZERO_PREFIX:
            result.issues.append(
                ParseIssue(
                    gap_pos,
                    "non-zero bytes in the reserved field prefix; expected 00 00",
                )
            )
            result.status = STATUS_AMBIGUOUS
            break
        if reserved[2] not in ALLOWED_RESERVED_FLAGS:
            result.issues.append(
                ParseIssue(
                    gap_pos + 2,
                    f"reserved flag 0x{reserved[2]:02x} outside the observed 0x00/0x01 set",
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
            count_value=decode_count(count_bytes),
            reserved=reserved,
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
        if record.flag_code is not None:
            key = f"0x{record.flag_code:02x}"
            result.flag_codes[key] = result.flag_codes.get(key, 0) + 1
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


def serialise_dynamic_lexicon(
    result: DynamicLexiconResult, header_u32be: int | None = None
) -> bytes:
    """Re-serialise a parsed result to bytes, preserving raw metadata verbatim.

    Uses the stored raw field bytes so the output is byte-for-byte identical to
    the original input for a complete parse.
    """
    header = result.header_u32be if header_u32be is None else header_u32be
    if header is None:
        raise ValueError("cannot serialise without a header value")
    buf = bytearray()
    buf += HEADER_SIGNATURE
    buf += struct.pack(">I", header)
    for record in result.records:
        buf += record.prefix
        buf += record.count_bytes
        buf += record.reserved
        buf += struct.pack(">I", record.timestamp)
        buf += record.word_bytes
        buf += b"\x00"
    return bytes(buf)


def _year_range(nonzero_timestamps: list[int]) -> str | None:
    """Calendar-year range of raw u32 timestamps read as Unix seconds.

    Present only for context; the epoch itself is inferred.
    """
    if not nonzero_timestamps:
        return None
    import datetime as _dt

    lo = _dt.datetime.fromtimestamp(min(nonzero_timestamps), _dt.UTC)
    hi = _dt.datetime.fromtimestamp(max(nonzero_timestamps), _dt.UTC)
    return f"{lo.date()}..{hi.date()}"


def _check_word_order(result: DynamicLexiconResult) -> bool | None:
    """Report whether words appear in non-decreasing byte order (observation)."""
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
