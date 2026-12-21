# FUTO v4 dictionary exporter

Status: **implemented and validated against the complete real extraction**,
2026-12-18. No synthetic production data was generated, no phone was modified
and the FUTO application was not changed.

## What it does

`akm export-futo` writes one manifest ZIP archive per recovered Apple locale,
containing a non-historical, non-decaying FUTO v4 dictionary:

```text
apple-personal-<locale>.v4.zip
  futo-v4-dictionary.json
  apple-personal-<locale>.header
  apple-personal-<locale>.body
```

The archive is accepted by the modified FUTO importer documented in
[futo_v4_non_destructive_import.md](futo_v4_non_destructive_import.md).

## Companion hardened FUTO fork

The importer hardening lives in a separate, public FUTO Keyboard fork:

```text
source:  https://github.com/48222/android-keyboard
branch:  public-fork (default)
upstream parent: https://github.com/futo-org/android-keyboard
```

- [Fork README](https://github.com/48222/android-keyboard/blob/public-fork/README.md)
- [Reproducible build, signing and installation](https://github.com/48222/android-keyboard/blob/public-fork/V4_IMPORT_RELEASE.md)
- [Fork source tree](https://github.com/48222/android-keyboard/tree/public-fork)

**Source availability:** public.
**APK availability:** no public fork APK release is provided yet. Build and sign
from source with an operator-controlled release key. The fork uses application
ID `org.futo.inputmethod.latin.appleimport` and a v2-signed release APK.

The two repositories remain independent and are cross-referenced only through
documentation.

## Building, installing and importing

1. Generate an archive for the device language with `akm export-futo`. The
   archive contains `futo-v4-dictionary.json`, one `.header` and one `.body`.
2. Build and install the compatible hardened FUTO fork from source, or use a
   locally built compatible APK. Upstream unmodified FUTO does not accept these
   archives.
3. In FUTO, open **Languages**, choose the current language, and use the
   resource-import action to select `apple-personal-<locale>.v4.zip`.
4. Confirm the archive language matches the selected keyboard language. The
   hardened importer validates hashes, size limits, format flags and locale
   before activating it.
5. FUTO reports the imported dictionary alongside the standard dictionary and
   transformer. Remove it through the same Languages screen if needed.

The importer keeps the archive's dictionary in internal app storage, preserves
the previous dictionary until validation succeeds and excludes imported data
from automatic cloud/device backup. See the fork's
`V4_IMPORT_RELEASE.md` and `V4_IMPORT_HARDENING.md` for details.

## FUTO native dependency and licence separation

The v4 container is written and read by an external bridge built against a
pinned FUTO Keyboard checkout:

```text
repository: https://github.com/futo-org/android-keyboard
revision:   0e47cdaf7932c4899d0860d24c619167b791e92a
licence:    FUTO Source First License 1.1-kb
```

The repository contains only original bridge/glue code under
`tools/futo_v4_bridge/`. It does not vendor FUTO source, FUTO headers, compiled
FUTO objects or real dictionary data. The bridge is used for non-commercial
personal research/testing and is not an official FUTO component.

Build the bridge with:

```bash
chmod +x tools/futo_v4_bridge/build_futo_bridge.sh
tools/futo_v4_bridge/build_futo_bridge.sh /path/to/futo-keyboard
```

The script refuses any checkout not at the pinned revision.

## CLI

```bash
akm export-futo \
  --vocabulary ~/KeyboardMigration-private/native-extraction/vocabulary.jsonl \
  --ngrams ~/KeyboardMigration-private/native-extraction/ngrams.jsonl \
  --output ~/KeyboardMigration-private/futo-v4-export \
  --bridge tools/futo_v4_bridge/build/futo_v4_bridge
```

Options:

| Option | Meaning |
|---|---|
| `--locale all` | all locales (default) |
| `--locale en,de,fr` | selected locales only |
| `--overwrite` | replace a previous export after all new archives validate |
| `--json` | machine-readable summary |
| `AKM_FUTO_BRIDGE` | alternative to `--bridge` |

The exporter is all-or-nothing: archives are built and validated in a private
staging directory, and are moved into the output directory only after every
selected locale succeeds. A failed parse or native validation produces no final
ZIP by default.

## Weight mapping

The validated mapping from
[futo-weight-mapping-2026-12-18.md](../experiments/futo-weight-mapping-2026-12-18.md)
is used:

* **Unigrams:** Apple `native.usageCount` rank mapped monotonically to a
  canonical destination `f`-value quantile table derived from FUTO's standard
  English dictionary. A single-word locale uses the median percentile rather
  than an endpoint.
* **Order-1 n-gram rows** for words absent from the vocabulary contribute a
  unigram weight using their Apple score rank and the same canonical
  distribution.
* **Bigrams, trigrams and 4-grams:**
  `p = encode_raw_probability(score / (score + 700))`, using FUTO's native
  `255 + log2(p) * 8.589237` encoding.

The canonical destination table is used for all locales because FUTO does not
ship compiled standard dictionaries for every recovered Apple locale. This
preserves per-locale usage ordering and destination scale; it is a calibration
choice, not locale-specific standard-dictionary matching.

## Deduplication and exclusions

* Source vocabulary is deduplicated by `(locale, word)`; the highest usage
  count is kept.
* N-gram rows are deduplicated by `(locale, exact token tuple)`. When duplicate
  rows carry different scores, the highest score is kept and the conflict is
  counted.
* Empty n-gram rows and 5-grams or higher are excluded from the v4 archive and
  counted. They remain untouched in the original extraction and are listed in
  the private quarantine JSONL.
* N-gram-only tokens are added as unigram support entries with weight 1 if they
  are not already present.
* Tokens longer than 48 code points, containing NUL, containing surrogates or
  invalid UTF-8 are excluded and quarantined.

## Full real-data validation

Command run against the complete private extraction:

```text
locales=11
vocabulary rows=7,327 (unique 7,327)
unigrams=7,400
bigrams=28,247
trigrams=43,429
quadgrams=44,785
total 1- to 4-gram entries=123,861
5-grams excluded=41,833
empty n-gram rows excluded=1
duplicate n-gram rows collapsed=2,002
duplicate score conflicts=1,993
unrepresentable 1- to 4-gram rows=0
order-1 rows used for unigram weights=6,362
extra order-1 unigrams beyond vocabulary=73
ngram-token support unigrams=0
```

Per locale:

| Locale | Vocab | Unigrams | Bigrams | Trigrams | 4-grams | 5+ excluded | Duplicates | Score conflicts |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| de | 6 | 10 | 3 | 2 | 1 | 0 | 0 | 0 |
| en | 7,254 | 7,296 | 28,223 | 43,410 | 44,771 | 41,824 | 1,984 | 1,976 |
| es | 6 | 9 | 5 | 4 | 3 | 2 | 0 | 0 |
| fr | 7 | 12 | 0 | 0 | 0 | 0 | 0 | 0 |
| is | 1 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| it | 34 | 40 | 13 | 11 | 9 | 7 | 18 | 17 |
| nb | 2 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| nl | 7 | 10 | 0 | 0 | 0 | 0 | 0 | 0 |
| pl | 2 | 4 | 3 | 2 | 1 | 0 | 0 | 0 |
| ro | 6 | 8 | 0 | 0 | 0 | 0 | 0 | 0 |
| ru | 2 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |

Every generated archive was re-extracted and validated with the native decoder:

* format 403;
* `HAS_HISTORICAL_INFO=0`;
* `USES_FORGETTING_CURVE=0`;
* 0 missing entries and 0 weight mismatches for every order;
* ZIP member set, manifest hashes and native header/body hashes all matched;
* two complete regenerations produced identical archive SHA-256 values because
  archive member timestamps are fixed and no generation timestamp is embedded.

The original extraction file hashes were unchanged after export and still match
the local extraction manifest. This confirms that five-grams and all other
source rows were preserved in place. The hashes themselves are not committed
because they are tied to private real data.

## Output layout

```text
<output>/
  apple-personal-<locale>.v4.zip
  summary.json          # aggregate and per-locale counts; no vocabulary
  validation.json       # native per-order retention results
  quarantine.jsonl      # private: excluded rows, may contain text
```

All output files and the output directory are written with owner-only
permissions where supported.

## Testing

`tests/test_futo.py` covers the pure-Python mapping, text rejection, dedup,
support-word and native record encoding logic. The native bridge itself is not
built in CI because it requires an external pinned FUTO checkout.

## Limitations

* The bridge must be built separately against the pinned FUTO source; it is not
  distributed with the Python package.
* The canonical destination calibration table is derived from FUTO's English
  standard dictionary and reused for all locales.
* Duplicate n-gram rows with conflicting scores are resolved by keeping the
  highest score; this is a deterministic policy, not an Apple semantic claim.
* Native validation proves container retention and exact stored weights, not
  prediction effectiveness.
* FUTO's transformer model may shadow or rerank dictionary suggestions as
  documented in the device verification note.
* The source extraction must come from the owner's own device/account; no cloud
  backup or elevated access is used by this exporter.
