"""TextReplacements, LocalDictionary and iCloud ZIP parser tests (synthetic)."""

from __future__ import annotations

import sqlite3
import zipfile
from pathlib import Path

from apple_keyboard_migration import fixtures
from apple_keyboard_migration.parsers.icloud import inspect_icloud_zip
from apple_keyboard_migration.parsers.spelling import parse_local_dictionary
from apple_keyboard_migration.parsers.text_replacements import (
    STATUS_AMBIGUOUS,
    STATUS_PARSED,
    STATUS_UNSUPPORTED,
    parse_text_replacements,
)


def test_text_replacements_schema_discovery(tmp_path: Path) -> None:
    database = tmp_path / "TextReplacements.db"
    fixtures.build_text_replacements_db(
        database, [("zavonex phrase", "zx"), ("morlavik phrase", "ml"), ("plain", None)]
    )
    result = parse_text_replacements(database)
    assert result.status == STATUS_PARSED
    assert result.table == "ZENTRY"
    assert result.phrase_column == "ZPHRASE"
    assert result.shortcut_column == "ZSHORTCUT"
    assert result.entry_count == 3
    assert result.entries[0].phrase == "zavonex phrase"
    assert result.entries[0].shortcut == "zx"
    assert result.entries[2].shortcut is None
    # Summaries are structural only.
    serialised = repr(result.to_summary_dict())
    assert "zavonex" not in serialised
    assert "morlavik" not in serialised


def test_text_replacements_ambiguous_schema_fails_safely(tmp_path: Path) -> None:
    database = tmp_path / "TextReplacements.db"
    connection = sqlite3.connect(database)
    try:
        connection.execute("CREATE TABLE one (phrase TEXT, shortcut TEXT)")
        connection.execute("CREATE TABLE two (text TEXT, trigger TEXT)")
        connection.commit()
    finally:
        connection.close()
    result = parse_text_replacements(database)
    assert result.status == STATUS_AMBIGUOUS
    assert result.entries == []


def test_text_replacements_unknown_schema_is_unsupported(tmp_path: Path) -> None:
    database = tmp_path / "TextReplacements.db"
    connection = sqlite3.connect(database)
    try:
        connection.execute("CREATE TABLE other (a TEXT, b TEXT)")
        connection.commit()
    finally:
        connection.close()
    result = parse_text_replacements(database)
    assert result.status == STATUS_UNSUPPORTED


def test_text_replacements_corrupt_file_fails_safely(tmp_path: Path) -> None:
    not_a_database = tmp_path / "TextReplacements.db"
    not_a_database.write_bytes(b"this is not sqlite at all")
    result = parse_text_replacements(not_a_database)
    assert result.status in ("inaccessible", "corrupt")
    assert result.entries == []


def test_text_replacements_skips_nul_rows(tmp_path: Path) -> None:
    database = tmp_path / "TextReplacements.db"
    connection = sqlite3.connect(database)
    try:
        connection.execute("CREATE TABLE ZENTRY (ZPHRASE TEXT, ZSHORTCUT TEXT)")
        connection.execute("INSERT INTO ZENTRY VALUES ('zavonex', 'zx')")
        # NUL cannot be passed as a text parameter; insert it as raw bytes so
        # the parser's NUL handling is exercised for real.
        connection.execute("INSERT INTO ZENTRY VALUES (CAST(x'62616400776f7264' AS TEXT), 'bw')")
        connection.execute("INSERT INTO ZENTRY VALUES (NULL, NULL)")
        connection.commit()
    finally:
        connection.close()
    result = parse_text_replacements(database)
    assert result.status == STATUS_PARSED
    assert result.entry_count == 1
    assert result.skipped_rows == 2


def test_local_dictionary_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "LocalDictionary"
    path.write_bytes("zavonex\nmorlavik\nkrrümpflün\n".encode())
    result = parse_local_dictionary(path)
    assert result.status == "parsed"
    assert [entry.word for entry in result.entries] == [
        "zavonex",
        "morlavik",
        "krrümpflün",
    ]
    assert result.skipped_lines == 0


def test_local_dictionary_handles_bom_and_crlf(tmp_path: Path) -> None:
    path = tmp_path / "LocalDictionary"
    path.write_bytes(b"\xef\xbb\xbfzavonex\r\nmorlavik\r\n")
    result = parse_local_dictionary(path)
    assert result.status == "parsed"
    assert [entry.word for entry in result.entries] == ["zavonex", "morlavik"]


def test_local_dictionary_empty_file(tmp_path: Path) -> None:
    path = tmp_path / "LocalDictionary"
    path.write_bytes(b"")
    result = parse_local_dictionary(path)
    assert result.status == "empty"
    assert result.entries == []


def test_local_dictionary_invalid_utf8_fails_safely(tmp_path: Path) -> None:
    path = tmp_path / "LocalDictionary"
    path.write_bytes(b"zavonex\n\xff\xfe\n")
    result = parse_local_dictionary(path)
    assert result.status == "invalid_utf8"


def test_local_dictionary_skips_padded_lines(tmp_path: Path) -> None:
    path = tmp_path / "LocalDictionary"
    path.write_bytes(b"zavonex\n  padded  \n")
    result = parse_local_dictionary(path)
    assert result.status == "parsed"
    assert [entry.word for entry in result.entries] == ["zavonex"]
    assert result.skipped_lines == 1


def test_icloud_zip_inspection_reports_structure_only(tmp_path: Path) -> None:
    archive = tmp_path / "Baseline.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("metadata", b"<?xml version='1.0'?><plist></plist>")
        handle.writestr("model", b"\x00\x01\x02\x03")
        handle.writestr("gcmodel", b"\x00gcmodel")
        handle.writestr("storeFilenameToData", b"\x00\x01")
        handle.writestr("storeFilename", b"name")
        handle.writestr("suspicious-personal-name", b"contents")
    result = inspect_icloud_zip(archive)
    summary = result.to_summary_dict()
    assert result.status == "parsed"
    assert result.member_count == 6
    known = [member["name"] for member in summary["members"] if member["name_known"]]
    assert set(known) == {
        "metadata",
        "model",
        "gcmodel",
        "storeFilenameToData",
        "storeFilename",
    }
    # The non-baseline member name is anonymised.
    anonymous = [m for m in summary["members"] if not m["name_known"]]
    assert anonymous and anonymous[0]["name"] == "member_6"


def test_icloud_zip_invalid_archive(tmp_path: Path) -> None:
    archive = tmp_path / "Baseline.zip"
    archive.write_bytes(b"not a zip")
    result = inspect_icloud_zip(archive)
    assert result.status == "invalid_zip"
