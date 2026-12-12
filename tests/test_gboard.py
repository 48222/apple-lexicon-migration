"""Gboard v2 writer/validator tests anchored to the native reference format.

The reference layout was captured from a real Gboard v2 export
(`personal dictionary on a HONOR device`):

    # Gboard Dictionary version:2
    # Gboard format:shortcut\tword\tlanguage_tag\tpos_tag
    akmtest\tApple Keyboard Migration Test\t\t
    \takmtestword\t\t

These tests reproduce that layout with invented words only.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

from apple_keyboard_migration.exporters import gboard
from apple_keyboard_migration.schema import EntryKind

from .conftest import make_gboard_zip, make_record

EXPECTED_HEADERS = (
    "# Gboard Dictionary version:2",
    "# Gboard Dictionary format:shortcut\tword\tlanguage_tag\tpos_tag",
)


def _write_archive(
    path: Path,
    rows: list[str],
    headers: tuple[str, ...] = EXPECTED_HEADERS,
    member: str = "dictionary.txt",
) -> Path:
    content = "".join(h + "\n" for h in headers) + "".join(r + "\n" for r in rows)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(member, content.encode("utf-8"))
    return path


def test_reference_layout_headers_exact(tmp_path: Path) -> None:
    archive = _write_archive(
        tmp_path / "reference.zip",
        ["zzshort\tzzphrase\t\t", "\tzzword\t\t"],
    )
    result = gboard.validate_gboard_archive(archive)
    assert result.status == "valid"
    assert result.version == 2
    assert result.header_lines == list(EXPECTED_HEADERS)
    assert result.row_count == 2


def test_writer_reproduces_reference_bytes(tmp_path: Path) -> None:
    records = [
        make_record(
            "Apple Keyboard Migration Test",
            kind=EntryKind.SHORTCUT.value,
            shortcut="akmtest",
        ),
        make_record("akmtestword"),
    ]
    out = tmp_path / "PersonalDictionary.zip"
    result = gboard.write_gboard_zip(records, out, version=2)
    assert result.compatibility == gboard.COMPATIBILITY_REFERENCE_MATCH
    with zipfile.ZipFile(out) as handle:
        assert handle.namelist() == ["dictionary.txt"]
        content = handle.read("dictionary.txt").decode("utf-8")
    assert content == (
        "# Gboard Dictionary version:2\n"
        "# Gboard Dictionary format:shortcut\tword\tlanguage_tag\tpos_tag\n"
        "akmtest\tApple Keyboard Migration Test\t\t\n"
        "\takmtestword\t\t\n"
    )
    # Exact byte recovery, no BOM, LF only.
    assert not content.startswith("\ufeff")
    assert "\r" not in content


def test_writer_matches_supplied_reference_structure(tmp_path: Path) -> None:
    # A synthetic "reference" built independently in the native layout.
    reference = _write_archive(
        tmp_path / "reference.zip",
        ["refshort\trefphrase\t\t", "\trefword\t\t"],
    )
    ours = tmp_path / "ours.zip"
    gboard.write_gboard_zip(
        [make_record("zavonex phrase", shortcut="zvx"), make_record("morlavik")],
        ours,
        version=2,
    )
    result = gboard.validate_gboard_archive(ours, version=2, reference_path=reference)
    assert result.status == "valid"
    assert result.reference_match is True


def test_reference_match_detects_missing_headers(tmp_path: Path) -> None:
    reference = _write_archive(tmp_path / "reference.zip", ["\trefword\t\t"])
    headerless = _write_archive(tmp_path / "headerless.zip", ["\tword\t\t"], headers=())
    result = gboard.validate_gboard_archive(headerless, version=2, reference_path=reference)
    assert result.reference_match is False


def test_v2_shortcut_expands_to_word(tmp_path: Path) -> None:
    records = [make_record("zavonex phrase", kind=EntryKind.SHORTCUT.value, shortcut="zvx")]
    out = tmp_path / "PersonalDictionary.zip"
    gboard.write_gboard_zip(records, out, version=2)
    with zipfile.ZipFile(out) as handle:
        lines = handle.read("dictionary.txt").decode("utf-8").splitlines()
    data_rows = [ln for ln in lines if not ln.startswith("#")]
    assert data_rows == ["zvx\tzavonex phrase\t\t"]


def test_duplicates_deduplicated(tmp_path: Path) -> None:
    records = [make_record("zavonex"), make_record("zavonex")]
    out = tmp_path / "PersonalDictionary.zip"
    result = gboard.write_gboard_zip(records, out, version=2)
    assert result.row_count == 1


def test_parse_round_trip(tmp_path: Path) -> None:
    records = [make_record("zavonex"), make_record("モルラビク", target_locale="ja_JP")]
    out = tmp_path / "PersonalDictionary.zip"
    gboard.write_gboard_zip(records, out, version=2)
    with zipfile.ZipFile(out) as handle:
        parsed = gboard.parse_gboard_tsv(handle.read("dictionary.txt").decode("utf-8"))
    assert parsed.version == 2
    assert parsed.status == "valid"
    assert parsed.row_count == 2


def test_bom_is_rejected(tmp_path: Path) -> None:
    archive = tmp_path / "bom.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("dictionary.txt", b"\xef\xbb\xbf\tword\t\t\n")
    result = gboard.validate_gboard_archive(archive)
    assert result.status == "invalid"


def test_validate_rejects_unsafe_rows(tmp_path: Path) -> None:
    archive = make_gboard_zip(
        tmp_path / "bad.zip",
        [("", "tab\tinside", "")],
        extra_members=[("other.txt", "x")],
    )
    result = gboard.validate_gboard_archive(archive)
    assert result.status == "invalid"


def test_split_for_import() -> None:
    rows = [gboard.GboardRow("", f"word{i}", "", "") for i in range(5)]
    chunks = gboard.split_for_import(rows, 2)
    assert [len(chunk) for chunk in chunks] == [2, 2, 1]
