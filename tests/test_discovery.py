"""Discovery and snapshot tests using synthetic directory trees."""

from __future__ import annotations

import sqlite3
import sys
import zipfile
from pathlib import Path

import pytest

from apple_keyboard_migration import fixtures
from apple_keyboard_migration.discovery import (
    STATUS_EMPTY,
    STATUS_INACCESSIBLE,
    STATUS_MISSING,
    STATUS_PARSED,
    STATUS_RECOGNISED,
    STATUS_UNSUPPORTED,
    aggregate_counts,
    discover_macos,
    discover_root,
)
from apple_keyboard_migration.parsers.text_replacements import parse_text_replacements
from apple_keyboard_migration.snapshot import (
    RefuseOverwriteError,
    snapshot_source,
)

LOCALES = ("en_US", "de_DE", "ja_JP", "fr_FR", "zh_Hans")


def _build_macos_library(tmp_path: Path) -> Path:
    """Build a synthetic macOS library with several language models."""
    library = tmp_path / "Library"
    (library / "LanguageModeling").mkdir(parents=True)
    for locale in LOCALES:
        model_dir = library / "LanguageModeling" / f"{locale}-dynamic.lm"
        model_dir.mkdir()
        (model_dir / "dynamic-lexicon.dat").write_bytes(
            fixtures.build_dynamic_lexicon(["zavonex", "morlavik", "xylotest42"])
        )
        (model_dir / "Info.plist").write_bytes(
            b"<?xml version='1.0'?><plist><dict>"
            b"<key>CFBundleIdentifier</key><string>com.apple.LanguageModeling</string>"
            b"</dict></plist>"
        )
        (model_dir / "dynamic.dat").write_bytes(b"\x00\x01\x02research")
        (model_dir / "meta.dat").write_bytes(b"\x00\x01meta")
    # One intentionally empty lexicon.
    (library / "LanguageModeling" / "it_IT-dynamic.lm").mkdir()
    (library / "LanguageModeling" / "it_IT-dynamic.lm" / "dynamic-lexicon.dat").write_bytes(b"")
    # Spelling and keyboard services.
    (library / "Spelling").mkdir()
    (library / "Spelling" / "LocalDictionary").write_text("zavonex\nmorlavik\n", encoding="utf-8")
    (library / "KeyboardServices").mkdir()
    fixtures.build_text_replacements_db(
        library / "KeyboardServices" / "TextReplacements.db",
        [("zavonex phrase", "zx"), ("morlavik phrase", "ml")],
        wal_mode=True,
    )
    # iCloud baseline zip with documented member names.
    dictionaries = library / "Mobile Documents" / "com~apple~TextInput" / "Dictionaries"
    dictionaries.mkdir(parents=True)
    with zipfile.ZipFile(dictionaries / "Baseline.zip", "w") as archive:
        archive.writestr("metadata", b"plist-ish")
        archive.writestr("model", b"\x00\x01\x02")
        archive.writestr("gcmodel", b"\x00gcmodel")
        archive.writestr("storeFilenameToData", b"\x00\x01")
        archive.writestr("storeFilename", b"name")
    return library


def test_discover_root_finds_all_languages_and_relative_ids(tmp_path: Path) -> None:
    _build_macos_library(tmp_path)
    sources = discover_root(tmp_path / "Library" / "LanguageModeling")
    lexicon_sources = [s for s in sources if s.source_id.endswith("dynamic-lexicon.dat")]
    assert len(lexicon_sources) == len(LOCALES) + 1  # every language plus the empty one
    # Source ids are POSIX relative paths, never absolute personal paths.
    assert all("\\" not in s.source_id and not s.source_id.startswith("/") for s in sources)
    counts = aggregate_counts(sources)
    assert counts["recognised"] >= len(LOCALES)
    assert counts["empty"] == 1


def test_discover_macos_manifest(tmp_path: Path) -> None:
    _build_macos_library(tmp_path)
    sources = discover_macos(tmp_path)
    by_id = {source.source_id: source for source in sources}
    assert len(by_id["LanguageModeling/en_US-dynamic.lm/dynamic-lexicon.dat"].errors) == 0
    assert (
        by_id["LanguageModeling/en_US-dynamic.lm/dynamic-lexicon.dat"].status == STATUS_RECOGNISED
    )
    assert by_id["LanguageModeling/it_IT-dynamic.lm/dynamic-lexicon.dat"].status == STATUS_EMPTY
    # All language directories were scanned, not just en_US.
    for locale in LOCALES[1:]:
        assert f"LanguageModeling/{locale}-dynamic.lm/dynamic-lexicon.dat" in by_id
    # Fixed manifest entries exist with expected statuses.
    assert by_id["KeyboardServices/TextReplacements.db"].status == STATUS_RECOGNISED
    assert by_id["Spelling/LocalDictionary"].status == STATUS_RECOGNISED
    assert by_id["Spelling/dynamic-counts.dat"].status == STATUS_MISSING
    # The iCloud baseline archive is classified as a ZIP.
    icloud = [s for s in sources if s.source_id.endswith("Baseline.zip")]
    assert icloud and icloud[0].kind == "icloud-baseline-zip"


def test_discover_root_does_not_follow_symlinks(tmp_path: Path) -> None:
    inside = tmp_path / "inside"
    outside = tmp_path / "outside"
    inside.mkdir()
    outside.mkdir()
    (outside / "secret-lexicon.dat").write_bytes(fixtures.build_dynamic_lexicon(["qezblorp"]))
    (inside / "link").symlink_to(outside, target_is_directory=True)
    sources = discover_root(inside)
    assert sources == []


def test_discover_root_skips_symlinked_files(tmp_path: Path) -> None:
    inside = tmp_path / "inside"
    outside_file = tmp_path / "outside.dat"
    inside.mkdir()
    outside_file.write_bytes(fixtures.build_dynamic_lexicon(["qezblorp"]))
    (inside / "link.dat").symlink_to(outside_file)
    sources = discover_root(inside)
    assert sources == []


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_inaccessible_file_is_reported(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    denied = root / "denied.dat"
    denied.write_bytes(b"secret")
    denied.chmod(0o000)
    try:
        sources = discover_root(root)
        assert sources[0].status == STATUS_INACCESSIBLE
    finally:
        denied.chmod(0o644)


def test_unsupported_file_is_unsupported(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    (root / "unknown.bin").write_bytes(b"\x00\x01\x02\x03mystery")
    sources = discover_root(root)
    assert sources[0].status == STATUS_UNSUPPORTED


def test_snapshot_copies_identical_and_refuses_different(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    source = root / "lexicon.dat"
    source.write_bytes(fixtures.build_dynamic_lexicon(["zavonex"]))
    destination = tmp_path / "private" / "lexicon.dat"

    digest = snapshot_source(source, destination)
    assert destination.is_file()
    assert len(digest) == 64

    # Identical source: skipped, no error, no rewrite.
    snapshot_source(source, destination)

    # Different source: refused by default, allowed with overwrite.
    source.write_bytes(fixtures.build_dynamic_lexicon(["zavonex", "morlavik"]))
    with pytest.raises(RefuseOverwriteError):
        snapshot_source(source, destination)
    digest2 = snapshot_source(source, destination, allow_overwrite=True)
    assert digest2 != digest


def test_sqlite_snapshot_is_consistent_with_wal(tmp_path: Path) -> None:
    source = tmp_path / "TextReplacements.db"
    fixtures.build_text_replacements_db(source, [("zavonex phrase", "zx")], wal_mode=True)
    # Leave WAL data un-checkpointed and read through the backup API.
    destination = tmp_path / "private" / "TextReplacements.db"
    snapshot_source(source, destination)
    parsed = parse_text_replacements(destination)
    assert parsed.status == STATUS_PARSED
    assert parsed.entry_count == 1
    assert parsed.entries[0].phrase == "zavonex phrase"
    # The snapshot is a standalone database without sidecars.
    assert not Path(str(destination) + "-wal").exists()


def test_snapshot_refuses_missing_source(tmp_path: Path) -> None:
    from apple_keyboard_migration.snapshot import SnapshotError

    with pytest.raises(SnapshotError):
        snapshot_source(tmp_path / "does-not-exist.dat", tmp_path / "private" / "x.dat")


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_private_dir_has_owner_only_permissions(tmp_path: Path) -> None:
    from apple_keyboard_migration.snapshot import ensure_private_dir

    private = ensure_private_dir(tmp_path / "KeyboardMigration-private")
    mode = private.stat().st_mode & 0o777
    assert mode == 0o700
    source = tmp_path / "lexicon.dat"
    source.write_bytes(b"data")
    snapshot_source(source, private / "lexicon.dat")
    assert (private / "lexicon.dat").stat().st_mode & 0o777 == 0o600


def test_snapshot_sqlite_never_modifies_source(tmp_path: Path) -> None:
    source = tmp_path / "TextReplacements.db"
    fixtures.build_text_replacements_db(source, [("zavonex phrase", "zx")])
    before = source.read_bytes()
    destination = tmp_path / "private" / "TextReplacements.db"
    snapshot_source(source, destination)
    assert source.read_bytes() == before
    connection = sqlite3.connect(source)
    try:
        assert connection.execute("PRAGMA journal_mode").fetchone()[0] != "wal"
    finally:
        connection.close()
