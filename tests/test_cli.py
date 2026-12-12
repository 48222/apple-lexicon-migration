"""End-to-end CLI integration tests on synthetic roots."""

from __future__ import annotations

import json
from pathlib import Path

from apple_keyboard_migration import fixtures
from apple_keyboard_migration.cli import main

from .conftest import INVENTED_WORDS


def _build_full_root(tmp_path: Path) -> Path:
    root = tmp_path / "root"
    (root / "LanguageModeling" / "en_US-dynamic.lm").mkdir(parents=True)
    (root / "LanguageModeling" / "en_US-dynamic.lm" / "dynamic-lexicon.dat").write_bytes(
        fixtures.build_dynamic_lexicon(INVENTED_WORDS)
    )
    (root / "LanguageModeling" / "en_US-dynamic.lm" / "Info.plist").write_bytes(
        b"<?xml version='1.0'?><plist><dict><key>A</key><integer>1</integer></dict></plist>"
    )
    (root / "Spelling").mkdir()
    (root / "Spelling" / "LocalDictionary").write_bytes(b"zavonex\nmorlavik\n")
    (root / "KeyboardServices").mkdir()
    fixtures.build_text_replacements_db(
        root / "KeyboardServices" / "TextReplacements.db",
        [("zavonex phrase", "zx")],
    )
    return root


def test_extract_export_validate_flow(capsys: object, tmp_path: Path) -> None:
    root = _build_full_root(tmp_path)
    private = tmp_path / "KeyboardMigration-private"
    review = private / "review"

    assert (
        main(
            ["extract", "--root", str(root), "--output", str(review), "--format", "all", "--dedupe"]
        )
        == 0
    )
    out = capsys.readouterr().out
    for word in INVENTED_WORDS:
        assert word not in out

    entries = (review / "entries.jsonl").read_text(encoding="utf-8")
    # Lexicon words (7) + LocalDictionary duplicates of zavonex/morlavik (deduped)
    # + one shortcut phrase = 8 unique records.
    assert len(entries.splitlines()) == 8

    archive = private / "PersonalDictionary.zip"
    assert (
        main(
            [
                "export",
                "--input",
                str(review / "entries.jsonl"),
                "--format",
                "gboard",
                "--gboard-version",
                "2",
                "--locale",
                "all",
                "--output",
                str(archive),
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert (
        main(
            [
                "validate",
                "--format",
                "gboard",
                "--file",
                str(archive),
                "--gboard-version",
                "2",
                "--json",
            ]
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "valid"
    assert payload["row_count"] == 8


def test_extract_blocks_on_unsupported_file_by_default(capsys: object, tmp_path: Path) -> None:
    root = _build_full_root(tmp_path)
    (root / "mystery.bin").write_bytes(b"\x00\x01mystery")
    private = tmp_path / "KeyboardMigration-private"
    review = private / "review"
    exit_code = main(["extract", "--root", str(root), "--output", str(review)])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "incomplete" in captured.err.lower()
    assert not (review / "entries.jsonl").exists()

    # Explicit research flag allows a partial, labelled review export.
    exit_code = main(
        ["extract", "--root", str(root), "--output", str(review), "--allow-partial", "--overwrite"]
    )
    assert exit_code == 1  # still reports partial status
    summary = json.loads((review / "summary.json").read_text(encoding="utf-8"))
    assert summary["complete"] is False
    assert summary["allow_partial"] is True


def test_snapshot_command(capsys: object, tmp_path: Path) -> None:
    root = _build_full_root(tmp_path)
    private = tmp_path / "KeyboardMigration-private"
    exit_code = main(["snapshot", "--root", str(root), "--output", str(private / "snap"), "--json"])
    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["failed"] == 0
    snapshot_lexicon = (
        private / "snap" / "LanguageModeling" / "en_US-dynamic.lm" / "dynamic-lexicon.dat"
    )
    assert snapshot_lexicon.is_file()


def test_research_binary_and_diff(capsys: object, tmp_path: Path) -> None:
    root = _build_full_root(tmp_path)
    lexicon = root / "LanguageModeling" / "en_US-dynamic.lm" / "dynamic-lexicon.dat"

    assert main(["research", "binary", "--file", str(lexicon), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["bytes"]["size"] == lexicon.stat().st_size

    snap_a = tmp_path / "a"
    snap_b = tmp_path / "b"
    snap_a.mkdir()
    snap_b.mkdir()
    (snap_a / "x.dat").write_bytes(b"one")
    (snap_b / "x.dat").write_bytes(b"two")
    (snap_b / "y.dat").write_bytes(b"new")
    assert (
        main(
            ["research", "diff", "--before", str(snap_a), "--after", str(snap_b), "--summary-only"]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "added=1" in out
    assert "changed=1" in out


def test_inspect_single_file(capsys: object, tmp_path: Path) -> None:
    lexicon = tmp_path / "dynamic-lexicon.dat"
    lexicon.write_bytes(fixtures.build_dynamic_lexicon(INVENTED_WORDS))
    assert main(["inspect", "--file", str(lexicon), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    source = payload["sources"][0]
    assert source["status"] == "parsed"
    assert source["parse_summary"]["record_count"] == len(INVENTED_WORDS)


def test_inspect_unsupported_file_exits_nonzero(capsys: object, tmp_path: Path) -> None:
    unknown = tmp_path / "mystery.bin"
    unknown.write_bytes(b"\x00\x01\x02\x03")
    assert main(["inspect", "--file", str(unknown), "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["sources"][0]["status"] == "unsupported"
