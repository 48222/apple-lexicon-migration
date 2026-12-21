# Release readiness audit

Status: **v0.1.0 published publicly**, 2026-12-21; documentation refreshed to
record the public FUTO fork.

No repository visibility was changed, nothing was pushed or published, no GitHub
release was created, no APK was installed, no personal dictionary was regenerated
and no Macedonian work was started.

## Repository state

| Item | State |
|---|---|
| Current branch | `main` |
| Other local branches | none |
| Tags at audit start | none |
| Remote refs | `origin/main` only |
| Remote | private GitHub `48222/apple-lexicon-migration` |
| Working tree | clean before release edits |
| FUTO checkout | separate repository; not modified by this preparation |

Only `main` and `origin/main` existed. The full object database, including
unreachable objects, was scanned for sensitive content.

## Sensitive-artefact audit

| Check | Result |
|---|---|
| Git blobs scanned | 190 |
| Large blobs skipped | 0 |
| Exact private extraction file hash hits | 0 |
| Known private dictionary/header/body hash hits | 0 |
| Sampled long real n-gram hits | 0 |
| Sampled long real vocabulary hits | 0 |
| Credentials/private-key patterns in files | 0 |
| Tracked JSONL/dictionary/ZIP/APK/keystore/backup files | none |
| Sensitive filenames in history | none |
| Absolute local user paths in history | none |
| Current tree files scanned | 97 |

Generic `KeyboardMigration-private` references are part of the documented
private-output convention and contain no user name, vocabulary or n-grams.
Three historical/documentation occurrences of generic strings such as
`keystore.properties` and `futo-release` were found only in audit prose; they
contain no credential or actual machine path.

### Author metadata

All reachable commit author and committer email addresses were rewritten to the
GitHub-provided noreply address:

```text
91550454+48222@users.noreply.github.com
```

Author names, commit messages and author/committer dates were preserved. The
rewrite was verified against a pre-rewrite bundle: the full commit sequence,
identical message/date/name sequence, only commit hashes and email addresses changed.
Local reflogs, original refs and unreachable old objects were purged.

The old private history may remain in GitHub's internal object storage until
the force-push and any server-side garbage collection; a guaranteed purge of
unreachable server objects may require GitHub support.

### Sensitive filenames and ignored local files

`.gitignore` excludes virtual environments, caches, coverage files, editor
files, logs and private keyboard-data directories. No release keystore,
password, token, APK, ZIP or dictionary is tracked.

## Licensing

Independently developed code is now MIT-licensed:

- `LICENSE` added;
- `pyproject.toml` uses `license = "MIT"` and includes `LICENSE` in distributions;
- `tools/futo_v4_bridge/futo_v4_bridge.cpp` is marked `SPDX-License-Identifier: MIT`;
- `THIRD_PARTY_NOTICES.md` records external boundaries.

Third-party scope is preserved:

- FUTO Keyboard is not bundled and remains under the FUTO Source First License
  1.1-kb. The hardened FUTO fork source is public at
  <https://github.com/48222/android-keyboard>; no public fork APK release is
  provided.
- AOSP `dicttool`/`apksigner` and development tools are external and remain under
  their own licences.
- Apple, Gboard, HeliBoard and FUTO are trademarks of their respective owners;
  no affiliation or endorsement is claimed.

## README, metadata and documentation

- README rewritten for public users: installation, usage, compatibility,
  verified results, privacy and limitations.
- Gboard v2 is marked device-import verified; Gboard v1 experimental;
  HeliBoard device-import verified; FUTO v4 exporter/importer verified with the
  public fork source linked directly and the absence of a public fork APK
  release stated explicitly.
- `docs/README.md` provides a categorised documentation index without deleting
  or rewriting research findings.
- `CHANGELOG.md` records the v0.1.0 release.
- `pyproject.toml` has MIT metadata, project URLs, updated description and
  Python classifiers.
- `akm --version` now reads the single package version source.
- CI adds a packaging job that builds the sdist/wheel and installs the wheel.
- `.gitignore` was expanded for public development.

## Validation gates

Local validation before the clean-checkout check:

```text
ruff format --check src tests   passed
ruff check src tests            passed
pytest -q                       135 passed
python -m build                 wheel + sdist built
git diff --check                passed
```

Clean-checkout verification was performed in a fresh clone of the release
commit:

```text
git clone --no-hardlinks <local-release-repo> /tmp/akm-clean-release
python -m venv .venv
pip install ".[dev]"
akm --version                         akm 0.1.0
pytest -q                             135 passed
ruff check / ruff format --check      passed
python -m build                       sdist + wheel built
wheel metadata                        Version 0.1.0, License-Expression: MIT
clone git status                      clean
```

## Release artefacts

- Version: `0.1.0`
- Changelog: `CHANGELOG.md`
- Licence: MIT
- Tag: `v0.1.0`
- GitHub release: created
- Push/publish: completed

## Remaining limitations

- `dynamic.dat` body and full iPhone typing history are not decoded.
- Gboard v1 is experimental and not reference-verified.
- FUTO v4 is limited to four-token contexts.
- FUTO offline ranking does not guarantee everyday prediction quality.
- FUTO unigram calibration uses a canonical destination curve for all locales.
- FUTO backup restore retains the surrounding FUTO DataStore restore ordering.
- The hardened FUTO fork source is public, but no public fork APK release is
  provided; users must build and sign from source.

## Readiness

The Apple repository is public under MIT with a verified v0.1.0 release and
sanitised author metadata. The FUTO fork source is also public and linked from
the documentation; no FUTO APK release is published.
