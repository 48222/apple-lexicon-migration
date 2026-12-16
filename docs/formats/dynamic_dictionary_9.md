# DynamicDictionary-9 — evidence status

Status: LAYOUT and several field **encodings** CONFIRMED against 11 local
samples; some field **meanings** remain inferred/unverified. This document is
kept in sync with `src/apple_keyboard_migration/parsers/dynamic_lexicon.py`;
the authoritative field-by-field investigation is
[metadata_semantics.md](metadata_semantics.md).

## Validated record layout

| Bytes | Interpretation | Status |
|---|---|---|
| 0–19 | ASCII `DynamicDictionary-9` + NUL (20 bytes) | Confirmed |
| 20–23 | Big-endian uint32 | **Entry count (confirmed)**: equals the number of records parsed for all 11 local samples (6, 7, 1, 2, 7, 2, 2, 34, 6, 6, **7252**). Still a consistency check, never a boundary source |
| record prefix | If first byte == `0xC0`: 4 bytes `[c0][flag][b2][b3]`. Otherwise: 2 bytes `[b0][b1]` (b0 range `0x83..0xBF`) | Boundary rule confirmed |
| prefix flag (`prefix[1]`, c0 only) | `0xC0` = dated record (timestamp present); `0x00–0x09` = small flag/level codes | Presence gate **confirmed**; per-value meaning **inferred** |
| count | Variable-length LE integer: 1 byte, or 2 bytes when byte0's high bit is set; value = `(b0 & 0x7F) | (b1 << 7)` | Encoding **confirmed**; meaning **inferred** (cumulative frequency) |
| reserved (3 bytes) | `[00 00][flag]`: first two bytes always zero; flag observed as `0x00` or `0x01` | Prefix zeroes **confirmed**; flag set **confirmed**, meaning **unknown** |
| 4 bytes | Big-endian uint32 timestamp; 0 = absent; read as **Unix seconds** (1970 epoch) → ~2011 for local samples | Parsing + presence **confirmed**; epoch **inferred** (CFAbsoluteTime would give ~2042, rejected). Gated by `prefix[1]==0xC0` (**confirmed**) |
| word | Exact UTF-8 bytes + NUL terminator | Confirmed; strict UTF-8 validated per record |
| word order | — | **Not globally sorted**; monotonicity is an observation only |

Record = `prefix + count + 3 zero bytes + u32BE timestamp + word + NUL`.

The parser is **lossless**: `serialise_dynamic_lexicon(result)` reproduces the
input byte-for-byte for every one of the 11 real lexicons (verified).

## Sample validation matrix

All files parsed by the strict parser (`akm inspect`), fully consumed, header
value == record count:

| Sample | size | header | records | c0-prefix | 2-byte prefix |
|---|---|---|---|---|---|
| de | 132 | 6 | 6 | 6 | 0 |
| en | 138212 | 7252 | 7252 | 6214 | 1038 |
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

## Resolved since the initial notes

* **English parse ambiguity (2026-12-16):** the parser stopped at record 1807
  because a new record used `00 00 01` in the 3-byte reserved field. The exact
  cause was the strict `gap == 00 00 00` check, not a shifted prefix/count or a
  multi-section file. Treating the field as `[00 00][flag]` and allowing flags
  `0x00`/`0x01` yields 7252/7252 records, zero trailing bytes, header count
  7252, and a byte-for-byte round-trip. No additional `DynamicDictionary`
  signature exists in the file. No raw private binary snapshot was available;
  the previous private review export contained 7222 English records, so the
  current file has 30 more.
* **Reserved-field flag (2026-12-16, confirmed observation):** the 3 bytes
  previously described as an always-zero gap are `[00 00][flag]`. In the
  current English file, 7224 records use flag `0x00` and 28 use flag `0x01`;
  the other ten lexicons use only `0x00`. All 28 flag-1 records have a dated
  `c0` prefix and a timestamp in a 20-second window
  (`1313030450..1313030469`, 2011-08-11 Unix). The flag's **meaning** is
  unknown; flags outside `{0x00, 0x01}` fail safely as ambiguous.
  The updated parser consumes all 7252 English records with zero trailing
  bytes and reserialises the 138212-byte file byte-for-byte.
* **Count encoding (confirmed):** variable-length LE integer,
  `value = (b0 & 0x7F) | (b1 << 7)` when byte0's high bit is set. (Previously
  listed as "could be LE-u16 padded or a varint".)
* **Timestamp presence gate (confirmed):** `prefix[1] == 0xC0` on c0 records.
* **`meta.dat` epoch (confirmed):** CFAbsoluteTime (2001-01-01).
* **Lexicon u32 epoch (inferred):** plain **Unix** seconds (1970 epoch),
  producing 2011 for local samples. This is a *different* field from
  `meta.dat`; it is NOT interpreted as CFAbsoluteTime (which would yield 2042).
  The parser exposes `timestamp_unix()` as the primary reading, preserves the
  raw value, and keeps `timestamp_as_cfabsolute()` only to document the
  rejected alternative.

## Unresolved / next experiments

* Per-value meaning of `prefix[1]` in `0x00–0x09`; meaning of `prefix[2..3]`.
* Whether the lexicon timestamp is "first learned", "last used" or "import
  time"; whether the count meaning is typed-vs-accepted and whether it decays.
* Whether a word learned *today* receives a current timestamp or stays
  timestamp-less (needs controlled typing; not done — synthetic typing avoided).
* `dynamic.dat`, `tags.dat` remain unsupported research targets (`meta.dat` and
  `dynamic-counts.dat` are now parsed).

