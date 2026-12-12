# DynamicDictionary-9 — evidence status

Status: LAYOUT VALIDATED against 11 local samples; field semantics largely
UNVERIFIED. Nothing here is a proven specification.

## Validated record layout

| Bytes | Interpretation | Status |
|---|---|---|
| 0–19 | ASCII `DynamicDictionary-9` + NUL (20 bytes) | Confirmed in all local samples |
| 20–23 | Big-endian uint32 | **Entry count (validated)**: equals the number of records parsed for all 11 local samples (6, 7, 1, 2, 7, 2, 2, 34, 6, 6, **7222**). The parser still treats it as a consistency check, never as a boundary source |
| record prefix | If first byte == `0xC0`: 4 bytes `[c0][b1][b2][b3]`. Otherwise: 2 bytes `[b0][b1]` (observed b0 range `0x83..0xBF`) | Boundary rule validated (full consumption of every sample). Prefix field semantics **unknown** |
| count | 1 byte, or 2 bytes when the first byte has its high bit set (`>= 0x80`) | Boundary rule validated. Numeric interpretation **unverified**: could be LE-u16 padded (e.g. `80 e0` → 0xE080) or a 7-bit-continuation varint (→ 0x7000). Frequency/counter hypothesis only |
| 3 bytes | Always zero in every validated record | Confirmed as zeros; meaning **unknown** (possibly high bytes of a wider count) |
| 4 bytes | Big-endian uint32; 0 = absent | Non-zero values decode as Unix-like seconds within a narrow window (local samples: 2011-07-31 to 2011-08-10). Epoch **unverified**. `b1 == 0xC0` in c0-prefixed records correlates with presence (1395/1401) |
| word | Exact UTF-8 bytes + NUL terminator | Confirmed; strict UTF-8 validated per record |
| word order | — | **Not globally sorted** in validated samples. The earlier "lexicographic initial segment" observation does not generalise; the parser reports monotonicity as an observation only |

Record = `prefix + count + 3 zero bytes + u32BE timestamp + word + NUL`.

## Sample validation matrix

All files parsed by the strict parser (`akm inspect`), fully consumed, header
value == record count:

| Sample | size | header | records | c0-prefix | 2-byte prefix |
|---|---|---|---|---|---|
| de | 132 | 6 | 6 | 6 | 0 |
| en | 137659 | 7222 | 7222 | 6184 | 1038 |
| es | 112 | 6 | 6 | 1 | 5 |
| fr | 139 | 7 | 7 | 7 | 0 |
| is | 41 | 1 | 1 | 1 | 0 |
| it | 543 | 34 | 34 | 15 | 19 |
| nb | 54 | 2 | 2 | 2 | 0 |
| nl | 145 | 7 | 7 | 7 | 0 |
| pl | 58 | 2 | 2 | 2 | 0 |
| ro | 120 | 6 | 6 | 5 | 1 |
| ru | 56 | 2 | 2 | 2 | 0 |

## How the boundaries were resolved

The earlier hypothesis (`c0c0` + 12-byte metadata / `8385` + 10-byte
metadata, lexicographic order) was **contradicted** by local evidence:

1. Ten small files parse completely under `[c0][u8][u8][u8][u32][u32]`, but
   es/it start with `0x98`/`0x86` and `en` derailed after 15 records.
2. The fixed 12/10-byte framing misread `en`; byte-level analysis showed the
   first records' "words" were fragments (`0.7s`, `1000mb`, `100B`), proving
   the walk was misaligned.
3. Re-derivation from fully-validated small files established: prefix (4/2
   bytes by first byte), count (1 byte, high bit = one extra byte), three
   zero bytes, u32 BE timestamp, word + NUL.
4. A full walk of every file then consumed all bytes with zero anomalies and
   header == record count for all 11 samples. This is the bounded-candidate
   search protocol from the research notes: boundaries were resolved before
   success was declared.

No words, hex dumps or personal paths from these samples are published.

## Unresolved / next experiments

* Semantics of the prefix bytes (`b0..b3` / `b0 b1`).
* Numeric semantics of the 1–2 byte count and of the timestamp epoch.
* Meaning of the three zero bytes.
* Controlled before/after experiments (type invented marker words, re-snapshot,
  diff) to confirm which field is a usage counter and whether the timestamp
  field updates — see the experiment protocol in FORMAT_RESEARCH.md.
* `dynamic.dat`, `meta.dat`, `tags.dat`, `dynamic-counts.dat` remain
  unsupported research targets.
