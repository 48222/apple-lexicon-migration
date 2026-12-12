"""Record validation before review and export."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .schema import NormalisedRecord


@dataclass(slots=True)
class RecordValidation:
    total: int = 0
    valid: int = 0
    issues: list[str] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        return not self.issues

    def to_dict(self) -> dict[str, Any]:
        return {"total": self.total, "valid": self.valid, "issues": self.issues}


def validate_records_for_export(
    records: list[NormalisedRecord], target: str = "gboard"
) -> RecordValidation:
    """Check export safety constraints without modifying any record.

    Gboard forbids tabs/newlines/NULs in any field and empty words. The
    validator reports per-record problems and never drops or fixes them here;
    writers apply their own documented rejection policy.
    """
    validation = RecordValidation(total=len(records), valid=len(records))
    for index, record in enumerate(records, start=1):
        problems: list[str] = []
        if record.text == "":
            problems.append("empty text")
        if "\x00" in record.text:
            problems.append("NUL in text")
        if target == "gboard" and any(char in record.text for char in "\t\n\r"):
            problems.append("tab or newline in text (unsupported by Gboard)")
        if record.shortcut is not None and "\x00" in record.shortcut:
            problems.append("NUL in shortcut")
        if (
            target == "gboard"
            and record.shortcut is not None
            and any(char in record.shortcut for char in "\t\n\r")
        ):
            problems.append("tab or newline in shortcut (unsupported by Gboard)")
        if problems:
            validation.valid -= 1
            validation.issues.append(f"record {index}: " + "; ".join(problems))
    return validation
