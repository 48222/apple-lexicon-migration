import json
import struct
from pathlib import Path

import pytest

from apple_keyboard_migration.exporters import futo


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")


def _vocab(word: str, locale: str, usage: int) -> dict:
    return {"word": word, "locale": locale, "native": {"usageCount": usage}}


def _ngram(text: str, locale: str, count: int, score: float | None) -> dict:
    return {
        "ngram": text,
        "locale": locale,
        "token_count": count,
        "score_raw": "" if score is None else str(score),
    }


def test_encode_raw_probability_is_monotonic_and_bounded():
    values = [futo.encode_raw_probability(p) for p in (1.0, 0.5, 0.1, 0.001, 0.00001)]
    assert values == sorted(values, reverse=True)
    assert values[0] == 255
    assert all(0 <= value <= 255 for value in values)
    assert futo.encode_raw_probability(0) == 0
    assert futo.encode_raw_probability(-1) == 0


def test_ngram_weight_preserves_score_order():
    scores = [0.02, 0.1, 0.5, 1.0, 10.0, 100.0]
    weights = [futo.ngram_weight(score) for score in scores]
    assert weights == sorted(weights)
    assert len(set(weights)) == len(weights)


def test_unigram_weight_uses_canonical_quantiles():
    low = futo.unigram_weight_from_percentile(0.0)
    middle = futo.unigram_weight_from_percentile(0.5)
    high = futo.unigram_weight_from_percentile(1.0)
    assert low >= 1
    assert low <= middle <= high
    assert middle == 115
    assert high == 222


def test_text_rejection_rules():
    assert futo._text_rejection_reason("invented") is None
    assert futo._text_rejection_reason("") == "empty token"
    assert futo._text_rejection_reason("x" * 49).startswith("token exceeds")
    assert futo._text_rejection_reason("bad\x00token") == "token contains NUL"


def test_load_ngrams_rejects_token_count_mismatch(tmp_path: Path):
    path = tmp_path / "ngrams.jsonl"
    _write_jsonl(path, [_ngram("alpha beta", "xx", 1, 1.0)])
    with pytest.raises(futo.FutoExportError):
        futo.load_ngrams(path)


def test_build_locale_records_dedup_exclusions_and_support():
    vocabulary = [
        futo.VocabularyEntry("alpha", "xx", 3, 1),
        futo.VocabularyEntry("beta", "xx", 9, 2),
        futo.VocabularyEntry("alpha", "xx", 1, 3),
    ]
    rows = [
        futo.NgramRow("", (), "xx", 0, None, 4),
        futo.NgramRow("alpha beta", ("alpha", "beta"), "xx", 2, 4.0, 5),
        futo.NgramRow("alpha beta", ("alpha", "beta"), "xx", 2, 5.0, 6),
        futo.NgramRow("gamma delta", ("gamma", "delta"), "xx", 2, 2.0, 7),
        futo.NgramRow("a b c d e", ("a", "b", "c", "d", "e"), "xx", 5, 1.0, 8),
    ]
    unigrams, ngrams, expected, stats, quarantine = futo._build_locale_records(
        "xx", vocabulary, rows
    )
    assert set(unigrams) == {"alpha", "beta", "gamma", "delta"}
    assert unigrams["gamma"] == 1
    assert unigrams["delta"] == 1
    assert len(ngrams) == 2
    assert expected == {2: 2, 3: 0, 4: 0}
    assert stats.vocabulary_duplicates == 1
    assert stats.vocabulary_exported == 2
    assert stats.ngram_empty_rows == 1
    assert stats.ngram_five_plus_rows == 1
    assert stats.ngram_duplicates == 1
    assert stats.ngram_score_conflicts == 1
    assert stats.support_unigrams == 2
    assert {entry["reason"] for entry in quarantine} >= {
        "empty n-gram row",
        "order 5 exceeds FUTO maximum of 4",
    }


def test_native_record_format_roundtrip_shape(tmp_path: Path):
    path = tmp_path / "records.bin"
    futo.write_native_records(path, {"alpha": 7}, [(("beta", "gamma"), 200)])
    data = path.read_bytes()
    assert data.startswith(futo.RECORD_MAGIC)
    offset = len(futo.RECORD_MAGIC)
    record_type, probability, token_count = struct.unpack_from(">BBB", data, offset)
    assert (record_type, probability, token_count) == (1, 7, 1)
    offset += 3
    length = struct.unpack_from(">H", data, offset)[0]
    assert length == 5
    assert struct.unpack_from(">I", data, offset + 2)[0] == ord("a")


def test_missing_bridge_is_rejected(tmp_path: Path):
    vocabulary = tmp_path / "vocabulary.jsonl"
    ngrams = tmp_path / "ngrams.jsonl"
    _write_jsonl(vocabulary, [_vocab("alpha", "xx", 1)])
    _write_jsonl(ngrams, [])
    with pytest.raises(futo.FutoExportError, match="bridge"):
        futo.write_futo_export(
            vocabulary,
            ngrams,
            tmp_path / "out",
            bridge_path=tmp_path / "missing-bridge",
        )
