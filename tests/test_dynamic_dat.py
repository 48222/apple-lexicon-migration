"""Header-only ``dynamic.dat`` parser tests (synthetic fixtures only).

The body grammar is unverified, so these tests intentionally assert only the
confirmed 24-byte header behaviour and the explicit "body unparsed" contract.
No real model data or vocabulary is used.
"""

from __future__ import annotations

import json
from pathlib import Path

from apple_keyboard_migration import fixtures
from apple_keyboard_migration.cli import main
from apple_keyboard_migration.discovery import (
    STATUS_RECOGNISED,
    discover_root,
)
from apple_keyboard_migration.extraction import extract_from_sources, source_class
from apple_keyboard_migration.parsers.dynamic_dat import (
    CONSTANT_AT_8,
    HEADER_LEN,
    MAGIC,
    STATUS_EMPTY,
    STATUS_INACCESSIBLE,
    STATUS_INVALID,
    STATUS_PARSED,
    parse_dynamic_dat,
    parse_dynamic_dat_file,
)


def test_synthetic_header_has_confirmed_byte_layout() -> None:
    data = fixtures.build_dynamic_dat(body=b"body", entry_count=4)
    assert len(data) == HEADER_LEN + 4
    assert data[:4] == MAGIC == b"\x04\x81\xab\xad"
    assert int.from_bytes(data[4:8], "little") == 0x40080500
    assert int.from_bytes(data[8:12], "little") == CONSTANT_AT_8
    assert int.from_bytes(data[12:16], "little") == len(data)
    assert int.from_bytes(data[16:20], "little") == 4
    assert int.from_bytes(data[20:24], "little") == 4


def test_empty_model_header() -> None:
    result = parse_dynamic_dat(fixtures.build_dynamic_dat())
    assert result.status == STATUS_EMPTY
    assert result.parsed is True
    assert result.empty is True
    assert result.issues == []
    assert result.header is not None
    summary = result.to_summary_dict()
    assert summary["entry_count"] == 0
    assert summary["body_bytes"] == 0
    assert summary["declared_size_matches"] is True
    assert summary["body_parsed"] is False


def test_populated_model_parses_header_only() -> None:
    body = b"invented-body-bytes"
    result = parse_dynamic_dat(fixtures.build_dynamic_dat(body=body, entry_count=3))
    assert result.status == STATUS_PARSED
    assert result.parsed is True
    assert result.empty is False
    assert result.header is not None
    summary = result.to_summary_dict()
    assert summary["entry_count"] == 3
    assert summary["body_bytes"] == len(body)
    assert summary["body_parsed"] is False
    assert summary["fields"] == {
        "magic": "confirmed",
        "version": "confirmed",
        "declared_size": "confirmed",
        "entry_count": "confirmed",
        "constant_at_8": "confirmed",
        "body": "unknown",
    }


def test_body_is_never_interpreted_or_leaked() -> None:
    marker = fixtures.DYNAMIC_DAT_BODY_MARKER
    result = parse_dynamic_dat(fixtures.build_dynamic_dat(body=marker, entry_count=9))
    serialised = repr(result.to_summary_dict())
    assert marker.decode("ascii") not in serialised
    assert "body_hex" not in serialised
    # The parser does not derive the declared count from the body.
    assert result.header is not None
    assert result.header.entry_count == 9
    assert result.header.size - HEADER_LEN == len(marker)


def test_short_header_is_invalid() -> None:
    result = parse_dynamic_dat(fixtures.build_dynamic_dat()[:20])
    assert result.status == STATUS_INVALID
    assert result.header is None
    assert any("shorter than" in issue for issue in result.issues)


def test_bad_magic_is_invalid() -> None:
    data = fixtures.build_dynamic_dat(magic=b"NOPE")
    result = parse_dynamic_dat(data)
    assert result.status == STATUS_INVALID
    assert result.header is None
    assert any("magic mismatch" in issue for issue in result.issues)


def test_declared_size_mismatch_is_invalid() -> None:
    data = fixtures.build_dynamic_dat(declared_size=999)
    result = parse_dynamic_dat(data)
    assert result.status == STATUS_INVALID
    assert result.header is not None
    assert result.header.declared_size == 999
    assert result.header.size == len(data)
    assert any("declared size" in issue for issue in result.issues)


def test_entry_count_fields_must_agree() -> None:
    data = fixtures.build_dynamic_dat(entry_count=3, count_duplicate=4)
    result = parse_dynamic_dat(data)
    assert result.status == STATUS_INVALID
    assert result.header is not None
    assert result.header.entry_count == 3
    assert any("count fields disagree" in issue for issue in result.issues)


def test_unexpected_version_is_invalid() -> None:
    result = parse_dynamic_dat(fixtures.build_dynamic_dat(version=1))
    assert result.status == STATUS_INVALID
    assert any("unexpected version" in issue for issue in result.issues)


def test_unexpected_constant_is_invalid() -> None:
    result = parse_dynamic_dat(fixtures.build_dynamic_dat(constant=0))
    assert result.status == STATUS_INVALID
    assert any("unexpected constant" in issue for issue in result.issues)


def test_parse_file_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "dynamic.dat"
    path.write_bytes(fixtures.build_dynamic_dat(body=b"x", entry_count=1))
    result = parse_dynamic_dat_file(path)
    assert result.status == STATUS_PARSED
    assert result.header is not None
    assert result.header.entry_count == 1


def test_missing_file_is_inaccessible(tmp_path: Path) -> None:
    result = parse_dynamic_dat_file(tmp_path / "does-not-exist.dat")
    assert result.status == STATUS_INACCESSIBLE
    assert result.parsed is False
    assert result.issues


def test_language_model_research_helper_delegates_header(tmp_path: Path) -> None:
    from apple_keyboard_migration.parsers.language_model import (
        inspect_language_model_file,
    )

    path = tmp_path / "dynamic.dat"
    path.write_bytes(fixtures.build_dynamic_dat(body=b"invented", entry_count=2))
    summary = inspect_language_model_file(path)
    assert summary["status"] == STATUS_PARSED
    assert summary["entry_count"] == 2
    assert summary["body_parsed"] is False


def test_discovery_recognises_dynamic_dat_as_research_target(tmp_path: Path) -> None:
    model_dir = tmp_path / "LanguageModeling" / "en_US-dynamic.lm"
    model_dir.mkdir(parents=True)
    (model_dir / "dynamic.dat").write_bytes(
        fixtures.build_dynamic_dat(body=b"invented", entry_count=2)
    )
    sources = discover_root(tmp_path / "LanguageModeling")
    assert len(sources) == 1
    source = sources[0]
    assert source.status == STATUS_RECOGNISED
    assert source.kind == "dynamic-dat"
    assert source.signature is not None
    assert source.signature["family"] == "dynamic-dat"
    assert source.research_target is True
    assert source.to_summary_dict()["research_target"] is True
    assert source.source_id == "en_US-dynamic.lm/dynamic.dat"


def test_extraction_skips_dynamic_dat_without_blocking(tmp_path: Path) -> None:
    model_dir = tmp_path / "LanguageModeling" / "en_US-dynamic.lm"
    model_dir.mkdir(parents=True)
    (model_dir / "dynamic.dat").write_bytes(fixtures.build_dynamic_dat(body=b"x"))
    sources = discover_root(tmp_path / "LanguageModeling")
    source = sources[0]
    assert source_class(source) == "research"
    result = extract_from_sources(sources)
    assert result.complete is True
    assert result.records == []
    assert result.skipped_sources[0]["source_id"] == source.source_id
    assert "research target" in result.skipped_sources[0]["reason"]


def test_cli_inspect_dynamic_dat_reports_header_only(capsys: object, tmp_path: Path) -> None:
    path = tmp_path / "dynamic.dat"
    marker = fixtures.DYNAMIC_DAT_BODY_MARKER
    path.write_bytes(fixtures.build_dynamic_dat(body=marker, entry_count=5))

    assert main(["inspect", "--file", str(path), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    source = payload["sources"][0]
    assert source["status"] == STATUS_RECOGNISED
    assert source["research_target"] is True
    assert source["signature"]["family"] == "dynamic-dat"
    summary = source["parse_summary"]
    assert summary["status"] == STATUS_PARSED
    assert summary["entry_count"] == 5
    assert summary["body_parsed"] is False
    assert summary["fields"]["body"] == "unknown"
    assert marker.decode("ascii") not in json.dumps(payload)
