"""Read-only source discovery.

Discovery distinguishes missing, empty, inaccessible, recognised, unsupported
and parsed files. ``source_id`` values are logical, non-identifying relative
paths (for the macOS source they are anchored at the home library, e.g.
``LanguageModeling/en_US-dynamic.lm/dynamic-lexicon.dat``). Absolute personal
paths are stored on the object for local actions but are never part of a
summary. Directory names are locale hints, not proof of language.

Scanning is bounded to explicitly scoped roots and never follows symlinks out
of them.
"""

from __future__ import annotations

import os
import plistlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .formats import detect_file

STATUS_MISSING = "missing"
STATUS_EMPTY = "empty"
STATUS_INACCESSIBLE = "inaccessible"
STATUS_RECOGNISED = "recognised"
STATUS_UNSUPPORTED = "unsupported"
STATUS_PARSED = "parsed"

ALL_STATUSES = (
    STATUS_MISSING,
    STATUS_EMPTY,
    STATUS_INACCESSIBLE,
    STATUS_RECOGNISED,
    STATUS_UNSUPPORTED,
    STATUS_PARSED,
)

LANGUAGE_MODELING_DIR = "LanguageModeling"
KEYBOARD_SERVICES_DIR = "KeyboardServices"
SPELLING_DIR = "Spelling"
ICLOUD_DICTIONARIES_DIR = "Mobile Documents/com~apple~TextInput/Dictionaries"

# Documented iCloud baseline archive members (not personal by nature).
ICLOUD_BASELINE_MEMBERS = (
    "metadata",
    "model",
    "gcmodel",
    "storeFilenameToData",
    "storeFilename",
)

# Files researched per dynamic language model directory.
DYNAMIC_LM_FILES = (
    "dynamic-lexicon.dat",
    "Info.plist",
    "dynamic.dat",
    "meta.dat",
    "tags.dat",
)

# Research targets are discovered and structurally inspected but never
# treated as vocabulary sources. They do not block extraction.
RESEARCH_SOURCE_NAMES = (
    "dynamic.dat",
    "meta.dat",
    "tags.dat",
    "dynamic-counts.dat",
)


@dataclass(slots=True)
class DiscoveredSource:
    """One discovered artefact plus its structural classification."""

    source_id: str
    path: Path | None = None
    kind: str = "file"  # file | sqlite-db | plist | zip | text | dynamic-lexicon
    status: str = STATUS_MISSING
    size: int | None = None
    signature: dict[str, object] | None = None
    locale_hint: str | None = None
    parse_summary: dict[str, object] | None = None
    errors: list[str] = field(default_factory=list)

    @property
    def research_target(self) -> bool:
        """True for structurally inspected, non-vocabulary research files."""
        return self.path is not None and self.path.name in RESEARCH_SOURCE_NAMES

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "kind": self.kind,
            "status": self.status,
            "size": self.size,
            "signature": self.signature,
            "locale_hint": self.locale_hint,
            "research_target": self.research_target,
            "parse_summary": self.parse_summary,
            "errors": self.errors,
        }

    def read_prefix(self, length: int = 512) -> bytes:
        if self.path is None:
            raise ValueError("source has no filesystem path")
        try:
            with open(self.path, "rb") as handle:
                return handle.read(length)
        except OSError:
            return b""


def _classify_file(path: Path) -> DiscoveredSource:
    """Classify one existing file by access, size and signature."""
    if not path.exists():
        return DiscoveredSource(source_id="", path=path, status=STATUS_MISSING)
    try:
        stat = path.stat()
    except PermissionError:
        return DiscoveredSource(
            source_id="", path=path, status=STATUS_INACCESSIBLE, errors=["permission denied"]
        )
    except OSError as exc:
        return DiscoveredSource(
            source_id="", path=path, status=STATUS_INACCESSIBLE, errors=[str(exc)]
        )

    size = stat.st_size
    if size == 0:
        return DiscoveredSource(source_id="", path=path, status=STATUS_EMPTY, size=0)

    signature = detect_file(path)
    if signature is None:
        return DiscoveredSource(
            source_id="",
            path=path,
            status=STATUS_INACCESSIBLE,
            size=size,
            errors=["unreadable file"],
        )

    kind = signature.family
    status = STATUS_RECOGNISED if signature.family != "unknown" else STATUS_UNSUPPORTED
    return DiscoveredSource(
        source_id="",
        path=path,
        kind=kind,
        status=status,
        size=size,
        signature=signature.to_dict(),
    )


def _dynamic_lm_sources(library: Path) -> list[DiscoveredSource]:
    """All ``*-dynamic.lm`` model directories, every language, never just English."""
    model_root = library / LANGUAGE_MODELING_DIR
    sources: list[DiscoveredSource] = []
    if not model_root.is_dir():
        return sources
    try:
        children = sorted(model_root.iterdir())
    except OSError:
        return sources
    for child in children:
        if not child.is_dir() or child.is_symlink():
            continue
        locale_hint = child.name
        for filename in DYNAMIC_LM_FILES:
            file_path = child / filename
            source = _classify_file(file_path)
            source.source_id = f"{LANGUAGE_MODELING_DIR}/{child.name}/{filename}"
            source.locale_hint = locale_hint
            sources.append(source)
    return sources


def _manifest_sources(library: Path) -> list[DiscoveredSource]:
    """Fixed per-user sources outside the dynamic model directories."""
    entries = [
        (f"{KEYBOARD_SERVICES_DIR}/TextReplacements.db", None, "sqlite-db"),
        (f"{KEYBOARD_SERVICES_DIR}/TextReplacements.db-wal", None, "sqlite-wal"),
        (f"{KEYBOARD_SERVICES_DIR}/TextReplacements.db-shm", None, "sqlite-shm"),
        (f"{SPELLING_DIR}/LocalDictionary", None, "text"),
        (f"{SPELLING_DIR}/dynamic-counts.dat", None, "dynamic-counts"),
        (
            f"Containers/com.apple.AppleSpell/Data/{SPELLING_DIR}",
            None,
            "directory",
        ),
    ]
    sources: list[DiscoveredSource] = []
    for source_id, _hint, kind in entries:
        path = library / source_id
        if path.is_dir():
            source = DiscoveredSource(
                source_id=source_id,
                path=path,
                kind=kind,
                status=STATUS_RECOGNISED,
                size=None,
                signature={"family": "directory", "format_id": "directory", "detail": ""},
            )
            try:
                source.size = sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
            except OSError:
                source.size = None
        else:
            source = _classify_file(path)
            source.source_id = source_id
            source.kind = kind
        sources.append(source)
    return sources


def _icloud_sources(library: Path) -> list[DiscoveredSource]:
    """Discover baseline ZIPs, per-device CDTs and the export-format ZIPs.

    The iCloud tree stores, under hashed directories:
      * ``.baseline/.../baseline.zip``            (full snapshot)
      * ``mobile~<UUID>/.../<name>.<n>.cdt``      (one change record)
      * ``mobile~<UUID>/.../receipt.0.cdt``       (sync receipt)

    Device UUIDs are replaced with anonymous labels in ``source_id`` so that
    summaries never expose identifying identifiers. Only file presence and
    type are reported here; contents are handled by the parsers.
    """
    dictionaries = library / ICLOUD_DICTIONARIES_DIR
    sources: list[DiscoveredSource] = []
    if not dictionaries.is_dir():
        return sources
    try:
        children = sorted(dictionaries.iterdir())
    except OSError:
        return sources
    device_labels: dict[str, str] = {}
    for child in children:
        if child.is_file() and not child.is_symlink():
            source = _classify_file(child)
            source.source_id = f"{ICLOUD_DICTIONARIES_DIR}/{child.name}"
            if source.signature and source.signature.get("family") == "zip":
                source.kind = "icloud-baseline-zip"
            sources.append(source)
        elif child.is_dir() and child.name.startswith("mobile~"):
            device_labels[child.name] = f"device_{len(device_labels) + 1:02d}"
    # Walk into hashed subtrees for baseline and CDT files.
    try:
        all_files = [p for p in dictionaries.rglob("*") if p.is_file()]
    except OSError:
        all_files = []
    for path in sorted(all_files):
        if path.parent == dictionaries and path.suffix == ".zip":
            continue  # already listed as a top-level baseline zip
        relative = path.relative_to(dictionaries)
        parts = relative.parts
        device = next((p for p in parts if p.startswith("mobile~")), None)
        label = device_labels.get(device, "baseline") if device else "baseline"
        name = path.name
        if name == "baseline.zip":
            source_id = f"{ICLOUD_DICTIONARIES_DIR}/baseline/{name}"
            kind = "icloud-baseline-zip"
        elif name.endswith(".cdt"):
            # Sequence-number CDTs and drop random names/UUIDs.
            prefix = f"{ICLOUD_DICTIONARIES_DIR}/{label}/cdt/"
            existing = sum(1 for s in sources if s.source_id.startswith(prefix))
            source_id = f"{prefix}record_{existing + 1}.cdt"
            kind = "icloud-cdt"
        else:
            source_id = f"{ICLOUD_DICTIONARIES_DIR}/{label}/other"
            kind = "icloud-other"
        source = _classify_file(path)
        source.source_id = source_id
        source.kind = kind
        sources.append(source)
    return sources


def discover_macos(home: str | os.PathLike[str] | None = None) -> list[DiscoveredSource]:
    """Discover the macOS source matrix under the user's home library.

    Read-only by design: no elevation, no backup creation, no writes.
    """
    root = Path(home).expanduser() if home is not None else Path.home()
    library = root / "Library"
    if not library.is_dir():
        return []
    sources = [
        *_dynamic_lm_sources(library),
        *_manifest_sources(library),
        *_icloud_sources(library),
    ]
    return sources


def discover_root(root: str | os.PathLike[str]) -> list[DiscoveredSource]:
    """Discover files inside an explicitly scoped root directory.

    Symlinked directories are never followed, keeping the scan inside the
    operator-provided root. Every discovered file gets a POSIX-style relative
    source id.
    """
    root_path = Path(root)
    if not root_path.is_dir():
        return []
    sources: list[DiscoveredSource] = []
    for dirpath, dirnames, filenames in os.walk(root_path, followlinks=False):
        # Prune symlinked directories so the walk cannot escape the root.
        dirnames[:] = [name for name in dirnames if not (Path(dirpath) / name).is_symlink()]
        for filename in sorted(filenames):
            file_path = Path(dirpath) / filename
            if file_path.is_symlink():
                continue
            relative = file_path.relative_to(root_path).as_posix()
            source = _classify_file(file_path)
            source.source_id = relative
            sources.append(source)
    return sources


def parse_info_plist(source: DiscoveredSource) -> dict[str, Any] | None:
    """Read a per-language Info.plist and summarise keys/types only.

    Values are never returned for arbitrary files; for the known macOS
    LanguageModeling plists only key names and value types are exposed.
    """
    if source.path is None or source.status not in (STATUS_RECOGNISED,):
        return None
    try:
        with open(source.path, "rb") as handle:
            plist = plistlib.load(handle)
    except (OSError, plistlib.InvalidFileException) as exc:
        return {"status": "invalid", "error": str(exc)}
    if not isinstance(plist, dict):
        return {"status": "unsupported", "error": "top-level plist value is not a dictionary"}
    return {
        "status": STATUS_PARSED,
        "top_level_keys": sorted(str(key) for key in plist),
        "value_types": {str(key): type(value).__name__ for key, value in plist.items()},
    }


def aggregate_counts(sources: list[DiscoveredSource]) -> dict[str, int]:
    counts = {status: 0 for status in ALL_STATUSES}
    counts["total"] = 0
    for source in sources:
        counts[source.status] = counts.get(source.status, 0) + 1
        counts["total"] += 1
    return counts
