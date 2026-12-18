# HeliBoard device import and binary retention — 2026-12-18

Status: **device import confirmed; binary retention audited; bigram prediction
effectiveness not independently measured.** No vocabulary is reproduced here.

## Device and application

| Item | Value |
|---|---|
| Device | HONOR Magic6 Pro (`BVL-N49`), Android 17 / SDK 37 |
| Keyboard | HeliBoard `helium314.keyboard` 4.2, versionCode 4201 |
| Active IME | `helium314.keyboard/.latin.LatinIME` |
| Imported file | `apple_personal_en.dict` from the production export |
| Package access | non-debuggable; `/data/user/0/helium314.keyboard` denied, `run-as` denied |

The app data directory is not readable without root, so the on-device copy
could not be hashed. Import recognition and runtime configuration were
verified through read-only UI diagnostics instead.

## Successful import — operator and UI evidence

The operator imported `apple_personal_en.dict` and observed imported
vocabulary appearing in HeliBoard suggestions.

Read-only UI evidence from the device:

* HeliBoard Settings → Dictionaries → **English (UK)** shows
  **Internal main dictionary, apple_personal**.
* Opening English (UK) lists **apple_personal** under **Add-on dictionaries**.
* The dictionary type is therefore recognised and loaded as an additive
  dictionary, not as a replacement for the standard main dictionary.
* The keyboard is the active input method.

This confirms the device-side import and dictionary recognition. It does not
by itself prove that every compiled word or bigram is used in prediction; that
is covered separately below.

## Optimised dictionary import verification — later 2026-12-18

The operator then imported `apple_personal_opt_en.dict`. Read-only UI checks
were repeated on the same device:

* HeliBoard Dictionaries summary for **English (UK)** now reads
  **Internal main dictionary, apple_personal_opt**.
* The English (UK) detail screen lists **Internal main dictionary** and, under
  **Add-on dictionaries**, only **apple_personal_opt**.
* The original **apple_personal** entry is no longer listed and is therefore
  no longer active on the device. The original compiled file remains preserved
  locally at `~/KeyboardMigration-private/heliboard/`.
* The standard English internal main dictionary remains present alongside the
  optimised add-on.

The dictionary type is additive (`apple_personal_opt`, not `main`), so this is
consistent with HeliBoard's documented dictionary loading. The private app
data remains inaccessible without root, so the on-device copy could not be
hashed; the loaded-type UI is the available evidence.

### Logcat check

A read-only `adb logcat -d -b main,system,crash` scan covered the available
12,414 log lines. No HeliBoard process, `BinaryDictionary`, dictionary-factory,
`apple_personal`, load-failure, or AndroidRuntime entries were found. The crash
buffer contained one unrelated older crash from `com.huckleberry_labs.app`
(2026-12-10); it does not involve HeliBoard. No dictionary loading error was
observed in the available log buffer.

## Runtime prediction settings

HeliBoard Settings → Text correction showed:

* **Show correction suggestions**: checked.
* **Personalised suggestions**: checked.
* **Next-word suggestions** (“Use the previous word when making
  suggestions”): checked.

The bigram path is therefore enabled at runtime. HeliBoard source also shows
`PREF_BIGRAM_PREDICTIONS` defaulting to true, `DictionaryFactory` loading all
cached dictionary types for the locale, and `ReadOnlyBinaryDictionary`
exposing `getNgramProbability`/`isValidNgram` through the native binary
dictionary.

## Binary retention audit

### Method

The compiled AOSP v2 dictionaries were decoded with the compatible upstream
`dicttool_aosp.jar` classes. The normal `dicttool` CLI `info`/binary path needs
a host native library that is not present on this Mac, so the audit invoked the
pure-Java AOSP v2 reader directly:

* `Ver2DictDecoder.openDictBuffer()`;
* `BinaryDictIOUtils.readUnigramsAndBigramsBinaryInner(...)` via reflection,
  using the dictionary header's body offset;
* word/weight and source-to-target bigram association extraction, followed by
  an exact comparison against the corresponding `.combined` export files.

Bigram reconstruction uses the **target word's unigram weight**, matching
`Ver2DictEncoder.writeBigrams` and native
`ProbabilityUtils::computeProbabilityForBigram`. The first audit pass used the
source word's weight; the figures below are the corrected target-reference
values.

This is the same AOSP v2 binary format used by HeliBoard's native dictionary
reader. No words were printed or committed.

### Results across all 11 locales

| Metric | Result |
|---|---:|
| Combined words | 7,369 |
| Binary words | 7,369 |
| Missing words | 0 |
| Extra words | 0 |
| Word-weight mismatches | **0 / 7,369** |
| Combined bigram associations | 27,126 |
| Binary bigram associations | 27,126 |
| Missing bigram associations | 0 |
| Extra bigram associations | 0 |
| Bigram associations with missing target | 0 |
| Bigram weights reconstructed exactly | 241 / 27,126 |
| Bigram-weight mean absolute error | 107.779 |
| Bigram-weight maximum absolute error | 250 |
| Stored bigram deltas equal to 0 | 26,727 / 27,126 (98.53 %) |
| Stored bigram delta values observed | 0–7, 9, 12, 15 (11 of 16 possible) |

### Interpretation

**Verified binary retention:**

* Every exported unigram word is present.
* Every exported unigram weight is preserved exactly.
* Every exported bigram **association** (source word → target word) is present,
  with no missing or extra pairs.

**Not retained exactly:**

* Bigram association *strength* is not preserved. The AOSP v2 format stores a
  bigram as a 4-bit delta relative to the **target** word's unigram weight
  (16 levels). In this export, 26,727 of 27,126 bigrams were encoded with
  delta 0, so their reconstructed probability sits in the first target-relative
  bucket. Only 241 associations reconstruct to the input bigram weight
  exactly.
* The original Apple `score_raw`, the relative 8-bit export weight, and the
  ordering among most bigrams from the same source word are therefore **not**
  faithfully represented in the compiled dictionary.

A corrected, ranking-preserving conversion is documented separately in
[heliboard-bigram-optimisation-2026-12-18.md](heliboard-bigram-optimisation-2026-12-18.md).
It raises within-context pairwise ranking accuracy from 0.615 to 0.962 and
reduces zero-delta bigrams from 26,727 to 5,315 without changing the word or
association set.

The association set is complete; the per-bigram weight signal is largely lost.
This is a property of the destination format and the current source-to-unigram
weight relationship, not a parse failure.

## Prediction effectiveness — what is and is not verified

### Verified

* HeliBoard recognises and lists `apple_personal` as an add-on dictionary for
  English (UK).
* The keyboard is active.
* Suggestion display and next-word (bigram) prediction are enabled.
* The operator observed imported vocabulary in the keyboard's suggestions.
  This confirms **unigram vocabulary effectiveness** at least for observed
  terms.

### Not independently verified

* Whether specific `apple_personal` bigrams influence next-word ranking.
* The ranking quality of the imported vocabulary against the standard
  dictionary.
* Whether the large number of zero-delta bigrams still provides useful
  contextual prediction beyond unigram frequency.

Those questions require controlled typing and suggestion observation, which
were explicitly excluded from this phase. No artificial typing was performed.

## Practical conclusion

The import is real and the compiled artifact is structurally complete:

* all 7,369 words and their weights survived;
* all 27,126 bigram associations survived;
* the bigram weight signal did not survive with useful resolution.

HeliBoard is clearly using the imported dictionary for unigram suggestions.
Bigram prediction is configured on and the associations are present, so the
path is eligible, but **actual bigram prediction effectiveness remains
unproven** and should not be claimed from this evidence alone. A future
controlled-typing experiment on a spare device could measure it; that was not
done here.

## Reproduce

Device UI checks (read-only):

```bash
adb shell dumpsys package helium314.keyboard
adb shell settings get secure default_input_method
adb shell am start -n helium314.keyboard/.settings.SettingsActivity
# Dictionaries -> English (UK): apple_personal listed
# Text correction: Show correction suggestions, Personalised suggestions,
#                  Next-word suggestions all checked
```

Binary audit used the private compiled files plus the AOSP v2 decoder classes
from `dicttool_aosp.jar`; the audit outputs contained personal vocabulary and
were kept in `/tmp` only, then deleted.

## Related documentation

* [HeliBoard production export](../formats/heliboard_export.md)
* [HeliBoard bigram-weight retention and optimisation](heliboard-bigram-optimisation-2026-12-18.md)
* [HeliBoard and FUTO dictionary assessment](../formats/heliboard_futo_dictionaries.md)
