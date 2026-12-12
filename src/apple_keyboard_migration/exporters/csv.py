"""CSV review export.

CSV is a convenience view, not canonical. Cells that could be interpreted as
spreadsheet formulas are escaped with a leading apostrophe; JSONL remains the
lossless format.
"""

from __future__ import annotations

import csv
from pathlib import Path

from ..schema import NormalisedRecord

CSV_FIELDS = (
    "schema_version",
    "text",
    "kind",
    "shortcut",
    "source_id",
    "source_format",
    "source_locale_hint",
    "target_locale",
    "offset",
    "frequency",
    "last_used",
    "confidence",
)

_FORMULA_TRIGGERS = ("=", "+", "-", "@", "\t", "\r")


def _escape_formula(value: str | None) -> str | None:
    """Prefix spreadsheet formula triggers so CSV stays safe to view."""
    if value is None:
        return None
    if value.startswith(_FORMULA_TRIGGERS):
        return "'" + value
    return value


def write_csv(
    path: str | Path,
    records: list[NormalisedRecord],
    allow_overwrite: bool = False,
) -> int:
    destination = Path(path)
    if destination.exists() and not allow_overwrite:
        raise FileExistsError(f"refusing to overwrite: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(CSV_FIELDS)
        for record in records:
            writer.writerow(
                [
                    _escape_formula(str(record.schema_version)),
                    _escape_formula(record.text),
                    _escape_formula(record.kind),
                    _escape_formula(record.shortcut),
                    _escape_formula(record.source_id),
                    _escape_formula(record.source_format),
                    _escape_formula(record.source_locale_hint),
                    _escape_formula(record.target_locale),
                    record.offset,
                    record.frequency,
                    _escape_formula(record.last_used),
                    _escape_formula(record.confidence),
                ]
            )
    return len(records)
