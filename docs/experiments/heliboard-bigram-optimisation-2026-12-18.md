# HeliBoard bigram-weight retention and optimisation — 2026-12-18

Status: **formula verified; original audit corrected; separate optimised export
generated and validated.** No vocabulary is reproduced here.

## 1. Exact AOSP v2 bigram encoding

### Encoder

HeliBoard / AOSP v2 `Ver2DictEncoder.writeBigrams` resolves the **target** word
of each bigram and passes its unigram probability into `makeBigramFlags`:

```text
target = FusionDictionary.findWordInTree(dict, bigram.mWord)
U_target = target.getProbability()
delta = getBigramFrequencyDiff(U_target, max(U_target, requested_bigram_f))
```

The step and first-step formulas are:

```text
step       = (255 - U_target) / 16.5
first_step = 1 + U_target + step / 2
delta      = floor((requested_bigram_f - first_step) / step)
delta      = clamp(delta, 0, 15)
```

If `requested_bigram_f <= U_target`, the encoder substitutes `U_target` and
stores delta 0.

### Decoder / native reconstruction

Native `ProbabilityUtils::computeProbabilityForBigram` and Java
`BinaryDictIOUtils.reconstructBigramFrequency` reconstruct with:

```text
step = (255 - U_target) / 16.5
P    = U_target + (delta + 1) * step
```

The native path calls this with the **target word's** unigram probability
(`ptNodeParams.getProbability()` of the target in `getProbabilityOfWord`).

### Confirmed reference

**The delta is relative to the target word’s unigram weight, not the source
word’s.** The earlier audit used the source weight. That was an audit
methodology error, corrected below.

## 2. Why the existing export had 98.53 % zero deltas

Existing English export: 27,104 bigrams, 26,705 encoded delta 0.

| Cause | Count |
|---|---:|
| `requested_bigram_f <= U_target` | 23,330 |
| `U_target < requested_bigram_f < first_step_start` | 1,629 |
| `first_step_start <= requested_bigram_f < first_step_start + step` | 1,746 |
| Total delta 0 | **26,705** |

- **Format limit:** the first quantization bucket spans
  `[U_target, U_target + 1.5 × step)` and still encodes delta 0. At high
  `U_target`, the step is small and the bucket is narrow; at `U_target = 254/255`
  no positive delta is possible.
- **Conversion contribution:** the previous export used a global score rank
  for `requested_bigram_f`, unrelated to `U_target`. Most requested values fell
  at or below the target unigram or inside the first bucket.

Both factors contributed. The dominant practical fix is to choose the
requested bigram value from the target-relative encoding rather than from a
global score rank.

## 3. Corrected audit of the existing export

Reconstruction now uses the target unigram weight.

| Metric | Source-reference (old, wrong) | Target-reference (corrected) |
|---|---:|---:|
| Words / weights exact | 7,369 / 7,369 | 7,369 / 7,369 |
| Bigram associations | 27,126 / 27,126 | 27,126 / 27,126 |
| Exact reconstructed bigram weights | 139 / 27,126 | 241 / 27,126 |
| Mean absolute error vs exported bigram f | 115.418 | **107.779** |
| Max absolute error | 250 | 250 |
| Zero-delta bigrams | 26,727 | **26,727** |

The zero-delta count is unchanged because delta is stored in the file; only
the reconstruction reference changed.

## 4. Improved conversion method

The optimised mapping preserves ranking **within each preceding context**
(source word), which is the relevant prediction condition.

For each source word with `n` bigrams:

```text
rank    = 0 for the highest raw Apple score, n-1 for the lowest
frac    = (n - 1 - rank) / (n - 1)          # 1.0 best, 0.0 worst
q       = 1 + 254 * frac^alpha              # alpha = 0.26
step    = (255 - U_target) / 16.5
choose delta in 0..15 minimising |U_target + (delta+1)*step - q|
choose requested_bigram_f that makes the encoder store that delta
```

`q` is a relative rank target, not an Apple probability. Ties are broken by
score and then target word, so the output is deterministic. The same word
weights, support words and association set are used as in the original export.

### Method evaluation (real English data)

| Mapping | Pairwise ranking accuracy | Zero deltas |
|---|---:|---:|
| Existing global rank | 0.6149 | 26,727 |
| Context percentile, alpha 0.20 | 0.9579 | ~4,649 |
| Context percentile, alpha 0.25 | 0.9612 | ~5,212 |
| **Context percentile, alpha 0.26** | **0.961614** | **5,315** |
| Context percentile, alpha 0.30 | 0.9613 | ~5,819 |
| Context percentile, alpha 0.50 | 0.9481 | ~8,056 |
| Direct rank-to-delta | 0.8692 | — |
| Target-range percentile | 0.8617 | — |
| Greedy descending | 0.5961 | — |

Alpha 0.26 was chosen because it gave the best measured pairwise ranking in
the tested range. The generated file confirms the estimate: 0.961614 accuracy,
5,315 zero deltas.

## 5. Existing vs optimised production export

Both exports contain the same 7,369 words, the same word weights and the same
27,126 bigram associations. Only the requested bigram weight values differ.

| Metric | Existing `apple_personal` | Optimised `apple_personal_opt` |
|---|---:|---:|
| Words | 7,369 | 7,369 |
| Word-weight mismatches | 0 | 0 |
| Bigram associations | 27,126 | 27,126 |
| Missing/extra associations | 0 / 0 | 0 / 0 |
| Pairwise ranking accuracy vs raw Apple score (within source) | **0.614893** | **0.961614** |
| Ranking ties | 28,613 | 15,568 |
| Top-1 context match | 898 / 2,374 | **1,924 / 2,374** |
| Bigrams with delta 0 | 26,727 | **5,315** |
| Exact reconstruction vs original exported f | 241 | 12 |
| Mean absolute error vs original exported f | **107.779** | 193.638 |

### Interpretation

- **Ranking preservation improved substantially.** Pairwise within-context
  ranking accuracy rose from 61.5 % to 96.2 %, and top-1 context agreement
  from 37.8 % to 81.0 %.
- **Delta distribution spread out.** The optimised file uses all 16 delta
  values instead of one dominant zero bucket.
- **Absolute calibration got worse** relative to the previous export’s f
  values. That is expected: the new f values are chosen to encode
  target-relative rank, not to stay close to the old global rank. The priority
  was prediction ordering, not reproducing the previous absolute f.
- **Association retention is unchanged.** No bigram was added or removed.
- **The remaining zero deltas are mostly format-limited.** Targets with high
  unigram weight, and cases where the desired level falls in the first bucket,
  cannot encode a positive distinction.

## 6. Generated optimised output

Base directory:

```text
~/KeyboardMigration-private/heliboard-optimised/
  combined/apple_personal_opt_<locale>.combined
  dict/apple_personal_opt_<locale>.dict
  manifest.json
  quarantine.jsonl
  support_words.jsonl
  IMPORT.txt
```

The optimised dictionary type is `apple_personal_opt`, deliberately different
from `apple_personal`, so it can coexist with both the standard HeliBoard main
dictionary and the existing import if both are installed. The existing
`~/KeyboardMigration-private/heliboard/` export was not overwritten.

Validation:

* strict in-package parser: 11 / 11 locales passed;
* `dicttool_aosp.jar makedict`: 11 / 11 compiled;
* `dicttool_aosp.jar header`: type/locale matched for 11 / 11;
* `akm validate-heliboard`: passed, 0 issues;
* binary audit: 7,369 / 7,369 words and weights exact, 27,126 / 27,126
  associations present, 0 missing targets;
* encoder-prediction check: the manifest/helper predicted delta matches the
  actual compiled delta for 27,126 / 27,126 bigrams (0 mismatches).

## 7. Reproduce

```bash
akm export-heliboard \
  --vocabulary ~/KeyboardMigration-private/native-extraction/vocabulary.jsonl \
  --ngrams ~/KeyboardMigration-private/native-extraction/ngrams.jsonl \
  --output ~/KeyboardMigration-private/heliboard-optimised \
  --dictionary-type apple_personal_opt \
  --bigram-mapping context-rank \
  --bigram-rank-exponent 0.26 \
  --dicttool /path/to/dicttool_aosp.jar \
  --overwrite

akm validate-heliboard \
  --dir ~/KeyboardMigration-private/heliboard-optimised \
  --dicttool /path/to/dicttool_aosp.jar
```

## 8. Limitations

- The optimised mapping is trained on the observed Apple score ordering, not
  on ground-truth next-word probabilities. `q` is a relative rank target, not
  a calibrated probability.
- The destination still has only 16 delta levels per bigram. Some ranking
  ties are unavoidable.
- Absolute error relative to the previous export’s f is worse; ranking is the
  deliberate priority.
- No device import of the optimised dictionary was performed. The device still
  has the earlier `apple_personal` import only.
- The on-device private copy remains inaccessible without root; device-side
  validation is through HeliBoard’s UI, not file hashing.
