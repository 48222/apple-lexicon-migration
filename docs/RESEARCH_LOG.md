# Research log

Chronological record of findings. Each item is tagged **confirmed** (observed
and independently cross-checked on local samples), **inferred** (strong
evidence, not yet cross-checked with a controlled experiment), **hypothesis**
(plausible, unverified), or **contradicted** (tested and rejected). No real
vocabulary or personal paths are recorded.

## 2026-12-11 — initial local validation

* **Confirmed**: `DynamicDictionary-9` signature is 20 bytes
  (`DynamicDictionary-9\0`).
* **Contradicted**: the earlier fixed `c0c0`+12 / `8385`+10 metadata
  hypotheses. Ten small files parsed, but `es`/`it`/`en` derailed; byte-level
  analysis showed "words" were fragments — the walk was misaligned.
* **Confirmed (layout)**: the record layout `[prefix][count][3 zero bytes]
  [u32 BE timestamp][word][NUL]`, where prefix is 4 bytes if its first byte is
  `0xC0` else 2 bytes, and count is 1 byte (2 bytes when the first byte
  `>= 0x80`). All 11 local lexicons now parse **completely**, with header
  integer == record count (de 6, en 7222, es 6, fr 7, is 1, it 34, nb 2, nl 7,
  pl 2, ro 6, ru 2).
* **Hypothesis**: the 1–2 byte count is a usage counter (values 1..65409).
  Unverified — needs the repeated-usage experiment.
* **Inferred**: the big-endian u32 is a Unix-style timestamp; the 1389
  non-zero values fall in a 10-day 2011 window. Epoch unverified.
* **Confirmed**: prefix byte 1 == `0xC0` correlates with the timestamp being
  present (1389/1395).
* **Confirmed**: words are **not** globally sorted; the initial-segment
  lexicographic observation does not generalise.

## 2026-12-11 — Gboard v2 format

* **Confirmed**: a native Gboard v2 export (HONOR device) has one member
  `dictionary.txt`, UTF-8, LF, no BOM, two comment header lines
  (`# Gboard Dictionary version:2`, `# Gboard Dictionary format:shortcut…`),
  and TSV rows `shortcut\tword\tlanguage_tag\tpos_tag` with empty leading
  fields for shortcut-less words and empty locale/pos.
* **Confirmed**: our writer reproduces the reference byte-for-byte (147/147).
* **Confirmed (local)**: a full export of 7295 raw records → 7238 unique rows
  (57 exact duplicates collapsed) imports cleanly under the format; the ZIP
  word set equals the raw unique set.
* **Hypothesis**: on-device import of the large archive succeeds; not yet
  verified on the device.

## 2026-12-12 — other artefacts

* **Confirmed**: `Spelling/dynamic-counts.dat` is a binary plist mapping
  locale → integer counter plus `total` (28 locales, total 573032, en_US
  566306). It is counters, not vocabulary.
* **Confirmed**: the iCloud `Dictionaries` tree holds `.baseline/…/baseline.zip`
  (members `metadata`, `model`, `gcmodel`, `storeFilenameToData`,
  `storeFilename`), six `mobile~<UUID>` device directories, and `.cdt` change
  records. `baseline.zip` members and one `.cdt` `contents` were decoded
  structurally (no content extracted to the repo).
* **Confirmed**: `.cdt` `contents` is a binary plist with `entityNames`,
  `peerIDs`, `inserted`/`deleted`/`updated`, `transactionNumber`. Observed
  entity name: `UserDictionaryEntry` with `phrase`/`shortcut`/`timestamp`.
* **Confirmed**: `receipt.0.cdt` holds `date`/`kv` only (sync receipts).
* **Inferred**: iCloud dictionary sync contains **synchronised user-dictionary
  (text replacement) entries, not automatic learned vocabulary**, from six
  device peers. No learned-lexicon entity was observed in any peer.
* **Unsupported (not extracted)**: `dynamic.dat`, `meta.dat`, `tags.dat`,
  AppleSpell container, `.baseline` `model`/`gcmodel` semantics.

## Next experiments

* Controlled typing (see `docs/experiments/controlled_typing.md`) to confirm
  count/timestamp semantics.
* A single iPhone experiment (type an invented word on iOS, check whether it
  appears in `dynamic-lexicon.dat` and *not* in iCloud `.cdt`) to upgrade the
  iCloud inference to confirmed.
