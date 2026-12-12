"""Normalised portable record model.

The schema keeps occurrences and provenance before deduplication. Raw binary
metadata is preserved only for private local research outputs; public summaries
must never include it.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any

# Portable record schema version. Bump when the JSON representation changes.
SCHEMA_VERSION = 1

# Confidence of a recovered record. ``carved`` is reserved for explicitly
# requested best-effort diagnostics and must never be treated as a parse.
CONFIDENCE_VALUES = ("verified", "experimental", "carved")


class EntryKind(StrEnum):
    """Validated record kinds. Unknown kinds fail safely instead of guessing."""

    LEARNED_WORD = "learned_word"
    SHORTCUT = "shortcut"
    SPELLING_WORD = "spelling_word"
    UNKNOWN = "unknown"


@dataclass(slots=True)
class NormalisedRecord:
    """One recovered keyboard entry, before deduplication.

    ``text`` is the exact recovered UTF-8 text; case, script, digits and
    punctuation are preserved verbatim. ``shortcut`` is a trigger string for
    text replacements and None for plain vocabulary. ``offset`` is an optional
    byte offset or source record id. ``frequency`` / ``last_used`` remain None
    until their semantics are validated for a format.
    """

    schema_version: int = SCHEMA_VERSION
    text: str = ""
    kind: str = EntryKind.UNKNOWN.value
    shortcut: str | None = None
    source_id: str = ""
    source_format: str = ""
    source_locale_hint: str | None = None
    target_locale: str | None = None
    offset: int | None = None
    frequency: int | None = None
    last_used: str | None = None
    confidence: str = "experimental"
    raw_metadata: dict[str, Any] | None = field(default=None)

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        if not isinstance(self.text, str) or self.text == "":
            raise ValueError("record text must be a non-empty string")
        if "\x00" in self.text:
            raise ValueError("record text must not contain NUL bytes")
        if self.kind not in {k.value for k in EntryKind}:
            raise ValueError(f"unknown record kind: {self.kind!r}")
        if self.confidence not in CONFIDENCE_VALUES:
            raise ValueError(f"unknown confidence: {self.confidence!r}")
        if self.shortcut is not None and "\x00" in self.shortcut:
            raise ValueError("record shortcut must not contain NUL bytes")

    def to_dict(self, include_metadata: bool = False) -> dict[str, Any]:
        """Serialise for review export.

        ``raw_metadata`` is included only in private local outputs, so callers
        must opt in explicitly.
        """
        data = asdict(self)
        if not include_metadata:
            data.pop("raw_metadata", None)
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NormalisedRecord:
        allowed = {f for f in cls.__dataclass_fields__}  # noqa: C416
        unknown = set(data) - allowed
        if unknown:
            raise ValueError(f"unknown record fields: {sorted(unknown)}")
        return cls(**data)

    @property
    def dedup_key(self) -> tuple[str, str | None, str | None]:
        """Identity for exact-text deduplication by text + shortcut + locale."""
        return (self.text, self.shortcut, self.target_locale)


def records_to_jsonl(records: list[NormalisedRecord], include_metadata: bool = False) -> str:
    """Render records as canonical JSONL (canonical review format)."""
    lines = []
    for record in records:
        payload = record.to_dict(include_metadata=include_metadata)
        lines.append(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return "\n".join(lines) + ("\n" if lines else "")


def parse_jsonl(content: str) -> list[NormalisedRecord]:
    records: list[NormalisedRecord] = []
    for lineno, line in enumerate(content.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSONL at line {lineno}: {exc}") from exc
        if not isinstance(payload, dict):
            raise ValueError(f"invalid JSONL record at line {lineno}: not an object")
        try:
            records.append(NormalisedRecord.from_dict(payload))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"invalid JSONL record at line {lineno}: {exc}") from exc
    return records


def deduplicate(records: list[NormalisedRecord]) -> list[NormalisedRecord]:
    """Deduplicate by exact text + shortcut + target locale, keeping first."""
    seen: set[tuple[str, str | None, str | None]] = set()
    out: list[NormalisedRecord] = []
    for record in records:
        key = record.dedup_key
        if key not in seen:
            seen.add(key)
            out.append(record)
    return out
