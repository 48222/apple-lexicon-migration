"""Language-model research files: ``dynamic.dat``, ``meta.dat``, ``tags.dat``.

These files are research targets (P1), not supported formats. ``dynamic.dat``
gets a strict 24-byte header summary; its body is never decoded. ``meta.dat``
and ``tags.dat`` are still signature-only. Nothing here is interpreted as
vocabulary, and unknown formats fail safely.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..formats import detect_file
from .dynamic_dat import parse_dynamic_dat_file


def inspect_language_model_file(path: str | Path) -> dict[str, Any]:
    """Return a structural summary for a per-language model research file."""
    if Path(path).name == "dynamic.dat":
        return parse_dynamic_dat_file(path).to_summary_dict()
    signature = detect_file(path)
    if signature is None:
        return {"status": "inaccessible", "path": str(path)}
    summary: dict[str, Any] = {
        "status": "unsupported_research_target",
        "size": signature.size,
        "signature": signature.to_dict(),
        "note": (
            "research target only; no parser exists and no words are extracted from this file"
        ),
    }
    return summary


def inspect_language_model_dir(directory: str | Path) -> list[dict[str, Any]]:
    """Summarise all research files in one dynamic model directory."""
    dir_path = Path(directory)
    if not dir_path.is_dir():
        return []
    summaries = []
    for name in ("dynamic.dat", "meta.dat", "tags.dat"):
        candidate = dir_path / name
        if candidate.is_file():
            summaries.append(inspect_language_model_file(candidate))
    return summaries
