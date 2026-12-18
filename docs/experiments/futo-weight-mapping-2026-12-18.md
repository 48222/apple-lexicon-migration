# Apple-to-FUTO prediction weight mapping

Status: **offline mapping research and validation**, 2026-12-18. No phone
modification, dictionary replacement or controlled typing was performed. No
vocabulary or n-gram text is reproduced here.

## Objective

Establish a deterministic conversion from Apple's raw unigram/n-gram scores to
FUTO's 8-bit v4 probabilities that preserves:

* relative word importance;
* within-context target rankings;
* relationships between bigram, trigram and 4-gram scores;
* reasonable competition with FUTO's standard English dictionary.

The complete existing English Apple dataset was evaluated with the existing
native v4 writer, decoder and contextual scoring routine.

## 1. Apple score observations

Apple's `score_raw` is not a confirmed probability. Aggregate English
distributions:

| Order | Rows | Unique scores | Median | p95 | Max |
|---|---:|---:|---:|---:|---:|
| Unigram | 6,241 | 3,964 | 0.5651 | 9.1454 | 1,915.77 |
| Bigram | 28,945 | 6,963 | 0.3085 | 1.5329 | 493.75 |
| Trigram | 43,632 | 3,939 | 0.2626 | 0.7664 | 105.91 |
| 4-gram | 44,829 | 1,530 | 0.2466 | 0.6247 | 22.8524 |

Score ranges and medians decrease with n-gram order. Higher scores are more
important: unigram `score_raw` has a positive rank correlation of **0.5076**
with native `usageCount` across 5,217 paired words.

Destination comparison:

* `usageCount` vs FUTO standard-dictionary unigram `f`: Spearman **0.4198**.
* Apple unigram `score_raw` vs FUTO standard `f`: Spearman **0.1948**.
* 5,397 of 7,254 Apple English words are present in the standard dictionary;
  1,857 are absent.
* Standard `f` for the overlapping Apple words: median **115**, p10 **75**,
  p90 **145**, range **0–222**.

Usage count is therefore the stronger unigram importance signal, while raw
score is the only available contextual signal for 2- to 4-grams.

### Context structure

| Order | Contexts | Median targets | p95 targets | Max targets | Contexts >255 targets |
|---|---:|---:|---:|---:|---:|
| Bigram | 4,358 | 2 | 20 | 798 | 7 |
| Trigram | 26,978 | 1 | 4 | 85 | 0 |
| 4-gram | 40,113 | 1 | 2 | 53 | 0 |

Many higher-order contexts have a single target, so context-conditional
probability normalisation would assign them full confidence regardless of the
underlying score. That was rejected as a primary mapping.

## 2. FUTO native scoring observations

The imported v4 dictionary is non-historical and stores one absolute 8-bit
probability per unigram/n-gram. Native prediction scoring uses:

```text
cost = (MAX_PROBABILITY - stored_probability) / MAX_PROBABILITY
```

Exact contextual entries are used directly; if no full match exists, the native
lookup backs off toward shorter contexts. Unigrams and n-grams therefore live on
the same 0–255 scale. The standard English dictionary also uses an 8-bit `f`
value, so destination calibration is meaningful.

## 3. Conversion methods evaluated

| Method | Result |
|---|---|
| Current arbitrary row-index weights | Baseline; no relationship to Apple scores |
| Per-order rank mapping | Preserves within-order rank but breaks cross-order score relationships |
| Per-context conditional sum | Rejected; single-target contexts and unconfirmed score semantics inflate confidence |
| Global log/min-max score mapping | Outlier-sensitive; most scores collapse near the bottom |
| **Global saturating score transform** | **Selected**; monotonic, ratio-sensitive, no saturation |
| Unigram min/max count mapping | Preserves usage order but does not align with destination scale |
| **Unigram usage-rank → standard `f` distribution** | **Selected**; matches destination distribution and preserves usage order |

### Selected mapping

**Unigrams**

Apple `native.usageCount` rank is mapped monotonically to the empirical `f`
distribution of FUTO's standard `main_en.dict` over the overlapping word set.
Words absent from the standard dictionary use the same destination quantile
distribution. N-gram-only support tokens keep weight 1.

**N-grams**

```text
p = clamp(round(255 + log2(score / (score + K)) * 8.589237), 0, 255)
K = 700
```

This is FUTO's native raw-probability encoding applied to a saturating function
of Apple's score. It is monotonic in score, so global and within-context order
are preserved except for 8-bit rounding ties. A sweep over `K = 300..800`
selected **K=700** because it minimised both the pooled median delta (0) and
mean absolute delta (33.039) between mapped n-gram weights and the standard
dictionary unigram `f` of the same target words.

## 4. Results: current vs optimised

Both dictionaries were opened with the existing native v4 decoder. The current
dictionary is the one already imported on the device; the optimised dictionary
was generated separately and never installed.

### Unigrams

| Metric | Current imported | Optimised |
|---|---:|---:|
| Median weight | 128 | 116 |
| p90 weight | 231 | 145 |
| Maximum weight | 255 | 222 |
| Spearman vs Apple usage | -0.0119 | 0.99999 |
| Spearman vs standard `f` | -0.0127 | 0.4199 |
| Mean absolute error vs standard `f` | 68.83 | 23.14 |

The optimised unigram median (116) matches the standard dictionary median
(115), preserving fair competition while retaining Apple usage ordering.

### Contextual n-grams

| Metric | Current bigram | Current trigram | Current 4-gram | Optimised bigram | Optimised trigram | Optimised 4-gram |
|---|---:|---:|---:|---:|---:|---:|
| Median weight | 128 | 128 | 128 | 159 | 157 | 156 |
| p90 weight | 230 | 230 | 230 | 172 | 167 | 166 |
| Maximum weight | 255 | 255 | 255 | 223 | 217 | 212 |
| At 255 | 111 | 170 | 175 | 0 | 0 | 0 |
| Within-context pairwise ranking | 0.5032 | 0.5046 | 0.5152 | **0.9698** | **0.9624** | **0.9615** |
| Top-1 context match | 0.6271 | 0.8869 | 0.9685 | **1.0000** | **1.0000** | **1.0000** |

The global n-gram Spearman correlation against Apple score rose from **0.0062**
to **0.9988**.

The remaining pairwise losses are almost entirely 8-bit quantization ties:

| Order | Tied pairs | Non-tied pairs | Tie rate |
|---|---:|---:|---:|
| Bigram | 47,996 | 1,591,644 | 3.02 % |
| Trigram | 4,193 | 111,399 | 3.76 % |
| 4-gram | 472 | 12,255 | 3.85 % |

Top-1 context match is 100 % for all orders. The seven bigram contexts with more
than 255 targets cannot retain a strict total order in an 8-bit field.

### Contextual boost and destination competition

| Order | Optimised weight > target unigram | Optimised weight > standard target `f` |
|---|---:|---:|
| Bigram | 15,540 / 28,223 (55.1 %) | 13,012 / 22,324 (58.3 %) |
| Trigram | 19,167 / 43,410 (44.2 %) | 16,103 / 33,711 (47.8 %) |
| 4-gram | 19,059 / 44,771 (42.6 %) | 15,547 / 34,092 (45.6 %) |

The optimised mapping therefore lets exact contextual matches outrank the
destination unigram weight for a meaningful minority of targets without
saturating the probability field.

## 5. Native retention validation

The optimised v4 archive was written with the existing native writer, flushed
with GC, reopened, and every expected entry was queried:

| Order | Expected | Missing | Weight mismatches |
|---|---:|---:|---:|
| Unigrams | 7,296 | 0 | 0 |
| Bigrams | 28,223 | 0 | 0 |
| Trigrams | 43,410 | 0 | 0 |
| 4-grams | 44,771 | 0 | 0 |

Header: format 403, `HAS_HISTORICAL_INFO=0`, `USES_FORGETTING_CURVE=0`,
locale `en`. Header size 176 B; body 2,829,697 B.

The optimised archive is stored separately in the private build directory as
`apple-en-optimised.v4.zip` (1,244,862 B). The existing `apple-en.v4.zip` and
the phone's imported dictionary were not changed.

## 6. Competition with the transformer channel

FUTO's APK bundles `res/raw/ml4_q6_k.gguf` (30,662,880 B). Transformer
prediction is enabled by default (`PREF_KEY_USE_TRANSFORMER_LM` defaults to
true), and `LanguageModelFacilitator.shouldPassThroughToLegacy()` returns false
while it is enabled. The transformer path can therefore bypass legacy
dictionary suggestions, potentially shadowing imported n-gram scores.

The transformer model was not executed offline in this study. No claim is made
that the improved imported-dictionary ordering changes everyday suggestions
while the transformer channel is active.

## 7. Limitations

* Apple `score_raw` semantics remain unconfirmed; the mapping is a monotonic
  calibration, not Apple's probability model.
* Offline metrics measure agreement with Apple's score ordering, not real typing
  quality.
* No device import, controlled typing or ranking experiment was performed with
  the optimised archive.
* Transformer predictions were not evaluated offline.
* 8-bit quantization causes approximately 3–4 % of within-context pairs to tie.
* Seven bigram contexts exceed 255 targets and cannot be fully ordered.
* The standard dictionary is locale-specific; calibration used English
  `main_en.dict` only.
* No synthetic data was used.

## Conclusion

The optimised mapping substantially improves measurable offline ordering:

* within-context pairwise ranking rises from roughly 0.50 to **0.96–0.97**;
* top-1 context match rises to **100 %**;
* global n-gram Spearman rises from **0.006** to **0.999**;
* unigram usage ordering rises from random to **0.99999**;
* unigram distribution moves from MAE **68.83** to **23.14** against the
  standard dictionary scale.

These are offline ranking improvements only. They do not establish better
everyday prediction, especially while FUTO's transformer channel is active.
