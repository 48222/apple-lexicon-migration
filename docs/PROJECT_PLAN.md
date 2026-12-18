# Implementation plan

## 1. Objective and non-goals
Build a reproducible, local-first Python CLI that migrates learned Apple vocabulary and manually configured shortcuts into Gboard, with an extensible source/exporter architecture. Research personalised prediction models separately. Gboard's public-facing personal dictionary import does not establish a way to import Apple probabilities, n-grams or model weights. Preserve such information in research exports if verified, rather than promising transfer of predictive behaviour. Avoid full phone backups for the initial release.

## 2. Proposed source matrix

| Priority | Input | Work |
|---|---|---|
| P0 | `~/Library/LanguageModeling/*-dynamic.lm/dynamic-lexicon.dat` | Version detection, strict parsers, all directories |
| P0 | Per-language `Info.plist` | Read with plistlib; record model/version metadata, not assumed semantics |
| P0 | `~/Library/KeyboardServices/TextReplacements.db` (+ WAL/SHM) | Inspect schema, consistent read-only snapshot, extract shortcut and phrase |
| P0 | `~/Library/Spelling/LocalDictionary` | Text vocabulary; encoding and empty-file handling |
| P1 | `dynamic.dat`, `meta.dat`, `tags.dat` per language | Format research, reference/ID mapping, controlled experiments |
| P1 | `~/Library/Spelling/dynamic-counts.dat` and accessible AppleSpell container | Discover, classify, validate before export |
| P1 | `~/Library/Mobile Documents/com~apple~TextInput/Dictionaries/` | Inspect baseline ZIP, metadata/model/gcmodel/storeFilenameToData and `.cdt` deltas; establish storage type and merge semantics |
| P2 | User-supplied iOS keyboard artefacts (e.g. `Library/Keyboard/*-dynamic.lm/`, `dynamic-text.dat`, `UserDictionary.sqlite`, `AutocorrectionRejections.db`, `user_model_database.sqlite`) | Verify names and versions; support exported files where available; optional local backup access only after evidence of inclusion |
| P3 | Other keyboard destinations; optional message-derived vocabulary | Separate explicitly opted-in modules, not needed for MVP |

Discovery must distinguish missing, empty, inaccessible, recognised, unsupported and successfully parsed files. Use logical paths and language/model labels; directory names are hints, not proof of language. Do not follow symlinks out of an explicitly scoped input directory. Account for OS version, model version and architecture. Avoid recursive scanning of unrelated personal files. Do not download iCloud placeholders automatically. No full disk access or backup as a prerequisite.

## 3. Architecture

```text
src/apple_keyboard_migration/
  cli.py
  discovery.py
  snapshot.py
  schema.py
  validation.py
  parsers/
    dynamic_lexicon.py
    language_model.py
    text_replacements.py
    spelling.py
    icloud.py
    ios.py
  exporters/
    gboard.py
    jsonl.py
    csv.py
    text.py
  research/
    binary_inspect.py
    structural_diff.py
    sanitise.py
tests/
  fixtures/          # synthetic only, reproducibly generated
  test_discovery.py
  test_dynamic_lexicon.py
  test_gboard.py
  test_privacy.py
docs/
  formats/           # version-specific evidence and compatibility
  experiments/       # sanitised experiment logs
```

Use Python 3.11+, argparse, pathlib, struct, sqlite3, plistlib, zipfile, dataclasses and csv initially. pytest + ruff as development dependencies. Prefer no external runtime dependencies, offline execution and a pip-installable CLI. Proposed executable: `akm` (verify naming availability before packaging). Keep format parsers separate from filesystem discovery and output generation. Snapshot files into a private external directory; detect changes during copies. For live SQLite data, open read-only and use a consistent SQLite backup to a private destination when supported; account for WAL, never blindly use immutable=1 on live databases or checkpoint originals.

## 4. CLI contract (proposed)

```bash
akm discover --source macos
akm discover --root /path/to/copied/keyboard-data
akm inspect --source macos --summary-only
akm inspect --file /path/to/dynamic-lexicon.dat --summary-only
akm extract --source macos --output ~/KeyboardMigration-private/review
akm export --input ~/KeyboardMigration-private/review/entries.jsonl --format gboard --gboard-version 2 --locale all --output ~/KeyboardMigration-private/PersonalDictionary.zip
akm validate --format gboard --file ~/KeyboardMigration-private/PersonalDictionary.zip
akm research diff --before /path/to/before --after /path/to/after --summary-only
```

Default discovery and inspection output includes aggregate counts, source type, format version, sizes, parser status and structural diagnostics without actual words or identifying paths. Extraction/export are explicit operations; review is required before import. Private paths are not a security boundary; enforce output directory safety, refuse accidental overwrite, create private files where supported. Provide an explicit `--allow-partial` research export option but never mark it verified. A Gboard export from incomplete input must be blocked by default. Exit nonzero on corrupt or unsupported requested sources, and document how multi-source partial success is reported. `--locale all` means empty Gboard language field; it must not imply a discovered language.

## 5. Normalised record model

| Field | Semantics |
|---|---|
| `schema_version` | Portable record schema version |
| `text` | Exact recovered UTF-8 text |
| `kind` | learned_word, shortcut, spelling_word, or other validated kind |
| `shortcut` | Optional trigger string; null for learned words |
| `source_id` / `source_format` | Non-identifying logical source and version |
| `source_locale_hint` | Nullable, derived from directory/model metadata, not actual language classification |
| `target_locale` | User-selected export locale, nullable |
| `offset` | Optional byte offset or source record ID |
| `frequency` / `last_used` | Nullable until semantics validated |
| `confidence` | verified, experimental, or carved |
| `raw_metadata` | Optional local research-only representation |

Keep occurrences and provenance before deduplication. Deduplicate export by exact text + shortcut + target locale; use NFC for comparison only if documented and selectable. Preserve case variants, mixed scripts, apostrophes, digits and technical words. No automatic spell correction. Provide filters for user review, including potentially sensitive items (URLs, email addresses, long tokens) without claiming secret detection is complete. Keep raw and clean datasets distinct. Do not conflate metadata values with confirmed word frequencies. CSV must be safe for spreadsheet viewing (avoid formula injection; JSONL is canonical).

## 6. Export target: Gboard

Community documentation describes both v1 (shortcut, word, locale) and v2 (shortcut, word, language tag, POS tag). Each is TSV inside a ZIP containing `dictionary.txt`. Verify using a real synthetic export from the target Gboard version. Implement each writer and parser independently, support only confirmed header and field conventions, use UTF-8, and reject or explicitly handle tabs, newlines, NULs, empty terms and invalid locales. Do not silently lose multiline shortcuts. Preserve case and user-selected locale. Default to all languages for mixed Latin-script vocabulary when selected by the operator; don't infer English solely from Apple `en`.

Validation: inspect archive path/member count, header and field counts; round-trip through a parser; test Unicode, no-shortcut words, shortcuts, duplicates, unsupported rows; test actual Gboard import on Android using a tiny synthetic dictionary first. Measure whether entries surface in suggestions and autocorrect in a controlled test. Then test a larger batch, document practical limits, backup the existing Gboard dictionary, and avoid duplicate imports. A ZIP that passes local checks is not proof of on-device compatibility.

Target-side investigation (2026-12-18) confirmed that Gboard's personal-dictionary database and v1/v2 importer carry only `word`, `shortcut`, `language_tag` and `pos_tag`; Apple frequencies, timestamps, scores, token IDs and n-grams are not representable. Gboard's learned user history is an app-private native model with no supported user import, and its Android backup provider is a cloud/device-transfer mechanism rather than a local file. See `docs/formats/gboard_personalisation.md`.

## 7. Milestones and acceptance gates

| Milestone | Deliverable | Acceptance gate |
|---|---|---|
| M0: Scaffold | Package, CLI, CI, synthetic fixtures, privacy rules | Tests run offline; no real data in git |
| M1: Discovery | All macOS sources, summaries, private snapshots | Finds all model dirs; distinguishes empty/missing/denied; source hashes unchanged |
| M2: Lexicon decoder | DynamicDictionary-9 experimental then validated parser | Synthetic fixture matches expected; real local sample fully consumed under a verified layout; known sample tokens recovered exactly; no unexplained bytes or ambiguity; count interpretation tested, not assumed |
| M3: Other P0 inputs | Text replacements, LocalDictionary, merged records | Schema-aware extraction; correct shortcut semantics; source provenance; no WAL loss |
| M4: Gboard MVP | Review file, v1/v2 exporters, validation | Synthetic device import succeeds, words/shortcuts verified, reproducible documented procedure |
| M5: Model research | `dynamic.dat`, `meta.dat`, `tags.dat`, counts and iCloud | Evidence-backed format notes; isolated unknowns; no fabricated frequency or n-gram claims |
| M6: iOS research | Optional user-supplied files / backup discovery | Demonstrated access path, version matrix, no jailbreak/full backup required for macOS release |
| M7: Public v0.1 | Release, docs, contribution guidelines, licence | Privacy audit, test suite, supported OS/format matrix, explicit operator approval |

M0-M4 are MVP. M5-M6 can proceed independently and must not delay a verified vocabulary exporter. Unknown formats are research targets, not supported formats.

## 8. Testing and release
- Synthetic binary fixtures: header, mixed metadata lengths, Unicode, case, digits, apostrophes, NUL termination, truncated data, corrupt count, unknown marker, ambiguous record, malformed UTF-8, trailing bytes, empty models.
- Discovery tests with multiple languages, symlinks, permission failures, missing files, cloud placeholders and empty dictionaries.
- SQLite tests using invented shortcuts and WAL-mode fixture; ZIP tests with traversal names, oversized members and malformed contents. Set file size/record count limits and avoid unsafe pickle or object deserialisation.
- Golden export tests using independently constructed synthetic reference dictionaries; no real user samples or full model files in CI.
- Controlled Mac experiment and Android device verification documented with OS/app versions, outcomes and limitations.
- Proposed GitHub milestones/issues mirror M0-M7. Add contribution templates requesting only structural summaries and synthetic reproductions. Add SECURITY.md and a disclosure policy before release. Proposed licence MIT; confirm before publication.

## 9. Research references
- iLEAPP forensic framework: https://github.com/abrignoni/iLEAPP (inspect current relevant source and licence; not assumed to contain a full v9 decoder).
- iOS keyboard artefact index: https://github.com/RealityNet/iOS-Forensics-References
- Gboard community v2 example: https://github.com/NatoBoram/PersonalDictionary
- Gboard community v1 format: https://gist.github.com/opain-replika/6a0d788bc9f98183a2020f1fd84fcdd7
- Distinguish Apple keyboard data from the separate Dictionary.app definition assets; parsers for the latter are not evidence about DynamicDictionary-9.
