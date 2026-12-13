# Handoff — dynamic.dat reverse engineering (in progress)

**Saved:** 2026-12-13 · **Repo:** `~/PycharmProjects/apple-lexicon-migration`
**Committed & pushed:** `0156b8c` (branch `main` in sync with `origin/main` → github.com:48222/apple-lexicon-migration).
Working tree clean. Gates: **96 tests pass, ruff check + format clean.**

---

## Copy-paste prompt for next session

> Carry out the dynamic.dat software update. Read `docs/HANDOFF_dynamic_dat.md`
> and `docs/formats/dynamic_dat.md` first. The header-only parser at
> `src/apple_keyboard_migration/parsers/dynamic_dat.py` already works on the
> real models. Next: add `tests/test_dynamic_dat.py`, wire `dynamic.dat` into
> the CLI `inspect` path and classify it as a research target in
> `discovery.py`/`extraction.py`, run pytest + ruff, and commit locally.
> Do NOT attempt a body parser until the grammar is verified against real data;
> keep confirmed / inferred / unknown clearly separated.

---

## What is DONE (committed)

- `src/apple_keyboard_migration/parsers/dynamic_dat.py` — **header-only parser**
  (`parse_dynamic_dat`, `parse_dynamic_dat_file`). Verified on all 12 models:
  bg/da/fi/sv → `empty_model`; is3 nb/ru/pl4 ro8 es9 fr12 nl/de10 it40 en5223.
- `docs/formats/dynamic_dat.md` — evidence table (confirmed / inferred / unknown).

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

**Confirmed relationship:** dynamic entry count > lexicon record count in every
populated model except `en` (5223 < 7222) → context/adaptation entries layered
on words, not a 1:1 word index.

## What is OPEN (do next)

1. Tests for `dynamic_dat.py` (synthetic: valid / empty / bad-magic /
   size-mismatch / count-mismatch).
2. Wire into CLI `inspect` (currently `parsers/language_model.py` stub) and
   classify as `research` in `discovery.py` / `extraction.py` (must NOT block
   vocabulary export).
3. Body grammar still **unverified**: variable-length entries; per-file 11-byte
   body prefix; `49 92 24 01` (= id `0x924924` + flag `0x01`) appears
   `count-1` times in small models (likely a root/sentinel marker). No word-ID
   map, frequencies, weights or n-grams recovered. Do not claim otherwise.

## Rules reminder
- Read AGENTS.md / docs/PROJECT_PLAN.md / docs/PRIVACY.md before acting.
- Real data only; never commit vocabulary, absolute paths or real hex dumps.
  Private outputs stay in `~/KeyboardMigration-private/`.
- Commit locally freely; push only when the operator says so (they approved
  pushing as of this checkpoint — still confirm before future releases).
- Keep confirmed / inferred / unknown explicit in every doc.
