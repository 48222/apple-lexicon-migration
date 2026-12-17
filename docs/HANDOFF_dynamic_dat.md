# Handoff — dynamic.dat (body structurally mapped, semantics still open)

**Updated:** 2026-12-16 · **Repo:** `~/PycharmProjects/apple-lexicon-migration`
**Branch:** `main` · working tree committed locally after this stage.

---

## Copy-paste prompt for next session

> Continue `dynamic.dat` research. Read `docs/HANDOFF_dynamic_dat.md` and
> `docs/formats/dynamic_dat.md` first. The strict header parser is wired into
> `discover`/`inspect` and covered by synthetic tests; `dynamic.dat` is a
> research target that must never block vocabulary export. Do **not** write a
> body parser until the grammar is verified against real data. Keep confirmed /
> inferred / unknown findings separated, never commit real vocabulary or paths,
> and use invented fixtures only.

---

## DONE (committed)

- `src/apple_keyboard_migration/parsers/dynamic_dat.py` — header-only parser
  (`parse_dynamic_dat`, `parse_dynamic_dat_file`). Strictly validates the
  24-byte header and explicitly reports `body_parsed: false`.
- `formats.py` recognises the `dynamic-dat` signature (magic `04 81 ab ad`);
  discovery reports it as a research target; CLI `inspect` summarises its
  header; `extraction.py` skips it as `research` without blocking export.
- `fixtures.build_dynamic_dat` plus `tests/test_dynamic_dat.py` cover valid,
  empty, short, bad-magic, size-mismatch, count-mismatch, bad-version/constant,
  inaccessible and no-body-leak cases.
- Re-validated on 26 local models: 15 `empty_model`, 11 `header_parsed`,
  0 invalid; declared size and duplicate-count fields agree 26/26.

**Confirmed 24-byte header (little-endian):**

| off | meaning |
|---|---|
| 0 | magic `04 81 ab ad` |
| 4 | version `0x40080500` |
| 8 | constant `0x00200000` |
| 12 | file size (== len) |
| 16 | entry count |
| 20 | duplicate of count |
| 24 | body — **unparsed** |

## DONE (2026-12-16 body investigation)

Read `docs/formats/dynamic_dat.md` for the full evidence tables. Confirmed:

- Body = `3 × (count + 1)`-byte prefix + record area + 9-byte trailer (11/11).
- Every marker-delimited record has length `12 + 4k`; first marker is exactly
  at `prefix_len`.
- `49 92 24 01` occurs once per record (header count) in 10/11 models. It is
  **not** the byte encoding of `0x924924` and not a separator. `en` has 4873
  markers vs 5260 count.
- Records contain three 4-byte cells; trailing cells group into 8-byte pairs.
  In de/es/pl, first pair values lie in the record cell-1 value set and second
  values in the cell-2 set.
- Trailer length is 9; its last three bytes are zero in 11/11.
- No prefix-offset or standard-hash relationship was found.

## OPEN (next research)

1. The 387 discrepancy is **not yet a located record set**. Current evidence:
   `count == prefix_cells - 1` in 11/11 models; all 1193 extra `0x49` cells in
   `en` lie inside marked payloads, and no alternative start rule matches 387.
   Best-supported interpretation: the header count is an index-entry count;
   the 387 identities remain unresolved. See the count-discrepancy section in
   `docs/formats/dynamic_dat.md`.
2. Prefix cells are structurally characterised: `3 × (count+1)` bytes =
   unique `[u16 value][u8 code]` entries plus one small sentinel. Little-endian
   byte order is confirmed against body values; order is unsorted and not
   `hash mod n`. **Confirmed 2026-12-17:** prefix code populations match
   DynamicDictionary-9 record flag populations exactly for every non-zero class
   in the ten small models, and use the same alphabet at ~72.5% class coverage
   in `en`. Rejected as individual mappings: lexicon ordinals, offsets, counts,
   timestamps, lengths and exact standard word hashes. The `0xC0` Adler-like
   overlap is collision-ambiguous (191 unique vs 580 ambiguous matches).
   Still unresolved: individual `u16 value → lexicon record` mapping and the
   sentinel meaning.
3. Decode the two 4-byte record cells and the 8-byte payload pairs; establish
   whether they are hash-map entries, trie edges, or n-gram context links.
4. ~~Resolve the `en` lexicon parser ambiguity.~~ **Done 2026-12-16:** the
   reserved field is `[00 00][flag]`; `en` now parses all 7254 records and
   reserialises byte-for-byte.
5. No body parser until these are verified. No word/ID mapping, frequencies,
   weights or n-grams are recovered today.

## Rules reminder

- Read `AGENTS.md`, `docs/PROJECT_PLAN.md`, `docs/PRIVACY.md` before acting.
- Original files are read-only; no elevation, backup, iCloud or external
  services. Never commit vocabulary, absolute paths or real hex dumps.
- Keep confirmed / inferred / unknown explicit in every doc.
- Commit locally freely; push only when the operator explicitly approves.
