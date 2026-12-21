# Documentation index

This index preserves the research history while giving public readers a
navigation path.

## Start here

- [Project plan](PROJECT_PLAN.md)
- [Format research overview](FORMAT_RESEARCH.md)
- [Artefact coverage matrix](formats/coverage_matrix.md)
- [Source status](formats/source_status.md)
- [Release readiness audit](RELEASE_READINESS.md)
- [Changelog](../CHANGELOG.md)
- [Research log](RESEARCH_LOG.md)

## Formats and parsers

- [DynamicDictionary-9](formats/dynamic_dictionary_9.md)
- [`dynamic.dat`](formats/dynamic_dat.md)
- [Apple metadata semantics](formats/metadata_semantics.md)
- [Apple native implementation notes](formats/apple_native_implementation.md)
- [Language-model dump API](formats/lm_dump_api.md)
- [iCloud dictionaries](formats/icloud_dictionaries.md)
- [Native extraction validation](formats/native_extraction_validation.md)

## Migration targets

- [Gboard personal dictionary format](formats/gboard_personal_dictionary.md)
- [Gboard personalisation](formats/gboard_personalisation.md)
- [HeliBoard export format](formats/heliboard_export.md)
- [HeliBoard and FUTO dictionaries](formats/heliboard_futo_dictionaries.md)
- [FUTO v4 export workflow](formats/futo_v4_export.md)
- [FUTO v4 native feasibility](formats/futo_v4_native_feasibility.md)
- [FUTO non-destructive import design](formats/futo_v4_non_destructive_import.md)
- [FUTO user-history format](formats/futo_user_history.md)
- [Public FUTO Apple Import fork](https://github.com/48222/android-keyboard) — source available; no public fork APK release

## Verified experiments

- [Local validation](experiments/local-validation-2026-12-11.md)
- [Gboard round-trip and device import](experiments/gboard-roundtrip-2026-12-12.md)
- [HeliBoard device import and binary retention](experiments/heliboard-device-import-2026-12-18.md)
- [HeliBoard bigram optimisation](experiments/heliboard-bigram-optimisation-2026-12-18.md)
- [FUTO imported-v4 device verification](experiments/futo-v4-device-verification-2026-12-18.md)
- [Apple-to-FUTO prediction weight mapping](experiments/futo-weight-mapping-2026-12-18.md)
- [FUTO transformer interaction](experiments/futo-optimised-device-transformer-2026-12-18.md)
- [Hardened FUTO release device verification](experiments/futo-hardened-device-verification-2026-12-21.md)

## Operations and policy

- [Packaging and installation](PACKAGING.md)
- [Privacy and publication rules](PRIVACY.md)
- [Controlled typing experiments](experiments/controlled_typing.md)
- [`dynamic.dat` handoff notes](HANDOFF_dynamic_dat.md)
- [Licence](../LICENSE)
- [Third-party notices](../THIRD_PARTY_NOTICES.md)

## Research history

The [research log](RESEARCH_LOG.md) is append-only by convention. It records
confirmed findings, hypotheses and limitations in chronological order and is
kept as part of the project's development history.
