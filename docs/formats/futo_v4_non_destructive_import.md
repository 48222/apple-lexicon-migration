# FUTO non-destructive v4 dictionary import

Status: **FUTO-specific design and validation**, 2026-12-18, updated
2026-12-21. The FUTO modification lives in a separate, public fork and is not
part of this repository. The fork source is available at
<https://github.com/48222/android-keyboard> (default branch `public-fork`);
no public fork APK release is provided. No vocabulary is reproduced here.

Upstream base: `futo-org/android-keyboard` at `0e47cda`.

Public FUTO branch: `public-fork`. The initial commit was `c658cf7ad`;
later hardening and release preparation are documented in the separate fork.
No local patch export path or hash is distributed here.

## Goal

Add a minimal, non-destructive way to load an imported, non-decaying v4
dictionary beside FUTO's built-in main dictionary and existing user history,
without using the destructive settings-backup restore path.

The imported dictionary must retain weighted unigrams through 4-grams, be
validated before activation, preserve unrelated resources, and be removable on
its own.

## Design

### 1. New imported-v4 resource type

A new `ImportedV4DictionaryManager.kt` owns the imported resource lifecycle:

* discovery and parsing of a packaged archive;
* authenticated extraction of one header/body pair;
* native validation;
* transactional activation;
* independent removal.

The FUTO UI gains a fourth per-language resource row, `Imported v4 dictionary`,
beside voice model, dictionary and transformer model. The existing import
activity accepts the archive, and the existing resource dialog removes it.

### 2. Archive format

The archive is a ZIP with a root manifest:

```text
futo-v4-dictionary.json
<name>.header
<name>.body
```

Manifest fields:

```json
{
  "format": "futo-v4-dictionary",
  "manifest_version": 1,
  "name": "display name",
  "locale": "en",
  "header": "<name>.header",
  "body": "<name>.body",
  "sha256": {
    "header": "<hex>",
    "body": "<hex>"
  }
}
```

Rules:

* manifest format and version are mandatory;
* exactly one header and one body entry are named;
* entry names must be simple filenames (no `/`, `\`, `.` or `..`);
* header is limited to 1 MiB and body to 8 MiB;
* the whole archive is limited to 16 MiB;
* optional SHA-256 values are checked when present.

The archive is not a FUTO settings backup and is detected separately. Settings
backups, Chinese dictionary ZIPs, themes and user-dictionary imports continue
to use their existing detectors.

### 3. Native directory loading

Validation and activation use FUTO's existing native directory path:

```text
BinaryDictionary(directory, 0, directory.length(), false, locale,
                 Dictionary.TYPE_MAIN, false /* isUpdatable */)
```

The native factory sees a directory and opens `<dir>/<dir>.header` and
`<dir>/<dir>.body` through the existing v4 implementation. No binary layout is
reimplemented.

This exposed an important naming requirement: the v4 loader derives the header
and body filenames from the **directory basename**. The manager therefore
renames an extracted pair to a content-addressed directory name before native
validation:

```text
imported_v4/en/<sanitised-name>-<content-digest>/<same-name>.header
imported_v4/en/<sanitised-name>-<content-digest>/<same-name>.body
```

### 4. Validation before activation

Activation only happens after all checks pass:

1. ZIP/manifest structure, entry names and size bounds.
2. Optional SHA-256 comparison.
3. Exactly one matching header/body pair with equal basenames.
4. Native `isValidDictionary()` and `isCorrupted()` checks.
5. Native format version must be `403`.
6. `HAS_HISTORICAL_INFO` must not be `1`.
7. `USES_FORGETTING_CURVE` must not be `1`.
8. Header locale, when present, must match the requested language.
9. Only then is the directory moved into `imported_v4/<locale>/` and the
   preference switched.

The previous imported dictionary stays active until the new one has passed
validation. On failure, staging is deleted and the previous setting remains.

### 5. Coexistence and protection from pruning

`DictionaryFactory` adds the validated imported dictionary to the existing
main-dictionary `DictionaryCollection` as an additional member. It does not
replace the built-in or custom main dictionary.

The dictionary is opened read-only and is never registered as a
`UserHistoryDictionary`. FUTO's user-history update, decay and GC paths
therefore never see it. Its header is also checked to be non-decaying.

### 6. Removal

Removal is independent of settings restore:

* read only the imported-v4 preference for that locale;
* canonicalise the path and require it to be inside `imported_v4/`;
* delete that directory recursively;
* clear only the imported-v4 directory and name preferences;
* ask FUTO to reload resources.

Unrelated dictionaries, transformers, themes, clipboard, Rime and Mozc data are
not touched.

## Files changed in the separate FUTO checkout

* `java/src/org/futo/inputmethod/latin/ImportedV4DictionaryManager.kt` (new)
* `java/src/org/futo/inputmethod/latin/BinaryDictionary.java`
  (raw header-attribute accessor)
* `java/src/org/futo/inputmethod/latin/DictionaryFactory.java`
  (add imported dictionary to the main collection)
* `java/src/org/futo/inputmethod/latin/uix/ImportResourceActivity.kt`
  (archive detection, activation, removal branch)
* `java/src/org/futo/inputmethod/latin/uix/settings/pages/Languages.kt`
  (per-language resource row and removal dialog)
* `java/res/values/strings-uix.xml` (resource label)
* `V4_IMPORT_MODIFICATIONS.md` (licence notice for the modified copy)

`BinaryDictionary.getHeader()` is unchanged. A new
`getHeaderAttributes()` accessor reads the raw native attribute map because the
legacy `DictionaryHeader` constructor requires `version` and `dictionary`
attributes that minimal v4 headers may omit.

## Validation performed

### Real dictionary

The existing real Apple-derived v4 dictionary generated in the previous
investigation was packaged as-is. No dictionary content was regenerated.

| Item | Value |
|---|---:|
| Archive size | 1,333,417 B |
| Header size | 176 B |
| Body size | 2,829,697 B |
| Format version read by native loader | 403 |
| `HAS_HISTORICAL_INFO` | 0 |
| `USES_FORGETTING_CURVE` | 0 |
| Header locale | en |
| ZIP integrity test | passed |
| Manifest SHA-256 checks | passed |

The packaged directory opened successfully through the native v4 directory
loader.

### Manager logic on the JVM

The new Kotlin manager was compiled and exercised on the JVM against functional
Android/FUTO test doubles. The test used the real archive and real packaged
directory, and reported only booleans:

| Check | Result |
|---|---|
| Archive inspection | passed |
| Archive installation and activation | passed |
| Invalid header rejected | passed |
| Previous activation retained after failed replacement | passed |
| No staging directory left behind | passed |
| Directory installation replaces previous activation | passed |
| Independent removal | passed |
| Existing transformer and user-history sentinels intact | passed |

The JVM test also caught and fixed two real defects before commit:

* the native loader's directory-basename requirement;
* a leaked staging directory after successful activation.

### Full Android build

The complete FUTO app could not be built in this environment because three
proprietary/local AARs normally supplied by the project's build process are
absent:

```text
libs/mozc-release.aar
libs/rime-release.aar
libs/futo-swipe-release.aar
```

Gradle reached dependency resolution and failed on `:mozc-release:`. The new
manager was therefore compiled separately against stubs; the Compose/UI edits
were reviewed statically but were not compiled by the full Android toolchain.

## Requirement coverage

| Requirement | Status |
|---|---|
| Accept a v4 header/body directory | Manager exposes `installFromDirectory()`; not yet wired to a directory picker. |
| Accept a packaged archive | Yes, via the manifest ZIP described above and the existing import activity. |
| Use existing native directory loader | Yes; `BinaryDictionary`/native v4 directory path. |
| Coexist with standard dictionary and user history | Yes; added as another main-collection member, user history untouched. |
| Preserve weighted unigrams through 4-grams | No transformation; previous native validation proved exact 8-bit 1- to 4-gram round-trip. |
| Non-decaying and protected from user-history pruning | Header flags required; loaded read-only; never a user-history dictionary. |
| Validate before activation | Manifest, sizes, hashes, native open, corruption, version, flags and locale checks. |
| Preserve settings, transformers and other resources | Manager writes only under `imported_v4/` and its own two preference keys. |
| Remove independently | Dedicated removal deletes only its own directory and preferences. |

## Compatibility and limitations

* **Requires a modified FUTO build.** Unmodified upstream FUTO still cannot
  import a non-historical v4 dictionary.
* **Not device-tested.** No APK was installed, no dictionary was activated on a
  phone, and no prediction behaviour was measured.
* **Full app build not completed locally.** Missing Mozc/Rime/Swipe AARs block
  the Android build in this environment.
* **Archive-only UI.** The UI accepts the manifest ZIP. The directory API is
  available but no `ACTION_OPEN_DOCUMENT_TREE` flow was added.
* **Locale matching is language-level.** An `en` archive can be activated for
  `en_GB`; a mismatched language is rejected.
* **No signature.** Integrity uses SHA-256 values stored in the same manifest.
  This detects corruption, not a maliciously rewritten archive.
* **No backup integration.** The imported-v4 directory is not yet included in
  FUTO settings backups. Import and removal themselves do not touch existing
  backup resources.
* **Header counts remain unreliable.** The upstream quadgram counter omission
  is unchanged. The manager validates native entry access, not header counts.
* **Transformer interaction unmeasured.** FUTO's transformer model may rerank
  dictionary suggestions on a device.
* **Error UI is minimal.** Import failures are reported through FUTO's existing
  bug viewer rather than a dedicated dialog.

## Licensing

FUTO Keyboard is under the **FUTO Source First License 1.1-kb**. The licence
permits modification for non-commercial personal research, experiment and
testing, and requires modified copies to carry a prominent modification notice
and to retain the upstream licence and notices. The separate checkout therefore
includes `V4_IMPORT_MODIFICATIONS.md`; `LICENSE.md`, `NOTICE` and copyright
headers remain intact. The modified build is not distributed commercially and
is not an official FUTO build.

The FUTO-specific source changes and patch are intentionally kept outside this
repository. Only this sanitised research note is recorded here.

## Next steps

1. Obtain or build the missing Mozc/Rime/Swipe AARs and compile the full APK.
2. Test on a spare device with the real Apple-derived archive and observe
   whether imported 2- to 4-grams affect ranking.
3. Add a directory-picker path if the archive route proves inconvenient.
4. Add a dedicated import/remove settings surface and clearer error UI.
5. Decide whether a future full settings backup should include `imported_v4/`.
6. Re-check the upstream quadgram counter omission before relying on header
   counts or decaying dictionaries.

## References

* [FUTO native v4 feasibility](futo_v4_native_feasibility.md)
* [FUTO user-history format and backup limits](futo_user_history.md)
* FUTO Keyboard: <https://github.com/futo-org/android-keyboard>
* FUTO Source First License 1.1-kb: upstream `LICENSE.md`
