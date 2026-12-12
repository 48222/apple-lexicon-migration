# Local validation — 2026-12-11 (sanitised)

Deterministic local analysis of the owner-provided macOS keyboard data.
Structural results only: counts, sizes, offsets, field-value ranges. No
words, hex dumps, hashes or identifying paths are recorded here.

## Environment

* macOS 26.7.3 (build 25G342), Apple Silicon.
* Data analysed read-only; originals untouched; no elevation.

## DynamicDictionary-9

Eleven `*-dynamic.lm/dynamic-lexicon.dat` files were parsed with the strict
parser. Every file was fully consumed (0 trailing bytes, 0 issues) and the
header integer matched the record count exactly:

de 6, en 7222, es 6, fr 7, is 1, it 34, nb 2, nl 7, pl 2, ro 6, ru 2.

Record layout established (see docs/formats/dynamic_dictionary_9.md):

    [prefix][count][3 zero bytes][u32 BE timestamp][word][NUL]

* prefix: 4 bytes when first byte is 0xC0 (6232 of 7295 records across all
  files), else 2 bytes with first byte in 0x83..0xBF.
* count: 1 byte normally, 2 bytes when the first byte >= 0x80. Observed
  decoded range 1..65409 (interpretation unverified).
* timestamp: 1389 of 7295 records have a non-zero value; they decode as
  Unix-like seconds in a 10-day window (min 2011-07-31T05:14:40Z, max
  2011-08-10T12:25:40Z). byte1 == 0xC0 in c0-records correlates with
  presence (1389/1395).
* Word lengths: 1..43 bytes (UTF-8); 2 of 7295 records contain non-ASCII.

## Other sources

* `KeyboardServices/TextReplacements.db`: SQLite, schema recognised, zero
  text-replacement rows.
* `Spelling/LocalDictionary`: present but empty.
* iCloud baseline ZIP under `Mobile Documents/com~apple~TextInput/Dictionaries`:
  not present on this machine.
* 28 files (per-language `dynamic.dat`, `meta.dat`, `tags.dat`, spelling
  `dynamic-counts.dat`) remain unsupported research targets; they fail safely
  and do not affect the vocabulary exporters.

## Conclusion

The DynamicDictionary-9 boundary hypotheses from the initial notes
(`c0c0`/`8385` fixed 12/10-byte metadata) were contradicted and replaced by
the validated layout above. Field semantics (prefix bytes, count encoding,
timestamp epoch) remain unverified pending controlled before/after
experiments.
