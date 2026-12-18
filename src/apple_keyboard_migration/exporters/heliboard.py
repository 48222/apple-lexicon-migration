"""HeliBoard combined-wordlist exporter.

This writer emits one additive ``apple_personal`` dictionary per Apple source
locale. It uses HeliBoard's directly supported ``.combined`` grammar:

    dictionary=<type>:<locale>,locale=<locale>,description=...,date=0,version=1
     word=<word>,f=<1..255>
      bigram=<next-word>,f=<1..255>

Weights are **relative ranks derived from Apple usage counts**, not Apple
probabilities. Bigrams use a separate relative score mapping and are then
quantised by HeliBoard's 4-bit bigram delta at import time.

All unrepresentable rows are written to a private quarantine JSONL rather than
silently dropped. Higher-order n-grams remain untouched in the source dataset
and are counted in the manifest; they are not representable in a custom AOSP
dictionary.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import os
import re
import stat
import subprocess
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..snapshot import ensure_private_dir

DEFAULT_DICTIONARY_TYPE = "apple_personal"
DEFAULT_DESCRIPTION = "Apple recovered personal vocabulary"
MAX_WORD_LENGTH_UTF16 = 48
WEIGHT_MIN = 1
WEIGHT_MAX = 255
RESERVED_TYPES = frozenset({"main", "user", "history", "contacts", "email", "emoji"})
BIGRAM_MAPPING_GLOBAL = "global"
BIGRAM_MAPPING_CONTEXT_RANK = "context-rank"
DEFAULT_BIGRAM_RANK_EXPONENT = 0.26
MEMBER_HEADER_VERSION = 1


class HeliBoardExportError(Exception):
    """Raised when the source or destination cannot produce a safe export."""


@dataclass(slots=True)
class VocabularyEntry:
    word: str
    locale: str
    usage_count: int
    source_index: int


@dataclass(slots=True)
class NgramEntry:
    ngram: str
    locale: str
    token_count: int
    score_raw: float | None
    source_index: int


@dataclass(slots=True)
class WordEntry:
    word: str
    locale: str
    usage_count: int
    weight: int
    native: bool
    support_occurrences: int = 0


@dataclass(slots=True)
class QuarantineEntry:
    kind: str
    locale: str
    text: str
    reason: str
    source_index: int
    usage_count: int | None = None
    score_raw: float | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "kind": self.kind,
            "locale": self.locale,
            "text": self.text,
            "reason": self.reason,
            "source_index": self.source_index,
        }
        if self.usage_count is not None:
            payload["usage_count"] = self.usage_count
        if self.score_raw is not None:
            payload["score_raw"] = self.score_raw
        return payload


@dataclass(slots=True)
class LocaleStats:
    locale: str
    native_records: int = 0
    native_unique: int = 0
    native_exported: int = 0
    native_quarantined: int = 0
    support_words: int = 0
    support_bigrams: int = 0
    words_exported: int = 0
    bigram_rows: int = 0
    bigram_unique: int = 0
    bigrams_exported: int = 0
    bigrams_quarantined: int = 0
    bigram_duplicates: int = 0
    unigram_ngram_rows: int = 0
    higher_order_ngram_rows: int = 0
    empty_ngram_rows: int = 0
    word_weight_min: int | None = None
    word_weight_max: int | None = None
    bigram_weight_min: int | None = None
    bigram_weight_max: int | None = None
    combined_path: str | None = None
    dict_path: str | None = None
    combined_sha256: str | None = None
    dict_sha256: str | None = None
    combined_validation: dict[str, Any] | None = None
    dict_validation: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "locale": self.locale,
            "native_records": self.native_records,
            "native_unique": self.native_unique,
            "native_exported": self.native_exported,
            "native_quarantined": self.native_quarantined,
            "support_words": self.support_words,
            "support_bigrams": self.support_bigrams,
            "words_exported": self.words_exported,
            "bigram_rows": self.bigram_rows,
            "bigram_unique": self.bigram_unique,
            "bigrams_exported": self.bigrams_exported,
            "bigrams_quarantined": self.bigrams_quarantined,
            "bigram_duplicates": self.bigram_duplicates,
            "unigram_ngram_rows": self.unigram_ngram_rows,
            "higher_order_ngram_rows": self.higher_order_ngram_rows,
            "empty_ngram_rows": self.empty_ngram_rows,
            "word_weight_min": self.word_weight_min,
            "word_weight_max": self.word_weight_max,
            "bigram_weight_min": self.bigram_weight_min,
            "bigram_weight_max": self.bigram_weight_max,
            "combined_path": self.combined_path,
            "dict_path": self.dict_path,
            "combined_sha256": self.combined_sha256,
            "dict_sha256": self.dict_sha256,
            "combined_validation": self.combined_validation,
            "dict_validation": self.dict_validation,
        }


@dataclass(slots=True)
class HeliBoardExportResult:
    output_dir: str
    dictionary_type: str
    manifest_path: str
    combined_files: list[str] = field(default_factory=list)
    dict_files: list[str] = field(default_factory=list)
    quarantine_path: str = ""
    support_words_path: str = ""
    totals: dict[str, Any] = field(default_factory=dict)
    locales: dict[str, LocaleStats] = field(default_factory=dict)
    validation_ok: bool = True
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "output_dir": self.output_dir,
            "dictionary_type": self.dictionary_type,
            "manifest_path": self.manifest_path,
            "combined_files": self.combined_files,
            "dict_files": self.dict_files,
            "quarantine_path": self.quarantine_path,
            "support_words_path": self.support_words_path,
            "totals": self.totals,
            "locales": {key: value.to_dict() for key, value in sorted(self.locales.items())},
            "validation_ok": self.validation_ok,
            "issues": self.issues,
        }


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


def _half_up(value: float) -> int:
    return int(math.floor(value + 0.5))


def _bounded_weight(value: float) -> int:
    return max(WEIGHT_MIN, min(WEIGHT_MAX, _half_up(value)))


def usage_count_to_weight(count: int, min_count: int, max_count: int) -> int:
    """Map a native usage count to a relative 1..255 HeliBoard weight.

    The mapping is a monotonic log-count rank over the observed range. It is
    deliberately **not** a probability calibration. The minimum observed count
    maps to 1 and the maximum to 255.
    """
    if count < 0:
        raise ValueError("usage count must not be negative")
    if max_count <= min_count:
        return WEIGHT_MAX
    numerator = math.log1p(count) - math.log1p(min_count)
    denominator = math.log1p(max_count) - math.log1p(min_count)
    if denominator <= 0:
        return WEIGHT_MAX
    return _bounded_weight(WEIGHT_MIN + (WEIGHT_MAX - WEIGHT_MIN) * numerator / denominator)


def score_to_weight(score: float, min_score: float, max_score: float) -> int:
    """Map a raw Apple n-gram score to a relative 1..255 bigram weight.

    Apple's ``score_raw`` is not a confirmed probability. This is a monotonic
    log-score rank over the observed range, used only to order bigram
    associations. HeliBoard reduces it further to a 4-bit delta at import.
    """
    if not math.isfinite(score) or score <= 0:
        raise ValueError("score must be a finite positive number")
    if max_score <= min_score:
        return WEIGHT_MAX
    numerator = math.log1p(score) - math.log1p(min_score)
    denominator = math.log1p(max_score) - math.log1p(min_score)
    if denominator <= 0:
        return WEIGHT_MAX
    return _bounded_weight(WEIGHT_MIN + (WEIGHT_MAX - WEIGHT_MIN) * numerator / denominator)


def bigram_step_size(target_unigram_weight: int) -> float:
    """AOSP v2 bigram step size for one target unigram probability."""
    return (WEIGHT_MAX - target_unigram_weight) / 16.5


def bigram_decode_probability(target_unigram_weight: int, delta: int) -> int:
    """AOSP v2/native reconstruction: target unigram + (delta + 1) * step."""
    step = bigram_step_size(target_unigram_weight)
    return int(target_unigram_weight + (delta + 1) * step)


def bigram_encoded_delta(target_unigram_weight: int, bigram_frequency: int) -> int:
    """Reproduce BinaryDictEncoderUtils.makeBigramFlags/getBigramFrequencyDiff.

    The reference unigram is the **target** word's weight, matching
    Ver2DictEncoder.writeBigrams and the native decoder.
    """
    if target_unigram_weight >= WEIGHT_MAX:
        return 0
    step = bigram_step_size(target_unigram_weight)
    first_step_start = 1 + target_unigram_weight + step / 2.0
    if bigram_frequency <= target_unigram_weight:
        return 0
    discretized = int((bigram_frequency - first_step_start) / step)
    return max(0, min(15, discretized))


def bigram_frequency_for_delta(target_unigram_weight: int, desired_delta: int) -> int:
    """Choose the combined-format bigram f that encodes ``desired_delta``."""
    if desired_delta <= 0 or target_unigram_weight >= WEIGHT_MAX:
        return max(WEIGHT_MIN, min(WEIGHT_MAX, target_unigram_weight))
    step = bigram_step_size(target_unigram_weight)
    first_step_start = 1 + target_unigram_weight + step / 2.0
    # Aim for the middle of the desired bucket so Java/Python float rounding
    # at the boundary cannot move the encoder into the adjacent bucket.
    target = first_step_start + (desired_delta + 0.5) * step
    low = max(WEIGHT_MIN, int(math.floor(target)) - 2)
    high = min(WEIGHT_MAX, int(math.ceil(target)) + 2)
    candidates = [
        candidate
        for candidate in range(low, high + 1)
        if bigram_encoded_delta(target_unigram_weight, candidate) == desired_delta
    ]
    if candidates:
        return min(candidates, key=lambda candidate: abs(candidate - target))
    return WEIGHT_MAX


def context_rank_bigram_frequency(
    target_unigram_weight: int, desired_probability: float
) -> int:
    """Pick the achievable delta whose decoded probability is closest to the target."""
    best_delta = min(
        range(16),
        key=lambda delta: (
            abs(bigram_decode_probability(target_unigram_weight, delta) - desired_probability),
            delta,
        ),
    )
    return bigram_frequency_for_delta(target_unigram_weight, best_delta)


def utf16_length(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def word_rejection_reason(word: str) -> str | None:
    """Return why a literal word cannot be written to a combined dictionary."""
    if not isinstance(word, str) or word == "":
        return "empty word"
    if word.strip() != word:
        return "leading or trailing whitespace"
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in word):
        return "control character or newline/tab"
    if "," in word:
        return "comma is the combined-format field separator"
    if "=" in word:
        return "equals sign is the combined-format key/value separator"
    if any(char.isspace() for char in word):
        return "whitespace inside a single dictionary word"
    if utf16_length(word) > MAX_WORD_LENGTH_UTF16:
        return f"word exceeds {MAX_WORD_LENGTH_UTF16} UTF-16 code units"
    try:
        word.encode("utf-8")
    except UnicodeEncodeError:
        return "word is not valid UTF-8"
    return None


def valid_locale(locale: str) -> bool:
    return bool(locale) and all(
        char.isascii() and (char.isalnum() or char in "-_") for char in locale
    )


def safe_filename_locale(locale: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", locale)
    return cleaned or "unknown"


def _read_jsonl(path: Path) -> list[tuple[int, dict[str, Any]]]:
    records: list[tuple[int, dict[str, Any]]] = []
    try:
        with open(path, encoding="utf-8") as handle:
            for lineno, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    payload = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise HeliBoardExportError(f"{path}:{lineno}: invalid JSON: {exc}") from exc
                if not isinstance(payload, dict):
                    raise HeliBoardExportError(f"{path}:{lineno}: JSON record is not an object")
                records.append((lineno, payload))
    except OSError as exc:
        raise HeliBoardExportError(f"cannot read {path}: {exc}") from exc
    return records


def load_vocabulary(path: Path) -> list[VocabularyEntry]:
    entries: list[VocabularyEntry] = []
    for lineno, payload in _read_jsonl(path):
        word = payload.get("word")
        locale = payload.get("locale")
        native = payload.get("native")
        if not isinstance(word, str) or word == "":
            raise HeliBoardExportError(f"{path}:{lineno}: missing or empty word")
        if not isinstance(locale, str) or not valid_locale(locale):
            raise HeliBoardExportError(f"{path}:{lineno}: missing or invalid locale")
        if not isinstance(native, dict) or "usageCount" not in native:
            raise HeliBoardExportError(f"{path}:{lineno}: missing native.usageCount")
        try:
            usage_count = int(native["usageCount"])
        except (TypeError, ValueError) as exc:
            raise HeliBoardExportError(
                f"{path}:{lineno}: usageCount is not an integer"
            ) from exc
        if usage_count < 0:
            raise HeliBoardExportError(f"{path}:{lineno}: negative usageCount")
        entries.append(
            VocabularyEntry(
                word=word,
                locale=locale,
                usage_count=usage_count,
                source_index=lineno,
            )
        )
    return entries


def load_ngrams(path: Path) -> list[NgramEntry]:
    entries: list[NgramEntry] = []
    for lineno, payload in _read_jsonl(path):
        ngram = payload.get("ngram")
        locale = payload.get("locale")
        token_count = payload.get("token_count")
        try:
            token_count_int = int(token_count)
        except (TypeError, ValueError) as exc:
            raise HeliBoardExportError(
                f"{path}:{lineno}: token_count is not an integer"
            ) from exc
        if not isinstance(locale, str) or not valid_locale(locale):
            raise HeliBoardExportError(f"{path}:{lineno}: missing or invalid locale")
        if not isinstance(ngram, str) or ngram == "":
            if token_count_int == 0:
                entries.append(
                    NgramEntry(
                        ngram="",
                        locale=locale,
                        token_count=0,
                        score_raw=None,
                        source_index=lineno,
                    )
                )
                continue
            raise HeliBoardExportError(f"{path}:{lineno}: missing or empty ngram")
        score: float | None = None
        if token_count_int == 2:
            try:
                score = float(payload.get("score_raw"))
            except (TypeError, ValueError):
                score = None
        entries.append(
            NgramEntry(
                ngram=ngram,
                locale=locale,
                token_count=token_count_int,
                score_raw=score,
                source_index=lineno,
            )
        )
    return entries


def parse_combined_file(
    path: Path,
    expected_locale: str | None = None,
    expected_type: str | None = None,
) -> dict[str, Any]:
    """Strict parser for the subset of HeliBoard combined format we write.

    This is intentionally stricter than HeliBoard: it rejects duplicate word
    definitions, duplicate bigrams, unknown fields, missing bigram targets and
    any separator character we cannot round-trip.
    """
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise HeliBoardExportError(f"cannot read {path}: {exc}") from exc
    if raw.startswith(b"\xef\xbb\xbf"):
        raise HeliBoardExportError(f"{path}: UTF-8 BOM is not allowed")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HeliBoardExportError(f"{path}: invalid UTF-8: {exc}") from exc
    if "\r" in text:
        raise HeliBoardExportError(f"{path}: CR line endings are not allowed")
    lines = text.split("\n")
    if not lines or not lines[0].strip():
        raise HeliBoardExportError(f"{path}: empty dictionary")
    header_fields = lines[0].strip().split(",")
    header: dict[str, str] = {}
    for header_field in header_fields:
        if "=" not in header_field:
            raise HeliBoardExportError(f"{path}: malformed header field {header_field!r}")
        key, value = header_field.split("=", 1)
        if key in header:
            raise HeliBoardExportError(f"{path}: duplicate header key {key!r}")
        header[key] = value
    dictionary = header.get("dictionary", "")
    if ":" not in dictionary:
        raise HeliBoardExportError(f"{path}: header dictionary value has no type separator")
    dictionary_type, header_locale = dictionary.split(":", 1)
    if expected_type is not None and dictionary_type != expected_type:
        raise HeliBoardExportError(f"{path}: dictionary type mismatch")
    if expected_locale is not None and header.get("locale", header_locale) != expected_locale:
        raise HeliBoardExportError(f"{path}: locale mismatch")

    words: set[str] = set()
    bigrams: dict[str, set[str]] = defaultdict(set)
    current_word: str | None = None
    bigram_count = 0
    for lineno, line in enumerate(lines[1:], start=2):
        if line == "":
            continue
        if line.lstrip().startswith("#"):
            continue
        if line.startswith(" word="):
            fields = line.strip().split(",")
            values: dict[str, str] = {}
            for item in fields:
                if "=" not in item:
                    raise HeliBoardExportError(f"{path}:{lineno}: malformed word field")
                key, value = item.split("=", 1)
                if key in values:
                    raise HeliBoardExportError(f"{path}:{lineno}: duplicate word field {key}")
                values[key] = value
            if "word" not in values or "f" not in values:
                raise HeliBoardExportError(f"{path}:{lineno}: word line missing word/f")
            word = values["word"]
            reason = word_rejection_reason(word)
            if reason:
                raise HeliBoardExportError(f"{path}:{lineno}: {reason}")
            if word in words:
                raise HeliBoardExportError(f"{path}:{lineno}: duplicate word definition")
            try:
                weight = int(values["f"])
            except ValueError as exc:
                raise HeliBoardExportError(f"{path}:{lineno}: non-integer f") from exc
            if not WEIGHT_MIN <= weight <= WEIGHT_MAX:
                raise HeliBoardExportError(f"{path}:{lineno}: f outside 1..255")
            words.add(word)
            current_word = word
        elif line.startswith("  bigram="):
            if current_word is None:
                raise HeliBoardExportError(f"{path}:{lineno}: bigram before any word")
            fields = line.strip().split(",")
            values = {}
            for item in fields:
                if "=" not in item:
                    raise HeliBoardExportError(f"{path}:{lineno}: malformed bigram field")
                key, value = item.split("=", 1)
                if key in values:
                    raise HeliBoardExportError(f"{path}:{lineno}: duplicate bigram field {key}")
                values[key] = value
            if "bigram" not in values or "f" not in values:
                raise HeliBoardExportError(f"{path}:{lineno}: bigram line missing bigram/f")
            target = values["bigram"]
            reason = word_rejection_reason(target)
            if reason:
                raise HeliBoardExportError(f"{path}:{lineno}: {reason}")
            if target in bigrams[current_word]:
                raise HeliBoardExportError(f"{path}:{lineno}: duplicate bigram target")
            try:
                weight = int(values["f"])
            except ValueError as exc:
                raise HeliBoardExportError(f"{path}:{lineno}: non-integer bigram f") from exc
            if not WEIGHT_MIN <= weight <= WEIGHT_MAX:
                raise HeliBoardExportError(f"{path}:{lineno}: bigram f outside 1..255")
            bigrams[current_word].add(target)
            bigram_count += 1
        else:
            raise HeliBoardExportError(f"{path}:{lineno}: unexpected line")
    missing_targets = {
        target
        for targets in bigrams.values()
        for target in targets
        if target not in words
    }
    if missing_targets:
        raise HeliBoardExportError(
            f"{path}: {len(missing_targets)} bigram target(s) have no word definition"
        )
    return {
        "dictionary_type": dictionary_type,
        "locale": header.get("locale", header_locale),
        "word_count": len(words),
        "bigram_count": bigram_count,
        "bigram_source_count": len(bigrams),
        "header": header,
    }


def _combined_line_for_word(word: str, weight: int) -> str:
    return f" word={word},f={weight}\n"


def _combined_line_for_bigram(target: str, weight: int) -> str:
    return f"  bigram={target},f={weight}\n"


def _write_combined(
    path: Path,
    locale: str,
    dictionary_type: str,
    words: dict[str, WordEntry],
    bigrams: dict[str, list[tuple[str, int]]],
) -> dict[str, Any]:
    header = (
        f"dictionary={dictionary_type}:{locale},locale={locale},"
        f"description={DEFAULT_DESCRIPTION},date=0,version={MEMBER_HEADER_VERSION}"
    )
    lines = [header + "\n"]
    for word in sorted(words):
        lines.append(_combined_line_for_word(word, words[word].weight))
        for target, weight in sorted(bigrams.get(word, [])):
            lines.append(_combined_line_for_bigram(target, weight))
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("".join(lines))
    _private_file(path)
    return parse_combined_file(
        path, expected_locale=locale, expected_type=dictionary_type
    )


def _dicttool_validate(
    jar: Path,
    combined_path: Path,
    dict_path: Path,
    locale: str,
    dictionary_type: str,
) -> dict[str, Any]:
    if not jar.is_file():
        return {"status": "failed", "issue": f"dicttool jar not found: {jar}"}
    if dict_path.exists():
        dict_path.unlink()
    command = [
        "java",
        "-jar",
        str(jar),
        "makedict",
        "-s",
        str(combined_path),
        "-d",
        str(dict_path),
    ]
    try:
        compile_result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"status": "failed", "issue": f"dicttool execution failed: {exc}"}
    if compile_result.returncode != 0:
        return {
            "status": "failed",
            "issue": "dicttool makedict returned nonzero",
            "stdout_tail": compile_result.stdout[-2000:],
            "stderr_tail": compile_result.stderr[-2000:],
        }
    if not dict_path.is_file() or dict_path.stat().st_size == 0:
        return {"status": "failed", "issue": "dicttool produced no dictionary"}
    header_result = subprocess.run(
        ["java", "-jar", str(jar), "header", str(dict_path)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if header_result.returncode != 0:
        return {
            "status": "failed",
            "issue": "dicttool header returned nonzero",
            "stderr_tail": header_result.stderr[-2000:],
        }
    dictionary_match = re.search(r"^\s*dictionary\s*=\s*(.+?)\s*$", header_result.stdout, re.M)
    locale_match = re.search(r"^\s*locale\s*=\s*(.+?)\s*$", header_result.stdout, re.M)
    if not dictionary_match or not locale_match:
        return {
            "status": "failed",
            "issue": "compiled dictionary header is missing dictionary/locale",
        }
    date_re = re.compile(r"^\s*date\s*=\s*(.+?)\s*$", re.M)
    date_match = date_re.search(header_result.stdout)
    if dictionary_match.group(1) != f"{dictionary_type}:{locale}":
        return {
            "status": "failed",
            "issue": "compiled dictionary type/locale does not match the combined header",
        }
    if locale_match.group(1) != locale:
        return {"status": "failed", "issue": "compiled dictionary locale mismatch"}
    _private_file(dict_path)
    return {
        "status": "passed",
        "tool": "dicttool_aosp.jar",
        "dict_bytes": dict_path.stat().st_size,
        "header_dictionary": dictionary_match.group(1),
        "header_locale": locale_match.group(1),
        "header_date": date_match.group(1) if date_match else None,
    }


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    _private_file(path)


def _import_instructions() -> str:
    return (
        "HeliBoard import instructions\n"
        "============================\n\n"
        "1. Copy the .dict files (preferred) or the .combined files to the phone.\n"
        "2. Open HeliBoard Settings -> Dictionary -> Add dictionary from file.\n"
        "3. Select apple_personal_<locale>.dict and choose the matching language.\n"
        "4. Repeat for each locale. The dictionary type is apple_personal, not\n"
        "   main, so it coexists with HeliBoard's standard dictionary.\n\n"
        "The .combined files are the human-readable source form and are also\n"
        "accepted directly by HeliBoard. The .dict files are precompiled with\n"
        "the compatible AOSP dicttool used for validation.\n\n"
        "Weights are relative ranks derived from native Apple usage counts; they\n"
        "are not Apple probabilities. Bigram weights are quantised by HeliBoard's\n"
        "4-bit bigram delta at import time. Higher-order n-grams were not\n"
        "representable and remain only in the original private extraction.\n"
        "Unrepresentable vocabulary/bigrams are listed in quarantine.jsonl.\n"
    )


def write_heliboard_export(
    vocabulary_path: str | Path,
    ngrams_path: str | Path,
    output_dir: str | Path,
    dictionary_type: str = DEFAULT_DICTIONARY_TYPE,
    include_support_words: bool = True,
    bigram_mapping: str = BIGRAM_MAPPING_GLOBAL,
    bigram_rank_exponent: float = DEFAULT_BIGRAM_RANK_EXPONENT,
    dicttool_jar: str | Path | None = None,
    allow_overwrite: bool = False,
) -> HeliBoardExportResult:
    """Write additive HeliBoard combined dictionaries and optional ``.dict`` files."""
    vocabulary_path = Path(vocabulary_path).expanduser()
    ngrams_path = Path(ngrams_path).expanduser()
    output_path = Path(output_dir).expanduser()
    if not vocabulary_path.is_file():
        raise HeliBoardExportError(f"vocabulary file not found: {vocabulary_path}")
    if not ngrams_path.is_file():
        raise HeliBoardExportError(f"ngrams file not found: {ngrams_path}")
    if not dictionary_type or any(char in dictionary_type for char in ",=:\n\r\t"):
        raise HeliBoardExportError("dictionary type contains a forbidden character")
    if dictionary_type in RESERVED_TYPES:
        raise HeliBoardExportError(
            f"dictionary type {dictionary_type!r} is reserved; use an additive type"
        )
    if bigram_mapping not in (BIGRAM_MAPPING_GLOBAL, BIGRAM_MAPPING_CONTEXT_RANK):
        raise HeliBoardExportError(f"unsupported bigram mapping: {bigram_mapping!r}")
    if not math.isfinite(bigram_rank_exponent) or bigram_rank_exponent <= 0:
        raise HeliBoardExportError("bigram rank exponent must be a positive finite number")
    if output_path.exists() and not allow_overwrite:
        raise HeliBoardExportError(f"output directory exists; refusing to overwrite: {output_path}")
    output_path = ensure_private_dir(output_path)
    combined_dir = output_path / "combined"
    dict_dir = output_path / "dict"
    combined_dir.mkdir(parents=True, exist_ok=True)
    dict_dir.mkdir(parents=True, exist_ok=True)
    if allow_overwrite:
        for directory, suffixes in ((combined_dir, {".combined"}), (dict_dir, {".dict"})):
            for old_file in directory.iterdir():
                if old_file.is_file() and old_file.suffix in suffixes:
                    old_file.unlink()

    vocabulary = load_vocabulary(vocabulary_path)
    ngrams = load_ngrams(ngrams_path)
    quarantine: list[QuarantineEntry] = []

    # First pass: deduplicate native vocabulary exactly by (locale, word).
    native_by_locale: dict[str, dict[str, VocabularyEntry]] = defaultdict(dict)
    vocab_duplicates = 0
    raw_vocab_by_locale: Counter[str] = Counter()
    for entry in vocabulary:
        raw_vocab_by_locale[entry.locale] += 1
        existing = native_by_locale[entry.locale].get(entry.word)
        if existing is not None:
            vocab_duplicates += 1
            if entry.usage_count > existing.usage_count:
                native_by_locale[entry.locale][entry.word] = entry
        else:
            native_by_locale[entry.locale][entry.word] = entry

    all_native = [entry for entries in native_by_locale.values() for entry in entries.values()]
    if not all_native:
        raise HeliBoardExportError("no vocabulary records found")
    min_count = min(entry.usage_count for entry in all_native)
    max_count = max(entry.usage_count for entry in all_native)

    # Second pass: select representable native words and quarantine the rest.
    words_by_locale: dict[str, dict[str, WordEntry]] = defaultdict(dict)
    native_quarantine_by_locale: Counter[str] = Counter()
    for locale, entries in native_by_locale.items():
        for word, entry in entries.items():
            reason = word_rejection_reason(word)
            if reason:
                native_quarantine_by_locale[locale] += 1
                quarantine.append(
                    QuarantineEntry(
                        kind="vocabulary",
                        locale=locale,
                        text=word,
                        reason=reason,
                        source_index=entry.source_index,
                        usage_count=entry.usage_count,
                    )
                )
                continue
            words_by_locale[locale][word] = WordEntry(
                word=word,
                locale=locale,
                usage_count=entry.usage_count,
                weight=usage_count_to_weight(entry.usage_count, min_count, max_count),
                native=True,
            )

    # Third pass: deduplicate bigrams and retain every representable one.
    bigram_rows_by_locale: Counter[str] = Counter()
    bigram_quarantine_by_locale: Counter[str] = Counter()
    bigram_duplicates_by_locale: Counter[str] = Counter()
    higher_order_by_locale: Counter[str] = Counter()
    unigram_ngram_by_locale: Counter[str] = Counter()
    empty_ngram_by_locale: Counter[str] = Counter()
    bigram_map: dict[str, dict[tuple[str, str], float]] = defaultdict(dict)
    for entry in ngrams:
        if entry.token_count == 0:
            empty_ngram_by_locale[entry.locale] += 1
            continue
        if entry.token_count == 1:
            unigram_ngram_by_locale[entry.locale] += 1
            continue
        if entry.token_count > 2:
            higher_order_by_locale[entry.locale] += 1
            continue
        bigram_rows_by_locale[entry.locale] += 1
        if entry.score_raw is None or not math.isfinite(entry.score_raw) or entry.score_raw <= 0:
            bigram_quarantine_by_locale[entry.locale] += 1
            quarantine.append(
                QuarantineEntry(
                    kind="bigram",
                    locale=entry.locale,
                    text=entry.ngram,
                    reason="missing or non-positive score_raw",
                    source_index=entry.source_index,
                    score_raw=entry.score_raw,
                )
            )
            continue
        tokens = entry.ngram.split()
        if len(tokens) != 2:
            bigram_quarantine_by_locale[entry.locale] += 1
            quarantine.append(
                QuarantineEntry(
                    kind="bigram",
                    locale=entry.locale,
                    text=entry.ngram,
                    reason="token_count is 2 but the text does not split into two tokens",
                    source_index=entry.source_index,
                    score_raw=entry.score_raw,
                )
            )
            continue
        source_word, target_word = tokens
        source_reason = word_rejection_reason(source_word)
        target_reason = word_rejection_reason(target_word)
        if source_reason or target_reason:
            bigram_quarantine_by_locale[entry.locale] += 1
            quarantine.append(
                QuarantineEntry(
                    kind="bigram",
                    locale=entry.locale,
                    text=entry.ngram,
                    reason=f"unrepresentable token: {source_reason or target_reason}",
                    source_index=entry.source_index,
                    score_raw=entry.score_raw,
                )
            )
            continue
        key = (source_word, target_word)
        existing_score = bigram_map[entry.locale].get(key)
        if existing_score is not None:
            bigram_duplicates_by_locale[entry.locale] += 1
            if entry.score_raw > existing_score:
                bigram_map[entry.locale][key] = entry.score_raw
        else:
            bigram_map[entry.locale][key] = entry.score_raw

    all_bigram_scores = [score for entries in bigram_map.values() for score in entries.values()]
    if all_bigram_scores:
        min_score = min(all_bigram_scores)
        max_score = max(all_bigram_scores)
    else:
        min_score = max_score = 0.0

    support_words: dict[str, Counter[str]] = defaultdict(Counter)
    support_bigrams_by_locale: Counter[str] = Counter()
    bigrams_by_source: dict[str, dict[str, list[tuple[str, int]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    context_groups: dict[str, dict[str, list[tuple[str, float]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for locale, entries in bigram_map.items():
        words = words_by_locale[locale]
        for (source_word, target_word), score in entries.items():
            if not include_support_words and (
                source_word not in words or target_word not in words
            ):
                bigram_quarantine_by_locale[locale] += 1
                quarantine.append(
                    QuarantineEntry(
                        kind="bigram",
                        locale=locale,
                        text=f"{source_word} {target_word}",
                        reason=(
                            "bigram references a word outside the native vocabulary "
                            "and support words are disabled"
                        ),
                        source_index=0,
                        score_raw=score,
                    )
                )
                continue
            needs_support = any(
                token not in words or not words[token].native
                for token in (source_word, target_word)
            )
            for token in (source_word, target_word):
                if token not in words:
                    words[token] = WordEntry(
                        word=token,
                        locale=locale,
                        usage_count=0,
                        weight=WEIGHT_MIN,
                        native=False,
                    )
                    support_words[locale][token] = 0
                if not words[token].native:
                    words[token].support_occurrences += 1
                    support_words[locale][token] += 1
            if needs_support:
                support_bigrams_by_locale[locale] += 1
            context_groups[locale][source_word].append((target_word, score))

    delta_distribution: Counter[int] = Counter()
    for locale, groups in context_groups.items():
        words = words_by_locale[locale]
        for source_word, items in groups.items():
            if bigram_mapping == BIGRAM_MAPPING_GLOBAL:
                for target_word, score in items:
                    weight = score_to_weight(score, min_score, max_score)
                    bigrams_by_source[locale][source_word].append((target_word, weight))
                    delta_distribution[
                        bigram_encoded_delta(words[target_word].weight, weight)
                    ] += 1
                continue
            count = len(items)
            ranked = sorted(items, key=lambda item: (-item[1], item[0]))
            for rank, (target_word, _score) in enumerate(ranked):
                fraction = (count - 1 - rank) / (count - 1) if count > 1 else 1.0
                desired_probability = 1 + 254 * (fraction**bigram_rank_exponent)
                target_weight = words[target_word].weight
                weight = context_rank_bigram_frequency(target_weight, desired_probability)
                bigrams_by_source[locale][source_word].append((target_word, weight))
                delta_distribution[
                    bigram_encoded_delta(target_weight, weight)
                ] += 1

    # Sort support words for deterministic output.
    support_payload = []
    for locale in sorted(support_words):
        for word, occurrences in sorted(support_words[locale].items()):
            support_payload.append(
                {
                    "locale": locale,
                    "word": word,
                    "support_bigram_count": occurrences,
                    "weight": WEIGHT_MIN,
                }
            )

    result = HeliBoardExportResult(
        output_dir=str(output_path),
        dictionary_type=dictionary_type,
        manifest_path="",
        quarantine_path=str(output_path / "quarantine.jsonl"),
        support_words_path=str(output_path / "support_words.jsonl"),
    )
    for locale in sorted(set(native_by_locale) | set(bigram_map) | set(words_by_locale)):
        if not valid_locale(locale):
            raise HeliBoardExportError(f"invalid locale in source data: {locale!r}")
        words = words_by_locale.get(locale, {})
        bigrams = bigrams_by_source.get(locale, {})
        native_entries = native_by_locale.get(locale, {})
        stats = LocaleStats(locale=locale)
        stats.native_records = raw_vocab_by_locale.get(locale, 0)
        stats.native_unique = len(native_entries)
        stats.native_exported = sum(1 for word in words.values() if word.native)
        stats.native_quarantined = native_quarantine_by_locale.get(locale, 0)
        stats.support_words = sum(1 for word in words.values() if not word.native)
        stats.support_bigrams = support_bigrams_by_locale.get(locale, 0)
        stats.words_exported = len(words)
        stats.bigram_rows = bigram_rows_by_locale.get(locale, 0)
        stats.bigram_unique = len(bigram_map.get(locale, {}))
        stats.bigrams_exported = sum(len(targets) for targets in bigrams.values())
        stats.bigrams_quarantined = bigram_quarantine_by_locale.get(locale, 0)
        stats.bigram_duplicates = bigram_duplicates_by_locale.get(locale, 0)
        stats.unigram_ngram_rows = unigram_ngram_by_locale.get(locale, 0)
        stats.higher_order_ngram_rows = higher_order_by_locale.get(locale, 0)
        stats.empty_ngram_rows = empty_ngram_by_locale.get(locale, 0)
        word_weights = [word.weight for word in words.values()]
        if word_weights:
            stats.word_weight_min = min(word_weights)
            stats.word_weight_max = max(word_weights)
        bigram_weights = [weight for targets in bigrams.values() for _, weight in targets]
        if bigram_weights:
            stats.bigram_weight_min = min(bigram_weights)
            stats.bigram_weight_max = max(bigram_weights)

        base = f"{safe_filename_locale(dictionary_type)}_{safe_filename_locale(locale)}"
        combined_path = combined_dir / f"{base}.combined"
        stats.combined_validation = _write_combined(
            combined_path, locale, dictionary_type, words, bigrams
        )
        stats.combined_path = str(combined_path.relative_to(output_path))
        stats.combined_sha256 = _sha256_file(combined_path)
        result.combined_files.append(str(combined_path))

        if stats.combined_validation["word_count"] != len(words):
            result.validation_ok = False
            result.issues.append(f"{locale}: combined word count mismatch")
        if stats.combined_validation["bigram_count"] != stats.bigrams_exported:
            result.validation_ok = False
            result.issues.append(f"{locale}: combined bigram count mismatch")

        if dicttool_jar is not None:
            dict_path = dict_dir / f"{base}.dict"
            stats.dict_validation = _dicttool_validate(
                Path(dicttool_jar).expanduser(),
                combined_path,
                dict_path,
                locale,
                dictionary_type,
            )
            if stats.dict_validation.get("status") == "passed":
                stats.dict_path = str(dict_path.relative_to(output_path))
                stats.dict_sha256 = _sha256_file(dict_path)
                result.dict_files.append(str(dict_path))
            else:
                result.validation_ok = False
                result.issues.append(f"{locale}: {stats.dict_validation.get('issue')}")

        result.locales[locale] = stats

    quarantine_path = output_path / "quarantine.jsonl"
    with open(quarantine_path, "w", encoding="utf-8", newline="\n") as handle:
        for entry in quarantine:
            handle.write(json.dumps(entry.to_dict(), ensure_ascii=False, sort_keys=True) + "\n")
    _private_file(quarantine_path)

    support_path = output_path / "support_words.jsonl"
    with open(support_path, "w", encoding="utf-8", newline="\n") as handle:
        for entry in support_payload:
            handle.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
    _private_file(support_path)

    (output_path / "IMPORT.txt").write_text(_import_instructions(), encoding="utf-8")
    _private_file(output_path / "IMPORT.txt")

    total_native_records = sum(stats.native_records for stats in result.locales.values())
    total_native_unique = sum(stats.native_unique for stats in result.locales.values())
    total_native_exported = sum(stats.native_exported for stats in result.locales.values())
    total_native_quarantined = sum(stats.native_quarantined for stats in result.locales.values())
    total_support = sum(stats.support_words for stats in result.locales.values())
    total_support_bigrams = sum(stats.support_bigrams for stats in result.locales.values())
    total_words = sum(stats.words_exported for stats in result.locales.values())
    total_bigram_rows = sum(stats.bigram_rows for stats in result.locales.values())
    total_bigram_unique = sum(stats.bigram_unique for stats in result.locales.values())
    total_bigrams = sum(stats.bigrams_exported for stats in result.locales.values())
    total_bigrams_quarantined = sum(stats.bigrams_quarantined for stats in result.locales.values())
    total_bigram_duplicates = sum(stats.bigram_duplicates for stats in result.locales.values())
    total_unigram_ngram = sum(stats.unigram_ngram_rows for stats in result.locales.values())
    total_higher_order = sum(stats.higher_order_ngram_rows for stats in result.locales.values())
    total_empty_ngram = sum(stats.empty_ngram_rows for stats in result.locales.values())

    result.totals = {
        "vocabulary_records": total_native_records,
        "vocabulary_unique": total_native_unique,
        "vocabulary_exported": total_native_exported,
        "vocabulary_quarantined": total_native_quarantined,
        "vocabulary_duplicates_collapsed": vocab_duplicates,
        "support_words_added": total_support,
        "bigrams_requiring_support_words": total_support_bigrams,
        "words_exported": total_words,
        "bigram_rows": total_bigram_rows,
        "bigram_unique": total_bigram_unique,
        "bigrams_exported": total_bigrams,
        "bigrams_quarantined": total_bigrams_quarantined,
        "bigram_duplicates_collapsed": total_bigram_duplicates,
        "ngram_rows_total": len(ngrams),
        "unigram_ngram_rows": total_unigram_ngram,
        "higher_order_ngram_rows": total_higher_order,
        "empty_ngram_rows": total_empty_ngram,
        "not_representable_ngram_rows": (
            total_unigram_ngram + total_higher_order + total_empty_ngram
        ),
        "quarantine_records": len(quarantine),
        "bigram_delta_zero_count": delta_distribution.get(0, 0),
    }

    if bigram_mapping == BIGRAM_MAPPING_GLOBAL:
        bigram_formula = (
            "f = 1 + round(254 * (log1p(score) - log1p(min_score)) / "
            "(log1p(max_score) - log1p(min_score)))"
        )
        bigram_interpretation = (
            "global relative log-score rank; encoder then converts f to a 4-bit "
            "delta relative to the target word unigram"
        )
    else:
        bigram_formula = (
            "for each source word, rank targets by raw score; "
            "q = 1 + 254 * ((n-1-rank)/(n-1))^alpha; choose delta minimizing "
            "|U_target + (delta+1)*(255-U_target)/16.5 - q|; choose f that "
            "encodes that delta"
        )
        bigram_interpretation = (
            "context-relative rank preservation; delta reference is the target "
            "word unigram, not the source word"
        )

    reason_counts = Counter(entry.reason for entry in quarantine)
    manifest = {
        "schema_version": 1,
        "destination": "heliboard",
        "dictionary_type": dictionary_type,
        "output_layout": {
            "combined": f"combined/{dictionary_type}_<locale>.combined",
            "dict": f"dict/{dictionary_type}_<locale>.dict",
            "quarantine": "quarantine.jsonl",
            "support_words": "support_words.jsonl",
            "instructions": "IMPORT.txt",
        },
        "source": {
            "vocabulary_file": vocabulary_path.name,
            "ngrams_file": ngrams_path.name,
            "vocabulary_sha256": _sha256_file(vocabulary_path),
            "ngrams_sha256": _sha256_file(ngrams_path),
        },
        "weight_mapping": {
            "usage": {
                "formula": (
                    "f = 1 + round(254 * (log1p(count) - log1p(min_count)) / "
                    "(log1p(max_count) - log1p(min_count)))"
                ),
                "min_count": min_count,
                "max_count": max_count,
                "output_min": WEIGHT_MIN,
                "output_max": WEIGHT_MAX,
                "interpretation": (
                    "relative log-count rank, not an Apple probability; "
                    "quantised to 255 levels"
                ),
            },
            "bigram": {
                "mode": bigram_mapping,
                "formula": bigram_formula,
                "rank_exponent": bigram_rank_exponent,
                "delta_reference": "target unigram weight",
                "min_score": min_score,
                "max_score": max_score,
                "output_min": WEIGHT_MIN,
                "output_max": WEIGHT_MAX,
                "delta_distribution": {
                    str(delta): count for delta, count in sorted(delta_distribution.items())
                },
                "interpretation": bigram_interpretation,
            },
        },
        "support_words": {
            "included": include_support_words,
            "policy": (
                "Bigram tokens absent from the native vocabulary are added as "
                "support words with f=1 so the bigram can be retained; they are "
                "not assigned a native usage weight."
            ),
            "count": total_support,
            "bigrams_requiring_support_words": total_support_bigrams,
        },
        "totals": result.totals,
        "quarantine_counts_by_reason": dict(sorted(reason_counts.items())),
        "locales": {
            key: value.to_dict() for key, value in sorted(result.locales.items())
        },
        "validation": {
            "combined_parser": "strict in-package parser",
            "dicttool_jar": str(Path(dicttool_jar).expanduser()) if dicttool_jar else None,
            "status": "passed" if result.validation_ok else "failed",
            "issues": result.issues,
        },
        "privacy": (
            "Private output; contains personal vocabulary and n-grams. "
            "Do not commit or publish."
        ),
    }
    manifest_path = output_path / "manifest.json"
    _write_json(manifest_path, manifest)
    result.manifest_path = str(manifest_path)
    return result


def validate_heliboard_directory(
    output_dir: str | Path,
    dicttool_jar: str | Path | None = None,
) -> dict[str, Any]:
    """Re-validate an existing HeliBoard export directory."""
    root = Path(output_dir).expanduser()
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        raise HeliBoardExportError(f"manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    issues: list[str] = []
    combined_reports: dict[str, Any] = {}
    dict_reports: dict[str, Any] = {}
    for locale, stats in sorted(manifest.get("locales", {}).items()):
        combined_rel = stats.get("combined_path")
        if not combined_rel:
            issues.append(f"{locale}: no combined path in manifest")
            continue
        combined_path = root / combined_rel
        try:
            combined_reports[locale] = parse_combined_file(
                combined_path,
                expected_locale=locale,
                expected_type=manifest.get("dictionary_type"),
            )
            if combined_reports[locale]["word_count"] != stats.get("words_exported"):
                issues.append(f"{locale}: combined word count differs from manifest")
            if combined_reports[locale]["bigram_count"] != stats.get("bigrams_exported"):
                issues.append(f"{locale}: combined bigram count differs from manifest")
        except HeliBoardExportError as exc:
            issues.append(f"{locale}: {exc}")
        dict_rel = stats.get("dict_path")
        if dicttool_jar is not None and dict_rel:
            dict_path = root / dict_rel
            dict_reports[locale] = _dicttool_validate(
                Path(dicttool_jar).expanduser(),
                combined_path,
                dict_path,
                locale,
                manifest.get("dictionary_type", DEFAULT_DICTIONARY_TYPE),
            )
            if dict_reports[locale].get("status") != "passed":
                issues.append(f"{locale}: {dict_reports[locale].get('issue')}")
    return {
        "status": "passed" if not issues else "failed",
        "combined": combined_reports,
        "dict": dict_reports,
        "issues": issues,
    }
