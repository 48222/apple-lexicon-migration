# HeliBoard and FUTO Keyboard — destination capability assessment

> **Update 2026-12-18:** the recommended HeliBoard path is now implemented and
> validated on the real extraction. See
> [heliboard_export.md](heliboard_export.md) for the production output,
> weight mapping and exact retention/loss counts. FUTO user-history and
> backup/restore limits are detailed in
> [futo_user_history.md](futo_user_history.md).

Status: **research note**, 2026-12-18. Source-level inspection only. No app was
installed, no device was connected or modified, no fixture or exporter was
generated, and no third-party source or vocabulary is committed here.

## Scope

This note asks whether HeliBoard and FUTO Keyboard can consume the recovered
Apple language-model data through their existing dictionary and model
mechanisms:

* weighted vocabulary;
* bigrams and higher-order n-grams;
* personalised scores and word associations;
* additional dictionaries alongside the standard dictionary;
* multilingual and transliterated vocabulary.

Gboard was already assessed separately; the documented Gboard limitations are
accepted and not revisited here.

## Sources inspected

| Project | Revision | Date | Licence |
|---|---|---|---|
| HeliBoard (`Helium314/HeliBoard`) | `1063863` | 2026-11-15 | GPL-3.0 |
| HeliBoard dictionary repository (`Helium314/aosp-dictionaries`) | `ff0cd52` | 2026-10-08 | mixed source licences; tooling only |
| FUTO Keyboard (`futo-org/android-keyboard`) | `0e47cda` | 2026-12-13 | FUTO Source First License 1.1-kb |

The trees were cloned into `/tmp` and inspected with `git`, `grep`, and direct
file reads. APKs were not fetched and no app was run. The relevant app source
is Apache-2.0/GPL-3.0 for HeliBoard and FUTO Source First for FUTO; no code is
copied into this repository.

## Apple data actually available

From the private native extraction (no words or n-grams reproduced here):

| Property | Value |
|---|---|
| Vocabulary records | 7,327 across 11 Apple locales |
| Vocabulary locale split | `en` 7,254; all other locales 73 total |
| Native `usageCount` range | 1–6,198; median 3; 99th percentile 306 |
| Non-placeholder timestamps | 1,417 of 7,327; 5,910 use the `2001-01-01` placeholder |
| N-gram rows | 165,660 across 11 locales |
| N-gram order distribution | 6,362 unigram; 28,970 bigram; 43,651 trigram; 44,843 4-gram; 41,833 5-gram; 1 empty |
| Bigrams with both words in vocabulary | 23,443 of 28,970 |
| Bigrams with first/second word missing | 2,018 / 3,653 |
| `score_raw` range | 0.0106392–1915.77 |
| Native word length | maximum 43 characters |
| Words containing comma / equals | 4 / 0 |
| N-grams containing comma / equals | 13,569 / 219 |

Only **28,970 bigrams (17.5 %)** of the recovered n-grams have an order that
a custom AOSP dictionary can represent. **130,327 rows are 3- to 5-grams** and
have no public custom-dictionary representation.

## Shared foundation: AOSP binary dictionaries

Both keyboards are AOSP LatinIME descendants. Their static dictionary format
is the AOSP binary dictionary (header magic `0x9bc13afe` in FUTO's importer;
HeliBoard reads the same family through `BinaryDictionaryUtils`). The common
constraints are:

| Constraint | Value |
|---|---|
| Maximum word length | 48 code units (`DICTIONARY_MAX_WORD_LENGTH`) |
| Unigram frequency | 8-bit, 0–255, logarithmic |
| Bigram frequency | 4-bit delta relative to the unigram frequency (16 levels) |
| Maximum bigrams per trie node | 10,000 |
| Higher-order custom-dictionary entries | None in the combined format or in the available encoders |

The `f` value is not a raw usage count. It is a logarithmic probability:
255 means probability 1, and each decrement divides by roughly 1.15. `f=0` has
special “do not suggest” semantics. A future exporter must normalise Apple
usage counts into this scale; the original count cannot be stored exactly.

## HeliBoard

### Import mechanism

HeliBoard's dictionary settings use the system file picker
(`ACTION_OPEN_DOCUMENT`, wildcard MIME type). The selected file is copied into
the app cache and converted on-device if necessary:

* a valid binary `.dict` is loaded directly;
* a `.combined` wordlist is parsed and written as an AOSP v2 binary dictionary;
* gzip-compressed `.combined` is accepted;
* an XML dictionary is accepted as a fallback.

No root, ADB, or external tool is required for the normal path. The chosen
locale is selected in the import dialog; the dictionary type comes from the
combined header's `dictionary=<type>:<locale>` field. The file is stored under
`files/dicts/<locale>/<type>_user.dict`.

### Combined wordlist grammar

The supported fields relevant to this project are:

```text
dictionary=<type>:<locale>,locale=<locale>,description=...,date=...,version=...
 word=<word>,f=<0..255>
  bigram=<next-word>,f=<0..255>
  shortcut=<target>,f=<0..255|whitelist>
```

`historicalInfo=<timestamp>:<level>:<count>` is parsed, but the on-device
static v2 conversion does not preserve it. The static encoder writes only the
unigram probability and bigram delta.

### Compilation tools

HeliBoard does not need an external compiler for the normal import path: its
own `DictIO`/`Ver2DictEncoder` converts a combined or XML source to a v2
binary `.dict` on-device. For reproducible host-side compilation, the
companion `aosp-dictionaries` repository ships `dicttool_aosp.jar` and a
`WordlistCombined.compile` helper that invokes:

```text
java -jar dicttool_aosp.jar makedict -s <wordlist>.combined -d <output>.dict
```

That host tool follows the same combined grammar and the same bigram-only
limitation described below.

### Capability matrix

| Requirement | HeliBoard result |
|---|---|
| Weighted unigram vocabulary | **Yes.** `word=...,f=0..255`; 8-bit logarithmic weight. |
| Bigrams | **Yes.** `bigram=...,f=...`; converted to a 4-bit delta (16 effective steps). |
| Trigrams and higher-order n-grams | **No.** The combined reader has a partial `ngram=` branch but collapses it to the first previous word; the v4 encoder contains an explicit “TODO: Support ngram” and writes only bigrams. |
| Personalised prediction scores | **No exact transfer.** Only quantised unigram/bigram weights; Apple `score_raw` is not a probability and needs an explicit, documented normalisation. |
| Additional dictionaries alongside standard | **Yes, with one-per-type limit.** User dictionaries are sorted before internal dictionaries and take priority for the same type. Different types (main, emoji, symbols, custom add-on) can coexist. All collections currently receive weight `1.0`; there is no per-dictionary weight UI (a source TODO). |
| Personal dictionary with weights | **Yes, manually.** Uses Android's `UserDictionary` provider with word, shortcut, locale and weight 0–255. Weights are scaled 250→160 inside the app. There is no general bulk text import UI. |
| Multilingual | **Yes, per locale.** Each dictionary has a locale header and is stored in a locale directory; multiple language subtypes can be active. |
| Transliteration | **No engine.** Words are stored literally in UTF-8. A transliterated form must be generated elsewhere and supplied as literal words; the app does not transliterate. A script/locale mismatch is warned about but not blocked. |
| Timestamps / historical counts | **No via custom dictionary.** The combined parser accepts `historicalInfo`, but the static `.dict` conversion drops it. HeliBoard's internal user-history v4 dictionary does store historical info, but that is not the custom-dictionary import path. |

### HeliBoard backup snapshot

HeliBoard's own backup ZIP includes user dictionaries of the pattern
`dicts/*/*user.dict` and internal `UserHistoryDictionary*` `.body`/`.header`
files. Restore is a whole-profile restore, not an additive dictionary import.
This is an internal snapshot format, not a stable public interchange format.
It is therefore a possible future research route for user-history transfer,
but not a supported importer for Apple data today.

## FUTO Keyboard

### Import mechanism

FUTO's resource importer (`ImportResourceActivity`) accepts:

* compiled AOSP `.dict` files (magic `0x9bc13afe`);
* Mozc Japanese dictionaries;
* transformer models (`.gguf`);
* voice-input models (`.bin`);
* Chinese dictionary ZIPs;
* FUTO settings backups (`.backup` ZIPs).

It explicitly **rejects source wordlists**. If the input is gzip or the
`dict`/wordlist magic, the UI says:

> “Error: This file appears to be a source wordlist (_wordlist.combined)
> instead of a compiled dictionary (.dict) file.”
>
> “Please download the compiled dictionary file, not the wordlist. If you made
> this wordlist yourself, compile it externally using dicttool.”

So HeliBoard's direct `.combined` route has no equivalent in FUTO. A FUTO
dictionary must first be compiled externally into `.dict` with `dicttool`.

### Dictionary placement

FUTO stores an imported dictionary in its external files directory and records
one resource per locale. `ResourceHelper.tryOpeningCustomMainDictionaryForLocale`
uses that file as the **main** dictionary for the locale. If present, it
replaces the built-in main dictionary rather than adding alongside it.
FUTO also always loads the system personal dictionary, contacts, email and
its internal user-history dictionary as separate types.

### Compilation tools

* Java host tool: `tools/dicttool` (`org.futo.inputmethod.latin.dicttool`).
  `makedict` accepts a combined source and emits binary v2 (default) or v4
  with `-4`; it also supports combined output.
* Native tool: `native/dicttoolkit` provides `info`, `header`, `diff` and a
  `makedict` command whose implementation currently prints “not implemented
  yet”. The Java tool is the practical compiler.
* The repository ships source wordlists under `dictionaries/*.combined.gz`;
  these are build inputs and are **not** accepted by the app's importer.

### Combined grammar and n-gram limits

FUTO's combined parser recognises `dictionary=`, `word=`, `f=`, `bigram=`,
`shortcut=`, `historicalInfo=`, `not_a_word=` and `possibly_offensive=`. It
does **not** recognise `ngram=`. Its v4 encoder is the AOSP encoder with the
same “TODO: Support ngram” restriction and writes only one-word contexts
(i.e. bigrams).

### Personal dictionary and settings backup

FUTO's personal dictionary uses Android's `UserDictionary` provider with
`word`, `frequency`, `locale`, `appId` and `shortcut`. The UI defaults new
words to frequency 250, and the native user-dictionary loader scales 250→160.
There is no general bulk import of a word/frequency table in the personal
dictionary UI. The “import additional file” action is enabled only for
Japanese (`locale.language == "ja"`); it detects Gboard **v1**, Microsoft IME
and ATOK formats.

FUTO's settings backup is more interesting. It is a ZIP (exported with a
`.backup` name) containing, among other entries:

```text
userdictionary.json          # JSON list of {word, frequency, locale, appId, shortcut}
ext/<file>.dict              # imported dictionary resources
userdict/<UserHistoryDictionary...>/<files>
datastore.preferences_pb
sharedPreferences.json
transformers/<model>.gguf
```

Restore writes `userdictionary.json` back through the Android user-dictionary
provider, copies `ext/*.dict`, and restores `userdict/` user-history files.
The restore is destructive: it can delete current user dictionaries and
external resources. This is the only existing bulk route that can carry
weighted personal-dictionary entries and an internal user-history snapshot
without root, but the backup is an app-internal format, not a documented
public dictionary format.

### Capability matrix

| Requirement | FUTO result |
|---|---|
| Weighted unigram vocabulary | **Yes.** Via compiled `.dict` unigram `f` or Android personal-dictionary `frequency` 0–255 (scaled 250→160). |
| Bigrams | **Yes.** Via compiled `.dict` bigrams; 4-bit delta. Combined source must be compiled externally. |
| Trigrams and higher-order n-grams | **No via custom dictionary.** No `ngram=` parsing and no higher-order encoder output. Internal `UserHistoryDictionary` supports up to 4-grams (`MAX_PREV_WORD_COUNT_FOR_N_GRAM = 3`); FUTO's settings backup includes those files, but they are an internal v4 snapshot, not an import format. 5-grams exceed even that limit. |
| Personalised prediction scores | **No exact transfer.** `.dict` stores quantised unigram/bigram weights only. FUTO's transformer `.gguf` route is a separate trained-model channel, not an Apple n-gram importer. |
| Additional dictionaries alongside standard | **Limited.** One custom main `.dict` per locale replaces the built-in main. The system personal dictionary, contacts, email and user history remain separate. No multiple custom main dictionaries per locale. |
| Personal dictionary with weights | **Yes, manually or via crafted settings backup.** `userdictionary.json` carries frequency, locale and shortcut; restore can bulk-load it. The UI's normal import is Japanese-only. |
| Multilingual | **Yes, per locale.** One dictionary resource per active language; locale is selected at import. |
| Transliteration | **No engine.** Literal UTF-8 words only; no transliteration conversion. |
| Timestamps / historical counts | **No via `.dict`.** The combined parser reads `historicalInfo`, but static `.dict` output does not preserve it. The internal user-history v4 dictionary does store timestamps and counts and is included in settings backups. |

### Transformer model channel

FUTO supports per-locale `.gguf` transformer models and an on-device
fine-tuning/export UI. This is a genuine language-model mechanism, but it is a
trained neural model, not a table of Apple n-grams. Using it would require
authoring/training a compatible model from the Apple data; that is a separate
research and implementation project, not a dictionary import.

One practical interaction matters: FUTO enables the transformer LM by default,
and its “Next-word suggestions” (bigram) toggle is only shown when the
transformer LM is disabled. Imported bigram data may therefore be shadowed by
the transformer unless the operator turns it off. HeliBoard has no transformer
channel and defaults bigram prediction on, so its imported bigrams are used
directly.

## Cross-cutting limitations

1. **No exact frequency transfer.** Apple `usageCount` is a count, while the
   destination `f` is a log probability. Any mapping is a new heuristic. The
   Apple values span 1–6,198; `f` has 256 levels. The original ranking can be
   approximated, not preserved.
2. **No exact score transfer.** Apple `score_raw` spans 0.0106–1915.77 and is
   model-specific. Bigram weights are reduced to 16 deltas. The resulting
   keyboard behaviour cannot be claimed equivalent to Apple's predictor.
3. **Only bigrams cross the custom-dictionary boundary.** 130,327 of the
   165,660 n-grams are 3- to 5-grams. No supported custom-dictionary importer
   writes them.
4. **Five-grams exceed even the internal user-history maximum.** Both projects
   support at most 4-grams internally (`MAX_PREV_WORD_COUNT_FOR_N_GRAM = 3`).
5. **Timestamps are mostly placeholders and are dropped by static `.dict`.**
   5,910 of 7,327 Apple records use the `2001-01-01` placeholder; only 1,417
   carry a real timestamp. Static dictionary import does not preserve any of
   them.
6. **Comma/equals are unescaped in the combined format.** Four Apple words
   contain commas; 13,569 n-grams contain commas and 219 contain equals signs.
   The combined parsers split on comma and `=` without quoting, so these rows
   cannot be represented through `.combined` without an escaping layer that
   neither app implements. A binary dictionary writer could represent them,
   but that is future exporter work.
7. **Word length is safe.** Apple's longest word is 43 characters; both
   keyboards cap at 48.
8. **No transliteration.** Both keyboards preserve literal UTF-8. They do not
   convert scripts or transliterations, and neither should be asked to guess a
   language from an Apple model directory name.
9. **No root needed.** Both import paths use Android's document picker and
   app-private/external app storage; neither requires root, ADB or Shizuku.

## Recommendation

**HeliBoard is the most promising immediate destination.** It is the only one
of the two that accepts a human-readable combined wordlist directly, and its
import path already supports weighted unigrams, weighted bigrams, multiple
dictionary types per locale, arbitrary UTF-8 words and no-root installation.
That makes it the lowest-risk way to carry the maximum representable portion
of the Apple extraction: 7,327 weighted words and up to 28,970 bigrams, with
explicit quantisation and no claim of predictive equivalence.

**FUTO is the stronger long-term research target, not the first exporter.**
Its settings backup can carry a weighted `userdictionary.json`, imported
`ext/*.dict` resources and internal user-history v4 dictionaries, and its
transformer `.gguf` channel is more capable than a static dictionary. But its
normal dictionary import rejects `.combined`, requires an external compiler,
replaces one main dictionary per locale, and its user-history/transformer
formats are internal and heavy. It is worth revisiting only if the operator
wants a Gboard-style “more than bigrams” experiment on a spare device.

## Recommended next steps (not implemented here)

1. Choose HeliBoard as the first destination and define an explicit mapping
   policy for Apple `usageCount` → `f` and `score_raw` → bigram delta.
2. Decide how to handle the 4 comma-bearing words and the comma-bearing
   n-grams; likely a binary path or a documented exclusion, never silent
   corruption.
3. Keep all 3- to 5-grams in the private review JSONL and do not pretend they
   were migrated.
4. If FUTO is pursued later, obtain a real FUTO settings backup from a spare
   device and inspect `userdictionary.json` and `userdict/` structure before
   attempting any restore; treat it as destructive and experimental.
5. Validate any future export on a spare device with a small, synthetic
   dictionary first, as required by the project’s existing rules.

## References

* HeliBoard source and README:
  <https://github.com/Helium314/HeliBoard>
* HeliBoard dictionary repository and wordlist format:
  <https://codeberg.org/Helium314/aosp-dictionaries>
* FUTO Keyboard source:
  <https://github.com/futo-org/android-keyboard>
* AOSP LatinIME dictionary format (upstream of both forks):
  <https://android.googlesource.com/platform/packages/inputmethods/LatinIME/>
* Project Gboard target-side notes:
  [gboard_personalisation.md](gboard_personalisation.md)
