# Handoff — dynamic.dat reverse engineering (in progress)

**Date saved:** 2026-12-13 · **Repo:** `~/PycharmProjects/apple-lexicon-migration`
**Last committed:** `ac5437c` (lexicon timestamp epoch fix). **Two untracked files** are the current work (see below). 96 tests pass, ruff clean.

---

## Resume with this

You were investigating **`dynamic.dat`** (the 1.4 MB English language model + small per-locale ones). The task was **only** this format — no Gboard, no other formats.

### What is DONE (confirmed, in the untracked files)

- `src/apple_keyboard_migration/parsers/dynamic_dat.py` — **header-only parser**, working on all 12 models (`parse_dynamic_dat_file`). Verified: bg/da/fi/sv → `empty_model`; others → `header_parsed` with counts is3 nb/ru/pl4 ro8 es9 fr12 nl/de10 it40 **en5223**.
- `docs/formats/dynamic_dat.md` — evidence write-up.

**Confirmed 24-byte header (LE):**
| off | meaning |
|---|---|
| 0 | magic `04 81 ab ad` |
| 4 | version `0x40080500` |
| 8 | constant `0x00200000` |
| 12 | file size (= len) |
| 16 | entry count |
| 20 | duplicate of count |
| 24 | body — **unparsed** |

**Confirmed relationship:** dynamic entry count > lexicon record count in every populated model except `en` (5223 < 7222) → model holds adapted/context entries, not a 1:1 word index.

### What is NOT done / open

- **Body grammar unverified.** Entries are variable-length (bodies not divisible by 7/8/9; uniform-grammar brute force fails on `en`). Observations only: per-file 11-byte body prefix; `49 92 24 01` (= id `0x924924` + flag `0x01`) appears `count-1` times in small models → likely a root/sentinel marker. No word-ID→lexicon mapping, no frequencies/weights/n-grams recovered.
- No tests written yet for `dynamic_dat.py`; it is not wired into `discovery.py`, `extraction.py`, or `cli.py` inspect yet (still classified as a research target).

---

## Next update steps (quick checklist)

1. `cd ~/PycharmProjects/apple-lexicon-migration && source .venv/bin/activate` (or use `.venv/bin/...`).
2. Add tests: `tests/test_dynamic_dat.py` (synthetic header: valid/empty/bad-magic/size-mismatch/count-mismatch).
3. Wire into CLI `inspect` for `dynamic.dat` (currently `parsers/language_model.py` stub) and classify in `discovery.py`/`extraction.py` as `research` (does NOT block export).
4. Run: `.venv/bin/python -m pytest -q` and `.venv/bin/ruff check src tests && .venv/bin/ruff format --check src tests`.
5. Commit both untracked files + tests + wiring, e.g. `docs: dynamic.dat header findings + header-only parser`.
6. **Do NOT** implement a body parser until the grammar is verified against real data. Follow the rules: no carved parsing as "verified", preserve originals, no synthetic typing.

## Rules reminder
- Read AGENTS.md / docs/PROJECT_PLAN.md / PRIVACY.md before acting.
- Real data only; never commit vocabulary, paths, or real hex dumps. Private outputs live in `~/KeyboardMigration-private/`.
- Commit locally only; **never push/publish without explicit operator approval**.
- Distinguish confirmed / inferred / unknown in all docs.
