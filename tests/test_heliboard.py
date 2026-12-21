"""HeliBoard exporter tests.

All vocabulary here is invented. These tests exercise the weight mapping,
bigram-support policy, quarantine behaviour and strict combined parser.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from apple_keyboard_migration.cli import main
from apple_keyboard_migration.exporters import heliboard


def _write_jsonl(path: Path, rows: list[dict[str, object]]) -> Path:
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )
    return path


def _vocab(word: str, locale: str, usage: int) -> dict[str, object]:
    return {
        "word": word,
        "locale": locale,
        "native": {"usageCount": usage},
    }


def _ngram(text: str, locale: str, token_count: int, score: str) -> dict[str, object]:
    return {
        "ngram": text,
        "locale": locale,
        "token_count": token_count,
        "score_raw": score,
    }


def _build_inputs(tmp_path: Path) -> tuple[Path, Path]:
    vocabulary = [
        _vocab("zavonex", "en", 100),
        _vocab("morlavik", "en", 10),
        _vocab("krrümpflün", "de", 5),
        _vocab("bad,word", "en", 3),
        _vocab("QEZBLORP", "en", 1),
    ]
    ngrams = [
        _ngram("zavonex morlavik", "en", 2, "10.0"),
        _ngram("zavonex xylotest42", "en", 2, "5.0"),
        _ngram("QEZBLORP zavonex", "en", 2, "2.0"),
        _ngram("zavonex bad,word", "en", 2, "1.0"),
        _ngram("zavonex morlavik xylotest42", "en", 3, "1.0"),
    ]
    return (
        _write_jsonl(tmp_path / "vocabulary.jsonl", vocabulary),
        _write_jsonl(tmp_path / "ngrams.jsonl", ngrams),
    )


def test_usage_weight_mapping_is_bounded_and_monotonic() -> None:
    weights = [heliboard.usage_count_to_weight(count, 1, 6198) for count in (1, 2, 10, 100, 6198)]
    assert weights[0] == 1
    assert weights[-1] == 255
    assert weights == sorted(weights)
    assert all(1 <= weight <= 255 for weight in weights)


def test_score_weight_mapping_is_bounded_and_monotonic() -> None:
    weights = [heliboard.score_to_weight(score, 0.01, 100.0) for score in (0.01, 0.1, 1, 10, 100)]
    assert weights[0] == 1
    assert weights[-1] == 255
    assert weights == sorted(weights)


def test_word_rejection_reasons() -> None:
    assert heliboard.word_rejection_reason("zavonex") is None
    assert "comma" in (heliboard.word_rejection_reason("bad,word") or "")
    assert "equals" in (heliboard.word_rejection_reason("bad=word") or "")
    assert "whitespace" in (heliboard.word_rejection_reason("bad word") or "")
    assert "empty" in (heliboard.word_rejection_reason("") or "")
    assert "exceeds" in (heliboard.word_rejection_reason("a" * 49) or "")


def test_export_preserves_unicode_and_quarantines_bad_rows(tmp_path: Path) -> None:
    vocabulary, ngrams = _build_inputs(tmp_path)
    result = heliboard.write_heliboard_export(
        vocabulary,
        ngrams,
        tmp_path / "out",
        include_support_words=True,
    )
    assert result.validation_ok
    assert result.totals["vocabulary_records"] == 5
    assert result.totals["vocabulary_exported"] == 4
    assert result.totals["vocabulary_quarantined"] == 1
    assert result.totals["support_words_added"] == 1
    assert result.totals["bigrams_requiring_support_words"] == 1
    assert result.totals["bigram_rows"] == 4
    assert result.totals["bigrams_exported"] == 3
    assert result.totals["bigrams_quarantined"] == 1
    assert result.totals["higher_order_ngram_rows"] == 1
    assert result.totals["quarantine_records"] == 2

    out = tmp_path / "out"
    en_combined = out / "combined" / "apple_personal_en.combined"
    de_combined = out / "combined" / "apple_personal_de.combined"
    en_parsed = heliboard.parse_combined_file(
        en_combined, expected_locale="en", expected_type="apple_personal"
    )
    assert en_parsed["word_count"] == 4
    assert en_parsed["bigram_count"] == 3
    assert "krrümpflün" in de_combined.read_text(encoding="utf-8")
    assert "bad,word" not in en_combined.read_text(encoding="utf-8")

    quarantine = (out / "quarantine.jsonl").read_text(encoding="utf-8")
    assert "bad,word" in quarantine
    assert "zavonex bad,word" in quarantine
    assert "zavonex morlavik xylotest42" not in quarantine

    support = (out / "support_words.jsonl").read_text(encoding="utf-8")
    assert "xylotest42" in support

    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["totals"]["bigrams_exported"] == 3
    assert manifest["totals"]["not_representable_ngram_rows"] == 1
    assert manifest["weight_mapping"]["usage"]["min_count"] == 1
    assert manifest["weight_mapping"]["usage"]["max_count"] == 100


def test_no_support_words_quarantines_missing_ngram_words(tmp_path: Path) -> None:
    vocabulary, ngrams = _build_inputs(tmp_path)
    result = heliboard.write_heliboard_export(
        vocabulary,
        ngrams,
        tmp_path / "out-nosupport",
        include_support_words=False,
    )
    assert result.totals["support_words_added"] == 0
    assert result.totals["bigrams_exported"] == 2
    assert result.totals["bigrams_quarantined"] == 2
    quarantine = (tmp_path / "out-nosupport" / "quarantine.jsonl").read_text(encoding="utf-8")
    assert "xylotest42" in quarantine


def test_duplicate_words_and_bigrams_are_counted(tmp_path: Path) -> None:
    vocabulary = [
        _vocab("zavonex", "en", 5),
        _vocab("zavonex", "en", 20),
        _vocab("morlavik", "en", 1),
    ]
    ngrams = [
        _ngram("zavonex morlavik", "en", 2, "1.0"),
        _ngram("zavonex morlavik", "en", 2, "9.0"),
    ]
    vocabulary_path = _write_jsonl(tmp_path / "vocabulary.jsonl", vocabulary)
    ngrams_path = _write_jsonl(tmp_path / "ngrams.jsonl", ngrams)
    result = heliboard.write_heliboard_export(vocabulary_path, ngrams_path, tmp_path / "out-dup")
    assert result.totals["vocabulary_unique"] == 2
    assert result.totals["vocabulary_duplicates_collapsed"] == 1
    assert result.totals["bigram_unique"] == 1
    assert result.totals["bigram_duplicates_collapsed"] == 1
    parsed = heliboard.parse_combined_file(
        tmp_path / "out-dup" / "combined" / "apple_personal_en.combined"
    )
    assert parsed["word_count"] == 2
    assert parsed["bigram_count"] == 1


def test_overwrite_is_refused(tmp_path: Path) -> None:
    vocabulary, ngrams = _build_inputs(tmp_path)
    heliboard.write_heliboard_export(vocabulary, ngrams, tmp_path / "out")
    with pytest.raises(heliboard.HeliBoardExportError, match="refusing to overwrite"):
        heliboard.write_heliboard_export(vocabulary, ngrams, tmp_path / "out")


def test_parser_rejects_missing_bigram_target(tmp_path: Path) -> None:
    path = tmp_path / "broken.combined"
    path.write_text(
        "dictionary=apple_personal:en,locale=en,description=x,date=0,version=1\n"
        " word=zavonex,f=10\n"
        "  bigram=missing,f=5\n",
        encoding="utf-8",
        newline="\n",
    )
    with pytest.raises(heliboard.HeliBoardExportError, match="no word definition"):
        heliboard.parse_combined_file(path)


def test_reserved_dictionary_type_is_rejected(tmp_path: Path) -> None:
    vocabulary, ngrams = _build_inputs(tmp_path)
    with pytest.raises(heliboard.HeliBoardExportError, match="reserved"):
        heliboard.write_heliboard_export(
            vocabulary, ngrams, tmp_path / "out-main", dictionary_type="main"
        )


def test_cli_export_and_validate(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    vocabulary, ngrams = _build_inputs(tmp_path)
    out = tmp_path / "cli-out"
    code = main(
        [
            "export-heliboard",
            "--vocabulary",
            str(vocabulary),
            "--ngrams",
            str(ngrams),
            "--output",
            str(out),
            "--json",
        ]
    )
    assert code == 0
    assert (out / "manifest.json").is_file()
    code = main(["validate-heliboard", "--dir", str(out), "--json"])
    assert code == 0
    captured = capsys.readouterr()
    assert "status" in captured.out


def test_bigram_delta_roundtrip_uses_target_unigram_reference() -> None:
    for target_weight in (1, 10, 50, 100, 200):
        for desired_delta in range(16):
            frequency = heliboard.bigram_frequency_for_delta(target_weight, desired_delta)
            assert heliboard.bigram_encoded_delta(target_weight, frequency) == desired_delta
    # At the top of the scale there is no room for a positive delta.
    assert heliboard.bigram_encoded_delta(254, 255) == 0
    assert heliboard.bigram_encoded_delta(255, 255) == 0


def test_bigram_decode_formula_matches_aosp_reconstruction() -> None:
    target_weight = 100
    step = (255 - target_weight) / 16.5
    for delta in range(16):
        assert heliboard.bigram_decode_probability(target_weight, delta) == int(
            target_weight + (delta + 1) * step
        )


def test_context_rank_mapping_mode_keeps_associations(tmp_path: Path) -> None:
    vocabulary, ngrams = _build_inputs(tmp_path)
    result = heliboard.write_heliboard_export(
        vocabulary,
        ngrams,
        tmp_path / "out-rank",
        bigram_mapping=heliboard.BIGRAM_MAPPING_CONTEXT_RANK,
    )
    assert result.totals["bigrams_exported"] == 3
    manifest = json.loads((tmp_path / "out-rank" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["weight_mapping"]["bigram"]["mode"] == "context-rank"
    assert manifest["weight_mapping"]["bigram"]["delta_reference"] == "target unigram weight"
    assert manifest["totals"]["bigram_delta_zero_count"] < manifest["totals"]["bigrams_exported"]
