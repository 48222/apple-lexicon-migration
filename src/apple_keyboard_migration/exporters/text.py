"""Plain-text review export.

Writes one word per line (UTF-8, exact case and script preserved). Shortcuts
are included only when explicitly requested, as ``shortcut<TAB>word`` lines.
"""

from __future__ import annotations

from pathlib import Path

from ..schema import NormalisedRecord


def write_text(
    path: str | Path,
    records: list[NormalisedRecord],
    include_shortcuts: bool = False,
    allow_overwrite: bool = False,
) -> int:
    destination = Path(path)
    if destination.exists() and not allow_overwrite:
        raise FileExistsError(f"refusing to overwrite: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for record in records:
        if include_shortcuts and record.shortcut:
            lines.append(f"{record.shortcut}\t{record.text}")
        else:
            lines.append(record.text)
    content = "\n".join(lines) + ("\n" if lines else "")
    destination.write_text(content, encoding="utf-8")
    return len(records)
