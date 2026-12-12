"""Privacy regression tests: stdout and repository outputs stay structural.

These tests assert the CLI never prints recovered words and that private
vocabulary only lands in explicit private directories.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from apple_keyboard_migration import fixtures
from apple_keyboard_migration.cli import main
from apple_keyboard_migration.research.binary_inspect import describe_bytes

from .conftest import INVENTED_WORDS


def _build_root(tmp_path: Path) -> Path:
    root = tmp_path / "root"
    (root / "en_US-dynamic.lm").mkdir(parents=True)
    (root / "en_US-dynamic.lm" / "dynamic-lexicon.dat").write_bytes(
        fixtures.build_dynamic_lexicon(INVENTED_WORDS)
    )
    (root / "en_US-dynamic.lm" / "Info.plist").write_bytes(
        b"<?xml version='1.0'?><plist><dict>"
        b"<key>CFBundleIdentifier</key><string>x</string></dict></plist>"
    )
    return root


def _assert_no_words(output: str) -> None:
    for word in INVENTED_WORDS:
        assert word not in output


def test_discover_cli_never_prints_words(capsys: object, tmp_path: Path) -> None:
    root = _build_root(tmp_path)
    assert main(["discover", "--root", str(root)]) == 0
    captured = capsys.readouterr()
    _assert_no_words(captured.out)
    _assert_no_words(captured.err)


def test_inspect_cli_never_prints_words(capsys: object, tmp_path: Path) -> None:
    root = _build_root(tmp_path)
    assert main(["inspect", "--root", str(root)]) == 0
    captured = capsys.readouterr()
    _assert_no_words(captured.out)
    _assert_no_words(captured.err)


def test_inspect_json_never_prints_words(capsys: object, tmp_path: Path) -> None:
    root = _build_root(tmp_path)
    assert main(["inspect", "--root", str(root), "--json"]) == 0
    payload = capsys.readouterr().out
    _assert_no_words(payload)
    assert json.loads(payload)  # still valid JSON


def test_extract_writes_words_only_to_private_dir(capsys: object, tmp_path: Path) -> None:
    root = _build_root(tmp_path)
    private = tmp_path / "KeyboardMigration-private"
    exit_code = main(
        [
            "extract",
            "--root",
            str(root),
            "--output",
            str(private / "review"),
        ]
    )
    captured = capsys.readouterr()
    _assert_no_words(captured.out)
    _assert_no_words(captured.err)
    assert exit_code == 0

    # The private JSONL contains the words; the stdout does not.
    content = (private / "review" / "entries.jsonl").read_text(encoding="utf-8")
    assert all(word in content for word in INVENTED_WORDS)

    # Sidecar summary is structural only.
    summary = (private / "review" / "summary.json").read_text(encoding="utf-8")
    _assert_no_words(summary)


def test_export_cli_never_prints_words(capsys: object, tmp_path: Path) -> None:
    root = _build_root(tmp_path)
    private = tmp_path / "KeyboardMigration-private"
    assert (
        main(
            [
                "extract",
                "--root",
                str(root),
                "--output",
                str(private / "review"),
            ]
        )
        == 0
    )
    archive = private / "PersonalDictionary.zip"
    assert (
        main(
            [
                "export",
                "--input",
                str(private / "review" / "entries.jsonl"),
                "--format",
                "gboard",
                "--gboard-version",
                "1",
                "--locale",
                "all",
                "--output",
                str(archive),
            ]
        )
        == 0
    )
    captured = capsys.readouterr()
    _assert_no_words(captured.out)
    _assert_no_words(captured.err)
    with zipfile.ZipFile(archive) as handle:
        names = handle.namelist()
    assert names == ["dictionary.txt"]


def test_binary_inspection_never_dumps_contents(tmp_path: Path) -> None:
    data = fixtures.build_dynamic_lexicon(INVENTED_WORDS)
    report = describe_bytes(data)
    serialised = json.dumps(report)
    _assert_no_words(serialised)
    assert "bytes" in report
    assert "printable_runs" in report


def test_repository_has_no_private_output_directories() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    for private_dir in ("KeyboardMigration-private", "private"):
        assert not (repo_root / private_dir).exists()


def test_gitignore_excludes_private_directories() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    gitignore = (repo_root / ".gitignore").read_text(encoding="utf-8")
    assert "KeyboardMigration-private/" in gitignore
    assert "*.snapshot/" in gitignore
