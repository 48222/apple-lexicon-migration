"""Schema-aware, read-only extraction from Apple's TextReplacements database.

The database schema is discovered at runtime; no column names are assumed.
Records are only extracted when exactly one table exposes both a phrase-like
and a shortcut-like column. Ambiguous or unknown schemas fail safely.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PHRASE_COLUMNS = ("zphrase", "phrase", "word", "text", "value")
SHORTCUT_COLUMNS = ("zshortcut", "shortcut", "trigger", "key", "abbreviation")

STATUS_PARSED = "parsed"
STATUS_UNSUPPORTED = "unsupported_schema"
STATUS_AMBIGUOUS = "ambiguous_schema"
STATUS_CORRUPT = "corrupt"
STATUS_INACCESSIBLE = "inaccessible"


@dataclass(slots=True)
class ShortcutEntry:
    phrase: str
    shortcut: str | None
    row_id: int

    def to_private_dict(self) -> dict[str, Any]:
        return {"phrase": self.phrase, "shortcut": self.shortcut, "row_id": self.row_id}


@dataclass(slots=True)
class TextReplacementsResult:
    status: str
    table: str | None = None
    phrase_column: str | None = None
    shortcut_column: str | None = None
    total_rows: int = 0
    skipped_rows: int = 0
    journal_mode: str | None = None
    entries: list[ShortcutEntry] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)

    @property
    def parsed(self) -> bool:
        return self.status == STATUS_PARSED

    @property
    def entry_count(self) -> int:
        return len(self.entries)

    def to_summary_dict(self) -> dict[str, Any]:
        phrase_lengths = [len(entry.phrase) for entry in self.entries]
        return {
            "status": self.status,
            "table": self.table,
            "phrase_column": self.phrase_column,
            "shortcut_column": self.shortcut_column,
            "total_rows": self.total_rows,
            "skipped_rows": self.skipped_rows,
            "entry_count": len(self.entries),
            "journal_mode": self.journal_mode,
            "phrase_stats": {
                "min_chars": min(phrase_lengths) if phrase_lengths else None,
                "max_chars": max(phrase_lengths) if phrase_lengths else None,
            },
            "issues": self.issues,
        }


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _lower_columns(connection: sqlite3.Connection, table: str) -> dict[str, str]:
    """Map lowercased column names to their real names for a table."""
    rows = connection.execute(f"PRAGMA table_info({_quote(table)})").fetchall()
    return {str(row[1]).lower(): str(row[1]) for row in rows}


def _pick_column(columns: dict[str, str], candidates: tuple[str, ...]) -> str | None:
    for name in candidates:
        if name in columns:
            return columns[name]
    return None


def parse_text_replacements(path: str | Path) -> TextReplacementsResult:
    """Parse a TextReplacements database snapshot or live read-only file.

    Opens the file read-only; it never modifies the original database.
    """
    uri = f"file:{path}?mode=ro"
    result = TextReplacementsResult(status=STATUS_INACCESSIBLE)
    try:
        connection = sqlite3.connect(uri, uri=True)
    except sqlite3.Error as exc:
        result.issues.append(f"cannot open read-only: {exc}")
        return result
    try:
        connection.execute("PRAGMA query_only=ON")
        quick_check = connection.execute("PRAGMA quick_check").fetchone()
        if quick_check is None or quick_check[0] != "ok":
            result.status = STATUS_CORRUPT
            result.issues.append(f"quick_check: {quick_check!r}")
            return result

        mode_row = connection.execute("PRAGMA journal_mode").fetchone()
        result.journal_mode = str(mode_row[0]) if mode_row else None

        tables = [
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        candidates: list[tuple[str, str, str]] = []
        for table in tables:
            columns = _lower_columns(connection, table)
            phrase = _pick_column(columns, PHRASE_COLUMNS)
            shortcut = _pick_column(columns, SHORTCUT_COLUMNS)
            if phrase and shortcut:
                candidates.append((table, phrase, shortcut))

        if not candidates:
            result.status = STATUS_UNSUPPORTED
            result.issues.append(
                f"no table with phrase-like and shortcut-like columns "
                f"(inspected {len(tables)} tables)"
            )
            return result
        if len(candidates) > 1:
            result.status = STATUS_AMBIGUOUS
            result.issues.append(
                f"{len(candidates)} candidate tables; refusing to guess: "
                + ", ".join(table for table, _p, _s in candidates)
            )
            return result

        table, phrase_column, shortcut_column = candidates[0]
        result.table = table
        result.phrase_column = phrase_column
        result.shortcut_column = shortcut_column

        query = (
            f"SELECT rowid, {_quote(phrase_column)}, {_quote(shortcut_column)} FROM {_quote(table)}"
        )
        try:
            rows = connection.execute(query).fetchall()
        except sqlite3.Error as exc:
            result.status = STATUS_CORRUPT
            result.issues.append(f"query failed: {exc}")
            return result

        for row_id, phrase, shortcut in rows:
            result.total_rows += 1
            if phrase is None or not str(phrase).strip():
                result.skipped_rows += 1
                continue
            text = str(phrase)
            trigger = None if shortcut is None else str(shortcut)
            if "\x00" in text or (trigger is not None and "\x00" in trigger):
                result.skipped_rows += 1
                result.issues.append(f"row {row_id}: NUL byte in phrase or shortcut; skipped")
                continue
            result.entries.append(ShortcutEntry(phrase=text, shortcut=trigger, row_id=int(row_id)))
        result.status = STATUS_PARSED
        return result
    except sqlite3.Error as exc:
        result.status = STATUS_CORRUPT
        result.issues.append(f"sqlite error: {exc}")
        return result
    finally:
        connection.close()
