# Changelog

All notable changes to this project are documented here.

## [0.1.0] - 2026-12-21

First public-release candidate.

### Added

- Read-only discovery and strict inspection of Apple DynamicDictionary-9,
  `dynamic.dat` headers, TextReplacements, LocalDictionary, dynamic-counts,
  iCloud CDT archives and baseline ZIPs.
- Private review exports in JSONL, CSV and text formats with source provenance.
- Gboard v1/v2 personal-dictionary writer; v2 format and device import verified.
- HeliBoard additive word/bigram export, optional compiled `.dict` output and
  context-rank bigram mapping.
- FUTO v4 exporter with deterministic manifest ZIPs, weighted unigrams through
  4-grams and native-readback validation.
- Hardened FUTO v4 importer changes and native bridge, documented in the
  separate public FUTO fork at <https://github.com/48222/android-keyboard>;
  fork source is public, but no public fork APK release is provided.
- Privacy-oriented output permissions, quarantine reports and structural-only
  command output.
- CI across macOS, Linux and Windows for Python 3.11, 3.12 and 3.13.
- Public documentation index and release-readiness audit.

### Verified

- DynamicDictionary-9 parsing across 11 local Apple language models.
- Gboard v2 device import/export retention: 100% of 7,238 entries, with no
  missing, modified, case-folded or Unicode-normalised entries.
- HeliBoard device import and binary retention for additive dictionaries.
- FUTO v4 real extraction: 11 locale archives, 7,400 unigrams, 28,247
  bigrams, 43,429 trigrams and 44,785 4-grams; 0 missing entries and 0 weight
  mismatches in native readback.
- 135 offline tests pass; `ruff check` and `ruff format --check` pass.

### Known limitations

- The `dynamic.dat` body and full iPhone typing history are not decoded.
- Gboard v1 is experimental and not reference-verified.
- HeliBoard and FUTO prediction quality is not guaranteed by offline weight
  ordering.
- FUTO transformer interaction is documented but not fully characterised.
- FUTO unigram calibration uses a canonical destination curve for all locales.
- FUTO archives require a separately built native bridge and compatible importer.
- No automatic cloud backup or privileged device access is used.

### Licensing

- Independently developed code is released under the MIT License.
- FUTO Keyboard is not bundled; external FUTO components remain under the FUTO
  Source First License 1.1-kb. See `THIRD_PARTY_NOTICES.md`.
- Gboard, HeliBoard and FUTO are trademarks of their respective owners.
