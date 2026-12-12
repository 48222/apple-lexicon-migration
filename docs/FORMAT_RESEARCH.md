# Initial reverse-engineering notes

> **Update 2026-12-11:** the DynamicDictionary-9 record-layout hypotheses
> below were contradicted by local validation and replaced by the validated
> layout in [formats/dynamic_dictionary_9.md](formats/dynamic_dictionary_9.md).
> The experiment protocol in this document remains the required procedure for
> confirming field semantics.

Status: preliminary observations from one local Mac sample; no full source binary supplied to the planning agent. All real word content and raw record dumps have been omitted from this public-ready draft. The observations below are not a general format specification.

## DynamicDictionary-9

Observed signature: ASCII `DynamicDictionary-9` followed by NUL (20 bytes). Bytes 20–23, interpreted as a big-endian integer, equal 7222 in the initial sample. **Hypothesis:** entry count. Do not assume this until a full parse and controlled before/after experiments confirm it. The sample size is 137659 bytes. The first candidate record starts at offset 24.

Common observed layout: a 12-byte metadata prefix beginning `c0 c0`, then UTF-8-looking word bytes followed by NUL. An alternative prefix beginning `83 85` has an observed 10-byte metadata region. Both sizes are inferred from known token offsets; other variants may exist. The word order appeared lexicographic in the initial segment. Do not assume universal collation or encoding without validation.

A 4-byte little-endian field within the common 12-byte metadata (offset 4) has small integer values in observed records. A frequency/counter interpretation is **unverified**. Do not interpret this same field using the same offsets in shorter records; variant layout is not known. Another 4-byte field at common offset 8 is unknown. First four bytes also unknown (the first two may act as flags or a marker). No timestamps, confidence weights or language IDs are confirmed.

The earlier ad hoc parser was only for the English file and guessed header sizes and counter validity; those guesses may reject legitimate records, and matching a guessed entry count alone cannot establish correctness. Implement a strict bounds-checked parser, explicitly mark supported record variants, and stop on ambiguity. Do not scan forward and silently skip bytes in verified mode. If research requires a bounded candidate search or backtracking, report the ambiguity and keep results separate from verified exports. Printable runs can contain adjacent binary bytes and are not dependable record boundaries.

## Other artefacts

The initial Mac contained language-specific dynamic directories and an English model around 1.4 MB. Two multilingual model files were 24 bytes each (likely empty/minimal, not proven). LocalDictionary was empty. The iCloud baseline ZIP listed members `metadata`, `model`, `gcmodel`, `storeFilenameToData` and `storeFilename`. This proves the archive exists, not that it contains learned words or syncs prediction models. Some spelling files were inaccessible under normal permissions.

## Controlled experiment protocol

1. Record `sw_vers`, model directory names, application/keyboard settings and Gboard version where relevant; retain only non-identifying details in public reports. Snapshot files locally and compute private hashes.
2. Prefer a separate macOS test account or spare device. Type invented marker terms such as `zavonex`, `morlavik`, `Xylotest42` in a local application with predictions enabled, using known repeat counts. Separately test an explicitly learned spelling, a rejected correction and a text replacement. Avoid real messages or credentials. Allow normal OS writes; do not force or modify language-model files.
3. Snapshot again and compare lengths, signatures, header integer, variant markers, candidate record boundaries, nearby fields and changes. Repeat to separate counters from flags, recency, saturation and unrelated changes. Test Unicode, multiple enabled languages, punctuation, case and duplicate terms.
4. Test iCloud origin separately: on a spare/test device or with explicit consent, create an invented iPhone-only learned token and an invented text replacement, then check whether either appears on the Mac after normal sync. Record conditions and time elapsed; absence in one experiment is not proof of no sync. Never assume Mac vocabulary equals a decade of iPhone history.
5. Investigate language model files via structure, endianness, identifiers, offset tables, compression signatures and controlled token/context changes. Establish whether words or IDs are present and whether cross-file relationships exist. Do not claim n-gram recovery without an independently verified mapping.
6. Inspect iCloud archive member sizes, signatures, plist/SQLite types and deltas in private; use safe bounded reads, no extraction of arbitrary paths or unsafe deserialisation. Establish transaction and merge semantics before reconstructing a dictionary. Do not write into the iCloud directory.
7. For every format maintain a versioned evidence table (observed / hypothesis / validated / contradicted), byte layout, synthetic fixture, known limitations and compatible OS versions.

## Publication rule

Only synthetic fixtures and sanitised structural observations belong in git. A lexicon can reveal names, private terms and other sensitive text even if passwords are normally excluded from keyboard learning. Do not publish real hex dumps, vocabulary, source paths or hashes tied to a personal sample. Use local diagnostics to return counts and structural results instead.
