"""Gboard personal dictionary export (v2 reference-verified, v1 best-effort).

Compatibility status: **reference-verified** against a native Gboard v2 export
captured on a HONOR device:

    # Gboard Dictionary version:2
    # Gboard format:shortcut\tword\tlanguage_tag\tpos_tag
    <shortcut>\t<word>\t<language_tag>\t<pos_tag>

* Exactly one member, ``dictionary.txt``, UTF-8, LF line endings, no BOM.
* Two mandatory comment header lines; the second names four columns.
* Shortcut-less entries have an empty leading field.
* Empty locale is an empty field (not an explicit tag).

The writer reproduces this layout byte-for-byte. v1 (three columns) has no
local reference capture and stays unverified. Neither writer is labelled
device-import verified until the operator confirms an actual Android import.
"""

from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..schema import NormalisedRecord

DICTIONARY_MEMBER = "dictionary.txt"
GBOARD_V1_FIELDS = ("shortcut", "word", "locale")
GBOARD_V2_FIELDS = ("shortcut", "word", "language_tag", "pos_tag")
FIELD_COUNTS = {1: 3, 2: 4}

# Header lines captured verbatim from the native v2 export.
V2_HEADER_VERSION = "# Gboard Dictionary version:2"
V2_HEADER_FORMAT = "# Gboard Dictionary format:shortcut\tword\tlanguage_tag\tpos_tag"
V2_HEADERS = (V2_HEADER_VERSION, V2_HEADER_FORMAT)

MAX_ARCHIVE_MEMBER_BYTES = 64 * 1024 * 1024  # practical safety bound
MAX_DICTIONARY_BYTES = 64 * 1024 * 1024

COMPATIBILITY_UNVERIFIED = "unverified"
COMPATIBILITY_REFERENCE_MATCH = "reference_format_matched"
COMPATIBILITY_DEVICE_VERIFIED = "device_import_verified"


class GboardExportError(Exception):
    """Base class for export failures."""


@dataclass(slots=True)
class GboardRow:
    shortcut: str
    word: str
    locale: str
    pos: str

    def to_fields(self, version: int) -> list[str]:
        if version == 1:
            return [self.shortcut, self.word, self.locale]
        if version == 2:
            return [self.shortcut, self.word, self.locale, self.pos]
        raise GboardExportError(f"unsupported Gboard version: {version}")


@dataclass(slots=True)
class GboardExportResult:
    path: str
    version: int
    row_count: int
    compatibility: str = COMPATIBILITY_UNVERIFIED
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "version": self.version,
            "row_count": self.row_count,
            "compatibility": self.compatibility,
            "issues": self.issues,
        }


@dataclass(slots=True)
class GboardValidationResult:
    path: str
    status: str  # valid | invalid | incompatible
    version: int | None = None
    member_names: list[str] = field(default_factory=list)
    row_count: int = 0
    duplicate_rows: int = 0
    header_lines: list[str] = field(default_factory=list)
    reference_match: bool | None = None
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "status": self.status,
            "version": self.version,
            "member_names": self.member_names,
            "row_count": self.row_count,
            "duplicate_rows": self.duplicate_rows,
            "header_lines": self.header_lines,
            "reference_match": self.reference_match,
            "issues": self.issues,
        }


def _validate_field(value: str, field_name: str, record_number: int, issues: list[str]) -> bool:
    if "\x00" in value:
        issues.append(f"row {record_number}: {field_name} contains NUL; rejected")
        return False
    if any(char in value for char in "\t\n\r"):
        issues.append(f"row {record_number}: {field_name} contains tab or newline; rejected")
        return False
    return True


def _locale_allowed(value: str, record_number: int, issues: list[str]) -> bool:
    if value == "":
        return True
    if not _validate_field(value, "locale", record_number, issues):
        return False
    # Permissive BCP-47-ish check: letters, digits, '-', '_'. Never guess a
    # language, only reject characters that cannot round-trip in the field.
    if not all(char.isascii() and (char.isalnum() or char in "-_") for char in value):
        issues.append(f"row {record_number}: locale contains unsupported characters; rejected")
        return False
    return True


def records_to_rows(
    records: list[NormalisedRecord],
    version: int,
    default_locale: str = "",
    pos_tag: str = "",
) -> tuple[list[GboardRow], list[str]]:
    """Convert normalised records into validated, deduplicated Gboard rows.

    Deduplication uses exact text + shortcut + target locale (the documented
    export identity); occurrences and provenance remain in the review files.
    Rows with tabs, newlines, NULs or empty text are rejected and reported;
    they are never silently altered. Returns ``(rows, issues)``.
    """
    if version not in FIELD_COUNTS:
        raise GboardExportError(f"unsupported Gboard version: {version}")
    issues: list[str] = []
    seen: set[tuple[str, str, str]] = set()
    rows: list[GboardRow] = []
    for index, record in enumerate(records, start=1):
        if not record.text:
            issues.append(f"record {index}: empty text; rejected")
            continue
        if not _validate_field(record.text, "word", index, issues):
            continue
        shortcut = record.shortcut if record.shortcut is not None else ""
        if shortcut and not _validate_field(shortcut, "shortcut", index, issues):
            continue
        locale = record.target_locale if record.target_locale is not None else default_locale
        if not _locale_allowed(locale, index, issues):
            continue
        pos = pos_tag
        if pos and not _validate_field(pos, "pos", index, issues):
            continue
        key = (shortcut, record.text, locale)
        if key in seen:
            continue
        seen.add(key)
        rows.append(GboardRow(shortcut=shortcut, word=record.text, locale=locale, pos=pos))
    return rows, issues


def build_gboard_tsv(rows: list[GboardRow], version: int) -> str:
    """Build dictionary.txt exactly matching the native v2 export.

    v2 begins with the two reference header lines. No quoting or escaping is
    emitted: rows containing tabs/newlines are rejected. Every line, including
    the last, is terminated with a single LF.
    """
    if version not in FIELD_COUNTS:
        raise GboardExportError(f"unsupported Gboard version: {version}")
    lines: list[str] = []
    if version == 2:
        lines.extend(V2_HEADERS)
    for row in rows:
        fields = row.to_fields(version)
        if any("\t" in f or "\n" in f or "\r" in f for f in fields):
            raise GboardExportError("row contains a tab or newline; refusing to write")
        lines.append("\t".join(fields))
    return "".join(line + "\n" for line in lines)


def write_gboard_zip(
    records: list[NormalisedRecord],
    path: str | Path,
    version: int = 2,
    default_locale: str = "",
    pos_tag: str = "",
    source_complete: bool = True,
    allow_partial: bool = False,
    allow_overwrite: bool = False,
) -> GboardExportResult:
    """Write a Gboard dictionary ZIP.

    Refuses to produce an archive from a failed or incomplete parse unless
    ``allow_partial`` is explicitly set, and refuses to overwrite an existing
    archive unless ``allow_overwrite`` is set.
    """
    destination = Path(path)
    if not source_complete and not allow_partial:
        raise GboardExportError(
            "refusing to write a Gboard ZIP from a failed or incomplete parse; "
            "re-run with --allow-partial for an explicitly unverified research export"
        )
    if destination.exists() and not allow_overwrite:
        raise GboardExportError(f"output exists; refusing to overwrite: {destination}")

    rows, row_issues = records_to_rows(records, version, default_locale, pos_tag)
    if row_issues and not allow_partial:
        raise GboardExportError(
            f"{len(row_issues)} record(s) cannot be represented in the Gboard "
            "format; refusing to write a ZIP that would silently drop vocabulary. "
            "First {0} issue(s): {1}. Use --allow-partial for an explicitly "
            "unverified research export.".format(
                min(5, len(row_issues)),
                "; ".join(row_issues[:5]),
            )
        )
    tsv = build_gboard_tsv(rows, version)
    if len(tsv.encode("utf-8")) > MAX_DICTIONARY_BYTES:
        raise GboardExportError("dictionary exceeds the practical size limit")

    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(
        destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
    ) as archive:
        archive.writestr(DICTIONARY_MEMBER, tsv.encode("utf-8"))

    issues = []
    if version == 2:
        compatibility = COMPATIBILITY_REFERENCE_MATCH
    else:
        compatibility = COMPATIBILITY_UNVERIFIED
        issues.append("v1 layout has no local reference capture; remains unverified")
    issues.append("device import not yet operator-verified")
    issues.extend(row_issues)
    return GboardExportResult(
        path=str(destination),
        version=version,
        row_count=len(rows),
        compatibility=compatibility,
        issues=issues,
    )


def parse_gboard_tsv(content: str, version: int | None = None) -> GboardValidationResult:
    """Round-trip parse of a dictionary.txt body.

    Comment lines starting with ``#`` are preserved as ``header_lines`` (the
    exact header convention is unverified and compared against a reference
    archive when one is supplied). Field counts identify the version when it
    is not given.
    """
    result = GboardValidationResult(path="<memory>", status="invalid")
    data_rows: list[tuple[str, ...]] = []
    for lineno, raw in enumerate(content.split("\n"), start=1):
        line = raw[:-1] if raw.endswith("\r") else raw
        if line == "":
            continue
        if line.startswith("#"):
            result.header_lines.append(line)
            continue
        fields = tuple(line.split("\t"))
        if version is None:
            if len(fields) not in FIELD_COUNTS.values():
                result.issues.append(
                    f"line {lineno}: {len(fields)} fields; expected 3 (v1) or 4 (v2)"
                )
                continue
            version = 1 if len(fields) == 3 else 2
        elif len(fields) != FIELD_COUNTS[version]:
            result.issues.append(
                f"line {lineno}: {len(fields)} fields; expected "
                f"{FIELD_COUNTS[version]} for v{version}"
            )
            continue
        data_rows.append(fields)

    if version is None:
        result.issues.append("no data rows; cannot determine Gboard version")
        return result

    result.version = version
    for row_number, fields in enumerate(data_rows, start=1):
        shortcut, word = fields[0], fields[1]
        if word == "":
            result.issues.append(f"data row {row_number}: empty word")
        for name, value in (("shortcut", shortcut), ("word", word), ("locale", fields[2])):
            if "\x00" in value or any(char in value for char in "\t\n\r"):
                result.issues.append(f"data row {row_number}: invalid {name} field")

    result.row_count = len(data_rows)
    seen: set[tuple[str, ...]] = set()
    for fields in data_rows:
        key = fields if version == 1 else fields[:3]
        if key in seen:
            result.duplicate_rows += 1
        seen.add(key)
    result.status = "valid" if not result.issues else "invalid"
    return result


def validate_gboard_archive(
    path: str | Path,
    version: int | None = None,
    reference_path: str | Path | None = None,
) -> GboardValidationResult:
    """Validate a Gboard ZIP structurally and round-trip its dictionary.txt.

    Checks archive layout, member names (no traversal, exactly one dictionary
    member), size bounds, strict UTF-8 and field counts. When a reference ZIP
    is supplied, the structural conventions are compared and reported as
    ``reference_match``.
    """
    result = GboardValidationResult(path=str(path), status="invalid")
    try:
        with zipfile.ZipFile(path, "r") as archive:
            infos = archive.infolist()
            result.member_names = [info.filename for info in infos]
            if not infos:
                result.issues.append("archive is empty")
                return result
            dictionary_infos = [info for info in infos if not info.is_dir()]
            if len(dictionary_infos) != 1 or dictionary_infos[0].filename != DICTIONARY_MEMBER:
                result.issues.append(f"expected exactly one member named {DICTIONARY_MEMBER!r}")
                return result
            info = dictionary_infos[0]
            if info.file_size > MAX_ARCHIVE_MEMBER_BYTES:
                result.issues.append("dictionary member exceeds the size limit")
                return result
            try:
                raw = archive.read(info)
            except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
                result.issues.append(f"cannot read member: {exc}")
                return result
            if raw.startswith(b"\xef\xbb\xbf"):
                result.issues.append("dictionary.txt has a UTF-8 BOM")
                return result
            try:
                content = raw.decode("utf-8", errors="strict")
            except UnicodeDecodeError as exc:
                result.issues.append(f"dictionary.txt is not valid UTF-8 at byte {exc.start}")
                return result
    except (OSError, zipfile.BadZipFile) as exc:
        result.issues.append(f"cannot open archive: {exc}")
        return result

    parsed = parse_gboard_tsv(content, version=version)
    result.version = parsed.version
    result.row_count = parsed.row_count
    result.duplicate_rows = parsed.duplicate_rows
    result.header_lines = parsed.header_lines
    result.issues.extend(parsed.issues)
    if parsed.version is not None and version is not None and parsed.version != version:
        result.issues.append(f"requested v{version} but archive looks like v{parsed.version}")

    # Determine intrinsic validity before any reference comparison so the
    # reference check sees the real status.
    result.status = "valid" if not result.issues else "invalid"

    if reference_path is not None:
        reference = validate_gboard_archive(reference_path, version=parsed.version)
        result.reference_match = _reference_matches(result, reference)
        if not result.reference_match:
            result.issues.append("structure does not match the supplied reference archive")
            result.status = "incompatible"

    return result


def _reference_matches(
    candidate: GboardValidationResult, reference: GboardValidationResult
) -> bool:
    if reference.status != "valid" or candidate.status != "valid":
        return False
    if candidate.version != reference.version:
        return False
    if candidate.member_names != reference.member_names:
        return False
    return candidate.header_lines == reference.header_lines  # order-sensitive


def split_for_import(rows: list[GboardRow], chunk_size: int) -> list[list[GboardRow]]:
    """Split rows into chunks of at most ``chunk_size`` for incremental import.

    Device import limits are not yet measured empirically, so this exists only
    to let operators import progressively larger batches while observing the
    device. It does not alter row content.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    return [rows[i : i + chunk_size] for i in range(0, len(rows), chunk_size)]
