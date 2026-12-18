# FUTO user-history dictionary and backup/restore assessment

Status: **research note**, 2026-12-18. Source-level inspection only. No
application was installed, no backup was restored, no exporter was written,
and no device was modified. No vocabulary is reproduced here.

> **2026-12-18 addendum:** a host build of the pinned native core subsequently
> confirmed that a **non-historical** v4 dictionary
> (`HAS_HISTORICAL_INFO=0`) can store exact 8-bit weights for unigrams through
> 4-grams, but `HAS_HISTORICAL_INFO=1` (even with
> `USES_FORGETTING_CURVE=0`) does not store an arbitrary probability. It also
> found an upstream `AllNgramTypes` omission that makes decaying GC treat the
> quadgram limit as zero, and confirmed that FUTO's external `.dict` resource
> loader rejects v4 files. No supported non-destructive delivery path exists.
> See [futo_v4_native_feasibility.md](futo_v4_native_feasibility.md).

## Sources inspected

| Item | Revision |
|---|---|
| FUTO Keyboard upstream | `0e47cda` (2026-12-13) |
| Licence | FUTO Source First License 1.1-kb |

The relevant source is under `java/src/org/futo/inputmethod/latin/`,
`native/jni/src/dictionary/`, `tools/dicttool/`, `native/dicttoolkit/` and the
shared test copies of the v4 encoder. The source was not copied into this
repository.

## 1. What a user-history dictionary is

FUTO's `UserHistoryDictionary` extends `ExpandableBinaryDictionary` with:

* dictionary type `history`;
* v4 binary format (`FormatSpec.VERSION4` = `VERSION403`);
* header attributes `USES_FORGETTING_CURVE=1` and `HAS_HISTORICAL_INFO=1`;
* no initial contents; entries are created by typing.

The on-disk path is a **directory**, not a single file:

```text
files/UserHistoryDictionary.<locale>.dict/
  UserHistoryDictionary.<locale>.header
  UserHistoryDictionary.<locale>.body
```

`ExpandableBinaryDictionary` uses `filesDir/<dictName>.dict` as the base path.
The v4 writer creates that directory and writes `.header` and `.body` files.
FUTO's settings backup copies every file inside each
`files/UserHistoryDictionary*` directory into:

```text
userdict/<directory-name>/<file-name>
```

## 2. Format capacity

### N-gram order

`MAX_PREV_WORD_COUNT_FOR_N_GRAM = 3`, so the maximum stored context is three
previous words plus the target: a **4-gram**. v4 has typed counters for
unigram, bigram, trigram and quadgram.

### Size and count caps

| Limit | Value |
|---|---|
| Maximum dictionary size | 8 MiB (3-byte offsets) |
| Extended region | 1 MiB |
| Default max unigram entries | 10,000 |
| Default max bigram entries | 30,000 |
| Default max trigram entries | 30,000 |
| Default max quadgram entries | 30,000 declared, but effectively 0 in decaying GC* |
| Maximum word length | 48 code points |
| Probabilities | 8-bit `0..255` when non-historical |
| Historical timestamp | 32-bit seconds |
| Historical level field in v4 | 0 bytes |
| Historical count | 16-bit |
| Forgetting-curve decay interval | 2 hours |
| Level decay interval | 15 days |
| Maximum level | 15 |

The max entry counts can be overridden by header attributes, but the 8 MiB
format ceiling still applies. The default counts matter because the user
history is a decaying dictionary and will be pruned toward those limits.

\* At the pinned revision, `AllNgramTypes::ASCENDING` omits `Quadgram`, so
`HeaderPolicy::readMaxNgramCounts()` never reads `MAX_QUADGRAM_ENTRY_COUNT`.
Decaying GC therefore truncates quadgrams against an effective maximum of 0.
Non-decaying dictionaries skip truncation and retain quadgrams. See
[futo_v4_native_feasibility.md](futo_v4_native_feasibility.md).

## 3. Weighted entries and historical information

### Unigrams and n-grams

The native API supports:

* `addUnigramEntry(word, probability, ..., timestamp)`;
* `addNgramEntry(NgramContext, targetWord, probability, timestamp)`;
* `updateEntriesForWordWithNgramContext(context, word, isValid, count,
  timestamp)`.

The Java `NgramContext` supports up to 3 previous words. A v4 user-history
dictionary can therefore technically hold unigrams, bigrams, trigrams and
4-grams.

### The historical-info problem

`UserHistoryDictionary` forces `HAS_HISTORICAL_INFO=1` and
`USES_FORGETTING_CURVE=1`. Under that header, `ProbabilityEntry.encode()` for
an entry with historical info stores:

```text
1 byte flags
4 byte timestamp
0 byte level      (v4 WORD_LEVEL_FIELD_SIZE = 0)
2 byte count
```

It does **not** store the 8-bit probability byte. The JNI add methods create
`HistoricalInfo(timestamp, level=0, count=1)`. Normal update paths pass a count
through `ForgettingCurveUtils`, whose `OCCURRENCES_TO_RAISE_THE_LEVEL` is 1;
`clampToValidCountRange` therefore clamps the count to `0` in that path.

Consequences:

* The standard user-history format is a **recency/forgetting-curve model**, not
  a general weighted-vocabulary store.
* Arbitrary Apple prediction scores cannot be stored as FUTO probabilities
  when `HAS_HISTORICAL_INFO=1`; the probability argument is not persisted.
* Historical count is not a reliable general usage counter in the normal
  update path. The count field is 16-bit, but the source clamps it to 0 for
  level-0 updates.
* The historical level field is absent in v4 (`0` bytes). The JNI add methods
  set level 0.
* A non-historical v4 dictionary could store an 8-bit probability, but
  `UserHistoryDictionary` explicitly sets `HAS_HISTORICAL_INFO=1`; that is not
  the standard user-history path.

## 4. Backup and restore behaviour

FUTO's settings backup is a ZIP with a `.backup` filename. Relevant members:

```text
FUTOKeyboardSettings_CfgExportVersion
datastore.preferences_pb
sharedPreferences.json
userdictionary.json
ext/<resource files>
transformers/<model files>
userdict/<UserHistoryDictionary dir>/<files>
clipboard/<files>
themes/<files>
mozc/<files>
rime/<files>
```

A full UI export calls `exportSettings(..., includeHeavyResources=true)`, so it
includes ext resources, transformer models, user dictionaries, clipboard,
themes, Mozc and Rime.

### Restore is destructive

FUTO's settings import UI always calls:

```kotlin
SettingsExporter.loadSettings(context, inputStream, destructive = true)
```

Before reading the ZIP, `destructive=true` deletes:

1. the clipboard file;
2. every transformer model file;
3. every external resource file (`ext/`, including imported `.dict` files);
4. every `UserHistoryDictionary*` directory under `filesDir`;
5. the clipboard directory;
6. the Rime directory;
7. the Mozc profile directory;
8. every custom theme.

Then it restores only entries present in the ZIP.

A **user-history-only** or otherwise incomplete backup therefore:

* restores the user-history directory;
* deletes existing transformer models, imported dictionaries, themes,
  clipboard, Rime and Mozc data that are not included in the ZIP;
* leaves built-in standard dictionaries in the APK intact;
* leaves datastore/shared-preference settings untouched if those entries are
  absent from the ZIP;
* clears the Android personal dictionary only if `userdictionary.json` is
  present (`readPersonalDict(..., clear=true)`).

There is no selective merge or non-destructive restore option. For the user's
requirements, preserving settings, standard dictionaries and neural models
requires a **complete** backup that includes those resources; a user-history-only
backup is not safe.

### No validation on userdict restore

The `userdict/` restore branch simply copies bytes into
`filesDir/<dir>/<file>`. It does not validate the v4 header/body, check hashes,
or refuse unknown files. A malformed user-history dictionary could therefore
be copied and only fail when the native dictionary is loaded. That is a safety
limitation, not an import feature.

## 5. Apple data fit

From the private native extraction:

| N-gram order | Rows | FUTO order support | Default count cap | Realistically retainable under defaults |
|---:|---:|---|---:|---:|
| 0 | 1 | no | — | 0 |
| 1 | 6,362 | yes | 10,000 | 6,362 |
| 2 | 28,970 | yes | 30,000 | 28,970 |
| 3 | 43,651 | yes | 30,000 | 30,000 |
| 4 | 44,843 | yes | 30,000 | 30,000 |
| 5 | 41,833 | **no** (max is 4-gram) | — | 0 |
| **Total** | **165,660** | | | **95,332 (57.5 %)** |

Additional observations:

* **Order-compatible upper bound:** 123,826 rows (74.75 %) are 1- to 4-grams.
  All of those have valid positive `score_raw` and token counts; no n-gram token
  exceeds 48 code points.
* **Default caps reduce the practical bound to 95,332 (57.5 %)** because
  trigram and quadgram defaults are 30,000 each.
* Raw UTF-8 text for all 1- to 4-grams is about 1.82 MB. The v4 format limit is
  8 MiB, but trie, terminal-table, language-model, and historical-entry
  overhead are not included in that raw text figure; the true size is not
  established without a writer.
* 5-grams (41,833 rows) can never be represented because the native maximum is
  a 4-gram.
* The empty n-gram row cannot be represented.
* Commas/equals are not a problem here: v4 is binary and does not use the
  combined-text separators.

### Historical metadata availability

| Apple field | Availability | FUTO fit |
|---|---|---|
| Unigram `usageCount` | 7,327 rows, 1–6,198 | Can be passed as a count only in a custom writer; normal user-history updates clamp count to 0 |
| Unigram timestamp | 1,417 real; 5,910 `2001-01-01` placeholders | 32-bit seconds; placeholders are not real timestamps |
| N-gram `score_raw` | 1- to 5-grams, 0.0106392–1915.77 | Not a probability; historical path does not persist an arbitrary probability |
| N-gram count | **not present** in the Apple extraction | Cannot be supplied honestly |
| N-gram timestamp | **not present** in the Apple extraction | Cannot be supplied honestly |
| Token IDs | Apple-specific | Not portable |

## 6. Can an Apple-derived FUTO user-history dictionary be generated and imported?

### Through existing tooling now

**No for 3-grams and 4-grams.** FUTO's available `Ver4DictEncoder` has:

```java
// TODO: Support ngram.
for (final WeightedString word1 : word0Property.getBigrams()) { ... }
```

It writes only one-word contexts (bigrams). The native `dicttoolkit` `makedict`
executor is also a stub:

```text
Command 'makedict' has not been implemented yet.
```

The combined-format `FusionDictionary` does not provide a general 3/4-gram
authoring path. The app's native `BinaryDictionary.addNgramEntry` can create
such entries at runtime, and a host build of the native core can also invoke the
same method to author a non-historical v4 directory (see
[futo_v4_native_feasibility.md](futo_v4_native_feasibility.md)). It is still not
exposed as a supported offline import tool.

### Through backup/restore

The restore code would copy a valid `userdict/` directory without root.
Therefore, **if** a valid v4 user-history directory could be produced, FUTO's
backup/restore is a plausible non-root delivery mechanism. But:

* no existing FUTO tool can author the required v4 header/body with
  trigrams/quadgrams;
* a custom v4 writer would need to reproduce the 8 MiB split body/header
  format, terminal table, language-model content, historical entries, and
  pruning limits;
* restoring a user-history-only backup would delete existing ext resources,
  transformer models, themes, clipboard, Rime and Mozc data.

So the realistic current count through existing mechanisms is **0 n-grams**,
not 95,332. The 95,332 figure is a capacity estimate for a future custom v4
writer, not a currently supported import path.

The later host-side validation shows a sharper split: a **non-historical** v4
directory can carry exact 8-bit 1- to 4-gram weights and fits the Apple data,
but FUTO's external resource loader rejects v4 files and no supported
non-destructive directory delivery exists. A historical v4 directory can be
delivered only through the destructive `userdict/` restore route and still does
not store arbitrary probabilities.

## 7. Preservation matrix

| Item | Full settings backup | User-history-only backup |
|---|---|---|
| FUTO settings/datastore | Restored if included | Preserved if omitted |
| Standard built-in dictionaries | Remain in APK | Remain in APK |
| Imported `ext/*.dict` dictionaries | Restored if included | **Deleted** |
| Transformer `.gguf` models | Restored if `includeHeavyResources` and included | **Deleted** |
| User history | Restored if included | Restored |
| Themes/clipboard/Rime/Mozc | Restored if included | **Deleted** |
| Android personal dictionary | Cleared/replaced if `userdictionary.json` included | Preserved if omitted |

A full backup is therefore required to preserve the operator's current setup;
the restore path is not additive.

## 8. Conclusion

* FUTO's v4 user-history format supports unigrams through 4-grams.
* It does **not** provide a usable arbitrary-probability or arbitrary-usage-count
  path while `HAS_HISTORICAL_INFO=1`; the standard user history is a
  forgetting-curve model.
* 5-grams (41,833 rows) are structurally impossible.
* Under the declared caps, 95,332 of 165,660 rows (57.5 %) would fit; however,
  the pinned revision's `AllNgramTypes` omission makes decaying GC treat the
  quadgram maximum as 0, so the actual decaying-user-history bound is lower.
  Non-decaying dictionaries skip truncation and are not affected.
* Existing shipped FUTO tooling cannot author trigrams or 4-grams. A host build
  over the existing native API can author a **non-historical** v4 directory
  with exact 1- to 4-gram weights, but this is not a supported user-facing
  generator.
* FUTO's external resource loader rejects v4 files; v4 directories are only
  opened by internal dynamic dictionaries. There is no supported
  non-destructive delivery path for a non-historical v4 dictionary.
* FUTO's backup/restore could copy a valid userdict directory without root,
  but restore is destructive and a user-history-only backup would delete
  imported dictionaries, neural models, themes and other resources.
* No migration should be attempted until a v4 writer/validator, a supported
  loader and a non-destructive or full-backup preservation strategy exist.

## 9. Suggested next work (not implemented)

1. Build a local, offline v4 user-history writer and parser against FUTO's
   exact format, with a synthetic test fixture only.
2. Validate header/body, terminal tables, historical info, timestamp/count
   encoding and 8 MiB limits on a spare device.
3. Establish a full-backup preservation procedure that includes ext
   dictionaries and transformer models, or add a non-destructive merge path.
4. Only then evaluate an Apple-derived export; do not claim weight transfer
   until actual FUTO prediction behavior is measured.

## References

* FUTO Keyboard source:
  <https://github.com/futo-org/android-keyboard>
* FUTO v4 writer/reader:
  `java/src/org/futo/inputmethod/latin/BinaryDictionary.java`,
  `ExpandableBinaryDictionary.java`,
  `native/jni/src/dictionary/structure/v4/`
* FUTO backup:
  `java/src/org/futo/inputmethod/latin/uix/SettingsExporter.kt`,
  `ImportResourceActivity.kt`
* Existing HeliBoard target-side notes:
  [gboard_personalisation.md](gboard_personalisation.md),
  [heliboard_futo_dictionaries.md](heliboard_futo_dictionaries.md)
