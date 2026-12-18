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

## 2026-12-18 — Gboard target-side personalisation investigation

Read-only device investigation on the HONOR Magic6 Pro (Android 17 / SDK 37)
plus static inspection of the installed Gboard 18.8.4 APK. Full write-up:
[formats/gboard_personalisation.md](formats/gboard_personalisation.md).

* **Confirmed (device)**: Gboard is a non-debuggable, Play-updated system app
  targeting SDK 37. `/data/user/0/com.google.android.inputmethod.latin` is
  `Permission denied` to the ADB shell, `run-as` reports "package not
  debuggable", the external app-data directory does not exist, and Shizuku
  was installed but not running.
* **Confirmed (device)**: a package-scoped `adb backup` produced only a 1.0 KB
  `ANDROID BACKUP` header with no payload; `bu backup` produced 0 bytes. This
  matches Android 12+ `RESTRICT_ADB_BACKUP` for non-debuggable apps targeting
  API 31+.
* **Confirmed (APK)**: `PersonalDictionary.db` has
  `entry(_id, word, shortcut, locale)` plus a Japanese-only `ja-JP_ext
  (_id, pos_tag)` table. There is no frequency, count, timestamp, score or
  weight column.
* **Confirmed (APK)**: the personal-dictionary importer accepts ZIP or plain
  text and maps only `shortcut`, `word`, `language_tag`, `pos_tag`; the
  exporter writes exactly those four fields. Apple counts/scores/n-grams are
  not representable.
* **Confirmed (APK)**: Gboard's `DynamicLm` native user-history model
  supports get/set/increment/iterate n-gram operations and records usage
  statistics and timestamps. It is protobuf-based and app-private; no
  user-facing import/export API was found.
* **Confirmed (APK)**: Gboard's custom `BackupAgent` registers file-backup
  providers `personal_dictionary`, `user_history`, `theme`, `blocklist`,
  `clipboard` and `expression_history`; `user_history` is therefore part of
  the Android backup contract. The `enable_backup_delight5_personalized_data`
  and `enable_hmm_user_history_backup` flags gate the dynamic-LM providers;
  their runtime value was not observable. Backup quota is 5 MiB (25 MiB with
  client-side encryption/D2D).
* **Inferred**: Gboard's Android backup/restore can carry a Gboard-generated
  user-history model between Android devices, but it is not a local file
  format and cannot carry Apple n-grams. Current Google backup state for
  Gboard was 304 state bytes with a pending request; no restore was tested.
* **Confirmed (device/UI)**: the previously imported 7,238 Apple rows are
  present under **All languages** (all rows have empty language and POS
  tags); the enabled English (UK) dictionary reports no personal words. The
  Privacy screen offers **Delete learned words and data** but no export.

## Next experiments

* Controlled typing (see `docs/experiments/controlled_typing.md`) to confirm
  count/timestamp semantics.
* A single iPhone experiment (type an invented word on iOS, check whether it
  appears in `dynamic-lexicon.dat` and *not* in iCloud `.cdt`) to upgrade the
  iCloud inference to confirmed.
* Optional spare-device test of Gboard Auto Backup/restore to see whether the
  flag-gated `user_history` provider actually survives a restore; this would
  test Gboard-to-Gboard transfer only, not Apple import.
