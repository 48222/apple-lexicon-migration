"""Header-only parser for ``dynamic.dat`` (DynamicDictionary language model).

Only the 24-byte header is parsed and validated; the body is **not** decoded.
The body grammar is not sufficiently understood (see
``docs/formats/dynamic_dat.md``), so this parser deliberately stops at the
header and never guesses at records. This follows the project rule "implement
parsers only where the structure is sufficiently understood".

Confirmed header (all 15 local models):
  offset 0  4 bytes  magic 04 81 ab ad
  offset 4  4 bytes  version 0x40080500 (LE)
  offset 8  4 bytes  constant 0x00200000 (LE; bytes 00 00 20 00)
  offset 12 4 bytes  file size (LE) == len(file)
  offset 16 4 bytes  entry count (LE)
  offset 20 4 bytes  duplicate of entry count
  offset 24 ...      body (unparsed)
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MAGIC = b"\x04\x81\xab\xad"
EXPECTED_VERSION = 0x40080500
CONSTANT_AT_8 = 0x00200000
HEADER_LEN = 24

STATUS_PARSED = "header_parsed"
STATUS_EMPTY = "empty_model"
STATUS_INVALID = "invalid_header"
STATUS_INACCESSIBLE = "inaccessible"

# Field-meaning status tags.
CONFIRMED = "confirmed"
INFERRED = "inferred"
UNKNOWN = "unknown"


@dataclass(slots=True)
class DynamicDatHeader:
    """Validated 24-byte header of a ``dynamic.dat`` model."""

    size: int
    declared_size: int
    version: int
    entry_count: int
    constant: int

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "size": self.size,
            "declared_size": self.declared_size,
            "declared_size_matches": self.declared_size == self.size,
            "version": f"0x{self.version:08x}",
            "entry_count": self.entry_count,
            "body_bytes": self.size - HEADER_LEN,
            "fields": {
                "magic": CONFIRMED,
                "version": CONFIRMED,
                "declared_size": CONFIRMED,
                "entry_count": CONFIRMED,
                "constant_at_8": CONFIRMED,
                "body": UNKNOWN,
            },
            "body_parsed": False,
            "note": (
                "Header validated; body not decoded (grammar unverified). "
                "Entry count is a record count, not a frequency."
            ),
        }


@dataclass(slots=True)
class DynamicDatResult:
    status: str
    header: DynamicDatHeader | None = None
    issues: list[str] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.issues is None:
            self.issues = []

    @property
    def parsed(self) -> bool:
        return self.status in (STATUS_PARSED, STATUS_EMPTY)

    @property
    def empty(self) -> bool:
        return self.status == STATUS_EMPTY

    def to_summary_dict(self) -> dict[str, Any]:
        summary: dict[str, Any] = {"status": self.status, "issues": list(self.issues)}
        if self.header is not None:
            summary.update(self.header.to_summary_dict())
        return summary


def parse_dynamic_dat(data: bytes) -> DynamicDatResult:
    """Validate the dynamic.dat header strictly; never parse the body."""
    if len(data) < HEADER_LEN:
        return DynamicDatResult(
            status=STATUS_INVALID,
            issues=[f"file shorter than {HEADER_LEN}-byte header ({len(data)} bytes)"],
        )
    if data[:4] != MAGIC:
        return DynamicDatResult(
            status=STATUS_INVALID,
            issues=[f"magic mismatch: {data[:4].hex()} != {MAGIC.hex()}"],
        )
    version, constant, declared_size, count1, count2 = struct.unpack_from("<IIIII", data, 4)
    issues: list[str] = []
    if version != EXPECTED_VERSION:
        issues.append(f"unexpected version 0x{version:08x}")
    if constant != CONSTANT_AT_8:
        issues.append(f"unexpected constant at offset 8: 0x{constant:08x}")
    if declared_size != len(data):
        issues.append(f"declared size {declared_size} != actual {len(data)}")
    if count1 != count2:
        issues.append(f"entry count fields disagree: {count1} != {count2}")

    header = DynamicDatHeader(
        size=len(data),
        declared_size=declared_size,
        version=version,
        entry_count=count1,
        constant=constant,
    )
    if issues:
        return DynamicDatResult(status=STATUS_INVALID, header=header, issues=issues)
    if len(data) == HEADER_LEN and count1 == 0:
        return DynamicDatResult(status=STATUS_EMPTY, header=header)
    return DynamicDatResult(status=STATUS_PARSED, header=header)


def parse_dynamic_dat_file(path: str | Path) -> DynamicDatResult:
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        return DynamicDatResult(status=STATUS_INACCESSIBLE, issues=[str(exc)])
    return parse_dynamic_dat(data)
