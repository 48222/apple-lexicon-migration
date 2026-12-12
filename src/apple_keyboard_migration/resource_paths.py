"""Deterministic, read-only resolution of locale to lexicon file paths.

Directory names are treated as *hints* (they encode the Apple language code),
never as proof of content language.
"""

from __future__ import annotations

import os
from pathlib import Path


def language_modeling_dir(home: str | os.PathLike[str] | None = None) -> Path:
    base = Path(home).expanduser() if home is not None else Path.home()
    return base / "Library" / "LanguageModeling"


def available_locale_lexicons(
    home: str | os.PathLike[str] | None = None,
) -> dict[str, Path]:
    """Map language-code hint -> existing dynamic-lexicon.dat path."""
    root = language_modeling_dir(home)
    out: dict[str, Path] = {}
    if not root.is_dir():
        return out
    for child in sorted(root.iterdir()):
        if not child.is_dir() or not child.name.endswith("-dynamic.lm"):
            continue
        lexicon = child / "dynamic-lexicon.dat"
        if lexicon.is_file() and lexicon.stat().st_size > 0:
            out[child.name[: -len("-dynamic.lm")]] = lexicon
    return out


def lexicon_for_locale(locale: str, home: str | os.PathLike[str] | None = None) -> Path | None:
    """Return the lexicon path for a language code (e.g. ``en``, ``de``)."""
    return available_locale_lexicons(home).get(locale)
