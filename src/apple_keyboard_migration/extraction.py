"""Extraction orchestration: parse discovered sources into normalised records.

Parsers stay separate from discovery and output generation. Extraction never
modifies originals and never prints words; records are only written to
explicit private local outputs by the CLI.

Completeness semantics (documented in docs/formats/source_status.md):

* ``vocabulary`` sources carry words or shortcuts. If one of them cannot be
  parsed completely, the extraction is incomplete and Gboard export is
  blocked by default.
* ``auxiliary`` files (Info.plist, SQLite -wal/-shm sidecars) never carry
  vocabulary and never affect completeness.
* ``research`` targets (dynamic.dat, meta.dat, tags.dat, dynamic-counts.dat,
  iCloud baseline ZIP) are reported but do not block the vocabulary exporter;
  they are M5+ research targets, not silently ignored.
* Any other non-empty recognised file is an unsupported format: it fails
  safely and blocks export by default.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .discovery import (
    STATUS_EMPTY,
    STATUS_INACCESSIBLE,
    STATUS_MISSING,
    STATUS_PARSED,
    DiscoveredSource,
)
from .parsers.dynamic_lexicon import parse_dynamic_lexicon_file
from .parsers.icloud import parse_cdt_archive
from .parsers.spelling import parse_local_dictionary
from .parsers.text_replacements import parse_text_replacements
from .schema import EntryKind, NormalisedRecord

VOCABULARY_SOURCE_NAMES = (
    "dynamic-lexicon.dat",
    "TextReplacements.db",
    "LocalDictionary",
    "UserDictionary.sqlite",
    "dynamic-text.dat",
)

AUXILIARY_SOURCE_NAMES = ("Info.plist",)

RESEARCH_SOURCE_NAMES = (
    "dynamic.dat",
    "meta.dat",
    "tags.dat",
    "dynamic-counts.dat",
)

SOURCE_FORMATS = {
    "dynamic_lexicon": "apple-dynamic-lexicon-9",
    "text_replacements": "apple-text-replacements-sqlite",
    "local_dictionary": "apple-spelling-local-dictionary",
    "icloud_cdt": "apple-icloud-cdt-userdictionary",
}

SOURCE_CLASSES = ("vocabulary", "auxiliary", "research", "unsupported")


@dataclass(slots=True)
class ExtractionResult:
    records: list[NormalisedRecord] = field(default_factory=list)
    parsed_sources: list[str] = field(default_factory=list)
    incomplete_sources: list[dict[str, Any]] = field(default_factory=list)
    skipped_sources: list[dict[str, Any]] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return not self.incomplete_sources

    @property
    def record_count(self) -> int:
        return len(self.records)

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "record_count": self.record_count,
            "complete": self.complete,
            "parsed_sources": self.parsed_sources,
            "incomplete_sources": self.incomplete_sources,
            "skipped_sources": self.skipped_sources,
            "issues": self.issues,
        }


def source_class(source: DiscoveredSource) -> str:
    """Classify a discovered source for completeness purposes."""
    if source.path is None:
        return "auxiliary"
    name = source.path.name
    if name in VOCABULARY_SOURCE_NAMES:
        return "vocabulary"
    if name in AUXILIARY_SOURCE_NAMES or name.endswith((".db-wal", ".db-shm")):
        return "auxiliary"
    if name in RESEARCH_SOURCE_NAMES:
        return "research"
    if source.kind in ("icloud-baseline-zip", "icloud-cdt", "icloud-other"):
        return "research"
    return "unsupported"


def _is_dynamic_lexicon(source: DiscoveredSource) -> bool:
    return (
        source.path is not None
        and source.path.name == "dynamic-lexicon.dat"
        and (source.signature or {}).get("family") == "dynamic-dictionary"
    )


def _is_supported_sqlite(source: DiscoveredSource) -> bool:
    return (
        source.path is not None
        and source.path.name in ("TextReplacements.db", "UserDictionary.sqlite")
        and (source.signature or {}).get("family") == "sqlite"
    )


def _is_local_dictionary(source: DiscoveredSource) -> bool:
    return (
        source.path is not None
        and source.path.name == "LocalDictionary"
        and (source.signature or {}).get("family") in ("text", None)
    )


def _locale_hint_from_dir(directory_hint: str | None) -> str | None:
    """Extract a locale hint from a model directory name (hint only)."""
    if not directory_hint:
        return None
    if directory_hint.endswith("-dynamic.lm"):
        return directory_hint[: -len("-dynamic.lm")]
    return directory_hint


def extract_from_sources(
    sources: list[DiscoveredSource],
    allow_partial: bool = False,
) -> ExtractionResult:
    """Extract normalised records from discovered sources.

    Partial records are only included when ``allow_partial`` is set; they are
    flagged in their private metadata and never marked verified.
    """
    result = ExtractionResult()
    for source in sources:
        if source.path is None or source.status == STATUS_MISSING:
            continue
        class_ = source_class(source)
        if class_ == "auxiliary":
            continue
        if source.status == STATUS_EMPTY:
            continue  # Empty sources contribute no records and block nothing.

        if source.status == STATUS_INACCESSIBLE:
            detail = {
                "source_id": source.source_id,
                "class": class_,
                "reason": "inaccessible",
                "detail": source.errors,
            }
            if class_ in ("vocabulary", "unsupported"):
                result.incomplete_sources.append(detail)
            else:
                result.skipped_sources.append(detail)
            continue

        if _is_dynamic_lexicon(source):
            try:
                parsed = parse_dynamic_lexicon_file(source.path)
            except OSError as exc:
                result.incomplete_sources.append(
                    {
                        "source_id": source.source_id,
                        "class": class_,
                        "reason": f"read failed: {exc}",
                    }
                )
                continue
            if not parsed.complete:
                detail = {
                    "source_id": source.source_id,
                    "class": class_,
                    "reason": f"parse {parsed.status}",
                    "issues": [issue.to_dict() for issue in parsed.issues],
                }
                if allow_partial:
                    result.incomplete_sources.append(detail)
                    result.issues.append(
                        f"{source.source_id}: partial records included, confidence experimental"
                    )
                else:
                    result.incomplete_sources.append(detail)
                    continue
            source.status = STATUS_PARSED
            result.parsed_sources.append(source.source_id)
            locale_hint = _locale_hint_from_dir(source.locale_hint)
            for record in parsed.records:
                result.records.append(
                    NormalisedRecord(
                        text=record.word,
                        kind=EntryKind.LEARNED_WORD.value,
                        source_id=source.source_id,
                        source_format=SOURCE_FORMATS["dynamic_lexicon"],
                        source_locale_hint=locale_hint,
                        offset=record.offset,
                        confidence="experimental",
                        raw_metadata={
                            **record.to_private_dict(),
                            "parse_complete": parsed.complete,
                        },
                    )
                )
            continue

        if _is_supported_sqlite(source):
            parsed = parse_text_replacements(source.path)
            if not parsed.parsed:
                result.incomplete_sources.append(
                    {
                        "source_id": source.source_id,
                        "class": class_,
                        "reason": f"sqlite parse: {parsed.status}",
                        "issues": parsed.issues,
                    }
                )
                continue
            source.status = STATUS_PARSED
            result.parsed_sources.append(source.source_id)
            for entry in parsed.entries:
                result.records.append(
                    NormalisedRecord(
                        text=entry.phrase,
                        kind=EntryKind.SHORTCUT.value,
                        shortcut=entry.shortcut,
                        source_id=source.source_id,
                        source_format=SOURCE_FORMATS["text_replacements"],
                        offset=entry.row_id,
                        confidence="experimental",
                        raw_metadata={"row_id": entry.row_id},
                    )
                )
            continue

        if _is_local_dictionary(source):
            parsed = parse_local_dictionary(source.path)
            if not parsed.parsed:
                result.incomplete_sources.append(
                    {
                        "source_id": source.source_id,
                        "class": class_,
                        "reason": f"LocalDictionary parse: {parsed.status}",
                        "issues": parsed.issues,
                    }
                )
                continue
            source.status = STATUS_PARSED
            result.parsed_sources.append(source.source_id)
            for entry in parsed.entries:
                result.records.append(
                    NormalisedRecord(
                        text=entry.word,
                        kind=EntryKind.SPELLING_WORD.value,
                        source_id=source.source_id,
                        source_format=SOURCE_FORMATS["local_dictionary"],
                        offset=entry.line_number,
                        confidence="experimental",
                        raw_metadata={"line_number": entry.line_number},
                    )
                )
            continue

        if source.kind == "icloud-cdt":
            parsed = parse_cdt_archive(source.path)
            if not parsed.parsed:
                result.incomplete_sources.append(
                    {
                        "source_id": source.source_id,
                        "class": class_,
                        "reason": f"cdt parse: {parsed.status}",
                        "issues": parsed.issues,
                    }
                )
                continue
            source.status = STATUS_PARSED
            result.parsed_sources.append(source.source_id)
            for entry in parsed.inserted:
                result.records.append(
                    NormalisedRecord(
                        text=entry.phrase,
                        kind=EntryKind.SHORTCUT.value,
                        shortcut=entry.shortcut or None,
                        source_id=source.source_id,
                        source_format=SOURCE_FORMATS["icloud_cdt"],
                        confidence="experimental",
                        raw_metadata={"timestamp": entry.timestamp},
                    )
                )
            continue

        # Recognised or unsupported file that carries no supported vocabulary.
        if class_ == "research":
            result.skipped_sources.append(
                {
                    "source_id": source.source_id,
                    "class": class_,
                    "reason": "research target; structural inspection only, no vocabulary export",
                }
            )
        else:
            result.incomplete_sources.append(
                {
                    "source_id": source.source_id,
                    "class": class_,
                    "reason": "unsupported format; failing safely",
                }
            )
    return result
