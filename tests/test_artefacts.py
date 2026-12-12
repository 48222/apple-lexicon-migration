"""DynamicCounts, iCloud CDT and baseline tests (synthetic only)."""

from __future__ import annotations

import plistlib
import zipfile
from pathlib import Path

from apple_keyboard_migration.parsers.dynamic_counts import parse_dynamic_counts
from apple_keyboard_migration.parsers.icloud import (
    inspect_icloud_zip,
    parse_cdt_archive,
)


def test_dynamic_counts_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "dynamic-counts.dat"
    path.write_bytes(
        plistlib.dumps({"en_US": 1000, "de": 33, "total": 1033}, fmt=plistlib.FMT_BINARY)
    )
    result = parse_dynamic_counts(path)
    assert result.parsed
    assert result.total == 1033
    summary = result.to_summary_dict()
    assert summary["locale_count"] == 2
    assert summary["top_locales"][0] == {"locale": "en_US", "count": 1000}


def test_dynamic_counts_non_integer_skipped(tmp_path: Path) -> None:
    path = tmp_path / "dynamic-counts.dat"
    path.write_bytes(plistlib.dumps({"en_US": 5, "bad": "x"}, fmt=plistlib.FMT_BINARY))
    result = parse_dynamic_counts(path)
    assert result.parsed
    assert "bad" not in result.counters
    assert any("non-integer" in issue for issue in result.issues)


def test_dynamic_counts_invalid(tmp_path: Path) -> None:
    path = tmp_path / "dynamic-counts.dat"
    path.write_bytes(b"not a plist")
    assert parse_dynamic_counts(path).status == "invalid"


def _cdt(tmp_path: Path, payload: dict) -> Path:
    path = tmp_path / "x.1.cdt"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("contents", plistlib.dumps(payload, fmt=plistlib.FMT_BINARY))
    return path


def test_cdt_user_dictionary_entry(tmp_path: Path) -> None:
    path = _cdt(
        tmp_path,
        {
            "cdVersion": 849,
            "transactionNumber": 1,
            "entityNames": ["UserDictionaryEntry"],
            "peerIDs": ["peer1"],
            "inserted": {
                "0": {
                    "phrase": "zavonex phrase",
                    "shortcut": "zvx",
                    "timestamp": 1_600_000_000,
                    "auxIntValue1": 0,
                }
            },
            "deleted": {},
            "updated": {},
        },
    )
    result = parse_cdt_archive(path)
    assert result.parsed
    assert result.entity_names == ["UserDictionaryEntry"]
    assert result.inserted[0].phrase == "zavonex phrase"
    assert result.inserted[0].shortcut == "zvx"
    assert result.peer_count == 1
    assert result.carries_learned_vocabulary is False


def test_cdt_receipt_is_unsupported(tmp_path: Path) -> None:
    # Receipts hold date/kv, no contents member -> unsupported, not extracted.
    path = tmp_path / "receipt.0.cdt"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("date", b"\x00" * 8)
        archive.writestr("kv", b"mobile~X:1")
    result = parse_cdt_archive(path)
    assert result.status == "unsupported"


def test_cdt_missing_phrase_skipped(tmp_path: Path) -> None:
    path = _cdt(
        tmp_path,
        {"entityNames": ["UserDictionaryEntry"], "inserted": {"0": {"shortcut": "x"}}},
    )
    result = parse_cdt_archive(path)
    assert result.parsed
    assert result.inserted == []
    assert result.issues


def test_icloud_baseline_members(tmp_path: Path) -> None:
    archive = tmp_path / "baseline.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("metadata", plistlib.dumps({"a": 1}, fmt=plistlib.FMT_BINARY))
        handle.writestr("model", b"\x00\x01\x02")
        handle.writestr("gcmodel", plistlib.dumps({"b": 2}, fmt=plistlib.FMT_BINARY))
        handle.writestr("storeFilenameToData", plistlib.dumps({"c": 3}, fmt=plistlib.FMT_BINARY))
        handle.writestr("storeFilename", b"x")
    result = inspect_icloud_zip(archive)
    assert result.status == "parsed"
    assert result.member_count == 5
