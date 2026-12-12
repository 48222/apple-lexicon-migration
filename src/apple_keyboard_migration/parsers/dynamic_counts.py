"""DynamicCounts parser (``~/Library/Spelling/dynamic-counts.dat``).

The file is a binary property list mapping locale identifiers to integer
usage counters plus a ``total`` entry. Values are aggregate keystroke/count
statistics, not vocabulary. Parsed strictly: non-integer values are reported
and skipped, never coerced.

Structure (validated on local sample):

    {"en_US": 566306, "de": 33, ..., "total": 573032}

Integer semantics are *inferred* from value ranges and locale keys; the exact
meaning (keystrokes vs. words) is unverified.
"""

from __future__ import annotations

import plistlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

STATUS_PARSED = "parsed"
STATUS_EMPTY = "empty"
STATUS_INVALID = "invalid"
STATUS_UNSUPPORTED = "unsupported"
STATUS_INACCESSIBLE = "inaccessible"

MAX_COUNTERS = 5000


@dataclass(slots=True)
class DynamicCountsResult:
    status: str
    counters: dict[str, int] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)

    @property
    def parsed(self) -> bool:
        return self.status == STATUS_PARSED

    @property
    def total(self) -> int | None:
        return self.counters.get("total")

    def to_summary_dict(self) -> dict[str, Any]:
        """Structural summary: locale keys and counts are non-sensitive."""
        locales = sorted(k for k in self.counters if k not in ("total",))
        nonzero = sorted(
            ((k, self.counters[k]) for k in locales if self.counters[k] > 0),
            key=lambda kv: kv[1],
            reverse=True,
        )
        return {
            "status": self.status,
            "locale_count": len(locales),
            "total": self.total,
            "non_zero_locales": len(nonzero),
            "top_locales": [{"locale": k, "count": v} for k, v in nonzero[:10]],
            "issues": self.issues,
        }


def parse_dynamic_counts(path: str | Path) -> DynamicCountsResult:
    try:
        raw = Path(path).read_bytes()
    except OSError as exc:
        return DynamicCountsResult(status=STATUS_INACCESSIBLE, issues=[str(exc)])
    if not raw:
        return DynamicCountsResult(status=STATUS_EMPTY)
    try:
        plist = plistlib.loads(raw)
    except (plistlib.InvalidFileException, ValueError) as exc:
        return DynamicCountsResult(status=STATUS_INVALID, issues=[f"not a plist: {exc}"])
    if not isinstance(plist, dict):
        return DynamicCountsResult(
            status=STATUS_UNSUPPORTED, issues=["top-level value is not a dictionary"]
        )
    result = DynamicCountsResult(status=STATUS_PARSED)
    for key, value in plist.items():
        if len(result.counters) >= MAX_COUNTERS:
            result.issues.append("counter limit reached; remaining entries skipped")
            break
        if isinstance(value, bool) or not isinstance(value, int):
            result.issues.append(f"non-integer counter for {key!r} skipped")
            continue
        result.counters[str(key)] = value
    return result
