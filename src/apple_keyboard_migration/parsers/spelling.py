"""Parser for ``~/Library/Spelling/LocalDictionary``.

The file is treated as UTF-8 text with one vocabulary token per line. The
parser is strict: undecodable bytes, embedded NULs and whitespace padding are
reported as issues and the affected lines are skipped, never guessed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

STATUS_PARSED = "parsed"
STATUS_EMPTY = "empty"
STATUS_INVALID_UTF8 = "invalid_utf8"
STATUS_INACCESSIBLE = "inaccessible"


@dataclass(slots=True)
class SpellingEntry:
    word: str
    line_number: int

    def to_private_dict(self) -> dict[str, Any]:
        return {"word": self.word, "line_number": self.line_number}


@dataclass(slots=True)
class SpellingResult:
    status: str
    entries: list[SpellingEntry] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    total_lines: int = 0
    skipped_lines: int = 0

    @property
    def parsed(self) -> bool:
        return self.status == STATUS_PARSED

    def to_summary_dict(self) -> dict[str, Any]:
        char_lengths = [len(entry.word) for entry in self.entries]
        return {
            "status": self.status,
            "word_count": len(self.entries),
            "total_lines": self.total_lines,
            "skipped_lines": self.skipped_lines,
            "word_stats": {
                "min_chars": min(char_lengths) if char_lengths else None,
                "max_chars": max(char_lengths) if char_lengths else None,
                "non_ascii_words": sum(
                    1 for entry in self.entries if any(ord(ch) > 127 for ch in entry.word)
                ),
            },
            "issues": self.issues,
        }


def parse_local_dictionary(path: str | Path) -> SpellingResult:
    """Parse LocalDictionary strictly, one token per line."""
    result = SpellingResult(status=STATUS_INACCESSIBLE)
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        result.issues.append(f"cannot read file: {exc}")
        return result

    if not data:
        result.status = STATUS_EMPTY
        return result

    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]  # UTF-8 BOM is an encoding marker, not vocabulary.

    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        result.status = STATUS_INVALID_UTF8
        result.issues.append(f"invalid UTF-8 at byte {exc.start}")
        return result

    lines = text.split("\n")
    # A trailing newline produces one final empty element, not a skipped line.
    if lines and lines[-1] == "":
        lines.pop()
    result.total_lines = len(lines)
    for line_number, raw_line in enumerate(lines, start=1):
        line = raw_line[:-1] if raw_line.endswith("\r") else raw_line
        if line == "":
            result.skipped_lines += 1
            continue
        if "\x00" in line or "\t" in line or line != line.strip():
            result.skipped_lines += 1
            result.issues.append(f"line {line_number}: NUL, tab or surrounding whitespace; skipped")
            continue
        result.entries.append(SpellingEntry(word=line, line_number=line_number))
    result.status = STATUS_PARSED
    return result
