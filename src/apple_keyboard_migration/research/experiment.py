"""Controlled reverse-engineering experiment helper.

Purpose: capture a baseline snapshot, instruct the operator to type invented
marker words into a *native* GUI text field (NOT Terminal — Terminal input does
not reliably reach the keyboard-learning path), capture the snapshot again,
and structurally diff the lexicon records and metadata.

Design rules
------------
* We never assume typing into this process triggers Apple's keyboard learning.
  Instructions tell the operator to use a real macOS app (Notes, TextEdit, the
  Messages compose field) with the native keyboard.
* Diffs report record counts, changed offsets, prefix-class distribution,
  count-field and timestamp-field changes — never real words.
* Only the *synthetic marker words* supplied to the experiment are matched,
  by exact text, so the operator can see whether their marker appeared. No
  other vocabulary is ever printed.
* Everything is written to a private directory chosen by the operator.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..discovery import discover_macos
from ..parsers.dynamic_lexicon import (
    DynamicLexiconResult,
    parse_dynamic_lexicon,
)
from ..resource_paths import lexicon_for_locale

# A fixed vocabulary of invented markers (never real words).
MARKER_TEMPLATES = (
    "zavonexmarker",
    "morlavikmarker",
    "xylotestmarker",
    "Qezblorpmarker",
    "krrümpfmarker",
)

EXPERIMENT_STEPS = (
    "Open a native macOS app with a normal text field (Notes, TextEdit or the "
    "Messages compose box). Do NOT type into Terminal: Terminal input does not "
    "reliably feed Apple's keyboard-learning path.",
    "Make sure the native macOS software keyboard (the on-screen keyboard) or "
    "the language whose lexicon you want to observe is the active input source.",
    "Type each marker word exactly as shown, once, then press space or Return "
    "to commit it. Repeat the word the number of times indicated.",
    "Leave the app open for a few minutes so the language model service can "
    "persist its writes to disk.",
    "Return here and continue; the helper captures the post snapshot and diffs "
    "the lexicon records against the baseline.",
)


@dataclass(slots=True)
class Marker:
    text: str
    repeat: int

    def to_dict(self) -> dict[str, Any]:
        return {"text": self.text, "repeat": self.repeat}


@dataclass(slots=True)
class Scenario:
    name: str
    description: str
    markers: list[Marker] = field(default_factory=list)
    language: str | None = None


def make_session_markers() -> list[str]:
    """Return invented markers with a random suffix so runs do not collide."""
    suffix = secrets.token_hex(3)
    return [f"{base}{suffix}" for base in MARKER_TEMPLATES]


def scenario_repeated_usage(markers: list[str]) -> Scenario:
    return Scenario(
        name="repeated_usage",
        description=(
            "Type each marker once (count=1). Then, in a second pass, type the "
            "first marker 25 more times to test whether a usage counter increases."
        ),
        markers=[Marker(markers[0], 1), Marker(markers[1], 1)],
    )


def scenario_capitalisation(markers: list[str]) -> Scenario:
    return Scenario(
        name="capitalisation",
        description=(
            "Type a marker in lower case, then the same word capitalised at the "
            "start of a sentence, to test whether case folds into one record or "
            "creates separate records."
        ),
        markers=[Marker(markers[2], 1)],
    )


def scenario_multilingual(markers: list[str]) -> Scenario:
    return Scenario(
        name="multilingual",
        description=(
            "Switch the active input source to a second language (e.g. German "
            "or Japanese) and type the marker with that keyboard, to test "
            "whether it lands in that language's lexicon."
        ),
        markers=[Marker(markers[3], 1)],
    )


def available_scenarios() -> list[Scenario]:
    markers = make_session_markers()
    return [
        scenario_repeated_usage(markers),
        scenario_capitalisation(markers),
        scenario_multilingual(markers),
    ]


@dataclass(slots=True)
class LexiconSnapshot:
    locale: str | None
    result: DynamicLexiconResult

    def words(self) -> set[str]:
        return {record.word for record in self.result.records}

    def fingerprint(self) -> dict[str, Any]:
        return self.result.to_summary_dict()


def capture_lexicon_snapshot(
    home: str | Path | None = None,
    locale: str | None = None,
) -> dict[str, LexiconSnapshot]:
    """Read the current dynamic lexicons into memory (no writes)."""
    snapshots: dict[str, LexiconSnapshot] = {}
    for source in discover_macos(home):
        if not source.source_id.endswith("dynamic-lexicon.dat"):
            continue
        if source.path is None or source.status == "empty":
            continue
        try:
            data = source.path.read_bytes()
        except OSError:
            continue
        result = parse_dynamic_lexicon(data)
        snapshots[source.source_id] = LexiconSnapshot(locale=source.locale_hint, result=result)
    return snapshots


def diff_snapshots(
    before: dict[str, LexiconSnapshot],
    after: dict[str, LexiconSnapshot],
    markers: list[str],
) -> dict[str, Any]:
    """Structural diff. Reports shapes and metadata deltas, never real words."""
    report: dict[str, Any] = {"sources": {}, "markers": {}}
    marker_set = set(markers)
    for source_id in sorted(set(before) | set(after)):
        before_snap = before.get(source_id)
        after_snap = after.get(source_id)
        entry: dict[str, Any] = {}
        if before_snap is None or after_snap is None:
            entry["appeared_or_vanished"] = True
            report["sources"][source_id] = entry
            continue
        before_words = before_snap.words()
        after_words = after_snap.words()
        added = after_words - before_words
        removed = before_words - after_words
        entry["records_before"] = len(before_snap.result.records)
        entry["records_after"] = len(after_snap.result.records)
        entry["added"] = len(added)
        entry["removed"] = len(removed)
        entry["markers_seen_added"] = sorted(m for m in added if m in marker_set)
        entry["prefix_classes_before"] = before_snap.result.prefix_classes
        entry["prefix_classes_after"] = after_snap.result.prefix_classes
        entry["metadata_changes"] = _metadata_changes(before_snap, after_snap)
        report["sources"][source_id] = entry
    report["markers"]["typed"] = list(markers)
    return report


def _metadata_changes(before: LexiconSnapshot, after: LexiconSnapshot) -> dict[str, Any]:
    """Compare per-word count/timestamp fields for words present in both."""
    before_index = {r.word: r for r in before.result.records}
    after_index = {r.word: r for r in after.result.records}
    count_changed = 0
    timestamp_changed = 0
    timestamp_appeared = 0
    count_samples: list[dict[str, int]] = []
    for word, after_record in after_index.items():
        before_record = before_index.get(word)
        if before_record is None:
            continue
        if before_record.count_value != after_record.count_value:
            count_changed += 1
            count_samples.append(
                {"before": before_record.count_value, "after": after_record.count_value}
            )
        if before_record.timestamp != after_record.timestamp:
            if before_record.timestamp == 0:
                timestamp_appeared += 1
            else:
                timestamp_changed += 1
    return {
        "count_field_changes": count_changed,
        "count_value_samples": count_samples[:25],
        "timestamp_appeared": timestamp_appeared,
        "timestamp_changed": timestamp_changed,
    }


def instruction_text(scenario: Scenario) -> str:
    lines = [f"Scenario: {scenario.name}", scenario.description, ""]
    lines.append("Steps:")
    for index, step in enumerate(EXPERIMENT_STEPS, start=1):
        lines.append(f"  {index}. {step}")
    lines.append("")
    lines.append("Type these invented markers (shown once; they are not real words):")
    for marker in scenario.markers:
        lined = f"      {marker.text}"
        if marker.repeat != 1:
            lined += f"   (x{marker.repeat})"
        lines.append(lined)
    lines.append("")
    lines.append(
        "When finished and after waiting a few minutes, run the 'after' capture. "
        "Nothing is written to Apple's files by this tool."
    )
    return "\n".join(lines)


def default_experiment_dir(home: str | Path | None = None) -> Path:
    base = Path(home) if home is not None else Path.home()
    return base / "KeyboardMigration-private" / "experiments"


def locale_lexicon_exists(locale: str, home: str | Path | None = None) -> bool:
    path = lexicon_for_locale(locale, home)
    return path is not None and path.is_file()
