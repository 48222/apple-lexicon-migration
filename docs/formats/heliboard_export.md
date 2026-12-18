# HeliBoard production export — Apple recovered vocabulary

Status: **export generated and validated**, 2026-12-18. Private output only.
No vocabulary is reproduced in this document.

## What was produced

The exporter reads the complete private native extraction across all 11 Apple
language models:

```text
~/KeyboardMigration-private/native-extraction/vocabulary.jsonl
~/KeyboardMigration-private/native-extraction/ngrams.jsonl
```

and writes additive HeliBoard dictionaries to:

```text
~/KeyboardMigration-private/heliboard/
  combined/apple_personal_<locale>.combined
  dict/apple_personal_<locale>.dict
  manifest.json
  quarantine.jsonl
  support_words.jsonl
  IMPORT.txt
```

The dictionary type is `apple_personal`, deliberately **not** `main`. HeliBoard
loads it alongside the standard `main_<locale>.dict` instead of replacing it.
One dictionary is produced per Apple locale: `de`, `en`, `es`, `fr`, `is`,
`it`, `nb`, `nl`, `pl`, `ro`, `ru`.

The `.combined` files are directly importable by HeliBoard and are the
human-readable source form. The `.dict` files were compiled with the
compatible AOSP `dicttool_aosp.jar` and are the preferred import form.

## Weight mapping — usage counts

Apple's `native.usageCount` is a count, not a probability. The exporter maps it
to HeliBoard's logarithmic 8-bit `f` field with a monotonic log-count rank over
the observed range:

```text
f = 1 + round(254 * (log1p(count) - log1p(min_count))
                  / (log1p(max_count) - log1p(min_count)))
```

with `min_count = 1`, `max_count = 6198`, and `f` clamped to `1..255`.
Rounding is half-up. The result is a **relative ranking weight**, not a
calibrated probability and not Apple's prediction score.

Representative values:

| Native count | HeliBoard f |
|---:|---:|
| 1 | 1 |
| 2 | 14 |
| 3 | 23 |
| 5 | 36 |
| 10 | 55 |
| 50 | 103 |
| 100 | 125 |
| 500 | 176 |
| 1,000 | 197 |
| 6,198 | 255 |

Because 7,327 words collapse into 255 levels, many words share a weight. The
manifest records the exact formula and range. No claim is made that this
reproduces Apple's ranking or probability model.

## Weight mapping — bigrams

Apple's `score_raw` is also not a confirmed probability. Each representable
bigram score is mapped with the same monotonic log-rank method over the
observed bigram score range:

```text
f = 1 + round(254 * (log1p(score) - log1p(min_score))
                  / (log1p(max_score) - log1p(min_score)))
```

with `min_score = 0.0136871`, `max_score = 493.75`. Representative values:
`0.0136871 → 1`, `1 → 29`, `10 → 99`, `100 → 190`, `493.75 → 255`.

HeliBoard does not store this 8-bit value directly. Its AOSP encoder converts
the bigram weight into a **4-bit delta relative to the target word's unigram
weight**, i.e. 16 effective levels. The original relative ordering is therefore
further quantised by the destination, and exact bigram scores are not
preserved.

## Bigrams outside the personal lexicon

Many Apple bigrams contain a word that is not in the recovered personal
vocabulary. Rather than drop them, the default policy adds those tokens as
**support words** with `f=1`:

* 46 unique support words were added across all locales;
* those support words retained 4,155 bigrams that would otherwise have been
  quarantined;
* support words do not receive an invented native usage weight; they are
  explicitly listed in `support_words.jsonl` with their bigram occurrence
  counts.

A future run can use `--no-support-words`, in which case those bigrams are
quarantined and reported instead of being retained.

## Unrepresentable rows

The combined format uses comma as the field separator and `=` as the
key/value separator, and has no escaping mechanism. Other limitations are
control characters, internal whitespace, and the 48-UTF-16-code-unit word
limit. Every rejected row is written to `quarantine.jsonl` with its kind,
locale, text, reason, source index and usage/score metadata. Nothing is
silently dropped.

| Loss class | Rows |
|---|---:|
| Vocabulary exported | 7,323 / 7,327 |
| Vocabulary quarantined | 4 (comma in the word) |
| Support words added | 46 |
| Total words written | 7,369 |
| Bigram rows in extraction | 28,970 |
| Bigram rows collapsed as exact duplicates | 692 |
| Bigrams exported | 27,126 |
| Bigrams quarantined | 1,152 (1,120 comma-token, 32 equals-token) |
| Bigrams retained through support words | 4,155 |
| Bigram rows not representable (order >2) | 130,327 |
| N-gram unigram rows not representable | 6,362 |
| Empty n-gram rows | 1 |
| Total non-bigram n-gram rows retained only in the source | 136,690 |

Higher-order n-grams are not copied into a loss file; they remain untouched in
the original `ngrams.jsonl`. The manifest records their counts. The source
files were not modified: `vocabulary.jsonl` remains 7,327 lines and
`ngrams.jsonl` remains 165,660 lines.

## Per-locale output

| Locale | Native records | Native exported | Native quarantined | Support words | Words written | Bigrams written | Bigrams using support words | Bigrams quarantined |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| de | 6 | 6 | 0 | 2 | 8 | 3 | 2 | 0 |
| en | 7,254 | 7,250 | 4 | 37 | 7,287 | 27,104 | 4,142 | 1,150 |
| es | 6 | 6 | 0 | 2 | 8 | 5 | 2 | 0 |
| fr | 7 | 7 | 0 | 0 | 7 | 0 | 0 | 0 |
| is | 1 | 1 | 0 | 0 | 1 | 0 | 0 | 0 |
| it | 34 | 34 | 0 | 3 | 37 | 11 | 7 | 2 |
| nb | 2 | 2 | 0 | 0 | 2 | 0 | 0 | 0 |
| nl | 7 | 7 | 0 | 0 | 7 | 0 | 0 | 0 |
| pl | 2 | 2 | 0 | 2 | 4 | 3 | 2 | 0 |
| ro | 6 | 6 | 0 | 0 | 6 | 0 | 0 | 0 |
| ru | 2 | 2 | 0 | 0 | 2 | 0 | 0 | 0 |

## Validation gates

1. **Strict combined parser**: every generated file was parsed back with a
   strict in-package parser that rejects BOM, CR line endings, duplicate word
   definitions, duplicate bigrams, missing bigram targets, unknown fields,
   separator characters, and `f` values outside `1..255`. Word and bigram
   counts match the manifest.
2. **Compatible upstream tooling**: every `.combined` file was compiled with
   `dicttool_aosp.jar makedict -s <combined> -d <dict>`. All 11 compilations
   returned success.
3. **Compiled header check**: `dicttool_aosp.jar header <dict>` confirmed the
   compiled type `apple_personal:<locale>` and matching locale for all 11
   files.
4. **Re-validation**: `akm validate-heliboard` re-parsed all 11 combined files
   and rechecked all 11 compiled headers; status `passed`, no issues.

`dicttool info` could not be used because the prebuilt jar expects a native
host library not present on this Mac. The compile and header gates above are
the compatible-tooling validation; no claim is made that the native `info`
walk was performed.

## Device import and binary retention (2026-12-18)

The operator imported `apple_personal_en.dict` into HeliBoard 4.2 on the HONOR
device and observed imported vocabulary in suggestions. HeliBoard’s
Dictionaries UI lists **apple_personal** as an add-on dictionary for English
(UK), and **Next-word suggestions** is enabled.

A binary audit with the compatible AOSP v2 decoder confirmed:

* 7,369 / 7,369 combined words are present in the compiled dictionaries;
* 7,369 / 7,369 unigram weights are preserved exactly;
* 27,126 / 27,126 bigram associations are present, with 0 missing or extra
  pairs and 0 missing targets;
* only 241 / 27,126 bigram weights reconstruct exactly using the corrected
  **target-unigram** reference, with mean absolute error 107.779 and 26,727
  bigrams stored with a zero 4-bit delta.

So the compiled dictionaries retain every word weight and every bigram
association, but they do **not** retain most bigram weight strength. HeliBoard
unigram suggestions are confirmed; bigram prediction is enabled and eligible,
but its actual ranking effectiveness has not been independently measured.
Full device and binary evidence:
[../experiments/heliboard-device-import-2026-12-18.md](../experiments/heliboard-device-import-2026-12-18.md).
A separate `apple_personal_opt` export now preserves within-context ranking
much better (0.615 → 0.962 pairwise accuracy; zero-delta 26,727 → 5,315):
[../experiments/heliboard-bigram-optimisation-2026-12-18.md](../experiments/heliboard-bigram-optimisation-2026-12-18.md).

## Import instructions

See the generated `IMPORT.txt`. In short:

1. Copy `dict/apple_personal_<locale>.dict` to the phone.
2. HeliBoard Settings → Dictionary → Add dictionary from file.
3. Select the file and choose the matching language.
4. Repeat for each locale.

The `.combined` files are also accepted directly by HeliBoard if preferred.

## Reproduce

```bash
akm export-heliboard \
  --vocabulary ~/KeyboardMigration-private/native-extraction/vocabulary.jsonl \
  --ngrams ~/KeyboardMigration-private/native-extraction/ngrams.jsonl \
  --output ~/KeyboardMigration-private/heliboard \
  --dicttool /path/to/dicttool_aosp.jar \
  --overwrite

akm validate-heliboard \
  --dir ~/KeyboardMigration-private/heliboard \
  --dicttool /path/to/dicttool_aosp.jar
```

## Known limitations

* Weights are relative log-count ranks, not Apple probabilities.
* Bigram scores are quantised twice: once to an 8-bit relative rank and again
  to HeliBoard's 4-bit delta.
* Four comma-bearing vocabulary rows and 1,152 comma/equals-bearing bigrams
  cannot be represented by the combined grammar; they are quarantined, not
  silently altered.
* 136,690 n-gram rows are unigrams, 3- to 5-grams, or empty and have no
  custom-dictionary representation. The original dataset still contains them.
* Support words are low-weight (`f=1`) context tokens, not native vocabulary
  weights.
* The Apple locale code is preserved as a hint. No transliteration or
  language classification is performed; non-ASCII words are written literally
  in UTF-8.
* Device import into HeliBoard has not been performed in this phase.
