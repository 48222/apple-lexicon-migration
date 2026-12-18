# FUTO optimised v4 dictionary and transformer interaction

Status: **read-only device verification and source inspection**, 2026-12-18.
No phone modification, dictionary replacement, setting change or further
implementation was performed. No vocabulary is reproduced here.

## Environment

| Item | Value |
|---|---|
| Device | HONOR Magic6 Pro (`BVL-N49`), Android 17 / SDK 37, `arm64-v8a` |
| IME | `org.futo.inputmethod.latin.unstable.appleimport` |
| IME version | `0.1.30-26-gb21586126-unstable-appleimport` |
| Active IME | yes |
| Imported dictionary | `files/imported_v4/en_GB/Apple_personal__en__optimised-fa17e2a19dbadbaa/` |
| Transformer model | `files/transformer-models/ml4_q6_k.gguf` (30,662,880 B) |

## 1. Optimised dictionary device integrity

| File | Size | Result |
|---|---:|---|
| Header | 176 B | SHA-256 matched the original optimised archive |
| Body | 2,829,697 B | SHA-256 matched the original optimised archive |

The actual hashes are omitted because they are tied to private vocabulary.

The device-retrieved dictionary was opened with the existing native decoder and
every expected optimised entry was queried:

| Order | Expected | Missing | Weight mismatches |
|---|---:|---:|---:|
| Unigrams | 7,296 | 0 | 0 |
| Bigrams | 28,223 | 0 | 0 |
| Trigrams | 43,410 | 0 | 0 |
| 4-grams | 44,771 | 0 | 0 |

Header verification:

```text
format_version: 403
HAS_HISTORICAL_INFO: 0
USES_FORGETTING_CURVE: 0
locale: en
```

DataStore contains `imported_v4_directory_en_GB` and
`imported_v4_name_en_GB`. The running FUTO process has both the imported header
and body mmapped read-only. The separate `UserHistoryDictionary.en_GB.dict`
also remains intact.

No package-scoped fatal, JNI, `UnsatisfiedLinkError`, `BinaryDictionary` or
`DictionaryFactory` errors were present in logcat. The only crash-buffer fatal
was the known unrelated `com.huckleberry_labs.app` entry dated 2026-12-10.

## 2. Transformer and dictionary suggestion pipeline

The relevant path is in `GeneralIME.updateSuggestionsDictionaryInternal()`:

1. `LanguageModelFacilitator.makePredictionInputValues()` decides whether the
   transformer path is active.
2. If it returns non-null, FUTO launches transformer suggestions
   asynchronously **and still calls** `inputLogic.getSuggestedWords()` for the
   legacy dictionary path.
3. If both results are present, `LanguageModelFacilitator.processAndMergeSuggestions()`
   merges them.
4. If the transformer returns no result, the dictionary result is used.

The imported v4 dictionary is part of the dictionary result through:

* `DictionaryFactory.createMainDictionaryFromManager()`, which adds it to the
  `TYPE_MAIN` `DictionaryCollection`;
* `DictionaryFacilitatorImpl.getSuggestions()`, which passes the current
  `NgramContext` to the main collection;
* native `getWordAttributesInContext()`, which walks up to three previous words.

### When the transformer path is bypassed

`LanguageModelFacilitator.shouldPassThroughToLegacy()` returns true, leaving only
the dictionary path, when:

* transformer predictions are disabled by setting;
* the primary locale language equals `skipLanguage` (no usable model for that
  language);
* `transformerDisabled` has been set after more than five consecutive transformer
  timeouts.

`makePredictionInputValues()` additionally returns null, again leaving the
dictionary path only, when:

* the input style is `INPUT_STYLE_TAIL_BATCH` or `INPUT_STYLE_UPDATE_BATCH`;
* suggestions are not needed;
* the field is an email field;
* the input connection is disconnected;
* the keyboard is composing on a non-QWERTY layout and
  `allow_transformer_lm_on_non_qwerty` is false.

### Can both sources contribute simultaneously?

**Yes.** With the transformer enabled and a usable model, FUTO computes both
the transformer result and the dictionary result and merges them. The merge is
controlled by `binary_dict_result_weight`:

* finite positive weight: both sources are included; the transformer score is
  multiplied by the weight (default **3.4**);
* `Float.NEGATIVE_INFINITY`: transformer suggestions are dropped, leaving the
  dictionary path;
* `Float.POSITIVE_INFINITY`: dictionary results are not appended, leaving the
  transformer path;
* multi-locale mode forces the weight to `1.0`.

The two models are **not fused at the model level**. The transformer does not
consume the imported v4 probabilities; only the resulting suggestion lists and
scores are merged.

## 3. Existing settings that favour imported contextual predictions

No application modification is needed to let the imported dictionary drive
contextual suggestions. The exact settings are:

| UI / purpose | Key | Default |
|---|---|---:|
| Transformer predictions toggle | `pref_key_use_transformer_lm` | `true` |
| Next-word prediction toggle | `next_word_prediction` | `true` |
| Transformer strength slider | `binary_dict_result_weight` | `3.4f` |
| Allow transformer on non-QWERTY layouts | `allow_transformer_lm_on_non_qwerty` | `false` |

Source paths:

* `PredictiveText.kt` exposes the transformer toggle and the next-word toggle.
  The next-word toggle is only shown when transformer prediction is disabled.
* `AdvancedParameters.kt` exposes the transformer-strength slider; its endpoints
  map to “always binary dictionary” (`NEGATIVE_INFINITY`) and “always
  transformer” (`POSITIVE_INFINITY`).
* `SettingsValues.java` defines:
  * `mTransformerPredictionEnabled = prefs.getBoolean("pref_key_use_transformer_lm", true)`;
  * `mBigramPredictionEnabled = readBigramPredictionEnabled(...) || mTransformerPredictionEnabled`.

To use imported contextual predictions without changing the application:

1. **Dictionary-only mode:** disable `pref_key_use_transformer_lm`.
   `GeneralIME` then uses the legacy dictionary path exclusively. Keep
   `next_word_prediction` enabled to preserve non-composing next-word lookup
   (default is true).
2. **Transformer enabled but dictionary-favoured:** lower
   `binary_dict_result_weight`, or set it to the minimum endpoint
   (`NEGATIVE_INFINITY` = always binary dictionary).
3. **Non-QWERTY layout:** with the default
   `allow_transformer_lm_on_non_qwerty=false`, the transformer path returns null
   and the imported dictionary path is used.

On the inspected device, none of these keys was overridden in shared
preferences or DataStore, so the defaults applied: transformer enabled,
transformer strength 3.4, non-QWERTY transformer use disabled, and next-word
prediction enabled. Both the optimised dictionary and the transformer model
were mmapped in the running process simultaneously.

## 4. Is additional integration necessary?

**For simultaneous contribution:** no. FUTO already computes and merges the
dictionary and transformer suggestion lists.

**For true model-level fusion:** yes. The imported Apple v4 probabilities do not
condition or train the transformer; they only affect the separately computed
dictionary suggestion scores before merging. Guaranteeing imported-context
influence while the transformer is active would require an application change
or a model/training pipeline change.

## 5. Limitations

* No setting was changed and no controlled typing was performed.
* The merge behaviour was established from source, not from logged suggestion
  rankings.
* The transformer model was present and mapped, but its predictions were not
  evaluated offline.
* The effect of the optimised weights on everyday suggestions while the
  transformer is active remains unmeasured.
* FUTO's transformer timeout fallback is session-dependent and not tested.
* No claim is made that offline ranking improvements translate into better
  real-world predictions.

## Conclusion

* The optimised dictionary is intact on the device: byte-identical to the
  archive and all 123,700 expected 1- to 4-gram entries retain their exact
  weights.
* The imported dictionary and transformer are both active in the running
  process.
* FUTO normally merges both suggestion sources; the transformer does not simply
  erase the dictionary path.
* Existing settings can make the imported dictionary dominant or exclusive
  without modifying the app: disable transformer predictions, lower the
  transformer strength, or use a non-QWERTY layout with the default
  non-QWERTY transformer setting disabled.
* Model-level integration of Apple probabilities into the transformer would
  require further application or model work.
