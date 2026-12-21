# Release readiness audit

Status: **release candidate prepared locally, not published or pushed**,
2026-12-21.

This audit covers:

- Apple Lexicon Migration repository
- separate hardened FUTO Keyboard fork at
  `27cd296b9` (`Prepare hardened FUTO fork for public release`)

No personal dictionary was regenerated, no APK was installed, no repository was
published and no Macedonian work was started.

## Repository independence

The projects remain independent repositories:

| Repository | Public state |
|---|---|
| Apple Lexicon Migration | local `main`; remote configured but nothing pushed |
| Hardened FUTO fork | local `futo-v4-import`; upstream base `0e47cdaf`; nothing pushed |

They are cross-referenced only by documentation. The Apple repository does not
vendor FUTO source. The FUTO fork does not include the Apple toolkit.

The FUTO fork adds `V4_IMPORT_RELEASE.md` with reproducible build, signing,
installation, upstream dependency and licence instructions, and points to the
Apple project. The Apple FUTO documentation points to the separate fork and its
release build.

## Sensitive-artefact audit

### Apple repository

| Check | Result |
|---|---|
| Git blobs scanned | 181 |
| Exact private extraction file hash hits | 0 |
| Known private dictionary/header/body hash hits | 0 |
| Private path or private-key string hits | 0 |
| Sampled long real n-gram hits | 0 |
| Sampled long real vocabulary hits | 0 |
| Sensitive filenames in history | none |
| Tracked JSONL/dictionary/ZIP/APK/keystore/backup files | none |
| Absolute local user path in history | none |

The only `KeyboardMigration-private` references are the documented default
private output directory and tests. They contain no user name, vocabulary or
n-grams. These generic references occur across the history as part of the
tool's documented private-output convention; there is no absolute local user
path in history.

### Hardened FUTO fork

| Check | Result |
|---|---|
| Working-tree files scanned | 3,281 |
| Exact private extraction file hash hits | 0 |
| Known private dictionary/header/body hash hits | 0 |
| Sampled long real n-gram hits | 0 |
| Release signing key or password tracked | none |
| `keystore.properties` / `local.properties` tracked | none (gitignored) |
| Sensitive APK/ZIP/JKS history filenames | none |
| Personal paths in tracked files | none |

Expected upstream artefacts remain:

- `java/shared.keystore` — upstream Android debug keystore, not the local
  release key;
- `java/res/raw/main.dict` and `empty.dict` — upstream standard dictionary
  assets.

The local release keystore, passwords and `keystore.properties` remain outside
the repository.

One earlier hardening documentation commit (`8498ea643`) contained a generic
`~/KeyboardMigration-private/futo-release/` reference. It has been sanitized in
the current release-preparation commit. No absolute username, credential,
signing key or personal content was present in that history.

## Formatting and validation gates

Apple repository:

```text
ruff format --check src tests   passed
ruff check src tests            passed
pytest -q                       135 passed
git diff --check                passed
```

Three pre-existing files were reformatted to satisfy the CI formatting gate.

FUTO fork:

```text
:compileProductionReleaseKotlin   BUILD SUCCESSFUL
:assembleProductionRelease        BUILD SUCCESSFUL
JVM importer harness              all checks true, all 11 real archives
APK signature                     v2 verified
zipalign                          verified
```

## FUTO build identity

Final clean release:

```text
package:        org.futo.inputmethod.latin.appleimport
versionName:    0.1.30-appleimport-hardened-27cd296b9
sourceRevision: 27cd296b9
upstream base:  0e47cdaf7932c4899d0860d24c619167b791e92a
```

`BuildConfig.SOURCE_REVISION` and `BuildConfig.UPSTREAM_BASE_COMMIT` carry the
same values. A dirty tracked tree is marked `-dirty` in the version.

## Supported migration targets

| Target | State |
|---|---|
| Gboard v2 | Reference-verified archive format; documented |
| HeliBoard | Production export and device-import validation; weighted words/bigrams and compiled `.dict` |
| FUTO Keyboard v4 | Production export and device-import validation; 11 locales, weighted 1- to 4-grams, native-readback verification |
| Gboard v1 | Experimental/legacy writer; not reference-verified |
| CSV / JSONL / text review exports | Private review formats, not device import formats |

## Verified extraction capabilities

- Read-only discovery across all macOS language-model directories.
- Strict DynamicDictionary-9 parsing for all 11 recovered language models.
- Strict `dynamic.dat` header validation; body remains unparsed.
- Text replacements, LocalDictionary, dynamic-counts, iCloud CDT and baseline
  ZIP inspection.
- Private review export with provenance preserved.
- Deterministic FUTO v4 generation with manifest ZIPs and native validation.

## Remaining limitations

- Apple `dynamic.dat` body and full typing history are not decoded.
- Gboard v1 is not reference-verified.
- FUTO transformer interaction is documented but everyday prediction quality is
  not proven.
- FUTO unigram calibration uses a canonical English standard-dictionary curve
  for all locales.
- FUTO backup restore retains the surrounding FUTO DataStore restore ordering.
- The FUTO native bridge requires an external pinned upstream checkout.
- No on-device release APK from this release-prep build was installed.

## Licensing review

### Hardened FUTO fork

The FUTO Source First License 1.1-kb permits source/object distribution only
free of charge and for non-commercial purposes. Modification is limited to
non-commercial research/testing/hobby use. The release must keep `LICENSE.md`,
`NOTICE`, copyright notices and payment functionality, and must include a
prominent modification notice.

This fork:

- is non-commercial;
- keeps the upstream licence and notices;
- adds an in-app modification/non-affiliation notice to the Credits screen;
- documents the modifications in `V4_IMPORT_MODIFICATIONS.md`;
- does not remove payment functionality;
- is not presented as official FUTO software.

Subject to the operator's final legal review, the intended free/non-commercial
source and APK distribution appears permitted by the upstream licence.

### Apple repository

**Blocker:** no `LICENSE` file exists and `pyproject.toml` still declares
`LicenseRef-Proprietary`. The operator must choose and add the final licence
before any public release. This audit does not choose a licence.

## Release readiness

| Area | Status |
|---|---|
| Sensitive-artefact audit | Passed |
| Apple formatting/lint/tests | Passed |
| FUTO compile/build/APK validation | Passed |
| FUTO source revision in version | Passed |
| Documentation and cross-references | Updated |
| FUTO licence conditions | Met for free/non-commercial release, pending legal review |
| Apple licence selection | **Outstanding blocker** |
| Publication/push | Not performed |

The FUTO fork is technically ready for a free, non-commercial source/APK
release, subject to operator legal review and publication approval.

The Apple repository is technically ready but **not publishable** until the
operator selects and adds a licence.
