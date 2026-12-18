# FUTO native v4 dictionary feasibility

Status: **research note and host-side validation**, 2026-12-18. Upstream source
was inspected and compiled locally; no FUTO installation, phone change, restore,
synthetic Apple fixture or production exporter was created. No vocabulary or
n-gram text is reproduced here.

Pinned upstream revision: `futo-org/android-keyboard` at `0e47cda`
(2026-12-13), FUTO Source First License 1.1-kb.

## Question

Can FUTO's existing native `BinaryDictionary` implementation be compiled and
invoked as a standalone generator for a v4 dictionary that:

1. carries historical information with the forgetting curve disabled;
2. preserves arbitrary weighted unigrams, bigrams, trigrams and 4-grams;
3. can be loaded by FUTO through its existing dictionary resource mechanism; and
4. has its higher-order n-grams actually used during prediction?

## Bottom line

| Question | Result |
|---|---|
| Upstream native code can be compiled and driven on the host | **Yes.** The C++ core builds as a static library and a small host driver authored and read back valid v4 dictionaries. No upstream standalone generator exists: `native/dicttoolkit` `makedict` is still a stub and the Java v4 encoder writes only bigrams. |
| v4 with historical information and forgetting curve disabled preserves arbitrary weights | **No.** With `HAS_HISTORICAL_INFO=1`, the entry encoding omits the probability byte and stores flags, timestamp, 0-byte level and 16-bit count. Probabilities are recomputed from counts/context. `USES_FORGETTING_CURVE=0` changes decay/GC behaviour, not the entry layout. |
| A non-historical v4 dictionary preserves arbitrary weights | **Yes, in the container.** With `HAS_HISTORICAL_INFO=0` and `USES_FORGETTING_CURVE=0`, all 7,296 unigrams and 116,404 unique 2- to 4-grams from the English extraction round-tripped with 0 missing entries and 0 weight mismatches across the full 8-bit range 1–255. |
| FUTO's existing resource mechanism loads such a dictionary | **No supported path.** v4 is a directory (`.header` + `.body`). The external resource importer copies a single `.dict` file; the native file path explicitly rejects v4. Only the internal dynamic/user-history directory path accepts v4. |
| Higher-order n-grams are consumed during prediction | **Source-confirmed up to 4-grams.** The prediction scoring entry point walks up to three previous-word IDs, and a host call to the same native method returned the exact stored 4-gram weight. Device-level prediction was not measured. |
| Apple 1- to 4-gram data fits the format | **Yes by size and order.** The English 1- to 4-gram set produced a ~2.83 MB (2.70 MiB) body with GC flush, below the 8 MiB limit. 5-grams remain structurally impossible. |

The practical blocker is therefore **delivery and loading**, not native
generation capacity.

> **Follow-up:** a separate local FUTO modification now designs a validated,
> non-destructive archive import beside the built-in dictionary. It passed
> native and JVM validation but was not built into an APK or device-tested. See
> [futo_v4_non_destructive_import.md](futo_v4_non_destructive_import.md).

## Method

1. Cloned the pinned FUTO revision into `/tmp` and inspected the v4 structure,
   header policy, probability entry encoding, loader, resource importer and
   prediction path.
2. Configured the upstream native core with its existing CMake project
   (`EXT_BUILD=ON`) and built `jni_latinime_common_static` on macOS with
   AppleClang 21 and JDK 24 JNI headers. No FUTO source was copied into this
   repository.
3. Wrote a private host-side C ABI driver in `/tmp` over the upstream
   `HeaderPolicy`, `Ver4DictBuffers`, `Ver4PatriciaTriePolicy` and
   `DictionaryStructureWithBufferPolicyFactory` classes. It only supplies
   UTF-8 code points and calls existing upstream methods; it does not implement
   the binary layout.
4. Drove the driver from a deterministic local Python program over the
   owner-provided private Apple extraction. The program printed only aggregate
   counts, sizes and pass/fail totals; all generated dictionaries stayed in
   `/tmp`.
5. Queried entries through `getProbabilityOfWord` and through the actual
   prediction scoring method `getWordAttributesInContext`, and re-opened each
   dictionary through the upstream factory.

## 1. v4 containers and probability encoding

`Ver4DictBuffers` reads a directory containing `<name>.header` and
`<name>.body`. Header attributes include `HAS_HISTORICAL_INFO` and
`USES_FORGETTING_CURVE`; `HeaderPolicy::isValid()` permits historical
information without decay, because it only requires historical information when
the dictionary is decaying.

The decisive difference is in `ProbabilityEntry::encode()`:

| Header state | Encoded terminal/ngram value | Arbitrary probability retained? |
|---|---|---|
| `HAS_HISTORICAL_INFO=0` | 1-byte flags + 1-byte probability | **Yes**, exact 8-bit value |
| `HAS_HISTORICAL_INFO=1`, decay on or off | 1-byte flags + 4-byte timestamp + 0-byte level + 2-byte count | **No**; no probability byte |

With historical information enabled, `LanguageModelDictContent::getWordAttributes()`
computes a probability from the stored count, the context count, assumed
minimum counts, an encoded backoff weight and (in principle) elapsed time. The
result is context-dependent and is not the input probability. Historical
n-grams also require nested prefix contexts to compute their context count.

Relevant upstream files:

* `native/jni/src/dictionary/structure/v4/content/probability_entry.h`
* `native/jni/src/dictionary/header/header_policy.{h,cpp}`
* `native/jni/src/dictionary/structure/v4/content/language_model_dict_content.cpp`
* `native/jni/src/dictionary/structure/v4/content/dynamic_language_model_probability_utils.{h,cpp}`

## 2. Host generation result: non-historical v4

The English locale of the private extraction was used because it contains
165,472 of the 165,660 n-gram rows and 7,254 of the 7,327 vocabulary rows.

Input selection and weights:

* 7,254 unique vocabulary words.
* 5,259 unique positive-score order-1 rows, mapped onto unigram entries.
* 28,223 unique bigrams, 43,410 unique trigrams and 44,771 unique 4-grams.
* 42 tokens that appeared only inside n-grams were added as support unigrams.
* 7,296 unigrams total and 116,404 unique 2- to 4-grams.
* Weights were a deterministic row-index mapping over **1..255**, not an Apple
  score-to-probability policy. All 255 values were exercised. The test proves
  exact 8-bit storage, not transfer of Apple's model semantics.

Results for both the plain flush and the GC flush used by FUTO's writer path:

| Metric | Plain `flush` | `flushWithGC` |
|---|---:|---:|
| Unigram add failures | 0 | 0 |
| Bigram add failures | 0 | 0 |
| Trigram add failures | 0 | 0 |
| 4-gram add failures | 0 | 0 |
| Re-open through upstream factory | yes | yes |
| Format version | 403 | 403 |
| Header `HAS_HISTORICAL_INFO` | 0 | 0 |
| Header `USES_FORGETTING_CURVE` | 0 | 0 |
| Unigram read missing / mismatched | 0 / 0 | 0 / 0 |
| Bigram read missing / mismatched | 0 / 0 | 0 / 0 |
| Trigram read missing / mismatched | 0 / 0 | 0 / 0 |
| 4-gram read missing / mismatched | 0 / 0 | 0 / 0 |
| Body size | 2,872,539 B | 2,829,697 B |
| Header size | 161 B | 176 B |
| Directory size | 2,872,700 B | 2,829,873 B |

The GC-flushed body is about 2.70 MiB, comfortably below the v4 8 MiB limit.

A real stored 4-gram was then queried through
`DictionaryStructureWithBufferPolicy::getWordAttributesInContext()`, the same
method used by the native prediction scoring code. The returned weight matched
the assigned 4-gram weight exactly (213/213) after both flush modes.

## 3. Historical information with decay disabled

A small real 4-gram and its nested prefixes were written with
`HAS_HISTORICAL_INFO=1` and `USES_FORGETTING_CURVE=0`. Input unigram and 4-gram
probabilities were deliberately set to 255 and 200, with counts of 8192.

| Variant | Read unigram probability | Read 4-gram probability | Input probabilities preserved? |
|---|---:|---:|---|
| No GC | -1 (`NOT_A_PROBABILITY`) | 7 | No |
| GC, current timestamp | -1 | 7 | No |
| GC, decaying enabled | -1 | -1 | No |

The values are derived from counts/context, and can even become
`NOT_A_PROBABILITY`. This directly answers the proposed header combination:
**historical information plus forgetting curve disabled does not preserve
arbitrary weighted n-grams.**

A non-historical v4 directory would load and be queried, but FUTO's
`UserHistoryDictionary` update path expects historical information:
`LanguageModelDictContent::updateAllEntriesOnInputWord()` refuses a dictionary
without historical info. Such a dictionary could therefore be read but would
not continue learning.

## 4. Upstream counter and GC findings

Two upstream limitations were observed at the pinned revision:

1. **Quadgrams are omitted from `AllNgramTypes::ASCENDING`**
   (`native/jni/src/utils/ngram_utils.h`). `HeaderPolicy::fillInHeader()` and
   `readMaxNgramCounts()` iterate only that array, so `QUADGRAM_COUNT` and
   `MAX_QUADGRAM_ENTRY_COUNT` are never written or read. The header reports
   `QUADGRAM_COUNT=0` even when 44,771 quadgrams were stored and read back
   correctly. For a decaying dictionary, `truncateEntries()` then sees a maximum
   quadgram count of 0, so GC removes all quadgrams. Non-decaying dictionaries
   skip truncation and retain them.
2. **GC header counts are inflated.** After GC, the header reported 52,818
   bigrams and 82,734 trigrams although the dictionary contained 28,223 and
   43,410 actual n-grams. The GC traversal counts intermediate trie prefix
   nodes as n-grams. This does not change lookup results but makes header counts
   unusable as an exact inventory after GC; the quadgram count remains 0 because
   of the omission above.

These are container/metadata defects, not reasons why non-historical storage
fails. They do mean that a future exporter must validate actual entries, not
trust header counts, and must not rely on the standard decaying user-history
path for quadgrams.

## 5. Can FUTO load it through the existing resource mechanism?

### External `.dict` resource: no

`ImportResourceActivity` recognises the AOSP magic and copies the selected
input as a **single file** named `dictionary_<locale>.dict`, then stores that
filename in a preference. `ResourceHelper` later opens that path as a
`ReadOnlyBinaryDictionary`.

The native factory distinguishes files and directories:

* a v4 **file** is explicitly rejected:
  `Given path is a file but the format is version 4`;
* a v4 **directory** is accepted, because that path is used by expandable
  dynamic dictionaries.

A host call to the same factory with the generated v4 `.header` file returned
no dictionary, confirming the rejection. A v4 directory is not accepted by the
import UI, which cannot copy a directory tree.

There is an additional safety concern: `DictionaryFactory` adds a custom main
dictionary whenever the resource helper returns an object, without checking
`isValidDictionary()` or falling back to the built-in main dictionary. A v4
file that is imported as a custom main resource could therefore shadow the
built-in dictionary with an invalid one. This was established by source
inspection, not exercised on a device.

### Internal dynamic dictionary directory: technically loadable

`UserHistoryDictionary` opens `files/UserHistoryDictionary.<locale>.dict/` as a
directory with `isUpdatable=true` and checks only that the format version is
403. A non-historical v4 directory at that path would load. However:

* the supported settings restore path is destructive and was not attempted;
* the standard user-history header forces historical info and decay;
* updates against a non-historical directory fail;
* delivery would require a crafted full settings backup or privileged file
  placement, neither of which is an accepted migration route.

So there is **no supported, non-destructive, user-facing load path for a
non-historical v4 dictionary today.**

## 6. Would higher-order n-grams be consumed by prediction?

The source path is capable of 4-grams:

* `MAX_PREV_WORD_COUNT_FOR_N_GRAM = 3` allows three previous words plus target.
* `NgramContextUtils.getNgramContextFromNthPreviousWord()` fills up to three
  previous-word slots from the text before the cursor.
* `DictionaryFacilitatorImpl.getSuggestions()` passes that context to each
  dictionary.
* `DicTraverseSession` resolves the previous-word IDs.
* Native scoring calls `getWordAttributesInContext()` with the full previous-word
  array; `LanguageModelDictContent::getWordAttributes()` walks the trie from the
  longest available context down to the unigram.
* A host call to that exact method returned the stored 4-gram weight.

This is **source-confirmed native capability**, not a device measurement. It
does not establish that a future imported dictionary would win against FUTO's
transformer language model or that the UI would surface the expected ranking.
That requires a controlled device experiment after a safe delivery path exists.

## 7. Fit against the real Apple extraction

Across all 11 Apple locales:

| Item | Count / value |
|---|---:|
| Vocabulary rows | 7,327 |
| N-gram rows | 165,660 |
| Order 1 / 2 / 3 / 4 rows | 6,362 / 28,970 / 43,651 / 44,843 |
| Order 5 rows (impossible) | 41,833 |
| Empty n-gram row | 1 |
| Exact duplicate n-gram rows | 2,021 |
| Rows with order 1–4 | 123,826 |
| Unique missing n-gram tokens (all locales) | 43 |
| Maximum vocabulary word length | 43 code points |
| Maximum n-gram token length | 18 code points |
| Raw UTF-8 bytes, orders 1–4 | 2,829,646 B |
| `score_raw` range | 0.0106392–1915.77 |

The English-only build demonstrates that all order-compatible rows fit by size
and count. Five-grams and the empty row cannot be represented. The mapping from
Apple `score_raw`/`usageCount` to FUTO's 8-bit weight remains an exporter design
decision and was deliberately not defined here.

## 8. Answers

1. **Standalone generation:** yes with a small host driver over the existing
   native core; no shipped upstream utility does it. The existing
   `native/dicttoolkit` `makedict` executor is still unimplemented, and the Java
   `Ver4DictEncoder` writes only bigrams because its `FusionDictionary` source
   model exposes only bigrams.
2. **Historical info + no forgetting curve:** cannot preserve arbitrary weights.
   The probability byte is not stored.
3. **Non-historical v4:** preserves arbitrary 8-bit unigram–4-gram weights and
   fits the real English data in about 2.83 MB (2.70 MiB).
4. **Loading:** no supported external resource path; v4 files are rejected and
   v4 directories are only used internally. The only technical delivery route is
   a destructive settings backup into `userdict/`, which is not acceptable as a
   normal migration and was not tested.
5. **Prediction:** the native scoring path supports and returned a stored 4-gram;
   on-device ranking remains unverified.

## 9. Blockers and next research steps

Blockers:

* no non-destructive, supported loader for a v4 directory;
* historical encoding is not a weighted-ngram store;
* standard user-history decay drops quadgrams because of the upstream
  `AllNgramTypes` omission;
* GC header counts are not an exact inventory;
* importing a v4 file as a custom main dictionary may displace the built-in
  dictionary with an invalid resource;
* device prediction behaviour and transformer interaction are unmeasured.

Possible next work, only if the operator wants to continue this line:

1. Evaluate whether FUTO's settings backup `userdict/` route can be made
   non-destructive or whether upstream would accept an explicit user-history
   import path. Do not test destructive restore on the operator's phone.
2. Ask upstream whether the missing quadgram entry in `AllNgramTypes` is a known
   bug and whether a non-decaying v4 dictionary is an intended user-history
   shape.
3. If a safe delivery path appears, run a controlled spare-device experiment
   with a tiny invented-vocabulary v4 directory and measure whether 3- and
   4-gram context changes ranking.
4. Only then define an Apple score/usage mapping and consider an exporter.

## Reproduction notes

* Upstream static library:
  `cmake -S native/jni -B /tmp/futo-build -DEXT_BUILD=ON -DCMAKE_BUILD_TYPE=Release`
  then build target `jni_latinime_common_static`.
* The host driver linked that static library and called only upstream public
  dictionary classes. It was kept outside the repository in `/tmp` and is not
  proposed as production code.
* Generated v4 directories and the driver output were kept outside the
  repository. Only aggregate counts and sizes appear in this document.

## References

* FUTO Keyboard: <https://github.com/futo-org/android-keyboard>
* `native/jni/src/dictionary/structure/v4/`
* `native/jni/src/dictionary/header/header_policy.{h,cpp}`
* `native/jni/src/dictionary/structure/dictionary_structure_with_buffer_policy_factory.cpp`
* `java/src/org/futo/inputmethod/latin/uix/ImportResourceActivity.kt`
* `java/src/org/futo/inputmethod/latin/DictionaryFactory.java`
* `java/src/org/futo/inputmethod/latin/personalization/UserHistoryDictionary.java`
* [FUTO user-history format and backup limits](futo_user_history.md)
* [HeliBoard and FUTO destination assessment](heliboard_futo_dictionaries.md)
