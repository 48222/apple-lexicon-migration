# Apple Keyboard Migration

**Release candidate — not yet published. Final licence selection is pending.**

An offline, local-first utility for recovering personalised Apple keyboard
vocabulary and text replacements and exporting them to portable formats for
Gboard, HeliBoard and a hardened FUTO Keyboard v4 import path.

## What works today

| Area | Status |
|---|---|
| `discover` (all macOS sources, every language) | Read-only, structural output only |
| `inspect` (DynamicDictionary-9, dynamic.dat header, TextReplacements, LocalDictionary, dynamic-counts, iCloud CDT, baseline ZIP) | Strict parsers, structural summaries; `dynamic.dat` body stays unparsed |
| `extract` (private review JSONL/CSV/text) | Validated extraction, provenance preserved |
| `export` (Gboard v2) | **Format reference-verified** byte-for-byte against a native Gboard v2 export |
| `export-heliboard` | **Production export validated**: additive weighted words + bigrams per locale, compiled `.dict` and `.combined`, strict losses manifest; `--bigram-mapping context-rank` preserves within-context ranking |
| `validate-heliboard` | Re-parses all combined files and rechecks compiled headers |
| `export-futo` | **Production export validated** against the complete real extraction: one native-validated v4 manifest ZIP per locale, weighted unigrams through 4-grams, explicit retention/exclusion/dedup manifest |
| `validate` (Gboard archive, optional reference) | Structural + round-trip + reference comparison |
| `experiment` (guided controlled-typing reverse engineering) | Needs physical interaction; see docs |
| `research diff` / `research binary` | Structural diagnostics |

## Capabilities (verified)

- Read-only discovery of every `~/Library/LanguageModeling/*-dynamic.lm`
  directory, `TextReplacements.db`, `Spelling/LocalDictionary`,
  `Spelling/dynamic-counts.dat`, and the iCloud TextInput `Dictionaries` tree.
- A strict **DynamicDictionary-9** parser. The record layout is validated
  against 11 local lexicons: every file parses completely, every byte
  consumed, and the header count matches the record count (e.g. `en` 7254).
- A strict **`dynamic.dat` header** validator (24-byte confirmed header:
  magic, version, declared size, entry count). All 26 local models validate
  size and duplicate-count consistency; the body is explicitly **not**
  decoded and no records are claimed.
- Provenance-preserving normalised records; JSONL is canonical, CSV is
  formula-injection safe.
- **Gboard v2** export reproduces the native format exactly:
  two `# Gboard Dictionary …` header lines, then
  `shortcut\tword\tlanguage_tag\tpos_tag` rows (UTF-8, LF, no BOM).
- **HeliBoard** export writes additive `apple_personal` dictionaries for all
  11 Apple locales: 7,323 native words plus 46 bigram-support words, and
  27,126 bigrams. The English `.dict` has been imported on the HONOR device
  and the operator observed its vocabulary in suggestions. A binary audit
  confirms all 7,369 words and weights and all 27,126 bigram associations are
  present; bigram weight strength is mostly collapsed by HeliBoard's 4-bit
  delta. The separate `apple_personal_opt` English dictionary was subsequently
  imported; HeliBoard lists it as the only `apple_personal` add-on, with the
  standard English main dictionary still present and the original
  `apple_personal` import no longer active on the device.
- iCloud `.cdt` change records are parsed as synchronised user-dictionary
  (`UserDictionaryEntry`) entries; sync receipts are correctly reported as
  unsupported rather than extracted.

## Explicit limitations

- **Gboard v1** is not produced by the captured device and remains
  unverified; v2 is the supported export.
- **On-device import of large archives** has been verified once: 7,238 rows
  imported with 100 % retention, but all rows had empty language/POS tags and
  appeared under **All languages**.
- **Gboard's own import is vocabulary-only.** Target-side inspection confirms
  that neither the personal-dictionary database nor its v1/v2 importer has
  fields for Apple frequencies, timestamps, prediction scores, token IDs or
  n-grams. Gboard's learned user history is an app-private native model; no
  supported import path was found. See
  [docs/formats/gboard_personalisation.md](docs/formats/gboard_personalisation.md).
- **HeliBoard bigram weights are lossy.** A compiled dictionary retains every
  word weight and every source→target bigram association. With the corrected
  target-unigram audit, 241 of 27,126 weights reconstruct exactly; the
  original export stores 26,727 zero-delta bigrams. A separate
  `apple_personal_opt` export uses context-relative ranking: zero-delta falls
  to 5,315 and within-context pairwise ranking accuracy rises from 0.615 to
  0.962, while absolute error against the old f values increases. Unigram
  suggestions are device-confirmed; bigram prediction effectiveness is still
  not independently measured. See
  [docs/experiments/heliboard-device-import-2026-12-18.md](docs/experiments/heliboard-device-import-2026-12-18.md)
  and
  [docs/experiments/heliboard-bigram-optimisation-2026-12-18.md](docs/experiments/heliboard-bigram-optimisation-2026-12-18.md).
- **FUTO user history is not a general weighted-ngram importer.** Its v4
  user-history format can hold up to 4-grams, but the standard header forces
  historical/forgetting-curve entries that do not persist arbitrary 8-bit
  probabilities or general usage counts. Existing FUTO tooling writes only
  bigrams and the native `makedict` is a stub. A host build of the native core
  confirmed that a **non-historical** v4 container can carry exact 8-bit
  unigram–4-gram weights. Unmodified FUTO still rejects v4 files, and the
  existing user-history-only backup is destructive. A separate local FUTO patch
  now adds a validated, non-destructive archive import beside the built-in
  dictionary; it passed native and JVM validation but is **not device-tested**
  and is not part of this repository. See
  [docs/formats/futo_user_history.md](docs/formats/futo_user_history.md),
  [docs/formats/futo_v4_native_feasibility.md](docs/formats/futo_v4_native_feasibility.md)
  and
  [docs/formats/futo_v4_non_destructive_import.md](docs/formats/futo_v4_non_destructive_import.md).
- **Field semantics** of DynamicDictionary-9 (count encoding, timestamp epoch,
  prefix bytes) are hypotheses; the layout is validated but meaning is not.
- The **body** of `dynamic.dat`, `meta.dat`, `tags.dat`, the AppleSpell
  container, and the `model`/`gcmodel` semantics inside `baseline.zip` are
  **not** parsed and are not counted as extracted.
- The tool does not migrate Apple's prediction engine, n-grams or model
  weights, and does not recover a full iPhone typing history.

See the [coverage matrix](docs/formats/coverage_matrix.md) for per-artefact
detail and the [research log](docs/RESEARCH_LOG.md) for confirmed vs.
hypothesis findings.

## Install

```bash
python3.11 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/akm --help
```

Runtime uses only the Python standard library. Python 3.11+.

## Quick start

```bash
akm discover --source macos            # aggregate counts, no words
akm inspect  --source macos --json     # strict parse summaries
akm snapshot --source macos            # private consistent copies
akm extract  --source macos            # private JSONL/CSV under ~/KeyboardMigration-private
akm export   --input ~/KeyboardMigration-private/review/entries.jsonl \
             --gboard-version 2 --locale all \
             --output  ~/KeyboardMigration-private/ApplePersonalDictionary.zip
akm export-futo --vocabulary ~/KeyboardMigration-private/native-extraction/vocabulary.jsonl \
                --ngrams ~/KeyboardMigration-private/native-extraction/ngrams.jsonl \
                --output ~/KeyboardMigration-private/futo-v4-export \
                --bridge tools/futo_v4_bridge/build/futo_v4_bridge
akm validate --file ~/KeyboardMigration-private/ApplePersonalDictionary.zip \
             --reference ~/KeyboardMigration-private/<native-export>.zip
```

Private data never enters the repository; every word-bearing output is written
to an operator-chosen private directory (owner-only permissions).

## Docs

- [Project plan](docs/PROJECT_PLAN.md)
- [DynamicDictionary-9 layout (validated)](docs/formats/dynamic_dictionary_9.md)
- [Gboard PersonalDictionary v2 format](docs/formats/gboard_personal_dictionary.md)
- [Gboard personalisation, import and backup](docs/formats/gboard_personalisation.md)
- [HeliBoard and FUTO Keyboard dictionary assessment](docs/formats/heliboard_futo_dictionaries.md)
- [HeliBoard production export and weight mapping](docs/formats/heliboard_export.md)
- [HeliBoard device import and binary retention](docs/experiments/heliboard-device-import-2026-12-18.md)
- [HeliBoard bigram-weight retention and optimisation](docs/experiments/heliboard-bigram-optimisation-2026-12-18.md)
- [FUTO user-history dictionary and backup/restore](docs/formats/futo_user_history.md)
- [FUTO native v4 generation and loading feasibility](docs/formats/futo_v4_native_feasibility.md)
- [FUTO non-destructive v4 import design](docs/formats/futo_v4_non_destructive_import.md)
- [FUTO imported-v4 device verification](docs/experiments/futo-v4-device-verification-2026-12-18.md)
- [Apple-to-FUTO prediction weight mapping](docs/experiments/futo-weight-mapping-2026-12-18.md)
- [FUTO optimised dictionary and transformer interaction](docs/experiments/futo-optimised-device-transformer-2026-12-18.md)
- [FUTO v4 dictionary exporter](docs/formats/futo_v4_export.md)
- [Hardened FUTO release and imported dictionary device verification](docs/experiments/futo-hardened-device-verification-2026-12-21.md)
- [Release readiness audit and licensing notes](docs/RELEASE_READINESS.md)
- [iCloud dictionaries investigation](docs/formats/icloud_dictionaries.md)
- [Artefact coverage matrix](docs/formats/coverage_matrix.md)
- [Controlled typing experiments](docs/experiments/controlled_typing.md)
- [Research log](docs/RESEARCH_LOG.md)
- [Privacy and publication rules](docs/PRIVACY.md)
- [Packaging and installation](docs/PACKAGING.md)
- [Coding agent instructions](AGENTS.md)

The project is independent. Apple and Gboard are trademarks of their
respective owners. Licence to be chosen by the operator before publication
(suggested: MIT).
