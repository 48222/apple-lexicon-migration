"""Shared test helpers. All fixtures are synthetic; real keyboard data is never used."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from apple_keyboard_migration.fixtures import build_dynamic_lexicon
from apple_keyboard_migration.schema import EntryKind, NormalisedRecord

INVENTED_WORDS = [
    "zavonex",
    "morlavik",
    "xylotest42",
    "QEZBLORP",
    "krrümpflün",
    "zavonex!",
    "モルラビク",
]


@pytest.fixture()
def lexicon_bytes() -> bytes:
    return build_dynamic_lexicon(INVENTED_WORDS, variant="c0c0")


@pytest.fixture()
def lexicon_path(tmp_path: Path, lexicon_bytes: bytes) -> Path:
    path = tmp_path / "dynamic-lexicon.dat"
    path.write_bytes(lexicon_bytes)
    return path


def make_record(
    text: str,
    kind: str = EntryKind.LEARNED_WORD.value,
    shortcut: str | None = None,
    target_locale: str | None = None,
    source_id: str = "LanguageModeling/en_US-dynamic.lm/dynamic-lexicon.dat",
    **kwargs: object,
) -> NormalisedRecord:
    defaults: dict[str, object] = {
        "source_format": "apple-dynamic-lexicon-9",
        "confidence": "experimental",
    }
    defaults.update(kwargs)
    return NormalisedRecord(
        text=text,
        kind=kind,
        shortcut=shortcut,
        source_id=source_id,
        target_locale=target_locale,
        **defaults,
    )


def make_gboard_zip(
    path: Path,
    rows: list[tuple[str, ...]],
    member_name: str = "dictionary.txt",
    extra_members: list[tuple[str, str]] | None = None,
) -> Path:
    """Build a synthetic Gboard-style ZIP with exact row contents."""
    content = "".join("\t".join(row) + "\n" for row in rows)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(member_name, content.encode("utf-8"))
        for name, payload in extra_members or []:
            archive.writestr(name, payload.encode("utf-8"))
    return path
