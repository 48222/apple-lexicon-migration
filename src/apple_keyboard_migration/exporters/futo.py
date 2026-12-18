"""FUTO Keyboard v4 dictionary exporter.

Generates one non-historical, non-decaying v4 dictionary archive per Apple
locale. The v4 container is written and validated by an external bridge built
from the pinned, compatible FUTO Keyboard native source. FUTO source is not
vendored in this repository.

Weights use the validated Apple-to-FUTO mapping:

* unigrams: Apple ``usageCount`` rank mapped to a canonical destination
  ``f``-value quantile table derived from FUTO's standard English dictionary;
* 2- to 4-grams: ``encode_raw_probability(score / (score + 700))``.

Original source files are never modified. Five-grams and every other
unrepresentable row are excluded and counted; they remain present in the source
extraction.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import os
import re
import shutil
import stat
import struct
import subprocess
import tempfile
import zipfile
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..snapshot import ensure_private_dir

FUTO_PINNED_COMMIT = "0e47cdaf7932c4899d0860d24c619167b791e92a"
FUTO_FORMAT_VERSION = 403
MAX_WORD_CODE_POINTS = 48
MAX_PROBABILITY = 255
NGRAM_SCORE_K = 700
PROBABILITY_SCALER = 8.58923700372
RECORD_MAGIC = b"FUTOV4IN1\n"
MANIFEST_NAME = "futo-v4-dictionary.json"
MANIFEST_FORMAT = "futo-v4-dictionary"
MANIFEST_VERSION = 1
MAX_HEADER_BYTES = 1024 * 1024
MAX_BODY_BYTES = 8 * 1024 * 1024

# Canonical destination f-value distribution (percentiles 0..100) derived from
# FUTO's standard English dictionary for the recovered Apple English word set.
CANONICAL_F_QUANTILES = (
    0,
    20,
    39,
    49,
    56,
    61,
    65,
    68,
    71,
    73,
    75,
    77,
    79,
    80,
    82,
    84,
    85,
    87,
    88,
    89,
    90,
    91,
    92,
    93,
    94,
    95,
    96,
    97,
    98,
    99,
    100,
    101,
    102,
    103,
    104,
    105,
    105,
    106,
    107,
    107,
    108,
    109,
    109,
    110,
    111,
    111,
    112,
    113,
    113,
    114,
    115,
    115,
    116,
    117,
    118,
    118,
    119,
    120,
    120,
    121,
    122,
    122,
    123,
    123,
    124,
    125,
    126,
    126,
    127,
    128,
    128,
    129,
    130,
    131,
    131,
    132,
    133,
    133,
    134,
    135,
    135,
    136,
    137,
    138,
    139,
    140,
    141,
    142,
    143,
    144,
    145,
    146,
    147,
    149,
    151,
    154,
    156,
    160,
    164,
    172,
    222,
)


class FutoExportError(Exception):
    """Raised when a safe, fully validated export cannot be produced."""


@dataclass(slots=True)
class VocabularyEntry:
    word: str
    locale: str
    usage_count: int
    source_index: int


@dataclass(slots=True)
class NgramRow:
    text: str
    tokens: tuple[str, ...]
    locale: str
    token_count: int
    score_raw: float | None
    source_index: int


@dataclass(slots=True)
class LocaleStats:
    locale: str
    vocabulary_rows: int = 0
    vocabulary_unique: int = 0
    vocabulary_exported: int = 0
    vocabulary_excluded: int = 0
    vocabulary_duplicates: int = 0
    ngram_rows: int = 0
    ngram_unique: int = 0
    ngram_exported: int = 0
    ngram_empty_rows: int = 0
    ngram_five_plus_rows: int = 0
    ngram_duplicates: int = 0
    ngram_score_conflicts: int = 0
    ngram_excluded: int = 0
    ngram_unigram_rows: int = 0
    order1_extra_unigrams: int = 0
    support_unigrams: int = 0
    unigrams_expected: int = 0
    bigrams_expected: int = 0
    trigrams_expected: int = 0
    quadgrams_expected: int = 0
    unigram_weight_min: int | None = None
    unigram_weight_max: int | None = None
    ngram_weight_min: dict[int, int] = field(default_factory=dict)
    ngram_weight_max: dict[int, int] = field(default_factory=dict)
    archive_path: str | None = None
    archive_sha256: str | None = None
    header_sha256: str | None = None
    body_sha256: str | None = None
    header_bytes: int = 0
    body_bytes: int = 0
    native_validation: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "locale": self.locale,
            "vocabulary_rows": self.vocabulary_rows,
            "vocabulary_unique": self.vocabulary_unique,
            "vocabulary_exported": self.vocabulary_exported,
            "vocabulary_excluded": self.vocabulary_excluded,
            "vocabulary_duplicates": self.vocabulary_duplicates,
            "ngram_rows": self.ngram_rows,
            "ngram_unique": self.ngram_unique,
            "ngram_exported": self.ngram_exported,
            "ngram_empty_rows": self.ngram_empty_rows,
            "ngram_five_plus_rows": self.ngram_five_plus_rows,
            "ngram_duplicates": self.ngram_duplicates,
            "ngram_score_conflicts": self.ngram_score_conflicts,
            "ngram_excluded": self.ngram_excluded,
            "ngram_unigram_rows": self.ngram_unigram_rows,
            "order1_extra_unigrams": self.order1_extra_unigrams,
            "support_unigrams": self.support_unigrams,
            "unigrams_expected": self.unigrams_expected,
            "bigrams_expected": self.bigrams_expected,
            "trigrams_expected": self.trigrams_expected,
            "quadgrams_expected": self.quadgrams_expected,
            "unigram_weight_min": self.unigram_weight_min,
            "unigram_weight_max": self.unigram_weight_max,
            "ngram_weight_min": {str(k): v for k, v in sorted(self.ngram_weight_min.items())},
            "ngram_weight_max": {str(k): v for k, v in sorted(self.ngram_weight_max.items())},
            "archive_path": self.archive_path,
            "archive_sha256": self.archive_sha256,
            "header_sha256": self.header_sha256,
            "body_sha256": self.body_sha256,
            "header_bytes": self.header_bytes,
            "body_bytes": self.body_bytes,
            "native_validation": self.native_validation,
        }


@dataclass(slots=True)
class FutoExportResult:
    output_dir: str
    bridge: str
    archives: list[str] = field(default_factory=list)
    totals: dict[str, Any] = field(default_factory=dict)
    locales: dict[str, LocaleStats] = field(default_factory=dict)
    validation_ok: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "output_dir": self.output_dir,
            "bridge": self.bridge,
            "archives": self.archives,
            "totals": self.totals,
            "locales": {k: v.to_dict() for k, v in sorted(self.locales.items())},
            "validation_ok": self.validation_ok,
        }


def encode_raw_probability(probability: float) -> int:
    """FUTO native raw-probability encoding, clamped to one byte."""
    if not math.isfinite(probability) or probability <= 0:
        return 0
    value = MAX_PROBABILITY + math.log2(probability) * PROBABILITY_SCALER
    return max(0, min(MAX_PROBABILITY, int(math.floor(value + 0.5))))


def ngram_weight(score: float, k: int = NGRAM_SCORE_K) -> int:
    """Monotonic saturating Apple score mapping used by the validated exporter."""
    if not math.isfinite(score) or score <= 0:
        raise ValueError("n-gram score must be a finite positive number")
    return encode_raw_probability(score / (score + k))


def unigram_weight_from_percentile(percentile: float) -> int:
    """Interpolate the canonical destination f-value distribution."""
    if not math.isfinite(percentile):
        raise ValueError("percentile must be finite")
    pct = min(1.0, max(0.0, percentile)) * 100.0
    low = int(math.floor(pct))
    high = int(math.ceil(pct))
    if low == high:
        value = float(CANONICAL_F_QUANTILES[low])
    else:
        fraction = pct - low
        value = (
            CANONICAL_F_QUANTILES[low] * (1.0 - fraction) + CANONICAL_F_QUANTILES[high] * fraction
        )
    return max(1, min(MAX_PROBABILITY, int(math.floor(value + 0.5))))


def _average_ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda index: values[index])
    ranks = [0.0] * len(values)
    index = 0
    while index < len(order):
        end = index
        while end + 1 < len(order) and values[order[end + 1]] == values[order[index]]:
            end += 1
        rank = (index + end) / 2.0 + 1.0
        for position in range(index, end + 1):
            ranks[order[position]] = rank
        index = end + 1
    return ranks


def _percentile_from_rank(rank: float, count: int) -> float:
    if count <= 1:
        return 0.5
    return (rank - 1.0) / (count - 1.0)


def _text_rejection_reason(text: str) -> str | None:
    if not text:
        return "empty token"
    if len(text) > MAX_WORD_CODE_POINTS:
        return f"token exceeds {MAX_WORD_CODE_POINTS} code points"
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return "token is not valid UTF-8"
    for char in text:
        code = ord(char)
        if code == 0:
            return "token contains NUL"
        if 0xD800 <= code <= 0xDFFF:
            return "token contains a surrogate code point"
    return None


def _valid_locale(locale: str) -> bool:
    return bool(locale) and all(
        char.isascii() and (char.isalnum() or char in "-_") for char in locale
    )


def _safe_locale(locale: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", locale)
    return cleaned or "unknown"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _private_file(path: Path) -> None:
    if os.name == "posix":
        with contextlib.suppress(OSError):
            path.chmod(stat.S_IRUSR | stat.S_IWUSR)


def _read_jsonl(path: Path) -> Iterable[tuple[int, dict[str, Any]]]:
    try:
        with open(path, encoding="utf-8") as handle:
            for lineno, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    payload = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise FutoExportError(f"{path}:{lineno}: invalid JSON: {exc}") from exc
                if not isinstance(payload, dict):
                    raise FutoExportError(f"{path}:{lineno}: JSON record is not an object")
                yield lineno, payload
    except OSError as exc:
        raise FutoExportError(f"cannot read {path}: {exc}") from exc


def load_vocabulary(path: Path) -> list[VocabularyEntry]:
    entries: list[VocabularyEntry] = []
    for lineno, payload in _read_jsonl(path):
        word = payload.get("word")
        locale = payload.get("locale")
        native = payload.get("native")
        if not isinstance(word, str) or not word:
            raise FutoExportError(f"{path}:{lineno}: missing or empty word")
        if not isinstance(locale, str) or not _valid_locale(locale):
            raise FutoExportError(f"{path}:{lineno}: missing or invalid locale")
        if not isinstance(native, dict) or "usageCount" not in native:
            raise FutoExportError(f"{path}:{lineno}: missing native.usageCount")
        try:
            usage_count = int(native["usageCount"])
        except (TypeError, ValueError) as exc:
            raise FutoExportError(f"{path}:{lineno}: usageCount is not an integer") from exc
        if usage_count < 0:
            raise FutoExportError(f"{path}:{lineno}: negative usageCount")
        entries.append(VocabularyEntry(word, locale, usage_count, lineno))
    return entries


def load_ngrams(path: Path) -> list[NgramRow]:
    rows: list[NgramRow] = []
    for lineno, payload in _read_jsonl(path):
        text = payload.get("ngram")
        locale = payload.get("locale")
        try:
            token_count = int(payload.get("token_count"))
        except (TypeError, ValueError) as exc:
            raise FutoExportError(f"{path}:{lineno}: token_count is not an integer") from exc
        if not isinstance(locale, str) or not _valid_locale(locale):
            raise FutoExportError(f"{path}:{lineno}: missing or invalid locale")
        if not isinstance(text, str):
            raise FutoExportError(f"{path}:{lineno}: ngram is not a string")
        tokens: tuple[str, ...] = tuple(text.split()) if text else ()
        if token_count == 0:
            if tokens:
                raise FutoExportError(f"{path}:{lineno}: token_count 0 has non-empty text")
        elif len(tokens) != token_count:
            raise FutoExportError(
                f"{path}:{lineno}: token_count {token_count} does not match {len(tokens)} tokens"
            )
        score: float | None = None
        if token_count >= 1:
            raw_score = payload.get("score_raw")
            try:
                score = float(raw_score)
            except (TypeError, ValueError):
                score = None
        rows.append(
            NgramRow(
                text=text,
                tokens=tokens,
                locale=locale,
                token_count=token_count,
                score_raw=score,
                source_index=lineno,
            )
        )
    return rows


def _record_bytes(record_type: int, probability: int, tokens: list[str]) -> bytes:
    if record_type not in (1, 2) or not 0 <= probability <= 255 or not 1 <= len(tokens) <= 4:
        raise FutoExportError("invalid native record")
    out = bytearray(struct.pack(">BBB", record_type, probability, len(tokens)))
    for token in tokens:
        code_points = [ord(char) for char in token]
        if not code_points or len(code_points) > MAX_WORD_CODE_POINTS:
            raise FutoExportError("invalid token length for native record")
        out += struct.pack(">H", len(code_points))
        for code_point in code_points:
            out += struct.pack(">I", code_point)
    return bytes(out)


def write_native_records(
    path: Path,
    unigrams: dict[str, int],
    ngrams: list[tuple[tuple[str, ...], int]],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(RECORD_MAGIC)
        for word in sorted(unigrams):
            handle.write(_record_bytes(1, unigrams[word], [word]))
        for tokens, probability in sorted(ngrams):
            handle.write(_record_bytes(2, probability, list(tokens)))
    _private_file(path)


def _parse_bridge_output(stdout: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in stdout.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        result[key.strip()] = value.strip()
    return result


def run_bridge(
    bridge: Path,
    command: str,
    dictionary_dir: Path,
    records_path: Path,
    locale: str | None = None,
) -> dict[str, str]:
    if not bridge.is_file():
        raise FutoExportError(f"FUTO bridge not found: {bridge}")
    args = [str(bridge), command, str(dictionary_dir)]
    if locale is not None:
        args.append(locale)
    args.append(str(records_path))
    try:
        completed = subprocess.run(
            args,
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
        )
    except OSError as exc:
        raise FutoExportError(f"cannot run FUTO bridge: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise FutoExportError("FUTO bridge timed out") from exc
    fields = _parse_bridge_output(completed.stdout)
    if completed.returncode != 0 or fields.get("status") != "ok":
        detail = (completed.stderr or completed.stdout or "").strip()
        raise FutoExportError(f"FUTO bridge {command} failed: {detail}")
    return fields


def _bridge_counts(fields: dict[str, str]) -> dict[str, int]:
    try:
        return {
            "format_version": int(fields["format_version"]),
            "has_historical_info": int(fields["has_historical_info"]),
            "uses_forgetting_curve": int(fields["uses_forgetting_curve"]),
            "unigrams": int(fields["unigrams"]),
            "bigrams": int(fields["bigrams"]),
            "trigrams": int(fields["trigrams"]),
            "quadgrams": int(fields["quadgrams"]),
            "unigram_missing": int(fields["unigram_missing"]),
            "unigram_mismatch": int(fields["unigram_mismatch"]),
            "bigram_missing": int(fields["bigram_missing"]),
            "bigram_mismatch": int(fields["bigram_mismatch"]),
            "trigram_missing": int(fields["trigram_missing"]),
            "trigram_mismatch": int(fields["trigram_mismatch"]),
            "quadgram_missing": int(fields["quadgram_missing"]),
            "quadgram_mismatch": int(fields["quadgram_mismatch"]),
        }
    except (KeyError, ValueError) as exc:
        raise FutoExportError("FUTO bridge returned malformed counts") from exc


def _check_bridge_validation(
    fields: dict[str, str],
    expected_unigrams: int,
    expected_ngrams: dict[int, int],
) -> dict[str, int]:
    counts = _bridge_counts(fields)
    expected = {
        "unigrams": expected_unigrams,
        "bigrams": expected_ngrams[2],
        "trigrams": expected_ngrams[3],
        "quadgrams": expected_ngrams[4],
    }
    for key, value in expected.items():
        if counts[key] != value:
            raise FutoExportError(f"native bridge count mismatch for {key}")
    for key in (
        "unigram_missing",
        "unigram_mismatch",
        "bigram_missing",
        "bigram_mismatch",
        "trigram_missing",
        "trigram_mismatch",
        "quadgram_missing",
        "quadgram_mismatch",
    ):
        if counts[key] != 0:
            raise FutoExportError(f"native validation failure: {key}={counts[key]}")
    if counts["format_version"] != FUTO_FORMAT_VERSION:
        raise FutoExportError(f"native format version is {counts['format_version']}")
    if counts["has_historical_info"] or counts["uses_forgetting_curve"]:
        raise FutoExportError("native dictionary has unexpected decay/history flags")
    return counts


def _build_locale_records(
    locale: str,
    vocabulary: list[VocabularyEntry],
    ngram_rows: list[NgramRow],
) -> tuple[
    dict[str, int],
    list[tuple[tuple[str, ...], int]],
    dict[int, int],
    LocaleStats,
    list[dict[str, Any]],
]:
    stats = LocaleStats(locale=locale)
    quarantine: list[dict[str, Any]] = []

    vocab_by_word: dict[str, VocabularyEntry] = {}
    for entry in vocabulary:
        stats.vocabulary_rows += 1
        existing = vocab_by_word.get(entry.word)
        if existing is not None:
            stats.vocabulary_duplicates += 1
            if entry.usage_count > existing.usage_count:
                vocab_by_word[entry.word] = entry
        else:
            vocab_by_word[entry.word] = entry

    valid_vocab: dict[str, VocabularyEntry] = {}
    for word, entry in vocab_by_word.items():
        reason = _text_rejection_reason(word)
        if reason:
            stats.vocabulary_excluded += 1
            quarantine.append(
                {
                    "kind": "vocabulary",
                    "locale": locale,
                    "text": word,
                    "reason": reason,
                    "source_index": entry.source_index,
                }
            )
        else:
            valid_vocab[word] = entry
    stats.vocabulary_unique = len(valid_vocab)
    stats.vocabulary_exported = len(valid_vocab)

    # Deduplicate n-gram rows by locale and exact token tuple. Conflicting
    # duplicate scores keep the maximum score and are reported.
    ngram_by_tokens: dict[tuple[str, ...], NgramRow] = {}
    order1_rows: dict[str, NgramRow] = {}
    for row in ngram_rows:
        stats.ngram_rows += 1
        if row.token_count == 0:
            stats.ngram_empty_rows += 1
            quarantine.append(
                {
                    "kind": "ngram",
                    "locale": locale,
                    "text": row.text,
                    "reason": "empty n-gram row",
                    "source_index": row.source_index,
                }
            )
            continue
        if row.token_count > 4:
            stats.ngram_five_plus_rows += 1
            quarantine.append(
                {
                    "kind": "ngram",
                    "locale": locale,
                    "text": row.text,
                    "reason": f"order {row.token_count} exceeds FUTO maximum of 4",
                    "source_index": row.source_index,
                }
            )
            continue
        if row.token_count == 1:
            stats.ngram_unigram_rows += 1
        existing = ngram_by_tokens.get(row.tokens)
        if existing is not None:
            stats.ngram_duplicates += 1
            old_score = existing.score_raw if existing.score_raw is not None else float("-inf")
            new_score = row.score_raw if row.score_raw is not None else float("-inf")
            if old_score != new_score:
                stats.ngram_score_conflicts += 1
            if new_score > old_score:
                ngram_by_tokens[row.tokens] = row
        else:
            ngram_by_tokens[row.tokens] = row
    stats.ngram_unique = len(ngram_by_tokens)
    order1_rows = {tokens[0]: row for tokens, row in ngram_by_tokens.items() if len(tokens) == 1}

    # Unigram weights: vocabulary usage rank -> canonical destination quantiles.
    words = sorted(valid_vocab)
    usage_ranks = _average_ranks([float(valid_vocab[word].usage_count) for word in words])
    unigrams: dict[str, int] = {}
    for word, rank in zip(words, usage_ranks, strict=True):
        percentile = _percentile_from_rank(rank, len(words))
        unigrams[word] = unigram_weight_from_percentile(percentile)

    # Order-1 rows without vocabulary usage use their Apple score rank.
    missing_order1 = sorted(word for word in order1_rows if word not in unigrams)
    stats.order1_extra_unigrams = len(missing_order1)
    if missing_order1:
        scores = [
            order1_rows[word].score_raw
            if order1_rows[word].score_raw is not None
            else float("-inf")
            for word in missing_order1
        ]
        score_ranks = _average_ranks(scores)
        for word, rank in zip(missing_order1, score_ranks, strict=True):
            percentile = _percentile_from_rank(rank, len(missing_order1))
            unigrams[word] = unigram_weight_from_percentile(percentile)

    exported_ngrams: list[tuple[tuple[str, ...], int]] = []
    expected_ngrams = {2: 0, 3: 0, 4: 0}
    support_tokens: set[str] = set()
    for tokens, row in sorted(ngram_by_tokens.items()):
        # Order-1 rows are unigram weights and are not written as n-grams.
        if len(tokens) == 1:
            continue
        if row.score_raw is None or not math.isfinite(row.score_raw) or row.score_raw <= 0:
            stats.ngram_excluded += 1
            quarantine.append(
                {
                    "kind": "ngram",
                    "locale": locale,
                    "text": row.text,
                    "reason": "missing or invalid positive score_raw",
                    "source_index": row.source_index,
                }
            )
            continue
        invalid_reason = None
        for token in tokens:
            invalid_reason = _text_rejection_reason(token)
            if invalid_reason:
                break
        if invalid_reason:
            stats.ngram_excluded += 1
            quarantine.append(
                {
                    "kind": "ngram",
                    "locale": locale,
                    "text": row.text,
                    "reason": invalid_reason,
                    "source_index": row.source_index,
                }
            )
            continue
        probability = ngram_weight(row.score_raw)
        exported_ngrams.append((tokens, probability))
        expected_ngrams[len(tokens)] += 1
        for token in tokens:
            if token not in unigrams:
                unigrams[token] = 1
                support_tokens.add(token)

    stats.support_unigrams = len(support_tokens)
    stats.unigrams_expected = len(unigrams)
    stats.bigrams_expected = expected_ngrams[2]
    stats.trigrams_expected = expected_ngrams[3]
    stats.quadgrams_expected = expected_ngrams[4]
    stats.ngram_exported = sum(expected_ngrams.values())
    if unigrams:
        values = list(unigrams.values())
        stats.unigram_weight_min = min(values)
        stats.unigram_weight_max = max(values)
    for order in (2, 3, 4):
        values = [probability for tokens, probability in exported_ngrams if len(tokens) == order]
        if values:
            stats.ngram_weight_min[order] = min(values)
            stats.ngram_weight_max[order] = max(values)
    return unigrams, exported_ngrams, expected_ngrams, stats, quarantine


def _write_archive(
    locale: str,
    dictionary_dir: Path,
    archive_path: Path,
    records_path: Path,
    stats: LocaleStats,
    bridge: Path,
) -> None:
    base_name = f"apple-personal-{_safe_locale(locale)}"
    header_path = dictionary_dir / f"{base_name}.header"
    body_path = dictionary_dir / f"{base_name}.body"
    header_bytes = header_path.read_bytes()
    body_bytes = body_path.read_bytes()
    if len(header_bytes) > MAX_HEADER_BYTES or len(body_bytes) > MAX_BODY_BYTES:
        raise FutoExportError(f"{locale}: native dictionary exceeds archive limits")
    header_sha = _sha256_bytes(header_bytes)
    body_sha = _sha256_bytes(body_bytes)
    manifest = {
        "format": MANIFEST_FORMAT,
        "manifest_version": MANIFEST_VERSION,
        "name": f"Apple personal ({locale})",
        "locale": locale,
        "header": header_path.name,
        "body": body_path.name,
        "sha256": {"header": header_sha, "body": body_sha},
        "exporter": {
            "tool": "apple-keyboard-migration",
            "futo_native_commit": FUTO_PINNED_COMMIT,
            "mapping": {
                "unigrams": "usage-rank-to-canonical-f-quantiles",
                "ngrams": f"encode_raw_probability(score/(score+{NGRAM_SCORE_K}))",
            },
            "counts": {
                "unigrams": stats.unigrams_expected,
                "bigrams": stats.bigrams_expected,
                "trigrams": stats.trigrams_expected,
                "quadgrams": stats.quadgrams_expected,
            },
        },
    }

    def add_member(archive: zipfile.ZipFile, name: str, data: bytes) -> None:
        info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o600 << 16
        archive.writestr(info, data)

    manifest_bytes = json.dumps(manifest, indent=2).encode("utf-8") + b"\n"
    with zipfile.ZipFile(archive_path, "w") as archive:
        add_member(archive, MANIFEST_NAME, manifest_bytes)
        add_member(archive, header_path.name, header_bytes)
        add_member(archive, body_path.name, body_bytes)
    _private_file(archive_path)

    # Validate the ZIP structure and hashes, then re-extract and run the native
    # decoder again so validation applies to the archive contents themselves.
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        expected_names = [MANIFEST_NAME, header_path.name, body_path.name]
        if sorted(names) != sorted(expected_names) or len(names) != len(set(names)):
            raise FutoExportError(f"{locale}: archive member set is invalid")
        if archive.read(MANIFEST_NAME) != manifest_bytes:
            raise FutoExportError(f"{locale}: archive manifest mismatch")
        if _sha256_bytes(archive.read(header_path.name)) != header_sha:
            raise FutoExportError(f"{locale}: archive header hash mismatch")
        if _sha256_bytes(archive.read(body_path.name)) != body_sha:
            raise FutoExportError(f"{locale}: archive body hash mismatch")
        verify_root = archive_path.parent / f".verify-{_safe_locale(locale)}"
        verify_dir = verify_root / base_name
        verify_dir.mkdir(parents=True, exist_ok=True)
        (verify_dir / header_path.name).write_bytes(archive.read(header_path.name))
        (verify_dir / body_path.name).write_bytes(archive.read(body_path.name))
    try:
        fields = run_bridge(bridge, "validate", verify_dir, records_path)
        _check_bridge_validation(
            fields,
            stats.unigrams_expected,
            {
                2: stats.bigrams_expected,
                3: stats.trigrams_expected,
                4: stats.quadgrams_expected,
            },
        )
        stats.native_validation = {
            **_bridge_counts(fields),
            "archive_revalidated": True,
            "missing": 0,
            "mismatch": 0,
        }
    finally:
        shutil.rmtree(verify_root, ignore_errors=True)

    stats.header_sha256 = header_sha
    stats.body_sha256 = body_sha
    stats.header_bytes = len(header_bytes)
    stats.body_bytes = len(body_bytes)
    stats.archive_sha256 = _sha256_file(archive_path)


def write_futo_export(
    vocabulary_path: str | Path,
    ngrams_path: str | Path,
    output_dir: str | Path,
    bridge_path: str | Path | None = None,
    locales: list[str] | None = None,
    allow_overwrite: bool = False,
) -> FutoExportResult:
    """Generate and validate one FUTO v4 archive per selected locale."""
    vocabulary_path = Path(vocabulary_path).expanduser()
    ngrams_path = Path(ngrams_path).expanduser()
    output_path = Path(output_dir).expanduser()
    bridge = Path(bridge_path or os.environ.get("AKM_FUTO_BRIDGE", "")).expanduser()
    if not vocabulary_path.is_file():
        raise FutoExportError(f"vocabulary file not found: {vocabulary_path}")
    if not ngrams_path.is_file():
        raise FutoExportError(f"ngrams file not found: {ngrams_path}")
    if not str(bridge) or not bridge.is_file():
        raise FutoExportError(
            "FUTO bridge not found; pass --bridge or set AKM_FUTO_BRIDGE. "
            "See tools/futo_v4_bridge/README.md"
        )
    if output_path.exists() and any(output_path.iterdir()) and not allow_overwrite:
        raise FutoExportError(f"output directory is not empty: {output_path}")
    output_path = ensure_private_dir(output_path)

    vocabulary = load_vocabulary(vocabulary_path)
    ngram_rows = load_ngrams(ngrams_path)
    all_locales = sorted(
        {entry.locale for entry in vocabulary} | {row.locale for row in ngram_rows}
    )
    if not all_locales:
        raise FutoExportError("no locales found in input data")
    if locales:
        requested = sorted(set(locales))
        missing = [locale for locale in requested if locale not in all_locales]
        if missing:
            raise FutoExportError(f"locales not present in source data: {missing}")
        selected = requested
    else:
        selected = all_locales

    work_parent = output_path.parent
    temp_dir = Path(tempfile.mkdtemp(prefix=".futo-v4-export-", dir=str(work_parent)))
    archives_temp = temp_dir / "archives"
    packages_dir = temp_dir / "packages"
    archives_temp.mkdir(parents=True)
    packages_dir.mkdir(parents=True)
    result = FutoExportResult(output_dir=str(output_path), bridge=str(bridge))
    quarantine: list[dict[str, Any]] = []
    try:
        vocabulary_by_locale: dict[str, list[VocabularyEntry]] = defaultdict(list)
        for entry in vocabulary:
            vocabulary_by_locale[entry.locale].append(entry)
        ngrams_by_locale: dict[str, list[NgramRow]] = defaultdict(list)
        for row in ngram_rows:
            ngrams_by_locale[row.locale].append(row)

        for locale in selected:
            unigrams, exported_ngrams, expected_ngrams, stats, locale_quarantine = (
                _build_locale_records(
                    locale,
                    vocabulary_by_locale.get(locale, []),
                    ngrams_by_locale.get(locale, []),
                )
            )
            if not unigrams:
                raise FutoExportError(f"{locale}: no representable unigrams")
            package_dir = packages_dir / locale
            dict_dir = package_dir / f"apple-personal-{_safe_locale(locale)}"
            dict_dir.mkdir(parents=True, exist_ok=True)
            records_path = temp_dir / f"{_safe_locale(locale)}.records"
            write_native_records(records_path, unigrams, exported_ngrams)
            create_fields = run_bridge(bridge, "create", dict_dir, records_path, locale)
            _check_bridge_validation(
                {
                    **create_fields,
                    "format_version": str(FUTO_FORMAT_VERSION),
                    "has_historical_info": "0",
                    "uses_forgetting_curve": "0",
                    "unigram_missing": "0",
                    "unigram_mismatch": "0",
                    "bigram_missing": "0",
                    "bigram_mismatch": "0",
                    "trigram_missing": "0",
                    "trigram_mismatch": "0",
                    "quadgram_missing": "0",
                    "quadgram_mismatch": "0",
                },
                stats.unigrams_expected,
                expected_ngrams,
            )
            validate_fields = run_bridge(bridge, "validate", dict_dir, records_path)
            _check_bridge_validation(validate_fields, stats.unigrams_expected, expected_ngrams)
            stats.native_validation = {
                **_bridge_counts(validate_fields),
                "archive_revalidated": False,
            }
            archive_temp = archives_temp / f"apple-personal-{_safe_locale(locale)}.v4.zip"
            _write_archive(locale, dict_dir, archive_temp, records_path, stats, bridge)
            stats.archive_path = str(output_path / archive_temp.name)
            result.archives.append(str(output_path / archive_temp.name))
            result.locales[locale] = stats
            quarantine.extend(locale_quarantine)

        # All locales validated. Move archives and reports into place.
        if allow_overwrite:
            for old in output_path.glob("apple-personal-*.v4.zip"):
                old.unlink()
            for name in ("summary.json", "quarantine.jsonl", "validation.json"):
                old = output_path / name
                if old.exists():
                    old.unlink()
        for archive in archives_temp.glob("*.v4.zip"):
            destination = output_path / archive.name
            if destination.exists():
                raise FutoExportError(f"refusing to overwrite existing archive: {destination}")
            shutil.move(str(archive), str(destination))
        totals = {
            "locales": len(result.locales),
            "vocabulary_rows": sum(s.vocabulary_rows for s in result.locales.values()),
            "vocabulary_unique": sum(s.vocabulary_unique for s in result.locales.values()),
            "unigrams_expected": sum(s.unigrams_expected for s in result.locales.values()),
            "bigrams_expected": sum(s.bigrams_expected for s in result.locales.values()),
            "trigrams_expected": sum(s.trigrams_expected for s in result.locales.values()),
            "quadgrams_expected": sum(s.quadgrams_expected for s in result.locales.values()),
            "ngram_exported": sum(s.ngram_exported for s in result.locales.values()),
            "ngram_five_plus_rows": sum(s.ngram_five_plus_rows for s in result.locales.values()),
            "ngram_empty_rows": sum(s.ngram_empty_rows for s in result.locales.values()),
            "ngram_duplicates": sum(s.ngram_duplicates for s in result.locales.values()),
            "ngram_score_conflicts": sum(s.ngram_score_conflicts for s in result.locales.values()),
            "ngram_excluded": sum(s.ngram_excluded for s in result.locales.values()),
            "ngram_unigram_rows": sum(s.ngram_unigram_rows for s in result.locales.values()),
            "order1_extra_unigrams": sum(s.order1_extra_unigrams for s in result.locales.values()),
            "support_unigrams": sum(s.support_unigrams for s in result.locales.values()),
        }
        result.totals = totals
        summary = {
            "format": "apple-keyboard-migration-futo-v4-export",
            "format_version": 1,
            "bridge": str(bridge),
            "futo_native_commit": FUTO_PINNED_COMMIT,
            "mapping": {
                "unigrams": "usage-rank-to-canonical-f-quantiles",
                "ngrams": f"encode_raw_probability(score/(score+{NGRAM_SCORE_K}))",
            },
            "totals": totals,
            "locales": {k: v.to_dict() for k, v in sorted(result.locales.items())},
        }
        summary_path = output_path / "summary.json"
        summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        _private_file(summary_path)
        quarantine_path = output_path / "quarantine.jsonl"
        with open(quarantine_path, "w", encoding="utf-8") as handle:
            for item in quarantine:
                handle.write(json.dumps(item, ensure_ascii=False) + "\n")
        _private_file(quarantine_path)
        validation_path = output_path / "validation.json"
        validation_path.write_text(
            json.dumps(
                {
                    "validation_ok": True,
                    "locales": {k: v.native_validation for k, v in sorted(result.locales.items())},
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        _private_file(validation_path)
        result.validation_ok = True
        return result
    except Exception:
        for archive in result.archives:
            with contextlib.suppress(OSError):
                Path(archive).unlink()
        raise
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
