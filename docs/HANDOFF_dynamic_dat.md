# Handoff — dynamic.dat (body structurally mapped, semantics still open)

**Updated:** 2026-12-17 · **Repo:** `~/PycharmProjects/apple-lexicon-migration`
**Branch:** `main` · working tree committed locally after this stage.

---

## Copy-paste prompt for next session

> Continue `dynamic.dat` research. Read `docs/HANDOFF_dynamic_dat.md`,
> `docs/formats/dynamic_dat.md` and
> `docs/formats/apple_native_implementation.md` first. The strict header parser is wired into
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

## DONE (2026-12-17 native implementation investigation)

Read `docs/formats/apple_native_implementation.md` for evidence and limitations.
Confirmed:

- `LanguageModeling.framework` owns dynamic model state and token IDs;
  `Lexicon.framework` owns `LXLexicon` serialization; `KeyboardServices`
  manages `dynamic.dat` path/size/date; `TextInputCore` integrates the
  dictionaries.
- Native LM token IDs are 32-bit; the dynamic range is high-bit marked
  (`0x80000000`). `TITokenID` is two 32-bit fields. The 16-bit prefix value is
  therefore not an LM token ID.
- Montreal conversion maps 32-bit token IDs to 32-bit Montreal IDs;
  `LMCreateMontrealIDsFromLMTokenIDSequence` does not generate the prefix.
- `LMVocabularyGetClassForTokenID` is a map/table lookup; no 16-bit vocabulary
  ID/hash generator is exported.
- `LXLexiconWrite`/`LXLexiconSerializedSize` are virtual-dispatch wrappers;
  token IDs are stored/read as 32-bit in `LXEntry`.
- The installed bundle metadata maps resource `dynamic` (Type 3) to
  `dynamic.dat`, `dynamic-lexicon` (Type 36) to `dynamic-lexicon.dat`, `tags`
  (8) and `meta` (9). This is consistent across 25/27 local bundles.
- Internal classes `LM::DynamicData`, `LM::DynamicLanguageModel`,
  `LM::DynamicLanguageModelMetadata`, `LM::DynamicLexiconImpl` and
  `LM::LegacyDynamicLexicon`, plus the `DynamicData` resource key and
  "dynamic resource serialization failed" error strings, identify the
  serialization layer. Exact `dynamic.dat` grammar remains unresolved.
- No native `0xC0` class constant or symbol was found. Data-level density
  suggests `0xC0` is allocated/range-local rather than hash-like, but that is
  not confirmed natively.
- No Apple binary or disassembly was committed; no private API was invoked in
  that binary-analysis stage.

## DONE (2026-12-17 dump/load API validation)

Read `docs/formats/lm_dump_api.md`. Confirmed against a private model copy:

- `LMLanguageModelCreate(CFDictionaryRef)` is a single-argument factory;
  `locale` is required and `customDynamicResourceDirectory` selects the parent
  directory containing `<locale>-dynamic.lm`.
- A private model copy loads independently of the keyboard; the returned
  bundle path was verified to stay inside the private parent.
- `LMLanguageModelCopyDynamicModelBundlePath` returns an owned `CFStringRef`.
- `LMLanguageModelCreateStringForTokenID(model, uint32_t)` returns an owned
  `CFStringRef`.
- `LMLanguageModelDumpDynamicData(model, CFURLRef directory, NULL)` writes
  `lexicon.plist`, `model.txt`, `tags.plist` and `cache.txt`. The directory
  argument must be a file `CFURLRef`; strings and non-null third arguments were
  rejected after isolated crashes and are not used.
- No reset, flush or prune API was called.
- The dump exposes:
  * 7,254 lexicon entries keyed by actual words/phrases;
  * per-entry `ID`, `flags`, `penaltyCount`, `timestamp`, `usageCount`;
  * 165,472 weighted n-gram lines with 1–5 tokens;
  * only an empty `Recipients` tag dictionary in this snapshot.
- All 7,254 token IDs resolved through
  `LMLanguageModelCreateStringForTokenID` and matched their plist keys exactly.
- `tools/lm_dump_probe.py` is the aggregate-only local utility. Raw outputs
  were deleted after aggregate review and never entered the repository.

## DONE (2026-12-17 11-model extraction validation)

Read `docs/formats/native_extraction_validation.md`. Confirmed:

- All 11 populated models loaded and dumped successfully from private copies.
- Native and binary lexicon counts and word sets matched exactly in 11/11.
- 7,327/7,327 token IDs resolved to their native lexicon keys exactly.
- 165,660 n-grams were extracted; token counts 0–5 and class values 0/64/128
  were preserved without interpretation.
- Native usage counts matched the binary count field except for 159 English
  entries.
- Native `flags` were all 0 and do not reproduce the binary reserved flags
  (28 English records have flag 1).
- Native timestamps are present for all entries but are not interchangeable
  with the binary timestamp representation.
- A complete private JSONL extraction (`vocabulary.jsonl`, `ngrams.jsonl`,
  `summary.json`, `schema.json`) was written outside the repository. Raw model
  copies and raw dumps were deleted after verification.
- No native-only or binary-only vocabulary was found.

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
   Native evidence now also rejects equality with LM token IDs (32-bit,
   high-bit dynamic range), Montreal IDs (32-bit conversion) and
   `LMLexiconCursorHash` (64-bit path hash). Still unresolved: individual
   `u16 value → lexicon record` mapping and the sentinel meaning.
3. Decode the two 4-byte record cells and the 8-byte payload pairs; establish
   whether they are hash-map entries, trie edges, or n-gram context links.
4. ~~Resolve the `en` lexicon parser ambiguity.~~ **Done 2026-12-16:** the
   reserved field is `[00 00][flag]`; `en` now parses all 7254 records and
   reserialises byte-for-byte.
5. No on-disk body parser until these are verified. The separate native dump
   API now exposes token IDs, vocabulary, counts, weights and n-grams from a
   loaded private model; that does not decode the `dynamic.dat` body grammar.
6. Native implementation follow-up: recover the concrete `LexiconImpl` and
   `LM::DynamicData` serializer boundaries without publishing Apple code.
   Determine whether `TITokenID`'s two 32-bit fields relate to the 24-bit
   prefix values, and test the allocated-ID interpretation of `0xC0` against
   insertion order and dynamic token-ID limits using aggregate-only output.
7. Resolve the opaque third argument of `LMLanguageModelDumpDynamicData`.
   Only `NULL` is validated; do not call non-null variants until their type is
   proven from the implementation.

## Rules reminder

- Read `AGENTS.md`, `docs/PROJECT_PLAN.md`, `docs/PRIVACY.md` before acting.
- Original files are read-only; no elevation, backup, iCloud or external
  services. Never commit vocabulary, absolute paths or real hex dumps.
- Keep confirmed / inferred / unknown explicit in every doc.
- Commit locally freely; push only when the operator explicitly approves.
