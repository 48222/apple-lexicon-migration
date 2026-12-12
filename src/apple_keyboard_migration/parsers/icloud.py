"""Structural inspection of the iCloud TextInput dictionaries baseline ZIP.

Only archive structure and member signatures are reported. Members are never
extracted to disk, and member names are only printed when they match the
documented baseline set; other members are reported anonymously. Placeholder
files are never downloaded.
"""

from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..formats import detect

KNOWN_MEMBER_NAMES = (
    "metadata",
    "model",
    "gcmodel",
    "storeFilenameToData",
    "storeFilename",
)

STATUS_PARSED = "parsed"
STATUS_INVALID_ZIP = "invalid_zip"
STATUS_INVALID = "invalid"
STATUS_INACCESSIBLE = "inaccessible"
STATUS_UNSUPPORTED = "unsupported"


@dataclass(slots=True)
class ICloudZipSummary:
    status: str
    member_count: int = 0
    total_uncompressed_bytes: int = 0
    members: list[dict[str, Any]] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "member_count": self.member_count,
            "total_uncompressed_bytes": self.total_uncompressed_bytes,
            "members": self.members,
            "issues": self.issues,
        }


def inspect_icloud_zip(path: str | Path) -> ICloudZipSummary:
    summary = ICloudZipSummary(status=STATUS_INACCESSIBLE)
    try:
        archive = zipfile.ZipFile(path, "r")
    except OSError as exc:
        summary.issues.append(f"cannot open archive: {exc}")
        return summary
    except zipfile.BadZipFile as exc:
        summary.status = STATUS_INVALID_ZIP
        summary.issues.append(str(exc))
        return summary

    try:
        infos = archive.infolist()
        summary.status = STATUS_PARSED
        summary.member_count = len(infos)
        for index, info in enumerate(infos):
            summary.total_uncompressed_bytes += info.file_size
            member: dict[str, Any] = {
                # Member names other than the documented baseline set may be
                # personal; report them anonymously.
                "name": info.filename
                if info.filename in KNOWN_MEMBER_NAMES
                else f"member_{index + 1}",
                "name_known": info.filename in KNOWN_MEMBER_NAMES,
                "uncompressed_size": info.file_size,
                "compressed_size": info.compress_size,
                "is_dir": info.is_dir(),
            }
            if not info.is_dir():
                try:
                    with archive.open(info, "r") as handle:
                        prefix = handle.read(512)
                    signature = detect(prefix)
                    member["signature"] = {
                        "family": signature.family,
                        "format_id": signature.format_id,
                    }
                except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
                    member["signature"] = {"family": "unreadable", "format_id": "unreadable"}
                    member["issue"] = str(exc)
            summary.members.append(member)
        return summary
    finally:
        archive.close()


@dataclass(slots=True)
class CdtEntry:
    phrase: str
    shortcut: str
    timestamp: int | None

    def to_private_dict(self) -> dict[str, Any]:
        return {"phrase": self.phrase, "shortcut": self.shortcut, "timestamp": self.timestamp}


@dataclass(slots=True)
class CdtResult:
    status: str
    cd_version: int | None = None
    transaction_number: int | None = None
    entity_names: list[str] = field(default_factory=list)
    peer_count: int = 0
    inserted: list[CdtEntry] = field(default_factory=list)
    deleted_count: int = 0
    updated_count: int = 0
    issues: list[str] = field(default_factory=list)

    @property
    def parsed(self) -> bool:
        return self.status == STATUS_PARSED

    @property
    def carries_learned_vocabulary(self) -> bool:
        """True only if the entity names include learned-word entities."""
        learned = {"DynamicLexiconEntry", "LearnedWord"}
        return any(name in learned for name in self.entity_names)

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "cd_version": self.cd_version,
            "transaction_number": self.transaction_number,
            "entity_names": self.entity_names,
            "peer_count": self.peer_count,
            "inserted_count": len(self.inserted),
            "deleted_count": self.deleted_count,
            "updated_count": self.updated_count,
            "carries_learned_vocabulary": self.carries_learned_vocabulary,
            "issues": self.issues,
        }


def parse_cdt_archive(path: str | Path) -> CdtResult:
    """Parse a ``*.cdt`` iCloud change-record archive.

    The archive holds one member, ``contents``, a binary plist with keys
    ``cdVersion``, ``transactionNumber``, ``entityNames``, ``peerIDs``,
    ``inserted``, ``deleted``, ``updated`` and various ID arrays. Only
    ``UserDictionaryEntry`` entities (text-replacement style phrase/shortcut
    records) have been observed; learned lexicon entities have not.
    """
    import plistlib

    result = CdtResult(status=STATUS_INACCESSIBLE)
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            if "contents" not in names:
                result.status = STATUS_UNSUPPORTED
                result.issues.append(f"no 'contents' member (has {names!r})")
                return result
            raw = archive.read("contents")
    except (OSError, zipfile.BadZipFile) as exc:
        result.issues.append(f"cannot open cdt: {exc}")
        return result
    try:
        payload = plistlib.loads(raw)
    except (plistlib.InvalidFileException, ValueError) as exc:
        result.status = STATUS_INVALID
        result.issues.append(f"contents is not a plist: {exc}")
        return result
    if not isinstance(payload, dict):
        result.status = STATUS_UNSUPPORTED
        result.issues.append("contents plist is not a dictionary")
        return result

    result.status = STATUS_PARSED
    result.cd_version = payload.get("cdVersion")
    result.transaction_number = payload.get("transactionNumber")
    entity_names = payload.get("entityNames") or []
    result.entity_names = [str(name) for name in entity_names]
    result.peer_count = len(payload.get("peerIDs") or [])
    inserted = payload.get("inserted") or {}
    deleted = payload.get("deleted") or {}
    updated = payload.get("updated") or {}
    result.deleted_count = len(deleted)
    result.updated_count = len(updated)
    for record_id, record in inserted.items():
        if not isinstance(record, dict):
            result.issues.append(f"inserted {record_id!r} is not a dictionary")
            continue
        phrase = record.get("phrase")
        shortcut = record.get("shortcut")
        if not isinstance(phrase, str) or phrase == "":
            result.issues.append(f"inserted {record_id!r} has no usable phrase")
            continue
        if "\x00" in phrase or (isinstance(shortcut, str) and "\x00" in shortcut):
            result.issues.append(f"inserted {record_id!r} contains NUL; skipped")
            continue
        result.inserted.append(
            CdtEntry(
                phrase=phrase,
                shortcut=shortcut if isinstance(shortcut, str) else "",
                timestamp=record.get("timestamp")
                if isinstance(record.get("timestamp"), int)
                else None,
            )
        )
    return result


def discover_icloud_dictionaries(base_dir: str | Path) -> list[dict[str, Any]]:
    """Summarise the iCloud TextInput dictionaries tree (no words).

    Reports the baseline ZIP, per-device directories and ``.cdt`` change
    records. Per-device UUIDs are replaced with stable anonymous labels.
    """
    base = Path(base_dir)
    if not base.is_dir():
        return []
    summaries: list[dict[str, Any]] = []
    for entry in sorted(base.iterdir()):
        if entry.name.startswith("."):
            continue
        is_device = entry.name.startswith("mobile~")
        label = "device_" + str(abs(hash(entry.name)) % 10000) if is_device else entry.name
        cdt_files = sorted(p.name for p in entry.rglob("*.cdt"))
        summaries.append(
            {
                "label": label,
                "is_device_dir": is_device,
                "cdt_count": len(cdt_files),
                "has_nonreceipt_cdt": any("receipt" not in n for n in cdt_files),
            }
        )
    return summaries
