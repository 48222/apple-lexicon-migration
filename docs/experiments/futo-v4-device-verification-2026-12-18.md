# FUTO imported-v4 dictionary device verification

Status: **read-only device verification**, 2026-12-18. No phone modification,
dictionary import, controlled typing or further development was performed during
this verification. No vocabulary is reproduced here.

## Environment

| Item | Value |
|---|---|
| Device | HONOR Magic6 Pro (`BVL-N49`) |
| Android | 17 / SDK 37 |
| ABI | `arm64-v8a` |
| IME package | `org.futo.inputmethod.latin.unstable.appleimport` |
| IME version | `0.1.30-26-gb21586126-unstable-appleimport` |
| Active IME | yes (`mSelectedImeId`, `mCurImeId`, `mActive=true`) |

The imported archive was `apple-en.v4.zip`, containing the real Apple-derived
English v4 dictionary. The operator imported it successfully through the
modified FUTO UI.

## 1. Imported files and integrity

Read-only discovery found one imported dictionary:

```text
files/imported_v4/en_GB/Apple_personal__en-5695b9e3b22e3feb/
  Apple_personal__en-5695b9e3b22e3feb.header
  Apple_personal__en-5695b9e3b22e3feb.body
```

Sizes matched the archive exactly:

| File | Size |
|---|---:|
| Header | 176 B |
| Body | 2,829,697 B |

The device-retrieved header and body SHA-256 hashes were compared with the
original archive entries. Both matched byte-for-byte. The actual hashes are
omitted from this repository because they are tied to the operator's private
vocabulary.

### `run-as` access limitation

`run-as` could not read the imported files because they are stored in FUTO's
external app-specific directory and the device's scoped-storage policy denies
the `run-as` process access to that path. Retrieval was therefore performed
read-only through the ADB shell with `cat`; no file was modified.

## 2. Native retention verification

The retrieved header/body pair was opened with the existing native v4 decoder
and every expected entry from the original real-data build was queried:

| Order | Expected | Missing | Weight mismatches |
|---|---:|---:|---:|
| Unigrams | 7,296 | 0 | 0 |
| Bigrams | 28,223 | 0 | 0 |
| Trigrams | 43,410 | 0 | 0 |
| 4-grams | 44,771 | 0 | 0 |
| **Total 1- to 4-grams** | **123,700** | **0** | **0** |

Header verification:

```text
format_version: 403
HAS_HISTORICAL_INFO: 0
USES_FORGETTING_CURVE: 0
locale: en
```

Header counters were reported as `{1: 7296, 2: 52818, 3: 82734, 4: 0}`. These
are not exact n-gram counts after GC because of the previously documented
upstream GC counter inflation and quadgram counter omission. The actual entry
retention above was verified by direct native lookup, not by trusting header
counters.

## 3. Activation alongside the standard dictionary

Confirmed runtime state:

* DataStore contains `imported_v4_directory_en_GB` and
  `imported_v4_name_en_GB`.
* The running FUTO process has both the imported `.header` and `.body` files
  mmapped read-only.
* No custom main-dictionary resource setting was present, so FUTO's built-in
  main dictionary path remains active.
* The APK contains the built-in `res/raw/main_en.dict` resource.
* The separate user-history dictionary
  `files/UserHistoryDictionary.en_GB.dict/` exists and was not replaced.

The imported dictionary is therefore active as an additional main-dictionary
collection member beside the built-in dictionary and the existing user history,
matching the intended non-destructive design.

## 4. Logcat and crash checks

| Check | Result |
|---|---|
| Package-scoped fatal/JNI/UnsatisfiedLink errors | 0 |
| `JNI DETECTED ERROR` | 0 |
| `UnsatisfiedLinkError` | 0 |
| `BinaryDictionary` error/failure/corruption lines | 0 |
| `DictionaryFactory` error/failure lines | 0 |

The only `FATAL EXCEPTION` in the captured crash buffer was from an unrelated
application, `com.huckleberry_labs.app`, dated 2026-12-10. No FUTO crash was
present.

The `ImportedV4Dictionary` activation log line was no longer present in the
rotated log buffer, so activation was confirmed through the preference keys and
process mappings instead.

## 5. Contextual prediction connection

**Runtime integration confirmed:**

* the imported v4 dictionary is open and mmapped inside the running FUTO
  process;
* FUTO's `DictionaryFactory` adds it to the same `TYPE_MAIN`
  `DictionaryCollection` as the built-in dictionary;
* `DictionaryFacilitatorImpl.getSuggestions()` passes the current
  `NgramContext` to main dictionaries;
* the native scoring path calls `getWordAttributesInContext()` and walks up to
  three previous words, so 2- to 4-gram entries are on the contextual scoring
  path.

**Prediction effectiveness not measured:** no controlled typing was performed.
The verification does not establish that imported 3-/4-grams win ranking against
the built-in model or FUTO's transformer model. That requires a separate
controlled experiment.

## 6. Conclusion

* The imported v4 header/body are byte-identical to the archive.
* All 7,296 unigrams and 116,404 unique 2- to 4-grams are present with exact
  assigned weights: **0 missing, 0 mismatches**.
* The dictionary is loaded and mmapped by the running IME alongside the built-in
  main dictionary and existing user history.
* No FUTO JNI, dictionary-loading or crash errors were observed.
* Runtime integration with the contextual n-gram scoring path is confirmed by
  process state and source inspection; actual prediction effectiveness remains
  unmeasured.

## Limitations

* `run-as` could not access external app-specific storage on this device; ADB
  shell read-only retrieval was used instead.
* Header counters remain unreliable after GC; direct entry verification was used.
* No controlled typing or ranking measurement was performed.
* No file, setting or application state was modified during this verification.
