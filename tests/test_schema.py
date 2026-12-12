"""Normalised record schema, JSONL round-trip, deduplication and CSV safety."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from apple_keyboard_migration.exporters.csv import write_csv
from apple_keyboard_migration.schema import (
    EntryKind,
    deduplicate,
    parse_jsonl,
    records_to_jsonl,
)
from apple_keyboard_migration.validation import validate_records_for_export

from .conftest import make_record


def test_record_validation_rules() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        make_record("")
    with pytest.raises(ValueError, match="NUL"):
        make_record("zav\x00onex")
    with pytest.raises(ValueError, match="unknown record kind"):
        make_record("zavonex", kind="made_up_kind")
    with pytest.raises(ValueError, match="unknown confidence"):
        make_record("zavonex", confidence="wild_guess")


def test_jsonl_round_trip_preserves_exact_text() -> None:
    records = [
        make_record("zavonex", shortcut=None),
        make_record("QEZBLORP", kind=EntryKind.SHORTCUT.value, shortcut="q"),
        make_record("モルラビク", target_locale="ja_JP"),
    ]
    content = records_to_jsonl(records, include_metadata=True)
    parsed = parse_jsonl(content)
    assert [record.text for record in parsed] == ["zavonex", "QEZBLORP", "モルラビク"]
    assert parsed[1].shortcut == "q"
    assert parsed[2].target_locale == "ja_JP"


def test_jsonl_rejects_unknown_fields() -> None:
    with pytest.raises(ValueError, match="unknown record fields"):
        parse_jsonl('{"text": "zavonex", "surprise": true}')


def test_jsonl_skips_raw_metadata_when_not_requested() -> None:
    record = make_record("zavonex", raw_metadata={"offset": 24})
    content = records_to_jsonl([record], include_metadata=False)
    assert "raw_metadata" not in content
    content = records_to_jsonl([record], include_metadata=True)
    assert '"raw_metadata"' in content


def test_deduplicate_by_exact_text_shortcut_locale() -> None:
    records = [
        make_record("zavonex", target_locale="en_US"),
        make_record("zavonex", target_locale="en_US"),
        make_record("zavonex", target_locale="de_DE"),
        make_record("zavonex", shortcut="zx", target_locale="en_US"),
    ]
    assert len(deduplicate(records)) == 3


def test_export_validation_flags_gboard_unsafe_text() -> None:
    records = [make_record("line\nbreak"), make_record("tab\there"), make_record("fine")]
    result = validate_records_for_export(records, target="gboard")
    assert result.valid == 1
    assert len(result.issues) == 2


def test_csv_escapes_formula_injection(tmp_path: Path) -> None:
    records = [
        make_record("=SUM(A1)"),
        make_record("+cmd"),
        make_record("-dash"),
        make_record("@mention"),
        make_record("zavonex"),
    ]
    path = tmp_path / "entries.csv"
    write_csv(path, records)
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    data_rows = rows[1:]
    assert data_rows[0][1] == "'=SUM(A1)"
    assert data_rows[1][1] == "'+cmd"
    assert data_rows[2][1] == "'-dash"
    assert data_rows[3][1] == "'@mention"
    assert data_rows[4][1] == "zavonex"


def test_jsonl_export_refuses_overwrite(tmp_path: Path) -> None:
    from apple_keyboard_migration.exporters.jsonl import write_jsonl

    path = tmp_path / "entries.jsonl"
    write_jsonl(path, [make_record("zavonex")])
    with pytest.raises(FileExistsError):
        write_jsonl(path, [make_record("morlavik")])
    write_jsonl(path, [make_record("morlavik")], allow_overwrite=True)
