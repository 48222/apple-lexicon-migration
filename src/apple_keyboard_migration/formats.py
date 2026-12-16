"""File-format signature detection and structural classification.

This module only looks at fixed magic bytes and small bounded prefixes. It
never extracts words and is safe to use on private data in discovery and
inspection paths.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Bounded prefix read for signature classification.
PREFIX_LEN = 512

_SQLITE = b"SQLite format 3\x00"
_BPLIST = b"bplist00"
_ZIP_LOCAL = b"PK\x03\x04"
_ZIP_EMPTY = b"PK\x05\x06"
_GZIP = b"\x1f\x8b"
_DYNAMIC_DICTIONARY_PREFIX = b"DynamicDictionary-"
# ``dynamic.dat`` (DynamicDictionary language model) starts with this magic.
# Only the four fixed bytes are used for classification; the body is never
# interpreted here.
_DYNAMIC_DAT_MAGIC = b"\x04\x81\xab\xad"
# No ^ or \A anchor: re.match is given an explicit position after the prefix.
_DYNAMIC_VERSION_RE = re.compile(rb"([0-9]+)\x00")


@dataclass(frozen=True, slots=True)
class Signature:
    """Structural signature of a file or byte buffer."""

    family: str
    format_id: str
    size: int
    detail: str = ""
    matched_prefix_len: int = 0

    def to_dict(self) -> dict[str, object]:
        return {
            "family": self.family,
            "format_id": self.format_id,
            "size": self.size,
            "detail": self.detail,
        }


def detect(data: bytes) -> Signature:
    """Classify a byte buffer by fixed signature only.

    Heuristic text detection is deliberately conservative: it only marks a
    buffer as UTF-8 text when the entire bounded prefix decodes strictly and
    contains no control characters except common whitespace. Anything else is
    ``unknown`` and fails safely.
    """
    size = len(data)
    if size == 0:
        return Signature("empty", "empty", 0, "zero-length file")

    if data.startswith(_DYNAMIC_DICTIONARY_PREFIX):
        version_match = _DYNAMIC_VERSION_RE.match(data, len(_DYNAMIC_DICTIONARY_PREFIX))
        if version_match:
            version = version_match.group(1).decode("ascii")
            matched = len(_DYNAMIC_DICTIONARY_PREFIX) + len(version_match.group(0))
            return Signature(
                "dynamic-dictionary",
                f"DynamicDictionary-{version}",
                size,
                f"dynamic-lexicon header, version {version}",
                matched,
            )
        return Signature(
            "dynamic-dictionary",
            "DynamicDictionary-unknown",
            size,
            "dynamic-lexicon prefix without parseable version",
        )

    if data.startswith(_DYNAMIC_DAT_MAGIC):
        return Signature(
            "dynamic-dat",
            "dynamic-dat",
            size,
            "dynamic.dat header (body unparsed)",
        )

    if data.startswith(_SQLITE):
        return Signature("sqlite", "sqlite3", size, "SQLite database header")
    if data.startswith(_BPLIST):
        return Signature("plist", "bplist", size, "binary property list")
    if data.startswith(_ZIP_LOCAL) or data.startswith(_ZIP_EMPTY):
        return Signature("zip", "zip", size, "ZIP archive")
    if data.startswith(_GZIP):
        return Signature("compressed", "gzip", size, "gzip stream")

    if _looks_like_utf8_text(data[:PREFIX_LEN]):
        return Signature(
            "text",
            "utf8-text",
            size,
            "bounded prefix decodes as UTF-8 text without control bytes",
        )
    return Signature("unknown", "unknown", size, "no recognised signature")


def _looks_like_utf8_text(data: bytes) -> bool:
    if not data or b"\x00" in data:
        return False
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return False
    # Allow only printable characters and common whitespace in the prefix.
    return all(ch.isprintable() or ch in " \t\r\n" for ch in text)


def detect_file(path: object) -> Signature | None:
    """Read a bounded prefix from a file and classify it.

    Returns None when the file is missing or unreadable; callers report the
    access status separately.
    """
    import os

    try:
        with open(os.fspath(path), "rb") as handle:
            prefix = handle.read(PREFIX_LEN)
        size = os.path.getsize(os.fspath(path))
    except OSError:
        return None
    signature = detect(prefix)
    # Replace the prefix-derived size with the true file size.
    return Signature(
        signature.family,
        signature.format_id,
        size,
        signature.detail,
        signature.matched_prefix_len,
    )
