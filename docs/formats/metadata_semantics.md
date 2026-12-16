# DynamicDictionary-9 metadata semantics — findings

Investigated 2026-12-12 using **existing real dictionaries and `meta.dat`
history only** — no synthetic vocabulary, no typing experiments. Findings are
tagged confirmed / inferred / unverified. No real words are reproduced.

## Method

1. Parsed every local `*-dynamic.lm/dynamic-lexicon.dat` with the validated
   layout `[prefix][count][3 zero bytes][u32 BE field][word][NUL]`.
2. Decoded the sibling `meta.dat` binary plist, which names several double
   timestamp fields (`creationTime`, `lastFlushTimeKey`, `lastDecay`,
   `lastPruning`, `wordsSinceLastDecay`, `numberOfTokensTyped`,
   `adaptationVersion`).
3. Cross-checked the lexicon `u32` field against `meta.dat` times and against
   the per-word count field.

## Epoch — how `meta.dat` times are encoded

**Confirmed: `meta.dat` doubles are `CFAbsoluteTime`** (seconds since
**2001-01-01 00:00:00 UTC**, offset **978307200** from Unix).

Evidence: `en` `lastFlushTimeKey = 818764803.370916`; the lexicon file mtime is
`1797072003.358` Unix (2026-12-12 10:40:03). Difference =
`1797072003.358 − 818764803.371 = 978307199.988 ≈ 978307200 s` (2001-01-01,
to within 12 ms). Under this epoch `creationTime` → 2025-01-16, `lastDecay` →
2026-12-11, `lastPruning` → 2026-08-02, all plausible.

## The lexicon `u32` timestamp field

The 4 bytes after the 3-byte reserved field are a **big-endian uint32**. It is
**present (≠0) only for a subset of records** and decodes as:

**Inferred: Unix epoch (seconds since 1970), not CFAbsoluteTime.**

| Epoch applied | Result for `en` | Plausible? |
|---|---|---|
| Unix (1970) | 2011-07-31 … 2011-08-11 | Yes — a ~11-day window, consistent across en/de/it/nl |
| CFAbsoluteTime (2001) | 2042-07-31 … 2042-08-10 | No — future date |

Evidence:
* All timestamps across en/de/it/nl fall in **one 10.3-day window in
  late July–early August 2011**, which is implausible as "future" and coherent
  as a legacy migration date.
* Values have full second resolution (all 60 second-values present, 173
  distinct hours), so they are real timestamps, not coarse counters.
* Current model times (2025–2026, from `meta.dat`) are ~10⁹ s larger; they are
  **not representable** in the same field under either epoch, confirming the
  lexicon field is a *separate, older* timestamp (the learning/import date of
  each word), not the model's flush time.

**Unverified:** whether the field is the word's first-learned date, last-used
date, or the legacy-import time. The presence gating below favours a
"user-typed/learned date."

### Which records carry a timestamp — the `prefix[1]` gate

**Confirmed:** the second byte of a `c0`-prefixed record (`prefix[1]`) **gates
the timestamp exactly**:

| `prefix[1]` | records (en) | timestamp present |
|---|---|---|
| `0xC0` | 1376 | **1376 / 1376 (100 %)** |
| `0x00 … 0x09` | 4808 | 0 / 4808 (0 %) |
| non-`c0` records | 1038 | 0 / 1038 (0 %) |

Across every lexicon, `prefix[1]` takes only `0–9` plus the special `0xC0`.

## Prefix flags

**Confirmed (structure):**
* Record prefix is **4 bytes when the first byte is `0xC0`, else 2 bytes**.
* For `0xC0` records the 4-byte prefix is `[C0][f][?][?]` where `f` is
  `prefix[1]`.
* `f == 0xC0` ⇒ this record is "dated" (timestamp present); every other value
  ⇒ timestamp is zero.

**Inferred:**
* `prefix[1]` values `0–9` look like a **small flag/level enum** (a
  user-source or adaptation tier), because they are bounded small integers and
  do not correlate monotonically with the count field.
* `0xC0` (192) is a **distinct boolean flag** ("has an explicit timestamp"),
  not part of the `0–9` enum.

**Unverified:**
* The exact meaning of each `0–9` value.
* The two trailing `c0` prefix bytes (`prefix[2]`, `prefix[3]`): they are not
  the count and not the timestamp; likely inner state, but unexplained.

## Count field — encoding

**Confirmed (encoding):** the count is a **variable-length little-endian
integer**, 1 or 2 bytes, spliced between the prefix and the 3-byte reserved
field (`[00 00][flag]`):

* 1 byte when the first count byte `< 0x80` → value `0…127` (observed 1–126).
* 2 bytes when the first count byte `≥ 0x80` → value
  `(b0 & 0x7F) | (b1 << 7)` → `128…32767+` (observed 128–32641).

The high bit of the first byte is the **length marker**, and the low 7 bits are
the value's low bits. The decode is fully self-consistent: all 7,252 current
`en` records re-serialise byte-for-byte, the reserved-prefix `00 00` holds in
every record, and 7,093 records use 1 byte while 159 use 2 bytes.

> Correction to the earlier draft in this repo: the previous implementation
> treated the value as "LE u16 with zero padding"; the accurate model is the
> high-bit length marker described above (the earlier decode also worked for
> values < 2¹⁴ but mis-scales the top range).

**Inferred (meaning):** the count is a **cumulative usage frequency**.
Evidence:
* Distribution is Zipf-like: count 1 → 1998 words, 2 → 1370, 3 → 719, 4 → 492,
  5 → 303, decaying smoothly (consistent with natural word frequencies).
* Summed counts for `en` = **3,053,691**, far larger than
  `meta.numberOfTokensTyped = 198,409` — so counts are *lifetime/cumulative*,
  not a current-session adaptation count.
* Values reach 32,641, impossible for a per-session counter.

**Unverified:** whether the count is "times typed" or "times accepted as
correction"; whether it decays. `meta.wordsSinceLastDecay` and `lastDecay`
suggest a decay system exists, but no before/after data was available to prove
per-word decay.

## Summary table

| Field | Status | Meaning |
|---|---|---|
| `meta.dat` doubles | **Confirmed** | CFAbsoluteTime (2001-01-01 epoch) |
| lexicon u32 after gap | **Inferred** | Unix-epoch learning timestamp, ~Aug 2011 legacy window |
| prefix length rule (`C0`→4, else 2) | **Confirmed** | record framing |
| `prefix[1] == 0xC0` | **Confirmed** | "has timestamp" flag |
| `prefix[1] in 0–9` | **Inferred** | small flag/level enum (meaning unverified) |
| `prefix[2..3]` | **Unverified** | unexplained |
| count encoding (high-bit length marker) | **Confirmed** | 1–2 byte variable-length integer |
| count meaning | **Inferred** | cumulative usage frequency |
| 4-byte BE timestamp epoch | **Inferred** | Unix; ~2011 window indicates legacy import |

## Why the 2011 window matters

The dated records span **2011-07-31 to 2011-08-10** across en, de, it and nl,
while the current model generation began in 2025 (`meta.creationTime`). This
indicates the timestamped vocabulary is **legacy data carried forward**, not
recently typed on this machine — which is itself useful evidence and is
consistent with "these words survived an import/migration." It also means a
freshly learned word today would appear with a *current* Unix timestamp only if
the OS writes one; the absence of any 2025–2026 timestamps suggests the current
OS generation writes dated records only for a specific source class
(`prefix[1]==0xC0`).

## What remains unverified

1. Exact per-value meaning of `prefix[1] in 0..9`.
2. Meaning of `prefix[2]`/`prefix[3]` on `c0` records.
3. Whether the u32 is "first learned" vs "last used" vs "import time".
4. Whether count decays over time (the `lastDecay`/`wordsSinceLastDecay` fields
   imply yes, but no temporal series existed to measure it).
5. Whether a *newly learned* word (typed now) gets a 2026 Unix timestamp or
   remains timestamp-less — could not test without controlled typing.
