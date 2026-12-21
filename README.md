# Apple Lexicon Migration

**Version 0.1.0 — offline, local-first, read-only Apple keyboard research and
migration toolkit.**

Apple Lexicon Migration discovers Apple keyboard language models and personal
text replacements on a Mac, parses supported artefacts, and exports the
recoverable vocabulary to portable review formats or supported Android keyboard
dictionaries. Runtime code uses only the Python standard library.

The project is independent and is not affiliated with or endorsed by Apple,
FUTO, Google or HeliBoard.

## What it does

- Discovers Apple keyboard artefacts without modifying them.
- Parses DynamicDictionary-9 vocabulary and 1- to 5-gram records.
- Provides strict structural inspection for related Apple formats.
- Exports private review data as JSONL, CSV or text.
- Writes Gboard, HeliBoard and FUTO v4 dictionary formats.
- Keeps recovered words out of stdout and out of the repository by default.
- Never requests a full iPhone backup or elevated permissions.

It does **not** recover a complete iPhone typing history, migrate Apple's
prediction model, or guarantee that offline ranking improvements produce better
everyday suggestions.

## Compatibility

| Target | Status |
|---|---|
| **Gboard v2** | Device-import verified: 7,238/7,238 entries retained byte-identically through a full import/export cycle. |
| **Gboard v1** | Experimental legacy writer; not reference-verified. |
| **HeliBoard** | Device-import verified for additive dictionaries; binary word/bigram retention audited. |
| **FUTO Keyboard v4** | Exporter and hardened importer validated on-device for all 11 extracted locales. The importer **source** is public in the [Apple Import Fork](https://github.com/48222/android-keyboard); no public fork APK release is provided yet. |
| **CSV / JSONL / text** | Private review formats; not directly importable by keyboard apps. |

FUTO output requires a separately built native bridge against pinned upstream
FUTO source and the public hardened importer fork. No FUTO source, binary or
signing key is distributed in this repository.

- **Source:** [48222/android-keyboard](https://github.com/48222/android-keyboard), default branch `public-fork`
- **Build instructions:** [V4_IMPORT_RELEASE.md](https://github.com/48222/android-keyboard/blob/public-fork/V4_IMPORT_RELEASE.md)
- **APK availability:** no public fork APK release is provided yet; build and sign from source with your own release key.
- **Compatible import procedure:** [FUTO importer setup](docs/formats/futo_v4_export.md#building-installing-and-importing)

## Installation

Requires Python 3.11 or newer.

```bash
python3.11 -m venv .venv
.venv/bin/pip install .
.venv/bin/akm --version
```

For development:

```bash
.venv/bin/pip install -e ".[dev]"
```

No Python runtime dependencies are required beyond the standard library.

## Quick start

All word-bearing outputs go to an operator-chosen private directory.

```bash
# Structural discovery only; no words are printed.
akm discover --source macos

# Strict parser summaries.
akm inspect --source macos --json

# Private review extraction.
akm extract --source macos

# Gboard v2 archive.
akm export \
  --input ~/KeyboardMigration-private/review/entries.jsonl \
  --gboard-version 2 --locale all \
  --output ~/KeyboardMigration-private/ApplePersonalDictionary.zip

# Validate a Gboard archive.
akm validate --file ~/KeyboardMigration-private/ApplePersonalDictionary.zip
```

### HeliBoard

```bash
akm export-heliboard \
  --vocabulary ~/KeyboardMigration-private/native-extraction/vocabulary.jsonl \
  --ngrams ~/KeyboardMigration-private/native-extraction/ngrams.jsonl \
  --output ~/KeyboardMigration-private/heliboard
```

### FUTO v4

Generate a validated archive with the native bridge. Build the bridge from an
operator-supplied FUTO checkout first; see
[`tools/futo_v4_bridge/README.md`](tools/futo_v4_bridge/README.md).

```bash
akm export-futo \
  --vocabulary ~/KeyboardMigration-private/native-extraction/vocabulary.jsonl \
  --ngrams ~/KeyboardMigration-private/native-extraction/ngrams.jsonl \
  --output ~/KeyboardMigration-private/futo-v4-export \
  --bridge tools/futo_v4_bridge/build/futo_v4_bridge
```

The compatible FUTO importer **source** is public at
[48222/android-keyboard](https://github.com/48222/android-keyboard). Build and
sign it using the fork's instructions, or use a compatible locally built APK.
No public fork APK release is provided.

## Verified results

- DynamicDictionary-9 parsing validated across 11 local Apple language models.
- Gboard v2 format matched a native export byte-for-byte and retained 100% of
  7,238 entries through a device import/export cycle.
- HeliBoard additive dictionaries imported on-device; standard and add-on
  dictionaries coexisted.
- FUTO v4 real-extraction export produced 11 locale archives containing 7,400
  unigrams, 28,247 bigrams, 43,429 trigrams and 44,785 4-grams. Native readback
  reported **0 missing entries and 0 weight mismatches**.
- 41,833 five-gram rows were preserved in the private source and excluded from
  FUTO v4, which supports at most four-token contexts.
- The hardened FUTO release reports the built-in dictionary, imported v4
  dictionary and transformer active together.
- 135 offline tests pass across the supported Python versions.

## Privacy

- Original Apple files are never modified.
- Recovered words are never printed by default.
- Word-bearing outputs are owner-only private files, not repository content.
- No telemetry, cloud upload, Apple account access, backup creation or
  privileged device access.
- Private samples, dictionaries, snapshots and device archives are excluded by
  `.gitignore` and must stay outside the checkout.

See [PRIVACY.md](docs/PRIVACY.md) for the full policy.

## Supported extraction capabilities

- `~/Library/LanguageModeling/*-dynamic.lm` discovery and strict
  DynamicDictionary-9 parsing.
- `Spelling/dynamic.dat` header validation; the body remains unparsed.
- `TextReplacements.db`, `Spelling/LocalDictionary`,
  `Spelling/dynamic-counts.dat`, iCloud TextInput `Dictionaries` and baseline
  ZIP inspection.
- Private review exports with locale and source provenance.

The detailed coverage matrix and confirmed/unknown fields are in
[`docs/README.md`](docs/README.md).

## Development

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check src tests
.venv/bin/ruff format --check src tests
.venv/bin/python -m build
```

CI runs on macOS, Linux and Windows with Python 3.11–3.13.

## Documentation

- [Documentation index](docs/README.md)
- [Release readiness audit](docs/RELEASE_READINESS.md)
- [Changelog](CHANGELOG.md)
- [Format research](docs/FORMAT_RESEARCH.md)
- [Research log](docs/RESEARCH_LOG.md)
- [Packaging](docs/PACKAGING.md)
- [Third-party notices](THIRD_PARTY_NOTICES.md)

## Known limitations

- `dynamic.dat` records and complete iPhone typing history are not decoded.
- Gboard v1 is experimental.
- FUTO v4 supports at most four-token contexts.
- FUTO transformer interaction is documented, but everyday prediction quality
  is not guaranteed.
- FUTO unigram calibration uses a single canonical destination curve for all
  locales.
- FUTO backup restore retains the surrounding FUTO DataStore restore ordering.
- Apple data formats are undocumented and may change between OS versions.
- Users are responsible for complying with Apple, Gboard, HeliBoard and FUTO
  terms when extracting or importing personal data.

## Licence

Independently developed code is MIT-licensed; see [LICENSE](LICENSE).
FUTO Keyboard is not bundled. External FUTO components remain under the FUTO
Source First License 1.1-kb; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Apple, Gboard, HeliBoard and FUTO are trademarks of their respective owners.
