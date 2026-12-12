# Source classification and completeness semantics

Discovery distinguishes seven statuses for every file:

| Status | Meaning |
|---|---|
| `missing` | Expected manifest entry does not exist |
| `empty` | Exists with size 0 |
| `inaccessible` | Exists but cannot be read (permissions or I/O error) |
| `recognised` | Known signature, no parser ran yet |
| `unsupported` | No recognised signature; fails safely |
| `parsed` | A strict parser ran and completed |

For extraction completeness, every non-empty readable file is classified:

| Class | Examples | Effect on `complete` |
|---|---|---|
| `vocabulary` | `dynamic-lexicon.dat`, `TextReplacements.db`, `LocalDictionary`, `UserDictionary.sqlite`, `dynamic-text.dat` | Must parse completely, or extraction is incomplete and Gboard export is blocked by default |
| `auxiliary` | `Info.plist`, `*.db-wal`, `*.db-shm` | Never carries vocabulary; ignored for completeness |
| `research` | `dynamic.dat`, `meta.dat`, `tags.dat`, `dynamic-counts.dat`, iCloud baseline ZIP | Reported in skipped sources; M5+ research targets; does not block the vocabulary exporter |
| `unsupported` | Anything else | Fails safely and blocks export by default |

`--allow-partial` enables research-only exports from incomplete extractions;
those outputs are labelled partial and are never marked verified.

## macOS discovery scope (read-only)

* `~/Library/LanguageModeling/*-dynamic.lm/` — **every** language directory:
  `dynamic-lexicon.dat`, `Info.plist`, `dynamic.dat`, `meta.dat`, `tags.dat`.
  Directory names are locale hints, not proof of language.
* `~/Library/KeyboardServices/TextReplacements.db` (+ `-wal`/`-shm`).
* `~/Library/Spelling/LocalDictionary`, `~/Library/Spelling/dynamic-counts.dat`.
* `~/Library/Mobile Documents/com~apple~TextInput/Dictionaries/` — baseline
  ZIP members are listed structurally; member names are only printed when
  they match the documented baseline set.
* AppleSpell container directory is discovered but not extracted.

`discover --root` scans an explicitly scoped directory without following
symlinks out of it. No full iPhone backup and no elevated permissions are
ever requested.
