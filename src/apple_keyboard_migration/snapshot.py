"""Private local snapshots.

Snapshots copy sources into an operator-owned private directory outside the
repository (default ``~/KeyboardMigration-private``). Original files are never
modified. Copies detect concurrent changes, refuse accidental overwrites, and
get owner-only permissions on POSIX systems. SQLite sources are copied with
the SQLite backup API so WAL-mode databases are captured consistently without
checkpointing or modifying the originals.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import shutil
import sqlite3
import stat
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PRIVATE_DIR_NAME = "KeyboardMigration-private"

CHUNK_SIZE = 1024 * 1024


class SnapshotError(Exception):
    """Base class for snapshot failures."""


class RefuseOverwriteError(SnapshotError):
    """A destination file already exists with different content."""


class ChangedDuringCopyError(SnapshotError):
    """The source changed while it was being copied."""


@dataclass(slots=True)
class SnapshotResult:
    source_id: str
    destination: str | None = None
    status: str = "skipped"  # copied | identical | overwritten | failed
    sha256: str | None = None
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "status": self.status,
            "sha256": self.sha256,
            "errors": self.errors,
        }


def default_private_dir() -> Path:
    return Path.home() / PRIVATE_DIR_NAME


def _apply_owner_only_permissions(path: Path) -> None:
    if os.name == "posix":
        try:
            if path.is_dir():
                path.chmod(stat.S_IRUSR | stat.S_IWUSR | stat.S_IXUSR)
            else:
                path.chmod(stat.S_IRUSR | stat.S_IWUSR)
        except OSError:
            pass  # Permissions are best effort on filesystems without chmod.


def ensure_private_dir(directory: str | os.PathLike[str]) -> Path:
    """Create (or verify) the private output directory with owner-only mode."""
    path = Path(directory).expanduser()
    path.mkdir(parents=True, exist_ok=True)
    if not path.is_dir():
        raise SnapshotError(f"not a directory: {path}")
    # Only the private directory itself is tightened; never touch home or
    # other pre-existing parent directories.
    _apply_owner_only_permissions(path)
    return path


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def copy_file_snapshot(source: Path, destination: Path, allow_overwrite: bool = False) -> str:
    """Copy one file to a private destination, refusing to clobber differing data.

    Returns the sha256 of the copied bytes. Raises RefuseOverwriteError when
    the destination exists with different content and overwrites are not
    allowed; identical destinations are left untouched.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    _apply_owner_only_permissions(destination.parent)

    source_hash = _sha256_file(source)
    if destination.exists():
        if not destination.is_file():
            raise RefuseOverwriteError(f"destination exists and is not a file: {destination}")
        if _sha256_file(destination) == source_hash:
            _apply_owner_only_permissions(destination)
            return source_hash
        if not allow_overwrite:
            raise RefuseOverwriteError(f"destination exists with different content: {destination}")

    digest = hashlib.sha256()
    before = _stat_snapshot(source)
    temp_path: Path | None = None
    try:
        with (
            open(source, "rb") as src,
            tempfile.NamedTemporaryFile(
                mode="wb", dir=destination.parent, prefix=".snapshot-", delete=False
            ) as tmp,
        ):
            temp_path = Path(tmp.name)
            while chunk := src.read(CHUNK_SIZE):
                digest.update(chunk)
                tmp.write(chunk)
        after = _stat_snapshot(source)
        if before != after:
            raise ChangedDuringCopyError(f"source changed during copy: {source}")
        os.replace(temp_path, destination)
        temp_path = None
        _apply_owner_only_permissions(destination)
    finally:
        if temp_path is not None:
            with contextlib.suppress(OSError):
                temp_path.unlink()
    return digest.hexdigest()


def _stat_snapshot(path: Path) -> tuple[int, int, int]:
    stat_result = path.stat()
    return (stat_result.st_size, stat_result.st_mtime_ns, stat_result.st_ino)


def snapshot_sqlite(source: Path, destination: Path, allow_overwrite: bool = False) -> str:
    """Consistent snapshot of a live SQLite database via the backup API.

    Opens the source read-only and never writes to it, never checkpoints its
    WAL and never applies ``immutable`` to a live file. The destination is a
    complete, self-contained database.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    _apply_owner_only_permissions(destination.parent)

    if destination.exists():
        if not allow_overwrite:
            raise RefuseOverwriteError(f"destination exists: {destination}")
        destination.unlink()

    source_uri = f"file:{source}?mode=ro"
    try:
        source_conn = sqlite3.connect(source_uri, uri=True)
    except sqlite3.Error as exc:
        raise SnapshotError(f"cannot open SQLite source read-only: {exc}") from exc
    try:
        source_conn.execute("PRAGMA query_only=ON")
        destination_conn = sqlite3.connect(destination)
        try:
            source_conn.backup(destination_conn)
            # The backup copies the source's database header, which may
            # declare WAL mode. Reset the snapshot to the default journal
            # mode so it is a standalone database without sidecar files.
            destination_conn.execute("PRAGMA journal_mode=DELETE")
            destination_conn.commit()
        finally:
            destination_conn.close()
    except sqlite3.Error as exc:
        raise SnapshotError(f"SQLite backup failed: {exc}") from exc
    finally:
        source_conn.close()

    _apply_owner_only_permissions(destination)
    return _sha256_file(destination)


def snapshot_source(source_path: Path, destination: Path, allow_overwrite: bool = False) -> str:
    """Snapshot one source, choosing the SQLite path when the header matches."""
    try:
        with open(source_path, "rb") as handle:
            prefix = handle.read(16)
    except OSError as exc:
        raise SnapshotError(f"cannot read source: {exc}") from exc
    if prefix.startswith(b"SQLite format 3\x00"):
        return snapshot_sqlite(source_path, destination, allow_overwrite=allow_overwrite)
    return copy_file_snapshot(source_path, destination, allow_overwrite=allow_overwrite)


def copy_tree(source: Path, destination: Path) -> None:
    """Copy a directory tree without following symlinks outside it."""
    shutil.copytree(
        source,
        destination,
        symlinks=True,
        dirs_exist_ok=True,
    )
    for dirpath, _dirnames, filenames in os.walk(destination):
        for name in filenames:
            _apply_owner_only_permissions(Path(dirpath) / name)
        _apply_owner_only_permissions(Path(dirpath))
