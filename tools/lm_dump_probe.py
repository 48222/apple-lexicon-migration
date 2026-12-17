#!/usr/bin/env python3
"""Aggregate-only local probe for Apple's private dynamic-data dump.

This is research tooling, not part of the migration package. It uses the
undocumented LanguageModeling.framework C API through ctypes, with private
copies of the owner's models only. The raw dump contains personal vocabulary
and is therefore required to stay outside this git checkout.

Established call contract used here:

    LMLanguageModelRef LMLanguageModelCreate(CFDictionaryRef options);
    CFStringRef LMLanguageModelCopyDynamicModelBundlePath(LMLanguageModelRef);
    void LMLanguageModelDumpDynamicData(
        LMLanguageModelRef, CFURLRef directory_url, void *optional);

The third dump argument is optional and is passed as NULL. Non-NULL behaviour
was not established and is deliberately not attempted.

The tool never calls reset/flush/prune functions and never prints a word,
plist key, n-gram or raw dump line. Only aggregate structure and counts are
written to stdout.
"""

from __future__ import annotations

import argparse
import contextlib
import ctypes
import plistlib
import re
import shutil
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

UTF8 = 0x08000100
CORE_FOUNDATION = "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
LANGUAGE_MODELING = (
    "/System/Library/PrivateFrameworks/LanguageModeling.framework/Versions/A/LanguageModeling"
)
DUMP_FILES = ("cache.txt", "lexicon.plist", "model.txt", "tags.plist")


class DumpProbeError(RuntimeError):
    """Raised when a safety guard or an expected API result fails."""


def _symbol_pointer(library: ctypes.CDLL, name: str) -> int:
    value = ctypes.c_void_p.in_dll(library, name).value
    if not value:
        raise DumpProbeError(f"symbol {name} is null")
    return int(value)


def _load_apis() -> tuple[ctypes.CDLL, ctypes.CDLL]:
    cf = ctypes.CDLL(CORE_FOUNDATION)
    lm = ctypes.CDLL(LANGUAGE_MODELING)

    pointer = ctypes.c_void_p
    cf.CFStringCreateWithCString.argtypes = [pointer, ctypes.c_char_p, ctypes.c_uint32]
    cf.CFStringCreateWithCString.restype = pointer
    cf.CFDictionaryCreateMutable.argtypes = [pointer, ctypes.c_long, pointer, pointer]
    cf.CFDictionaryCreateMutable.restype = pointer
    cf.CFDictionarySetValue.argtypes = [pointer, pointer, pointer]
    cf.CFStringGetCString.argtypes = [pointer, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
    cf.CFStringGetCString.restype = ctypes.c_bool
    cf.CFURLCreateWithFileSystemPath.argtypes = [
        pointer,
        pointer,
        ctypes.c_long,
        ctypes.c_bool,
    ]
    cf.CFURLCreateWithFileSystemPath.restype = pointer
    cf.CFEqual.argtypes = [pointer, pointer]
    cf.CFEqual.restype = ctypes.c_bool
    cf.CFRelease.argtypes = [pointer]

    lm.LMLanguageModelCreate.argtypes = [pointer]
    lm.LMLanguageModelCreate.restype = pointer
    lm.LMLanguageModelCopyDynamicModelBundlePath.argtypes = [pointer]
    lm.LMLanguageModelCopyDynamicModelBundlePath.restype = pointer
    lm.LMLanguageModelCreateStringForTokenID.argtypes = [pointer, ctypes.c_uint32]
    lm.LMLanguageModelCreateStringForTokenID.restype = pointer
    lm.LMLanguageModelDumpDynamicData.argtypes = [pointer, pointer, pointer]
    lm.LMLanguageModelDumpDynamicData.restype = None
    lm.LMLanguageModelRelease.argtypes = [pointer]
    return cf, lm


def _guard_paths(model_parent: Path, output_dir: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    live_root = (Path.home() / "Library/LanguageModeling").resolve()
    model_parent = model_parent.resolve()
    output_dir = output_dir.resolve()

    if model_parent == live_root or live_root in model_parent.parents:
        raise DumpProbeError("refusing the live LanguageModeling directory; use a private copy")
    if model_parent == repo_root or repo_root in model_parent.parents:
        raise DumpProbeError("model copies must stay outside the git checkout")
    if output_dir == repo_root or repo_root in output_dir.parents:
        raise DumpProbeError("dump output must stay outside the git checkout")
    if not model_parent.is_dir():
        raise DumpProbeError(f"model parent does not exist: {model_parent}")
    if output_dir.exists() and any(output_dir.iterdir()):
        raise DumpProbeError(f"output directory is not empty: {output_dir}")


def _create_model(cf: ctypes.CDLL, lm: ctypes.CDLL, locale: str, model_parent: Path) -> int:
    locale_key = _symbol_pointer(lm, "kLMLanguageModelLocaleKey")
    dynamic_key = _symbol_pointer(lm, "kLMLanguageModelCustomDynamicResourceDirectoryKey")

    options = cf.CFDictionaryCreateMutable(None, 0, None, None)
    locale_value = cf.CFStringCreateWithCString(None, locale.encode(), UTF8)
    parent_value = cf.CFStringCreateWithCString(None, str(model_parent).encode(), UTF8)
    if not options or not locale_value or not parent_value:
        raise DumpProbeError("could not construct the model options dictionary")
    cf.CFDictionarySetValue(options, locale_key, locale_value)
    cf.CFDictionarySetValue(options, dynamic_key, parent_value)
    model = lm.LMLanguageModelCreate(options)
    cf.CFRelease(parent_value)
    cf.CFRelease(locale_value)
    cf.CFRelease(options)
    if not isinstance(model, int) or not model:
        raise DumpProbeError("LMLanguageModelCreate returned null")
    return model


def _bundle_path(cf: ctypes.CDLL, lm: ctypes.CDLL, model: int) -> str:
    bundle = lm.LMLanguageModelCopyDynamicModelBundlePath(model)
    if not bundle:
        raise DumpProbeError("LMLanguageModelCopyDynamicModelBundlePath returned null")
    buffer = ctypes.create_string_buffer(4096)
    ok = cf.CFStringGetCString(bundle, buffer, len(buffer), UTF8)
    cf.CFRelease(bundle)
    if not ok:
        raise DumpProbeError("could not decode the dynamic model bundle path")
    return buffer.value.decode("utf-8", "replace")


def _dump(cf: ctypes.CDLL, lm: ctypes.CDLL, model: int, output_dir: Path) -> None:
    path_value = cf.CFStringCreateWithCString(None, str(output_dir).encode(), UTF8)
    if not path_value:
        raise DumpProbeError("could not construct the dump URL path")
    url = cf.CFURLCreateWithFileSystemPath(None, path_value, 0, True)
    cf.CFRelease(path_value)
    if not url:
        raise DumpProbeError("could not construct the dump directory URL")
    lm.LMLanguageModelDumpDynamicData(model, url, None)
    cf.CFRelease(url)


def _classify_plist(lexicon_path: Path) -> dict[str, object]:
    data = plistlib.loads(lexicon_path.read_bytes())
    if not isinstance(data, dict):
        raise DumpProbeError("lexicon.plist top level is not a dictionary")

    key_classes: Counter[str] = Counter()
    key_lengths: list[int] = []
    nested_keys: Counter[str] = Counter()
    nested_types: dict[str, Counter[str]] = defaultdict(Counter)
    numeric_values: dict[str, list[int]] = defaultdict(list)

    for key, value in data.items():
        if isinstance(key, str):
            key_lengths.append(len(key))
            if re.fullmatch(r"\d+", key):
                key_classes["numeric"] += 1
            elif re.fullmatch(r"[0-9a-fA-F]+", key):
                key_classes["hex"] += 1
            elif any(character.isalpha() for character in key):
                key_classes["alpha"] += 1
            else:
                key_classes["other"] += 1
        if isinstance(value, dict):
            for nested_key, nested_value in value.items():
                nested_keys[nested_key] += 1
                nested_types[nested_key][type(nested_value).__name__] += 1
                if isinstance(nested_value, int):
                    numeric_values[nested_key].append(nested_value)

    return {
        "entries": len(data),
        "key_classes": dict(key_classes),
        "key_length_min": min(key_lengths) if key_lengths else None,
        "key_length_median": statistics.median(key_lengths) if key_lengths else None,
        "key_length_max": max(key_lengths) if key_lengths else None,
        "nested_key_names": sorted(nested_keys),
        "nested_types": {key: dict(value) for key, value in nested_types.items()},
        "numeric_ranges": {
            key: {
                "count": len(values),
                "min": min(values),
                "max": max(values),
                "distinct": len(set(values)),
            }
            for key, values in numeric_values.items()
        },
    }


def _classify_model(model_path: Path) -> dict[str, object]:
    lines = model_path.read_text(encoding="utf-8").splitlines()
    field_counts: Counter[int] = Counter()
    field_classes: dict[int, Counter[str]] = defaultdict(Counter)
    field1_values: Counter[int] = Counter()
    scores: list[float] = []
    ngram_lengths: Counter[int] = Counter()

    for line in lines:
        fields = line.split("|")
        field_counts[len(fields)] += 1
        for position, field in enumerate(fields):
            if re.fullmatch(r"-?\d+", field):
                field_classes[position]["int"] += 1
            elif re.fullmatch(r"-?\d+\.\d+(?:[eE][+-]?\d+)?", field):
                field_classes[position]["float"] += 1
            elif re.fullmatch(r"[0-9a-fA-F]{2,}", field):
                field_classes[position]["hex"] += 1
            elif not field:
                field_classes[position]["empty"] += 1
            else:
                field_classes[position]["text"] += 1
        if len(fields) >= 3:
            with contextlib.suppress(ValueError):
                scores.append(float(fields[0]))
            with contextlib.suppress(ValueError):
                field1_values[int(fields[1])] += 1
            if fields[2]:
                ngram_lengths[len(fields[2].split(" "))] += 1

    return {
        "lines": len(lines),
        "field_counts": dict(field_counts),
        "field_classes": {key: dict(value) for key, value in field_classes.items()},
        "score_min": min(scores) if scores else None,
        "score_median": statistics.median(scores) if scores else None,
        "score_max": max(scores) if scores else None,
        "field1_values": dict(sorted(field1_values.items())),
        "ngram_token_counts": dict(sorted(ngram_lengths.items())),
    }


def _classify_tags(tags_path: Path) -> dict[str, object]:
    data = plistlib.loads(tags_path.read_bytes())
    if not isinstance(data, dict):
        raise DumpProbeError("tags.plist top level is not a dictionary")
    return {
        "top_keys": sorted(str(key) for key in data),
        "value_types": {str(key): type(value).__name__ for key, value in data.items()},
    }


def _resolve_token_ids(
    cf: ctypes.CDLL, lm: ctypes.CDLL, model: int, lexicon_path: Path
) -> dict[str, int]:
    data = plistlib.loads(lexicon_path.read_bytes())
    if not isinstance(data, dict):
        raise DumpProbeError("lexicon.plist top level is not a dictionary")
    tried = 0
    returned = 0
    equal = 0
    skipped = 0
    for key, value in data.items():
        if not isinstance(value, dict):
            skipped += 1
            continue
        token_id = value.get("ID")
        if not isinstance(token_id, int) or not 0 <= token_id <= 0xFFFFFFFF:
            skipped += 1
            continue
        tried += 1
        rendered = lm.LMLanguageModelCreateStringForTokenID(model, token_id)
        if rendered:
            returned += 1
            buffer = ctypes.create_string_buffer(4096)
            if cf.CFStringGetCString(
                rendered, buffer, len(buffer), UTF8
            ) and buffer.value == key.encode("utf-8"):
                equal += 1
            cf.CFRelease(rendered)
    return {"tried": tried, "returned": returned, "equal_to_entry_key": equal, "skipped": skipped}


def run(args: argparse.Namespace) -> dict[str, object]:
    model_parent = Path(args.model_parent).expanduser()
    output_dir = Path(args.output_dir).expanduser()
    _guard_paths(model_parent, output_dir)
    bundle = model_parent / f"{args.locale}-dynamic.lm"
    if not bundle.is_dir():
        raise DumpProbeError(f"locale bundle not found: {bundle.name}")

    created = not output_dir.exists()
    output_dir.mkdir(parents=True, exist_ok=True)
    cf, lm = _load_apis()
    model = _create_model(cf, lm, args.locale, model_parent)
    try:
        reported_bundle = _bundle_path(cf, lm, model)
        if not Path(reported_bundle).resolve().is_relative_to(model_parent.resolve()):
            raise DumpProbeError("created model did not use the private model copy")
        _dump(cf, lm, model, output_dir)
        results: dict[str, object] = {
            "bundle_is_private": True,
            "files": {},
            "lexicon": _classify_plist(output_dir / "lexicon.plist"),
            "model": _classify_model(output_dir / "model.txt"),
            "tags": _classify_tags(output_dir / "tags.plist"),
            "token_resolution": _resolve_token_ids(cf, lm, model, output_dir / "lexicon.plist"),
        }
        results["files"] = {name: (output_dir / name).stat().st_size for name in DUMP_FILES}
    finally:
        lm.LMLanguageModelRelease(model)
        if not args.keep_output:
            for name in DUMP_FILES:
                (output_dir / name).unlink(missing_ok=True)
            if created:
                shutil.rmtree(output_dir, ignore_errors=True)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-parent", required=True, help="private copy of model parent")
    parser.add_argument("--locale", default="en", help="locale directory prefix (default: en)")
    parser.add_argument("--output-dir", required=True, help="empty directory outside the repo")
    parser.add_argument(
        "--keep-output",
        action="store_true",
        help="keep raw dump files (they contain personal vocabulary)",
    )
    args = parser.parse_args(argv)
    try:
        results = run(args)
    except (DumpProbeError, OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    for category, value in results.items():
        print(f"{category}: {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
