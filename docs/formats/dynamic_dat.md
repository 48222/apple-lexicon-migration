# dynamic.dat — DynamicDictionary language model (investigation)

Status: **header confirmed; body partially understood but NOT verified.**
No body parser is implemented; the file is classified and header-decoded
only. Investigated 2026-12-13 from the owner's real models (no synthetic
data, no typing experiments). No vocabulary or personal paths are recorded.

## Implementation status (2026-12-16)

* `parsers/dynamic_dat.py` remains **header-only** and strict: it validates
  magic, version, constant, declared size and duplicate count fields, and
  explicitly reports `body_parsed: false`. It never reads body records.
* Diagnostic signature `dynamic-dat` (magic `04 81 ab ad`) is wired into
  discovery and the CLI `inspect` path. `extraction.py` classifies
  `dynamic.dat` as a **research** target, so it does not block vocabulary
  export and contributes no records.
* Synthetic tests cover valid/empty headers, short files, bad magic,
  size mismatch, count mismatch, unexpected version/constant, inaccessible
  files, and proof that invented body bytes never leak into summaries.
* Re-validated locally on 26 real models: **15 `empty_model`, 11
  `header_parsed`, 0 invalid**; declared size matched actual size and the two
  count fields agreed in **26/26** files. Body grammar remains unverified.

## File set (per `*-dynamic.lm/`, declared by `Info.plist` `Contents`)

| File | Info.plist `Type` | Status |
|---|---|---|
| `dynamic-lexicon` | 36 | Parsed (see `dynamic_dictionary_9.md`) |
| `dynamic` | 3 | **Header only** (this document) |
| `tags` | 8 | Parsed: bplist `{Version:3, Recipients:[]}` |
| `meta` | 9 | Parsed: bplist (CFAbsoluteTime fields) |

`Info.plist` also carries `CFBundleIdentifier` (`com.apple.LanguageModeling.<locale>`),
`Locale`, `LexiconMigrationStage: 1`, and the four-entry `Contents` table.

## Confirmed: 24-byte header

All 15 models (bg, da, fi, sv empty; is, nb, ru, pl, ro, es, fr, nl, de, it,
en populated) share one header layout:

| Offset | Size | Value / meaning | Status |
|---|---|---|---|
| 0 | 4 | magic `04 81 ab ad` | confirmed (identical in all) |
| 4 | 4 | version `0x40080500` (LE) — repeats bytes `00 05 08 40` | confirmed |
| 8 | 4 | `0x00200000` (bytes `00 00 20 00`) | confirmed (constant) |
| 12 | 4 | **file size** (LE) — equals `len(file)` in all | confirmed |
| 16 | 4 | **entry count** (LE) | confirmed (equals @20 in all) |
| 20 | 4 | duplicate of @16 | confirmed (identical) |
| 24 | — | body | see below |

Empty models (`bg`, `da`, `fi`, `sv`) are exactly 24 bytes with count 0 and no
body. The populated models' counts: is 3, nb/ru/pl 4, ro 8, es 9, fr 12, nl/de 10,
it 40, **en 5223**.

## Confirmed relationship with the lexicon

For every populated model, `dynamic` count **exceeds** the
`dynamic-lexicon` record count:

| locale | lexicon records | dynamic count |
|---|---|---|
| is | 1 | 3 |
| nb/ru/pl | 2 | 4 |
| ro | 6 | 8 |
| es | 6 | 9 |
| de | 6 | 10 |
| nl | 7 | 10 |
| fr | 7 | 12 |
| it | 34 | 40 |
| en | 7222 | 5223 (see note) |

The count grows with lexicon size but adds extra entries beyond one-per-word.
This is consistent with **n-gram / context records layered on the learned
words** rather than a 1:1 word index. (For `en`, dynamic 5223 < lexicon 7222 —
the dynamic model appears to hold only *adapted/used* contexts, not every
learned word, which is an important structural distinction.)

## Inferred (not confirmed): body structure

* The body begins with a **variable per-file prefix** (11 bytes in is/nb/ru/
  pl/ro/es/fr/nl/de/it/en) that differs by locale; it is not constant.
* The recurring byte pattern `49 92 24 01` (`id 0x924924` + flag `0x01`) occurs
  exactly `count-1` times in the small models (is 3, nb 4, ru 4, pl 4, ro 8,
  it 40, en 4836) — strongly suggesting `0x924924` is a **sentinel/root id**
  emitted as a separator or link marker.
* Body entries are **variable length** (bodies are not divisible by any fixed
  stride; 4-byte gaps between marker occurrences are multiples of 4 but vary).
* A candidate entry shape `[3-byte id][1-byte flag][3-byte value]` appears in
  the smallest models but does not generalise to the 1.4 MB English model and
  an exhaustive grammar search over uniform shapes fails to consume the large
  bodies exactly.

## Unknown / not recoverable with current evidence

* Exact entry/record grammar for the body (id width, flag bits, value field,
  child linkage). **No verified parser.**
* Whether the body is a trie, a flat n-gram table, or a linked structure.
* Word-ID mapping to lexicon records: no confirmed ID scheme linked `0x924924`
  or other ids to lexicon offsets.
* Per-context frequencies / prediction weights / n-gram text.
* Whether any *personal* vocabulary exists outside the decoded lexicons: the
  dynamic model's count tracking lexicon count (and exceeding it) suggests its
  content is derived from the same learned words plus contexts; nothing in the
  header indicates an independent word store. **Unverified.**

## Word frequencies / weights / n-grams

**Not recovered.** Per the project rules, byte patterns that *look* like
weights were not interpreted. The count field represents *entries*, not
frequencies; no verified frequency, weight or n-gram text was extracted.

## Decision

A parser is implemented **only for the 24-byte header** (magic, version,
declared size, entry count, and an empty/populated classifier with a strict
consistency check). The body is left unparsed and the file is reported as a
research target. This follows the rule "implement parsers only where the
structure is sufficiently understood" and "never mistake carving for a
verified parser".

## Evidence commands (local, structural)

* Header decode over all 15 models — `size@12==len`, `count@16==@20`: holds
  for all.
* `49 92 24 01` occurrence count vs header count: `count-1` for populated
  small models.
* Body divisibility: not divisible by 7/8/9 (it: 1012 bytes) → variable length.
* Exhaustive uniform-grammar search: no candidate consumes `en` (1.49 MB body).
