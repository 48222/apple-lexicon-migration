"""Controlled-experiment helper tests (synthetic home)."""

from __future__ import annotations

from pathlib import Path

from apple_keyboard_migration import fixtures
from apple_keyboard_migration.research import experiment as exp


def _home_with_lexicon(tmp_path: Path, words: list[str]) -> Path:
    home = tmp_path / "home"
    lm = home / "Library" / "LanguageModeling" / "en-dynamic.lm"
    lm.mkdir(parents=True)
    (lm / "dynamic-lexicon.dat").write_bytes(fixtures.build_dynamic_lexicon(words))
    return home


def test_capture_and_diff_detects_added_marker(tmp_path: Path) -> None:
    home = _home_with_lexicon(tmp_path, ["zavonex", "morlavik"])
    before = exp.capture_lexicon_snapshot(home)
    sid = next(iter(before))
    lexicon = home / "Library" / "LanguageModeling" / "en-dynamic.lm" / "dynamic-lexicon.dat"
    lexicon.write_bytes(lexicon.read_bytes() + fixtures.build_record("markerzzz", index=5))
    after = exp.capture_lexicon_snapshot(home)
    report = exp.diff_snapshots(before, after, ["markerzzz"])
    entry = report["sources"][sid]
    assert entry["added"] == 1
    assert entry["removed"] == 0
    assert entry["markers_seen_added"] == ["markerzzz"]


def test_diff_reports_count_field_changes(tmp_path: Path) -> None:
    home = _home_with_lexicon(tmp_path, ["zavonex"])
    before = exp.capture_lexicon_snapshot(home)
    sid = next(iter(before))
    lexicon = home / "Library" / "LanguageModeling" / "en-dynamic.lm" / "dynamic-lexicon.dat"
    # Rewrite the same word with a different count value.
    record = fixtures.build_record("zavonex", index=0, count=99)
    lexicon.write_bytes(fixtures.HEADER_SIGNATURE + (2).to_bytes(4, "big") + record)
    after = exp.capture_lexicon_snapshot(home)
    report = exp.diff_snapshots(before, after, ["zavonex"])
    assert report["sources"][sid]["metadata_changes"]["count_field_changes"] == 1


def test_instructions_do_not_recommend_terminal_typing() -> None:
    text = exp.instruction_text(exp.available_scenarios()[0])
    assert "Do NOT type into Terminal" in text
    assert "Native" in text or "native" in text


def test_scenarios_have_unique_markers() -> None:
    scenarios = exp.available_scenarios()
    assert {s.name for s in scenarios} == {
        "repeated_usage",
        "capitalisation",
        "multilingual",
    }
    for scenario in scenarios:
        assert scenario.markers


def test_diff_marks_vanished_source(tmp_path: Path) -> None:
    home = _home_with_lexicon(tmp_path, ["zavonex"])
    before = exp.capture_lexicon_snapshot(home)
    lexicon = home / "Library" / "LanguageModeling" / "en-dynamic.lm" / "dynamic-lexicon.dat"
    lexicon.write_bytes(b"")
    after = exp.capture_lexicon_snapshot(home)
    report = exp.diff_snapshots(before, after, [])
    entry = next(iter(report["sources"].values()))
    assert entry["appeared_or_vanished"] is True
