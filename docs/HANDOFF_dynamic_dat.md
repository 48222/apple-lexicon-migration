# Handoff — dynamic.dat (header stage complete, body still open)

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

## OPEN (next research)

1. Verify body grammar against real data before implementing anything.
2. Resolve the per-file 11-byte body prefix and variable-length entry shape.
3. Investigate `49 92 24 01` (`id 0x924924` + flag `0x01`) as a possible
   root/sentinel marker (`count-1` occurrences in small models).
4. Establish any word-ID mapping to `dynamic-lexicon` records, frequencies,
   weights or n-grams. None are recovered today.

## Rules reminder

- Read `AGENTS.md`, `docs/PROJECT_PLAN.md`, `docs/PRIVACY.md` before acting.
- Original files are read-only; no elevation, backup, iCloud or external
  services. Never commit vocabulary, absolute paths or real hex dumps.
- Keep confirmed / inferred / unknown explicit in every doc.
- Commit locally freely; push only when the operator explicitly approves.
