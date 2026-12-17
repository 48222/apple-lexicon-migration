# Native extraction validation across 11 Apple language models

Validated 2026-12-17 with `tools/lm_dump_probe.py` against private copies of the
11 populated local `*-dynamic.lm` bundles:

`de`, `en`, `es`, `fr`, `is`, `it`, `nb`, `nl`, `pl`, `ro`, `ru`.

All copies were outside the git checkout. The live model directory was not
modified. No reset, flush, prune, SIP or keyboard operation was used. Raw model
copies and raw dump directories were deleted after the machine-readable
extraction was written and verified.

No vocabulary, n-gram text, plist key or personal path is recorded here.

## Loading and dumping

All **11 / 11** models:

* loaded through the validated single-argument `LMLanguageModelCreate` options
  path;
* reported a private bundle path;
* dumped successfully with `LMLanguageModelDumpDynamicData(model, CFURLRef,
  NULL)`;
* produced `lexicon.plist`, `model.txt`, `tags.plist` and `cache.txt`;
* had `cache.txt` empty and `tags.plist` containing only `Recipients` and
  `Version`.

## Aggregate results

| Locale | Binary records | Native entries | N-grams | Token IDs resolved | Usage = binary | Usage ≠ binary | Binary flags | Native timestamp distinct / binary nonzero | Raw score range |
|---|---:|---:|---:|---:|---:|---:|---|---|---:|
| de | 6 | 6 | 16 | 6 / 6 | 6 | 0 | `0:6` | 2 / 2 | 0.043746–0.600781 |
| en | 7254 | 7254 | 165472 | 7254 / 7254 | 7095 | 159 | `0:7226, 1:28` | 1018 / 1404 | 0.0160503–1915.77 |
| es | 6 | 6 | 23 | 6 / 6 | 6 | 0 | `0:6` | 1 / 0 | 0.0196972–0.196954 |
| fr | 7 | 7 | 12 | 7 / 7 | 7 | 0 | `0:7` | 1 / 0 | 0.0107107–0.393164 |
| is | 1 | 1 | 3 | 1 / 1 | 1 | 0 | `0:1` | 1 / 0 | 0.0106392 |
| it | 34 | 34 | 98 | 34 / 34 | 34 | 0 | `0:34` | 5 / 10 | 0.0109377–1.29984 |
| nb | 2 | 2 | 4 | 2 / 2 | 2 | 0 | `0:2` | 1 / 0 | 0.027957 |
| nl | 7 | 7 | 10 | 7 / 7 | 7 | 0 | `0:7` | 2 / 1 | 0.0108633–0.637478 |
| pl | 2 | 2 | 10 | 2 / 2 | 2 | 0 | `0:2` | 1 / 0 | 0.0136871 |
| ro | 6 | 6 | 8 | 6 / 6 | 6 | 0 | `0:6` | 1 / 0 | 0.0583067–0.406007 |
| ru | 2 | 2 | 4 | 2 / 2 | 2 | 0 | `0:2` | 1 / 0 | 0.340275 |
| **Total** | **7327** | **7327** | **165660** | **7327 / 7327** | **7168** | **159** | — | — | — |

## Exact correspondence with the decoded binary lexicon

For every model:

* native entry count exactly equals the strict DynamicDictionary-9 record count;
* the native word set exactly equals the parser's word set;
* **0** native-only entries;
* **0** binary-only entries;
* every token ID is distinct within its model;
* all token IDs resolve to a non-null string;
* **7,327 / 7,327** resolved strings equal their native lexicon key exactly.

No additional vocabulary was recovered by the native dump beyond the standalone
parser, and the parser did not miss any native vocabulary in these snapshots.

## N-grams

* Total: **165,660** n-grams.
* Token-count distribution:
  * 0 tokens: 1
  * 1 token: 6,362
  * 2 tokens: 28,970
  * 3 tokens: 43,651
  * 4 tokens: 44,843
  * 5 tokens: 41,833
* Integer class distribution:
  * class 0: 158,739
  * class 64: 4,430
  * class 128: 2,491
* No duplicate `(class, ngram)` rows in any model.
* One English row has four pipe-separated fields with an empty n-gram field; it
  is preserved verbatim and indexed with `token_count = 0`.
* All score fields were parseable as exact decimal strings; no rows required
  interpretation or normalisation.

## Usage, timestamps, flags and scores

### Usage counts

* Every native entry has an integer `usageCount`.
* For ten models, `usageCount` equals the parser's binary `count_value` for
  every entry.
* English is the exception: 7,095 equal, **159 differ**.
* `penaltyCount` is 0 for all 7,327 entries.

### Flags

* Native `flags` is 0 for all 7,327 entries.
* Binary reserved flags are 0 except for **28** English records with flag 1.
* Therefore the native dump's `flags` value must **not** be treated as the
  DynamicDictionary-9 reserved flag byte without further evidence.

### Timestamps

* Every native entry has a non-empty timestamp string.
* Native distinct timestamp counts per model are shown above.
* Binary timestamps are nonzero for 1,404 English, 10 Italian, 2 German,
  1 Dutch and 0 in the other models.
* The native timestamp strings were preserved verbatim.
* No direct equality between the native timestamp string and the binary raw
  `u32` was established; they must not be conflated.

### Prediction scores

* Native scores are positive decimal strings; raw values were retained exactly.
* Per-model raw ranges are shown in the table.
* No score was rescaled, rounded, log-transformed or otherwise normalised.

## Private machine-readable extraction

A complete private extraction was written outside the repository:

| File | Rows / size | Content |
|---|---:|---|
| `vocabulary.jsonl` | 7,327 rows / 2,186,078 B | Exact words plus native and binary metadata |
| `ngrams.jsonl` | 165,660 rows / 17,886,686 B | Exact score text, class text, n-gram text and token count |
| `binary_only.jsonl` | 0 rows | Empty; parser had no extra words |
| `summary.json` | 15,315 B | Per-model counts and comparisons, no words |
| `schema.json` | 2.3 KB | Field definitions and SHA-256 checksums |

`vocabulary.jsonl` preserves:

* native `ID`, `flags`, `penaltyCount`, `timestamp`, `usageCount`;
* a boolean indicating whether the word was recovered by the binary parser;
* binary `count_value`, `reserved_flag`, `prefix_hex`, `flag_code` and raw
  `timestamp_raw_u32be` when matched.

`ngrams.jsonl` preserves:

* `score_raw` exactly as emitted;
* `class_raw` exactly as emitted;
* `ngram` exactly as emitted;
* an indexing-only `token_count`.

The extraction contains personal vocabulary and n-grams and must remain outside
the repository. Raw model copies and raw dump directories were deleted after
verification; only the extraction and aggregate-only logs remain in the private
`/tmp` work area.

## Inconsistencies and limitations

* English has 159 entries where native `usageCount` differs from the binary
  count field.
* Native `flags` do not reproduce the binary reserved flag distribution.
* Native timestamp strings are present for all entries but do not match the
  binary timestamp representation by direct comparison.
* `penaltyCount` is uniformly zero in this snapshot.
* The meaning of the integer n-gram class field remains undecoded.
* Prediction scores are preserved as raw decimal text; their normalisation and
  semantic role remain unproven.
* `tags.plist` contains only an empty `Recipients` dictionary and `Version`; no
  tag associations were available.
* The extraction reflects this local snapshot and does not decode the on-disk
  `dynamic.dat` body grammar.
* No Gboard integration or further binary reverse engineering was started.
