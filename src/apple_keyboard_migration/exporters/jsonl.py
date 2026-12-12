"""JSONL review export (canonical review format).

JSONL is the canonical portable representation. Raw binary metadata is
preserved only here, and only in private local outputs, when the caller opts
in with ``include_metadata``.
"""

from __future__ import annotations

from pathlib import Path

from ..schema import NormalisedRecord, records_to_jsonl


def write_jsonl(
    path: str | Path,
    records: list[NormalisedRecord],
    include_metadata: bool = True,
    allow_overwrite: bool = False,
) -> int:
    destination = Path(path)
    if destination.exists() and not allow_overwrite:
        raise FileExistsError(f"refusing to overwrite: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    content = records_to_jsonl(records, include_metadata=include_metadata)
    destination.write_text(content, encoding="utf-8")
    return len(records)
