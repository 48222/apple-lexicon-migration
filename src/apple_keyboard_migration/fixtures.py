"""Deterministic synthetic fixture generators.

Every fixture uses invented words. These builders exist so tests and public
documentation never depend on real keyboard data. Malformed and adversarial
inputs are first-class: each builder produces a known, expected outcome.

The DynamicDictionary-9 builders implement the layout cross-validated against
local samples (see docs/formats/dynamic_dictionary_9.md):

    [prefix][count][3 zero bytes][u32 BE timestamp][UTF-8 word][NUL]

* prefix: 4 bytes when its first byte is 0xC0, otherwise 2 bytes.
* count: 1 byte when < 0x80, otherwise a 2-byte form whose low byte has the
  high bit set (numeric semantics unverified; fixtures assert the exact byte
  sequence and boundary, not a decoded value).
* the 3 zero bytes and the timestamp are preserved verbatim by the parser.
"""

from __future__ import annotations

import sqlite3
import struct
from collections.abc import Callable, Iterable, Sequence

from .parsers.dynamic_dat import (
    CONSTANT_AT_8,
    EXPECTED_VERSION,
    HEADER_LEN,
)
from .parsers.dynamic_dat import MAGIC as DYNAMIC_DAT_MAGIC
from .parsers.dynamic_lexicon import HEADER_SIGNATURE

# Invented words only. Never replace with real learned vocabulary.
PUBLIC_SAMPLE_WORDS: tuple[str, ...] = (
    "zavonex",
    "morlavik",
    "xylotest42",
    "QEZBLORP",
    "krrümpflün",
    "zavonex!",
    "モルラビク",
    "mörlavik",
)

# Prefix variants: first byte selects the prefix length in the parser.
PREFIX_C0_TS = b"\xc0\xc0\x00"  # 4-byte prefix once the factory appends b3
PREFIX_C0_NOTS = b"\xc0\x09\x00"
PREFIX_SHORT = b"\x83\x85"
PREFIX_SHORT_EXT = b"\x84\x33"


def encode_count(value: int) -> bytes:
    """Encode a count the way the validated layout does.

    Values below 0x80 use one byte; larger values use two bytes with the low
    byte's high bit set. The numeric decoding of the two-byte form is
    explicitly unverified in the parser; fixtures assert the byte sequence
    and the boundary, not a decoded value.
    """
    if value < 0x80:
        return bytes([value])
    if value > 0x3FFF:
        raise ValueError(f"fixture count out of encodable range: {value}")
    return bytes([0x80 | (value & 0x7F), (value >> 7) & 0xFF])


def default_count(index: int, word: str) -> int:
    """Deterministic per-word count, exercising both 1- and 2-byte forms."""
    return (index * 7 + len(word) * 3 + 1) % 200


def default_prefix(index: int, word: str) -> bytes:
    """Deterministic prefix, mixing both prefix classes."""
    if index % 4 == 0:
        # c0 prefix (4 bytes): byte1 == 0xC0 marks the timestamped class.
        return PREFIX_C0_TS + bytes([(index * 5 + 3) & 0xFF])
    if index % 4 == 1:
        # c0 prefix without the timestamp marker (byte1 < 0x80).
        return PREFIX_C0_NOTS + bytes([(index * 3 + 2) & 0xFF])
    if index % 4 == 2:
        return PREFIX_SHORT
    return PREFIX_SHORT_EXT


def default_timestamp(index: int, word: str) -> int:
    """Deterministic timestamp; 0 for the no-timestamp prefix class."""
    prefix = default_prefix(index, word)
    if len(prefix) == 4 and prefix[1] == 0xC0:
        return 1_300_000_000 + index * 3600
    return 0


def build_record(
    word: str,
    index: int = 0,
    prefix: bytes | None = None,
    count: int | None = None,
    timestamp: int | None = None,
    reserved_flag: int = 0,
) -> bytes:
    """Build one synthetic record for the validated layout.

    ``reserved_flag`` is the third byte of the reserved ``[00 00][flag]``
    field. Real samples currently use only 0x00 and 0x01.
    """
    encoded = word.encode("utf-8")
    if b"\x00" in encoded:
        raise ValueError(f"fixture word must not contain NUL: {word!r}")
    prefix_bytes = prefix if prefix is not None else default_prefix(index, word)
    if prefix_bytes[0] == 0xC0:
        if len(prefix_bytes) != 4:
            raise ValueError("0xC0 records must use a 4-byte prefix")
    elif len(prefix_bytes) != 2:
        raise ValueError("non-0xC0 records must use a 2-byte prefix")
    if prefix_bytes[0] < 0x80 or prefix_bytes[0] > 0xC0:
        raise ValueError("fixture prefix first byte outside the validated 0x80..0xC0 range")

    if not 0 <= reserved_flag <= 0xFF:
        raise ValueError("reserved_flag must fit in one byte")
    count_value = default_count(index, word) if count is None else count
    count_bytes = encode_count(count_value)
    timestamp_value = default_timestamp(index, word) if timestamp is None else timestamp
    return (
        prefix_bytes
        + count_bytes
        + b"\x00\x00"
        + bytes([reserved_flag])
        + struct.pack(">I", timestamp_value)
        + encoded
        + b"\x00"
    )


def build_dynamic_lexicon(
    words: Sequence[str],
    header_value: int | None = None,
    sort_words: bool = False,
    record_factory: Callable[[str, int], bytes] | None = None,
) -> bytes:
    """Build a well-formed synthetic DynamicDictionary-9 buffer.

    ``header_value`` defaults to ``len(words)``. Passing a different value
    deliberately tests that the parser compares it with the observed record
    count without trusting it.
    """
    ordered = sorted(words) if sort_words else list(words)
    payload = bytearray()
    payload += HEADER_SIGNATURE
    payload += struct.pack(">I", len(ordered) if header_value is None else header_value)
    factory = record_factory or (lambda w, i: build_record(w, index=i))
    for index, word in enumerate(ordered):
        payload += factory(word, index)
    return bytes(payload)


def build_mixed_variant_lexicon(
    words: Sequence[str],
    header_value: int | None = None,
) -> bytes:
    """Build a lexicon that mixes prefix classes and count widths."""
    return build_dynamic_lexicon(words, header_value=header_value, sort_words=True)


# --- dynamic.dat (header-only synthetic fixtures) ---------------------------

# Invented body bytes only. The parser must never interpret them; tests use
# this marker to prove no body bytes leak into public summaries.
DYNAMIC_DAT_BODY_MARKER = b"zavonex-body-not-parsed"


def build_dynamic_dat(
    body: bytes = b"",
    entry_count: int = 0,
    *,
    declared_size: int | None = None,
    count_duplicate: int | None = None,
    magic: bytes = DYNAMIC_DAT_MAGIC,
    version: int = EXPECTED_VERSION,
    constant: int = CONSTANT_AT_8,
) -> bytes:
    """Build a synthetic ``dynamic.dat`` buffer with an explicit header.

    The body is arbitrary bytes and is deliberately not required to match
    ``entry_count``: the header-only parser validates header consistency only
    and never claims to decode records. Overrides exist to build malformed
    fixtures with known expected outcomes.
    """
    if len(magic) != 4:
        raise ValueError("dynamic.dat magic must be exactly 4 bytes")
    actual_size = HEADER_LEN + len(body)
    size = actual_size if declared_size is None else declared_size
    duplicate = entry_count if count_duplicate is None else count_duplicate
    header = magic + struct.pack("<IIIII", version, constant, size, entry_count, duplicate)
    return header + body


# --- Malformed / adversarial builders ---------------------------------------


def header_only(header_value: int = 0) -> bytes:
    return HEADER_SIGNATURE + struct.pack(">I", header_value)


def truncated(data: bytes, length: int) -> bytes:
    if length < 0 or length > len(data):
        raise ValueError(f"truncation length out of range: {length}")
    return data[:length]


def with_trailing_bytes(data: bytes, trailing: bytes) -> bytes:
    return data + trailing


def with_corrupt_word_utf8(data: bytes, word_offset: int, bad_byte: int = 0xFF) -> bytes:
    mutated = bytearray(data)
    mutated[word_offset] = bad_byte
    return bytes(mutated)


def with_removed_terminator(data: bytes, terminator_offset: int) -> bytes:
    """Replace one word terminator with a valid UTF-8 byte ('A').

    The parser then reaches the unterminated-record check instead of stopping
    at an invalid byte.
    """
    mutated = bytearray(data)
    mutated[terminator_offset] = 0x41
    return bytes(mutated)


def with_empty_word(data: bytes, insert_at: int) -> bytes:
    """Insert a structurally complete record whose word is empty."""
    empty_record = PREFIX_SHORT + encode_count(1) + b"\x00\x00\x00" + struct.pack(">I", 0) + b"\x00"
    mutated = bytearray(data)
    mutated[insert_at:insert_at] = empty_record
    return bytes(mutated)


def with_nonzero_gap(data: bytes, gap_offset: int, byte_value: int = 0x01) -> bytes:
    """Corrupt one of the two reserved-prefix bytes (expected ``00 00``)."""
    mutated = bytearray(data)
    mutated[gap_offset] = byte_value
    return bytes(mutated)


def with_prefix_out_of_range(data: bytes, record_offset: int) -> bytes:
    """Replace a record's first byte with one below the validated range."""
    mutated = bytearray(data)
    mutated[record_offset] = 0x41  # 'A': cannot be a validated prefix byte
    return bytes(mutated)


def word_offset_of_first_record(prefix_len: int, count_len: int) -> int:
    """Byte offset of the first word after a synthetic record header."""
    return 24 + prefix_len + count_len + 3 + 4


# --- SQLite text-replacement fixtures (synthetic schema) --------------------


def build_text_replacements_db(
    path: object,
    rows: Iterable[tuple[str, str]],
    wal_mode: bool = False,
) -> None:
    """Create a synthetic shortcut database with an Apple-like schema.

    The schema is deliberately a test stand-in (``ZENTRY`` with ``ZPHRASE``
    and ``ZSHORTCUT``). The parser discovers columns at runtime and must work
    with this schema and reject unknown ones. ``wal_mode`` exercises the
    WAL-aware consistent-snapshot path.
    """
    import os

    os.makedirs(os.path.dirname(os.path.abspath(os.fspath(path))), exist_ok=True)
    connection = sqlite3.connect(os.fspath(path))
    try:
        connection.execute(
            "CREATE TABLE ZENTRY ("
            " Z_PK INTEGER PRIMARY KEY,"
            " Z_ENT INTEGER,"
            " Z_OPT INTEGER,"
            " ZPHRASE TEXT,"
            " ZSHORTCUT TEXT,"
            " ZTIMESTAMP REAL"
            ")"
        )
        connection.execute("CREATE TABLE Z_METADATA (Z_VERSION INTEGER PRIMARY KEY, Z_UUID TEXT)")
        if wal_mode:
            connection.execute("PRAGMA journal_mode=WAL")
        connection.executemany(
            "INSERT INTO ZENTRY (ZPHRASE, ZSHORTCUT) VALUES (?, ?)",
            [(phrase, shortcut) for phrase, shortcut in rows],
        )
        connection.commit()
    finally:
        connection.close()
