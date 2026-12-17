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

At the 2026-12-16 scan, 26 models were present: 15 empty and 11 populated.
All populated models share one header layout:

| Offset | Size | Value / meaning | Status |
|---|---|---|---|
| 0 | 4 | magic `04 81 ab ad` | confirmed (identical in all) |
| 4 | 4 | version `0x40080500` (LE) — repeats bytes `00 05 08 40` | confirmed |
| 8 | 4 | `0x00200000` (bytes `00 00 20 00`) | confirmed (constant) |
| 12 | 4 | **file size** (LE) — equals `len(file)` in all | confirmed |
| 16 | 4 | **entry count** (LE) | confirmed (equals @20 in all) |
| 20 | 4 | duplicate of @16 | confirmed (identical) |
| 24 | — | body | see below |

Empty models in the current scan are exactly 24 bytes with count 0 and no
body. Populated counts at this checkpoint: is 3, nb/ru/pl 4, ro 8, es 9, fr 12,
nl/de 10, it 40, **en 5258**.

## Lexicon relationship (small models only)

For the ten small populated models, the dynamic count exceeds the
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

This is consistent with context/adaptation entries layered on learned words,
but it is not proof of the body grammar. The earlier `en` figures
(7222 lexicon / 5223 dynamic) are **stale**: the current `en` lexicon is
138212 bytes, parses completely as **7252 records**, and the current
`dynamic.dat` count is **5258** (fewer than the lexicon, unlike the small
models).

## Body structure investigation (2026-12-16)

Method: read-only local diagnostics over the 11 non-empty real models only
(no synthetic data, no typing experiments, no words or body dumps emitted).
All offsets below are relative to the start of the **body**, not the file.

### Confirmed: body decomposition

For every populated model the body decomposes exactly as:

```
[ prefix: 3 x (entry_count + 1) bytes ]
[ record area: sequence of records, total length divisible by 4 ]
[ trailer: 9 bytes ]
```

`prefix_len = 3 * (entry_count + 1)` holds in **11/11** models. The record area
ends exactly 9 bytes before EOF, and every record begins and ends on a 4-byte
boundary within the record area. The 9-byte trailer's final **three bytes are
zero in 11/11** models; the preceding six bytes vary per file.

Structural measurements (no vocabulary):

| model | count | marker records | body | prefix | record area | marker span lengths |
|---|---:|---:|---:|---:|---:|---|
| de | 10 | 10 | 210 | 33 | 168 | 12–36 |
| en | 5258 | **4871** | 1495954 | 15777 | 1480168 | 12–97552 |
| es | 9 | 9 | 259 | 30 | 220 | 12–44 |
| fr | 12 | 12 | 192 | 39 | 144 | 12 |
| is | 3 | 3 | 57 | 12 | 36 | 12 |
| it | 40 | 40 | 1012 | 123 | 880 | 12–84 |
| nb | 4 | 4 | 72 | 15 | 48 | 12 |
| nl | 10 | 10 | 162 | 33 | 120 | 12 |
| pl | 4 | 4 | 120 | 15 | 96 | 12–36 |
| ro | 8 | 8 | 132 | 27 | 96 | 12 |
| ru | 4 | 4 | 72 | 15 | 48 | 12 |

### Confirmed: record boundary and length invariant

* In the ten models `de/es/fr/is/it/nb/nl/pl/ro/ru`, the 4-byte sequence
  `49 92 24 01` occurs **exactly entry_count times**, once at the start of each
  record. The first occurrence begins exactly at `prefix_len`.
* Every marker-delimited span satisfies `span_length = 12 + 4k` (`k >= 0`). In
  the ten small models the spans are proven record boundaries; in `en` a span
  may contain more than one unmarked record. In the small models most records
  are exactly 12 bytes; longer records append whole 4-byte cells before the
  next record.
* The earlier claim that the pattern occurs `count-1` times is **contradicted**:
  the observed counts are `count`, not `count-1`, for all ten matching models.

### Confirmed: repeated unit byte order, and correction to the sentinel claim

The repeated unit is exactly `49 92 24 01`.

* It is **not** the byte encoding of `0x924924`: little-endian `24 92 49`,
  big-endian `92 49 24`, and `00 92 49 24` each occur **0 times** in all 11
  bodies.
* The earlier “`0x924924` sentinel” label mixed up byte order and role. The unit
  is a fixed record-start cell, not a separator between records: there is one
  per record in 10/11 models and no additional copy at the end.
* The English model is the exception: 4871 exact occurrences versus a declared
  count of 5258 (387 fewer). The 387 are not a separate marker-free trailing
  section; their interpretation is analysed in the count-discrepancy section.

### Confirmed: header cells and payload pairs

The 12-byte record header can be read as three 4-byte cells; longer records add
further 4-byte cells. Numeric observation:

* Cell 0: fixed `49 92 24 01`.
* Cell 1: low byte has the form `(nibble << 4) | code`, with code 1–3 observed
  in every model; the upper 24 bits vary. In the English model the nibble takes
  values 0–15.
* Cell 2: low byte takes small values (0–20 in small models; 0–76 in English);
  the upper 24 bits vary.
* A record with zero trailing cells always has cell-1 high nibble `0`; records
  with trailing cells usually have a non-zero nibble. The converse is not
  universal (`it` has one-cell payloads with nibble 0).

Trailing cells group into 8-byte pairs. In `de`, `es` and `pl` the pairing is
complete, and the set relationship is exact:

| model | payload pairs | first cell value in record-cell-1 value set | second cell value in record-cell-2 value set |
|---|---:|---:|---:|
| de | 6 | 6/6 | 6/6 |
| es | 14 | 14/14 | 12/14 |
| pl | 6 | 6/6 | 4/6 |

In `it` the relationship is partial (33/46 and 23/46). The first pair cell is
often (but not always) equal to the record's own cell-1 value (de 3/6, es
10/14, pl 6/6). This strongly indicates that trailing cells are further
key/value-like cells using the same encoding as the record's two variable
fields, but their semantic role is **not confirmed**.

### Confirmed: prefix is not a simple offset or plain hash table

* The prefix is exactly `count + 1` cells of 3 bytes each.
* Its 3-byte values do **not** match record-start offsets (absolute or
  prefix-relative) in any small model; overlaps in `en` are consistent with
  chance.
* Its third byte per cell has a small alphabet: 2–5 distinct values in small
  models and 6 in English, including `0` and `0xC0`. The first two bytes span
  the full 16-bit range in the large model.
* No tested standard hash matched: CRC32, Adler32, FNV-1a, MurmurHash3,
  MD5/SHA-1/SHA-256 truncations (16- and 24-bit, both endiannesses) produced no
  systematic overlap with prefix or record-cell values.
* Prefix values are not positionally correlated with record cell-1/cell-2
  fields.

### Confirmed relationship with the lexicon

The header count no longer has a single unambiguous relationship to the
lexicon:

* For ten models, marker-record count equals the declared count.
* The `en` lexicon changed since the 2026-12-13 checkpoint (138212 bytes now)
  and parses completely as **7252 records** after the 2026-12-16 reserved-flag
  fix. The current `en` dynamic count is **5258**, i.e. fewer than the lexicon;
  the earlier 7222/5223 figures are stale.
* No standard hash of decoded lexicon words matched dynamic record cells or
  prefix cells.

### Count discrepancy investigation (2026-12-16)

Recalculated from the current files (no historical counts):

| model | declared count | exact markers | difference | prefix entries | last prefix value |
|---|---:|---:|---:|---:|---:|
| de | 10 | 10 | 0 | 11 | 0x000003 |
| en | 5258 | 4871 | **387** | 5259 | 0x000017 |
| es | 9 | 9 | 0 | 10 | 0x000005 |
| fr | 12 | 12 | 0 | 13 | 0x000003 |
| is | 3 | 3 | 0 | 4 | 0x000003 |
| it | 40 | 40 | 0 | 41 | 0x000004 |
| nb | 4 | 4 | 0 | 5 | 0x000003 |
| nl | 10 | 10 | 0 | 11 | 0x000003 |
| pl | 4 | 4 | 0 | 5 | 0x000005 |
| ro | 8 | 8 | 0 | 9 | 0x000003 |
| ru | 4 | 4 | 0 | 5 | 0x000003 |

Confirmed observations:

* The discrepancy exists **only in `en`**: 5258 declared vs 4871 exact
  `49 92 24 01` starts. All ten small models have difference 0.
* `en` record area: 370042 4-byte cells; 355429 cells are not part of the
  three-cell header of a marked record.
* `en` contains 1193 additional cells whose first byte is `0x49`
  (`49b40300` 637, `499e0700` 67, `49244902` 43, `49550900` 41, …). **Every one
  occurs after the three header cells of a marked span**; none occurs at
  offset 0 of a marked span.
* Restricting candidate starts to tags outside the learned header-tag sets and
  requiring the next two tags to match marked-record header grammar produced no
  alternative start type with a count near 387. The naïve unrestricted triple
  search is dominated by payload pairs and is not evidence for a new type.
* Marker-span parity and length categories do not isolate 387: `en` has 4306
  odd-length and 565 even-length spans, with no category count equal to 387.
* The declared count equals `prefix_cells - 1` in **11/11** models. The final
  prefix cell is small and sentinel-like (0x000003–0x000017).
* In `en`, the final prefix value `0x000017` also occurs earlier at index 2757;
  therefore distinct prefix values = **5258**, exactly the declared count.
* Prefix values are strongly related to the body value space: 3949/5258
  (75.1%) of `en` prefix values also occur as 24-bit cell values somewhere in
  the body, far above chance for a 24-bit space.

Rejected or unsupported explanations:

* A second top-level constant marker analogous to `49 92 24 01` was not found.
* The 1193 payload `0x49` cells do not equal 387 and are distributed across both
  payload-pair positions; they are not a clean start set.
* Even-length spans (565) are not the missing count.
* No structural category count within ±25 of 387 emerged from span length,
  cell-1 tag/nibble, cell-2 tag, or payload-pair tags.

### Prefix-cell investigation (2026-12-16)

Recalculated across all 11 populated models using the current files.

Confirmed structure:

* Prefix length is `3 × (count + 1)`: **count unique data entries plus one final
  sentinel-like entry**, in 11/11 models.
* Every non-sentinel entry contains a full 24-bit value that is unique within
  its file. No non-sentinel duplicates were found in any model.
* The final sentinel entry is always a small value and always has code byte
  `0x00` (values observed: `0x000003`, `0x000004`, `0x000005`, `0x000017`).
* Byte order is confirmed as little-endian `b0 b1 b2` against body values: for
  `en`, this permutation matches 3949 prefix values to body cell values, versus
  1985 or fewer for every other byte permutation. The same ordering wins in
  every small model where any overlap exists.
* The natural split is `[u16 value][u8 code]`:
  * the 16-bit field is full-range and looks randomly distributed;
  * the code byte has a small alphabet per model.
* Code alphabets observed: `{0,1,2,3,4,0xC0}` in `en`; small models use subsets
  such as `{0,4}`, `{0,9,0xC0}`, `{0,2,3}`, or `{0,2,3,6,0xC0}`.
* Code `0xC0` is qualitatively different: its 16-bit values are **small unique
  integers**, not random hashes (`en`: 1010 entries spanning 1..1579, 734
  consecutive-gap-1 steps; `it`: 10 entries spanning 1..20; `de`: 1,2;
  `nl`: 1). Other codes carry full-range 16-bit values.
* Prefix order is **not sorted**: monotonic fraction is about 0.44–0.67 for
  small models and 0.508 for `en`; low16 monotonic fraction is also ≈0.50.
  Prefix order is effectively uncorrelated with body occurrence order
  (`en` 0.505) and marker-record ordinal (0.506).
* The prefix is **not a simple open-addressed table**: testing
  `index == hash mod n`, with 0/1/2 probe displacements, yielded essentially
  no slot matches across all 11 models.
* Collision behaviour is consistent with random 16-bit draws: `en` has 5089
  distinct 16-bit fields out of 5258 entries (random expectation ≈5047), while
  all 24-bit values remain unique.

Relationship to body values:

* `en`: 3949/5258 (75.1%) of prefix 24-bit values occur somewhere among body
  cell values, versus a chance expectation of about 32. Matches occur
  predominantly in payload cells (59667 occurrences) and record cell-2
  positions (3857), with only 16 in header cell-1 positions.
* The ten small models show little or no exact 24-bit overlap: `fr`, `is`,
  `nb`, `nl`, `ro`, `ru` have 0 matched entries; `de` 3/10, `es` 5/9,
  `it` 12/40, `pl` 3/4. Thus a direct shared identifier table is **not**
  universal.
* Prefix values are not offsets: they do not match record starts, cell indices,
  or marker ordinals under the tested transformations.
* The 8-bit code does not equal the tag byte of matched body cells
  systematically, nor does it match record header properties.

Interpretation:

The most coherent confirmed model is:

```text
prefix = [ count unique 24-bit entries ][ 1 small sentinel ]
entry  = [ u16 value ][ u8 code ]        (little-endian 24-bit value)
```

This looks like a compact identifier/key table with an 8-bit class or flag
field, not a sorted array, not a direct offset table, and not a trivial
open-addressed hash table. The `0xC0` class behaves as a separate small-integer
ID space. The meaning of the other code values and the sentinel remains
unknown.

### Competing hypotheses for the discrepancy

1. **Index-entry interpretation (best supported):** the declared count is the
   number of prefix/index entries (non-sentinel prefix cells), not a literal
   count of top-level marker records. This fits `count = prefix_cells - 1`
   exactly in all 11 models; `en` is simply the only model where several index
   entries do not correspond to a marked top-level record. The prefix itself is
   confirmed as a unique-entry table with one sentinel, but the mapping from
   entries to body records is not proven.
2. **Alternative record type (unresolved):** the 387 may be records whose start
   cell is not `49 92 24 01`, embedded among payload cells. The extra `0x49`
   payload variants are candidates, but no boundary grammar identifies exactly
   387 of them, so this remains unproven.
3. **Logical entries vs physical records:** `en` may consolidate multiple
   logical entries into fewer marked records, or include deleted/non-emitted
   entries. No tombstone or consolidation rule was verified.

### Inferred (not confirmed)

* The prefix is most plausibly a compact index/hash table (3 bytes per entry,
  final cell sentinel-like, third byte a type/length tag). The declared count
  behaves like its entry count, but the indexing function is unproven.
* The 12-byte header may represent a key/value node: cell 1 a 24-bit key plus
  4-bit class/level nibble, cell 2 a 24-bit value/link plus small tag. This is
  a hypothesis; endianness and field roles are not confirmed.
* A trailing-cell candidate modulo 3 (`tag 0x49` + background cell-1/cell-2
  tags) matches exactly in the ten small models but yields 5034 candidates in
  `en` with 163 false positives — insufficient to recover 5258 records.

### Unknown / unresolved

* Identity and encoding of the 387 `en` index entries that lack a top-level
  marker; they are not proven to be missing records.
* Whether the declared count is an index-entry count, a logical-entry count, or
  a record count whose semantics changed for large models.
* Exact meaning of prefix cells, cell-1 nibble, cell-2 low byte, and the
  9-byte trailer.
* Whether the record area is a hash map, trie/edge list, n-gram table, or a
  hybrid. The pair relationship suggests key/value or parent/child edges, but
  no root, ordering, or traversal rule is verified.
* Word-ID mapping to lexicon records; no hash or offset scheme was found.
* Per-context frequencies, weights, n-gram text, and any personal vocabulary
  outside the decoded lexicons.
* The `en` lexicon parser ambiguity is a separate blocker that must be resolved
  before any large-model semantic comparison.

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

All checks were run locally over the 11 populated real models; diagnostics
printed aggregates only and were deleted after the investigation.

* Header decode: `size@12 == len(file)` and `count@16 == count@20` in 26/26.
* Body split: `prefix_len == 3 * (count + 1)` in 11/11; `body_end - 9` equals
  the end of the last record in 11/11.
* Record length: `(length - 12) % 4 == 0` for every marker-delimited record.
* Marker occurrence: `49 92 24 01` count equals header count in 10/11 models;
  `en` is 4871 vs 5258. The `count-1` claim is retracted.
* Byte order: `24 92 49`, `92 49 24` and `00 92 49 24` occur 0 times in all
  11 bodies; the repeated unit is only `49 92 24 01`.
* Payload pairing: complete 8-byte pairing in de/es/pl; first values drawn
  from the record cell-1 value set 6/6, 14/14, 6/6; second values from the
  cell-2 set 6/6, 12/14, 4/6.
* Prefix: no offset match and no standard CRC/Adler/FNV/Murmur/MD5/SHA
  truncation match against record or prefix values.
* Spatial check: `en` marker starts are distributed across all deciles of the
  record area, ruling out one large marker-free trailing section.
