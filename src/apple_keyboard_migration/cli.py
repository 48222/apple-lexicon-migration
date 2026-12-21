"""Command-line interface for the Apple Keyboard Migration research utility.

Privacy contract: stdout carries structural summaries only — counts, sizes,
signatures, statuses, offsets. Recovered words are never printed by any
command; they exist only in explicit private local outputs.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .discovery import (
    DiscoveredSource,
    aggregate_counts,
    discover_macos,
    discover_root,
    parse_info_plist,
)
from .exporters import futo as futo_export
from .exporters import gboard as gboard_export
from .exporters import heliboard as heliboard_export
from .exporters.csv import write_csv
from .exporters.jsonl import write_jsonl
from .exporters.text import write_text
from .extraction import extract_from_sources
from .parsers.dynamic_counts import parse_dynamic_counts
from .parsers.dynamic_dat import parse_dynamic_dat_file
from .parsers.dynamic_lexicon import parse_dynamic_lexicon_file
from .parsers.icloud import inspect_icloud_zip, parse_cdt_archive
from .parsers.spelling import parse_local_dictionary
from .parsers.text_replacements import parse_text_replacements
from .research import experiment
from .research.binary_inspect import describe_bytes
from .research.structural_diff import diff_directories
from .schema import deduplicate, parse_jsonl
from .snapshot import (
    SnapshotError,
    default_private_dir,
    ensure_private_dir,
    snapshot_source,
)

EXIT_OK = 0
EXIT_FAIL = 1


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="akm",
        description=(
            "Offline, local-first Apple keyboard dictionary recovery and migration "
            "tool. Supports Gboard, HeliBoard and FUTO v4 workflows. Structural "
            "output only; words are never printed."
        ),
    )
    parser.add_argument("--version", action="version", version=f"akm {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    discover = subparsers.add_parser("discover", help="discover keyboard artefacts read-only")
    _add_source_args(discover)
    discover.add_argument("--json", action="store_true", help="machine-readable output")

    inspect = subparsers.add_parser(
        "inspect", help="read-only structural analysis of discovered artefacts"
    )
    _add_source_args(inspect)
    inspect.add_argument(
        "--summary-only",
        action="store_true",
        help="print only the aggregate summary (default is per-source)",
    )
    inspect.add_argument("--json", action="store_true", help="machine-readable output")

    extract = subparsers.add_parser(
        "extract", help="parse sources into normalised review records (private outputs only)"
    )
    _add_source_args(extract)
    extract.add_argument(
        "--output",
        type=str,
        default=None,
        help="private output directory (default ~/KeyboardMigration-private/review)",
    )
    extract.add_argument(
        "--format",
        choices=("jsonl", "csv", "text", "all"),
        default="jsonl",
        help="review formats to write; JSONL is always the canonical copy",
    )
    extract.add_argument(
        "--allow-partial",
        action="store_true",
        help="research-only: include records from incomplete parses",
    )
    extract.add_argument(
        "--dedupe", action="store_true", help="deduplicate by exact text + shortcut + target locale"
    )
    extract.add_argument(
        "--no-raw-metadata",
        action="store_true",
        help="omit raw binary metadata from the JSONL review copy",
    )
    extract.add_argument(
        "--overwrite", action="store_true", help="allow overwriting existing review files"
    )
    extract.add_argument("--json", action="store_true", help="machine-readable output")

    export = subparsers.add_parser("export", help="export review records to Gboard")
    export.add_argument("--input", required=True, help="canonical entries.jsonl review file")
    export.add_argument("--format", choices=("gboard",), default="gboard")
    export.add_argument("--gboard-version", type=int, choices=(1, 2), default=2)
    export.add_argument(
        "--locale",
        default="",
        help="target locale, or 'all' for an empty Gboard language field",
    )
    export.add_argument("--pos", default="", help="POS tag for Gboard v2 (unverified convention)")
    export.add_argument("--output", required=True, help="destination ZIP path")
    export.add_argument(
        "--allow-partial",
        action="store_true",
        help="research-only: allow export from an incomplete extraction",
    )
    export.add_argument(
        "--overwrite", action="store_true", help="allow overwriting an existing ZIP"
    )
    export.add_argument("--json", action="store_true", help="machine-readable output")

    export_heliboard = subparsers.add_parser(
        "export-heliboard",
        help="export Apple native vocabulary/ngrams as additive HeliBoard dictionaries",
    )
    export_heliboard.add_argument(
        "--vocabulary", required=True, help="private native-extraction vocabulary.jsonl"
    )
    export_heliboard.add_argument(
        "--ngrams", required=True, help="private native-extraction ngrams.jsonl"
    )
    export_heliboard.add_argument("--output", required=True, help="private output directory")
    export_heliboard.add_argument(
        "--dictionary-type",
        default=heliboard_export.DEFAULT_DICTIONARY_TYPE,
        help="additive HeliBoard dictionary type (must not be a reserved type)",
    )
    export_heliboard.add_argument(
        "--no-support-words",
        action="store_true",
        help="do not add bigram-only support words; those bigrams are quarantined",
    )
    export_heliboard.add_argument(
        "--bigram-mapping",
        choices=(
            heliboard_export.BIGRAM_MAPPING_GLOBAL,
            heliboard_export.BIGRAM_MAPPING_CONTEXT_RANK,
        ),
        default=heliboard_export.BIGRAM_MAPPING_GLOBAL,
        help="global score rank (existing) or context-rank preservation",
    )
    export_heliboard.add_argument(
        "--bigram-rank-exponent",
        type=float,
        default=heliboard_export.DEFAULT_BIGRAM_RANK_EXPONENT,
        help="exponent for context-rank percentile mapping",
    )
    export_heliboard.add_argument(
        "--dicttool",
        default=None,
        help="path to a compatible AOSP dicttool_aosp.jar for .dict compilation/validation",
    )
    export_heliboard.add_argument(
        "--overwrite", action="store_true", help="allow replacing an existing export directory"
    )
    export_heliboard.add_argument("--json", action="store_true", help="machine-readable output")

    export_futo = subparsers.add_parser(
        "export-futo",
        help="export Apple native vocabulary/ngrams as FUTO v4 manifest archives",
    )
    export_futo.add_argument(
        "--vocabulary", required=True, help="private native-extraction vocabulary.jsonl"
    )
    export_futo.add_argument(
        "--ngrams", required=True, help="private native-extraction ngrams.jsonl"
    )
    export_futo.add_argument(
        "--output", required=True, help="private output directory for .v4.zip archives"
    )
    export_futo.add_argument(
        "--bridge",
        default=None,
        help="path to futo_v4_bridge (or set AKM_FUTO_BRIDGE); see tools/futo_v4_bridge",
    )
    export_futo.add_argument(
        "--locale",
        default="all",
        help="all locales, or a comma-separated list such as en,de,fr",
    )
    export_futo.add_argument(
        "--overwrite", action="store_true", help="allow replacing an existing export"
    )
    export_futo.add_argument("--json", action="store_true", help="machine-readable output")

    validate_heliboard = subparsers.add_parser(
        "validate-heliboard", help="validate an existing HeliBoard export directory"
    )
    validate_heliboard.add_argument("--dir", required=True, help="export directory")
    validate_heliboard.add_argument(
        "--dicttool", default=None, help="path to a compatible AOSP dicttool_aosp.jar"
    )
    validate_heliboard.add_argument("--json", action="store_true", help="machine-readable output")

    validate = subparsers.add_parser("validate", help="validate a Gboard ZIP structurally")
    validate.add_argument("--format", choices=("gboard",), default="gboard")
    validate.add_argument("--file", required=True, help="ZIP to validate")
    validate.add_argument("--gboard-version", type=int, choices=(1, 2), default=None)
    validate.add_argument(
        "--reference",
        default=None,
        help="synthetic Gboard reference ZIP exported by the target device",
    )
    validate.add_argument("--json", action="store_true", help="machine-readable output")

    snapshot = subparsers.add_parser(
        "snapshot", help="copy sources into a private directory (consistent SQLite snapshots)"
    )
    _add_source_args(snapshot)
    snapshot.add_argument(
        "--output",
        default=None,
        help="private snapshot directory (default ~/KeyboardMigration-private/snapshot)",
    )
    snapshot.add_argument(
        "--overwrite", action="store_true", help="allow replacing existing snapshot files"
    )
    snapshot.add_argument("--json", action="store_true", help="machine-readable output")

    research = subparsers.add_parser("research", help="local diagnostics (structural only)")
    research_sub = research.add_subparsers(dest="research_command", required=True)

    diff = research_sub.add_parser("diff", help="structural diff of two snapshot directories")
    diff.add_argument("--before", required=True)
    diff.add_argument("--after", required=True)
    diff.add_argument("--summary-only", action="store_true")
    diff.add_argument("--json", action="store_true", help="machine-readable output")

    binary = research_sub.add_parser("binary", help="bounded structural binary inspection")
    binary.add_argument("--file", required=True)
    binary.add_argument("--json", action="store_true", help="machine-readable output")

    experiment = subparsers.add_parser(
        "experiment",
        help="guided controlled-typing experiment (needs physical interaction)",
    )
    experiment_sub = experiment.add_subparsers(dest="experiment_command", required=True)

    exp_start = experiment_sub.add_parser(
        "start", help="capture the baseline and print instructions"
    )
    exp_start.add_argument(
        "--scenario",
        choices=("repeated_usage", "capitalisation", "multilingual"),
        default="repeated_usage",
    )
    exp_start.add_argument("--output", default=None, help="private experiment directory")
    exp_start.add_argument("--json", action="store_true")

    exp_finish = experiment_sub.add_parser("finish", help="capture the post snapshot and diff")
    exp_finish.add_argument("--output", default=None, help="private experiment directory")
    exp_finish.add_argument("--json", action="store_true")

    return parser


def _add_source_args(parser: argparse.ArgumentParser) -> None:
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--source",
        choices=("macos", "ios"),
        default=None,
        help="built-in read-only discovery scope",
    )
    group.add_argument(
        "--root", default=None, help="explicitly scoped directory containing copied keyboard data"
    )
    group.add_argument("--file", default=None, help="single file to analyse")


def _collect_sources(args: argparse.Namespace) -> list[DiscoveredSource]:
    if args.root:
        return discover_root(args.root)
    if args.file:
        from .discovery import _classify_file

        source = _classify_file(Path(args.file))
        source.source_id = Path(args.file).name
        return [source]
    if args.source == "macos":
        return discover_macos()
    if args.source == "ios":
        # iOS discovery requires an explicit directory; the --root form is
        # the safe default and this branch only exists for CLI symmetry.
        raise SystemExit("iOS discovery needs --root /path/to/copied/keyboard-data")
    raise SystemExit("no source selected")


def _print_json(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))


def _print_source_rows(sources: list[DiscoveredSource]) -> None:
    header = f"{'source_id':<58} {'class':<10} {'status':<13} {'size':>10} {'signature':<28} detail"
    print(header)
    print("-" * len(header))
    for source in sources:
        signature = (source.signature or {}).get("format_id", "-")
        detail = ""
        if source.parse_summary:
            summary = source.parse_summary
            detail = summary.get("status", "")
            if "record_count" in summary:
                detail += f" records={summary['record_count']}"
            if "complete" in summary:
                detail += f" complete={summary['complete']}"
        elif source.errors:
            detail = "; ".join(source.errors[:2])
        print(
            f"{source.source_id:<58} {source.kind:<10} {source.status:<13} "
            f"{str(source.size if source.size is not None else '-'):>10} "
            f"{str(signature):<28} {detail}"
        )


def _run_discover(args: argparse.Namespace) -> int:
    sources = _collect_sources(args)
    counts = aggregate_counts(sources)
    if args.json:
        _print_json(
            {
                "aggregate_counts": counts,
                "sources": [source.to_summary_dict() for source in sources],
            }
        )
        return EXIT_OK
    _print_source_rows(sources)
    print()
    print("Aggregate counts: " + ", ".join(f"{key}={value}" for key, value in counts.items()))
    return EXIT_OK


def _inspect_one(source: DiscoveredSource) -> dict[str, Any] | None:
    """Run the appropriate strict parser for one source (structural only)."""
    if source.path is None or source.status in ("missing", "empty", "inaccessible"):
        return None
    family = (source.signature or {}).get("family")
    if source.path.name == "dynamic.dat":
        # Header-only parser: validates the 24-byte header and reports the
        # body as unparsed. Never guesses at records.
        return parse_dynamic_dat_file(source.path).to_summary_dict()
    if family == "dynamic-dictionary":
        try:
            parsed = parse_dynamic_lexicon_file(source.path)
        except OSError as exc:
            return {"status": "inaccessible", "error": str(exc)}
        return parsed.to_summary_dict()
    if family == "sqlite" and source.path.name in ("TextReplacements.db", "UserDictionary.sqlite"):
        return parse_text_replacements(source.path).to_summary_dict()
    if family == "plist" and source.path.name == "Info.plist":
        return parse_info_plist(source)
    if source.path.name == "dynamic-counts.dat":
        return parse_dynamic_counts(source.path).to_summary_dict()
    if source.kind == "icloud-cdt":
        return parse_cdt_archive(source.path).to_summary_dict()
    if family == "zip":
        return inspect_icloud_zip(source.path).to_summary_dict()
    if source.path.name == "LocalDictionary" and family in ("text", None):
        return parse_local_dictionary(source.path).to_summary_dict()
    if family == "unknown":
        try:
            data = source.path.read_bytes()
        except OSError as exc:
            return {"status": "inaccessible", "error": str(exc)}
        return {"status": "unsupported", "structural": describe_bytes(data)}
    return {
        "status": "recognised_no_parser",
        "note": f"family {family!r} is recognised but has no vocabulary parser",
    }


def _run_inspect(args: argparse.Namespace) -> int:
    sources = _collect_sources(args)
    failures = 0
    for source in sources:
        summary = _inspect_one(source)
        if summary:
            source.parse_summary = summary
            if summary.get("status") in ("parsed", "complete"):
                source.status = "parsed"
        if source.status == "unsupported":
            failures += 1
        if source.status in ("inaccessible",) and source.path is not None:
            failures += 1
    counts = aggregate_counts(sources)
    if args.json:
        _print_json(
            {
                "aggregate_counts": counts,
                "sources": [source.to_summary_dict() for source in sources],
            }
        )
    else:
        if not args.summary_only:
            _print_source_rows(sources)
            print()
        print("Aggregate counts: " + ", ".join(f"{key}={value}" for key, value in counts.items()))
    return EXIT_FAIL if failures else EXIT_OK


def _run_extract(args: argparse.Namespace) -> int:
    sources = _collect_sources(args)
    result = extract_from_sources(sources, allow_partial=args.allow_partial)
    if not result.complete and not args.allow_partial:
        print("Extraction incomplete; refusing to write review files.", file=sys.stderr)
        for detail in result.incomplete_sources:
            print(f"  {detail['source_id']}: {detail['reason']}", file=sys.stderr)
        if args.json:
            _print_json({"status": "incomplete", **result.to_summary_dict()})
        return EXIT_FAIL

    output_dir = Path(args.output) if args.output else default_private_dir() / "review"
    ensure_private_dir(output_dir)
    records = deduplicate(result.records) if args.dedupe else result.records

    written: list[str] = []
    jsonl_path = output_dir / "entries.jsonl"
    write_jsonl(
        jsonl_path,
        records,
        include_metadata=not args.no_raw_metadata,
        allow_overwrite=args.overwrite,
    )
    written.append(str(jsonl_path))
    if args.format in ("csv", "all"):
        csv_path = output_dir / "entries.csv"
        write_csv(csv_path, records, allow_overwrite=args.overwrite)
        written.append(str(csv_path))
    if args.format in ("text", "all"):
        text_path = output_dir / "entries.txt"
        write_text(text_path, records, allow_overwrite=args.overwrite)
        written.append(str(text_path))

    summary_path = output_dir / "summary.json"
    summary = {
        "complete": result.complete,
        "allow_partial": args.allow_partial,
        "deduplicated": args.dedupe,
        "record_count": len(records),
        **result.to_summary_dict(),
    }
    if summary_path.exists() and not args.overwrite:
        print(f"refusing to overwrite summary: {summary_path}", file=sys.stderr)
        return EXIT_FAIL
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    written.append(str(summary_path))

    payload = {"status": "complete" if result.complete else "partial", **summary}
    if args.json:
        _print_json(payload)
    else:
        print(
            f"records={len(records)} complete={result.complete} parsed_sources="
            f"{len(result.parsed_sources)}"
        )
        for path in written:
            print(f"wrote {path}")
        for detail in result.skipped_sources:
            print(f"note: {detail['source_id']}: {detail['reason']}")
    return EXIT_OK if result.complete else EXIT_FAIL


def _run_export(args: argparse.Namespace) -> int:
    input_path = Path(args.input)
    if not input_path.is_file():
        print(f"input not found: {input_path}", file=sys.stderr)
        return EXIT_FAIL

    sidecar = input_path.parent / "summary.json"
    source_complete = True
    if sidecar.is_file():
        try:
            sidecar_data = json.loads(sidecar.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"cannot read sidecar summary: {exc}", file=sys.stderr)
            return EXIT_FAIL
        source_complete = bool(sidecar_data.get("complete", True))
    elif not args.allow_partial:
        print(
            "no extract summary.json next to the review file; cannot prove the "
            "extraction was complete. Re-run extract first, or pass "
            "--allow-partial for an explicitly unverified research export.",
            file=sys.stderr,
        )
        return EXIT_FAIL

    try:
        records = parse_jsonl(input_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"cannot load review file: {exc}", file=sys.stderr)
        return EXIT_FAIL

    locale = "" if args.locale == "all" else args.locale
    try:
        export_result = gboard_export.write_gboard_zip(
            records,
            path=args.output,
            version=args.gboard_version,
            default_locale=locale,
            pos_tag=args.pos,
            source_complete=source_complete,
            allow_partial=args.allow_partial,
            allow_overwrite=args.overwrite,
        )
    except gboard_export.GboardExportError as exc:
        print(f"export failed: {exc}", file=sys.stderr)
        return EXIT_FAIL

    if args.json:
        _print_json(export_result.to_dict())
    else:
        print(
            f"wrote {export_result.path} (rows={export_result.row_count}, "
            f"compatibility={export_result.compatibility})"
        )
    return EXIT_OK


def _run_export_heliboard(args: argparse.Namespace) -> int:
    try:
        result = heliboard_export.write_heliboard_export(
            vocabulary_path=args.vocabulary,
            ngrams_path=args.ngrams,
            output_dir=args.output,
            dictionary_type=args.dictionary_type,
            include_support_words=not args.no_support_words,
            bigram_mapping=args.bigram_mapping,
            bigram_rank_exponent=args.bigram_rank_exponent,
            dicttool_jar=args.dicttool,
            allow_overwrite=args.overwrite,
        )
    except heliboard_export.HeliBoardExportError as exc:
        print(f"export failed: {exc}", file=sys.stderr)
        return EXIT_FAIL

    if args.json:
        _print_json(result.to_dict())
    else:
        totals = result.totals
        print(
            "wrote HeliBoard dictionaries: "
            f"locales={len(result.locales)} words={totals.get('words_exported')} "
            f"bigrams={totals.get('bigrams_exported')} "
            f"quarantine={totals.get('quarantine_records')} "
            f"validation={'passed' if result.validation_ok else 'failed'}"
        )
        print(f"manifest: {result.manifest_path}")
        print(f"quarantine: {result.quarantine_path}")
        print(f"support words: {result.support_words_path}")
        for path in result.combined_files:
            print(f"combined: {path}")
        for path in result.dict_files:
            print(f"dict: {path}")
        for issue in result.issues:
            print(f"  issue: {issue}")
    return EXIT_OK if result.validation_ok else EXIT_FAIL


def _run_export_futo(args: argparse.Namespace) -> int:
    locales = None
    if args.locale and args.locale.lower() != "all":
        locales = [part.strip() for part in args.locale.split(",") if part.strip()]
    try:
        result = futo_export.write_futo_export(
            vocabulary_path=args.vocabulary,
            ngrams_path=args.ngrams,
            output_dir=args.output,
            bridge_path=args.bridge,
            locales=locales,
            allow_overwrite=args.overwrite,
        )
    except futo_export.FutoExportError as exc:
        print(f"export failed: {exc}", file=sys.stderr)
        return EXIT_FAIL
    if args.json:
        _print_json(result.to_dict())
    else:
        totals = result.totals
        print(
            "wrote FUTO v4 archives: "
            f"locales={len(result.locales)} unigrams={totals.get('unigrams_expected')} "
            f"bigrams={totals.get('bigrams_expected')} "
            f"trigrams={totals.get('trigrams_expected')} "
            f"quadgrams={totals.get('quadgrams_expected')} "
            f"five_plus_excluded={totals.get('ngram_five_plus_rows')} "
            f"duplicates={totals.get('ngram_duplicates')} "
            f"validation={'passed' if result.validation_ok else 'failed'}"
        )
        for path in result.archives:
            print(f"archive: {path}")
        print(f"summary: {result.output_dir}/summary.json")
        print(f"quarantine: {result.output_dir}/quarantine.jsonl")
        print(f"validation: {result.output_dir}/validation.json")
    return EXIT_OK if result.validation_ok else EXIT_FAIL


def _run_validate_heliboard(args: argparse.Namespace) -> int:
    try:
        report = heliboard_export.validate_heliboard_directory(args.dir, dicttool_jar=args.dicttool)
    except (OSError, ValueError, heliboard_export.HeliBoardExportError) as exc:
        print(f"validation failed: {exc}", file=sys.stderr)
        return EXIT_FAIL
    if args.json:
        _print_json(report)
    else:
        print(f"status={report['status']} locales={len(report['combined'])}")
        for issue in report["issues"]:
            print(f"  issue: {issue}")
    return EXIT_OK if report["status"] == "passed" else EXIT_FAIL


def _run_validate(args: argparse.Namespace) -> int:
    result = gboard_export.validate_gboard_archive(
        args.file, version=args.gboard_version, reference_path=args.reference
    )
    if args.json:
        _print_json(result.to_dict())
    else:
        print(
            f"status={result.status} version={result.version} rows={result.row_count} "
            f"duplicates={result.duplicate_rows} members={result.member_names} "
            f"reference_match={result.reference_match}"
        )
        for issue in result.issues:
            print(f"  issue: {issue}")
    return EXIT_OK if result.status == "valid" else EXIT_FAIL


def _run_snapshot(args: argparse.Namespace) -> int:
    sources = _collect_sources(args)
    output_dir = Path(args.output) if args.output else default_private_dir() / "snapshot"
    ensure_private_dir(output_dir)
    results = []
    failed = 0
    for source in sources:
        if source.path is None or source.status in ("missing", "inaccessible"):
            continue
        destination = output_dir / source.source_id
        try:
            digest = snapshot_source(source.path, destination, allow_overwrite=args.overwrite)
            results.append(
                {"source_id": source.source_id, "status": "copied", "sha256": digest[:16]}
            )
        except SnapshotError as exc:
            failed += 1
            results.append({"source_id": source.source_id, "status": "failed", "error": str(exc)})
    if args.json:
        _print_json({"snapshot_dir": str(output_dir), "results": results, "failed": failed})
    else:
        for result in results:
            print(
                f"{result['source_id']}: {result['status']}"
                + (f" ({result.get('error')})" if result.get("error") else "")
            )
    return EXIT_FAIL if failed else EXIT_OK


def _run_research(args: argparse.Namespace) -> int:
    if args.research_command == "diff":
        report = diff_directories(args.before, args.after)
        if args.json:
            _print_json(report)
        elif args.summary_only:
            print(
                f"added={report['added_files']} removed={report['removed_files']} "
                f"changed={report['changed_files']} unchanged={report['unchanged_files']}"
            )
        else:
            _print_json(report)
        return EXIT_OK
    if args.research_command == "binary":
        try:
            data = Path(args.file).read_bytes()
        except OSError as exc:
            print(f"cannot read file: {exc}", file=sys.stderr)
            return EXIT_FAIL
        payload = describe_bytes(data)
        if args.json:
            _print_json(payload)
        else:
            _print_json(payload)
        return EXIT_OK
    return EXIT_FAIL


def _experiment_dir(args: argparse.Namespace) -> Path:
    if args.output:
        return Path(args.output)
    return experiment.default_experiment_dir()


def _run_experiment(args: argparse.Namespace) -> int:
    from .research import experiment as exp

    directory = _experiment_dir(args)
    ensure_private_dir(directory)
    baseline_path = directory / "baseline_words.json"
    scenario_path = directory / "scenario.json"

    if args.experiment_command == "start":
        scenarios = {s.name: s for s in exp.available_scenarios()}
        scenario = scenarios[args.scenario]
        markers = [m.text for m in scenario.markers]
        snapshots = exp.capture_lexicon_snapshot()
        # Store only word *sets* in a private file so `finish` can diff exactly.
        baseline = {
            "scenario": scenario.name,
            "markers": markers,
            "words": {sid: sorted(snap.words()) for sid, snap in snapshots.items()},
            "fingerprints": {sid: snap.fingerprint() for sid, snap in snapshots.items()},
        }
        baseline_path.write_text(json.dumps(baseline, indent=2, sort_keys=True), encoding="utf-8")
        scenario_path.write_text(
            json.dumps({"markers": markers, "languages": sorted(snapshots)}, indent=2),
            encoding="utf-8",
        )
        instructions = exp.instruction_text(scenario)
        (directory / "instructions.txt").write_text(instructions, encoding="utf-8")
        if args.json:
            _print_json(
                {
                    "scenario": scenario.name,
                    "markers": markers,
                    "lexicon_record_counts": {
                        sid: snap.result.record_count for sid, snap in snapshots.items()
                    },
                    "instructions_file": str(directory / "instructions.txt"),
                }
            )
        else:
            print(instructions)
            print()
            print(f"Baseline captured for {len(snapshots)} lexicons.")
        return EXIT_OK

    if args.experiment_command == "finish":
        if not baseline_path.is_file() or not scenario_path.is_file():
            print("No baseline found; run `akm experiment start` first.", file=sys.stderr)
            return EXIT_FAIL
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        markers = baseline["markers"]
        marker_set = set(markers)
        after = exp.capture_lexicon_snapshot()
        report: dict[str, object] = {"scenario": baseline.get("scenario"), "lexicons": {}}
        lexicons = report["lexicons"]  # type: ignore[assignment]
        for sid, snap in after.items():
            before_words = set(baseline["words"].get(sid, []))
            after_words = snap.words()
            added = after_words - before_words
            removed = before_words - after_words
            lexicons[sid] = {
                "records_before": len(before_words),
                "records_after": len(after_words),
                "added": len(added),
                "removed": len(removed),
                "markers_seen_added": sorted(m for m in added if m in marker_set),
            }
        (directory / "result.json").write_text(
            json.dumps(report, indent=2, sort_keys=True), encoding="utf-8"
        )
        if args.json:
            _print_json(report)
        else:
            for sid, entry in lexicons.items():
                print(
                    f"{sid}: before={entry['records_before']} after={entry['records_after']} "
                    f"added={entry['added']} removed={entry['removed']} "
                    f"markers_seen={entry['markers_seen_added']}"
                )
            print(f"Result saved: {directory / 'result.json'}")
        return EXIT_OK
    return EXIT_FAIL


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "discover":
            return _run_discover(args)
        if args.command == "inspect":
            return _run_inspect(args)
        if args.command == "extract":
            return _run_extract(args)
        if args.command == "export":
            return _run_export(args)
        if args.command == "export-heliboard":
            return _run_export_heliboard(args)
        if args.command == "export-futo":
            return _run_export_futo(args)
        if args.command == "validate-heliboard":
            return _run_validate_heliboard(args)
        if args.command == "validate":
            return _run_validate(args)
        if args.command == "snapshot":
            return _run_snapshot(args)
        if args.command == "experiment":
            return _run_experiment(args)
        if args.command == "research":
            return _run_research(args)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_FAIL
    parser.error("unknown command")
    return EXIT_FAIL


if __name__ == "__main__":
    raise SystemExit(main())
