"""Structural diff of two private snapshots or parse results.

Comparisons operate on sizes, hashes, signatures and record counts. Word
contents are compared only in memory (set operations) so the diff can report
how many entries appeared or disappeared without ever printing them.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from pathlib import Path
from typing import Any


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def diff_directories(before: str | Path, after: str | Path) -> dict[str, Any]:
    """Compare two snapshot directories at manifest level.

    Reports added/removed/changed files by relative path plus sha256 prefixes
    (short, non-identifying prefixes) for private local logs.
    """
    before_dir = Path(before)
    after_dir = Path(after)
    before_files: dict[str, str] = {}
    after_files: dict[str, str] = {}

    for root in (before_dir, after_dir):
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            relative = path.relative_to(root).as_posix()
            (before_files if root == before_dir else after_files)[relative] = _hash_file(path)

    added = sorted(set(after_files) - set(before_files))
    removed = sorted(set(before_files) - set(after_files))
    changed = sorted(
        name
        for name in set(before_files) & set(after_files)
        if before_files[name] != after_files[name]
    )
    unchanged = sorted(set(before_files) & set(after_files) - set(changed))

    return {
        "before_root": str(before_dir),
        "after_root": str(after_dir),
        "added_files": len(added),
        "removed_files": len(removed),
        "changed_files": len(changed),
        "unchanged_files": len(unchanged),
        "changed_relative_paths": changed,
        "added_relative_paths": added,
        "removed_relative_paths": removed,
    }


def diff_word_sets(before: Iterable[str], after: Iterable[str]) -> dict[str, Any]:
    """Set-level vocabulary diff. Counts only; words are never returned."""
    before_set = set(before)
    after_set = set(after)
    return {
        "before_count": len(before_set),
        "after_count": len(after_set),
        "added_count": len(after_set - before_set),
        "removed_count": len(before_set - after_set),
        "common_count": len(before_set & after_set),
    }
