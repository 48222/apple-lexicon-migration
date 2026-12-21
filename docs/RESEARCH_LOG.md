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

## 2026-12-18 — HeliBoard and FUTO Keyboard destination assessment

Source-level inspection only; no app installed, no device modified, no
exporter implemented. Full write-up:
[formats/heliboard_futo_dictionaries.md](formats/heliboard_futo_dictionaries.md).

* **Confirmed (HeliBoard source)**: the dictionary file picker accepts a
  `.combined` wordlist directly, converts it on-device to AOSP v2 `.dict`, and
  supports `word=...,f=0..255` plus `bigram=...,f=...` (stored as a 4-bit
  delta). It also accepts gzip `.combined`, XML and valid binary `.dict`.
* **Confirmed (HeliBoard source)**: multiple dictionary types can coexist per
  locale (`main`, `emoji`, add-on types); same-type user dictionaries replace
  the internal dictionary. All collections currently use weight `1.0`; there
  is no per-dictionary weight UI.
* **Confirmed (HeliBoard source)**: custom dictionaries are bigram-only.
  `CombinedInputOutput` has a partial `ngram=` branch that collapses to one
  previous word, and `Ver4DictEncoder` has an explicit “TODO: Support ngram”.
* **Confirmed (HeliBoard source)**: the Android personal dictionary carries
  word, shortcut, locale and weight 0–255 (scaled 250→160 internally), but
  there is no general bulk text import for it.
* **Confirmed (FUTO source)**: the resource importer accepts compiled `.dict`
  files only and explicitly rejects `.combined`/gzip wordlists with a message
  telling the user to compile externally with `dicttool`. A custom main
  dictionary replaces the built-in main dictionary for that locale; it is not
  additive.
* **Confirmed (FUTO source)**: FUTO ships `tools/dicttool` (Java host
  `makedict`, v2/v4 output) and `native/dicttoolkit`; the native `makedict`
  executor is currently a “not implemented yet” stub, so the Java tool is the
  practical compiler.
* **Confirmed (FUTO source)**: FUTO's settings backup is a ZIP containing
  `userdictionary.json` (`word`, `frequency`, `locale`, `appId`, `shortcut`),
  `ext/*.dict`, `userdict/` user-history files and transformer models. Restore
  is destructive, but it is a local bulk route for weighted personal-dictionary
  entries and internal user-history snapshots.
* **Confirmed (both sources)**: custom dictionaries expose only unigrams and
  bigrams. Internal user-history dictionaries support up to 4-grams
  (`MAX_PREV_WORD_COUNT_FOR_N_GRAM = 3`); no public importer writes higher-order
  contexts.
* **Confirmed (Apple data)**: 28,970 of 165,660 n-grams are bigrams; 130,327
  are 3- to 5-grams. 23,443 bigrams have both words in the recovered
  vocabulary; 2,018 first words and 3,653 second words are missing. Four words
  contain commas and 13,569 n-grams contain commas, which the unescaped
  combined format cannot represent.
* **Recommendation**: HeliBoard is the most promising immediate destination
  because it directly accepts a weighted combined wordlist and multiple
  dictionary types without root or compilation. FUTO is the stronger
  long-term research target because its settings backup can carry weighted
  personal-dictionary data and internal user-history snapshots, but its normal
  dictionary import is narrower and its model/history formats are internal.

## 2026-12-18 — HeliBoard production exporter and real-data validation

Implemented `akm export-heliboard` and `akm validate-heliboard`; generated a
private production export from the complete 11-model native extraction. Full
method and counts: [formats/heliboard_export.md](formats/heliboard_export.md).

* **Confirmed (real data)**: 7,323 of 7,327 native vocabulary records were
  exportable. The four losses contain commas, which the combined grammar
  cannot escape; they are listed in `quarantine.jsonl`.
* **Confirmed (real data)**: 46 unique n-gram tokens absent from the personal
  vocabulary were added as `f=1` support words, retaining 4,155 bigrams that
  would otherwise have been lost.
* **Confirmed (real data)**: 27,126 of 28,970 bigram rows were exported after
  collapsing 692 exact duplicates. 1,152 bigrams were quarantined (1,120
  comma-token, 32 equals-token); 130,327 higher-order n-grams, 6,362 unigram
  n-grams and 1 empty n-gram remain only in the original dataset.
* **Confirmed (real data)**: the weight mapping is a monotonic log-count rank
  from native usage counts into HeliBoard `f=1..255`, not Apple probability.
  Bigram scores are log-rank mapped and then further quantised by HeliBoard's
  4-bit bigram delta.
* **Validated**: all 11 generated combined dictionaries passed the strict
  in-package parser; all 11 compiled successfully with compatible upstream
  `dicttool_aosp.jar`; all 11 compiled headers matched
  `apple_personal:<locale>` and the expected locale. `akm validate-heliboard`
  re-validated the whole directory with no issues.
* **Confirmed (integrity)**: the source extraction was not modified;
  `vocabulary.jsonl` remains 7,327 lines and `ngrams.jsonl` remains 165,660
  lines. Their hashes match the manifest’s source hashes.
* **Not performed**: device import into HeliBoard. The `.dict` files are
  compiled and validated but have not yet been imported on the phone.

## 2026-12-18 — HeliBoard device import and binary retention

Read-only device diagnostics plus a compatible AOSP v2 binary audit. Full
write-up:
[experiments/heliboard-device-import-2026-12-18.md](experiments/heliboard-device-import-2026-12-18.md).

* **Confirmed (device/UI)**: the operator imported `apple_personal_en.dict`
  into HeliBoard 4.2 on the HONOR device and observed imported vocabulary in
  suggestions. HeliBoard’s Dictionaries UI lists `apple_personal` as an add-on
  dictionary for English (UK), with the standard internal main dictionary
  still present.
* **Confirmed (device/UI)**: HeliBoard is the active IME; Text correction
  shows Show correction suggestions, Personalised suggestions and Next-word
  suggestions all checked.
* **Confirmed (binary audit)**: across all 11 locales, all 7,369 exported
  words and all 7,369 word weights are present exactly; all 27,126 exported
  bigram associations are present with 0 missing or extra pairs and 0 missing
  targets.
* **Confirmed (binary audit)**: with the target-unigram reference, 241 of
  27,126 bigram weights reconstruct exactly. Mean absolute error is 107.779,
  maximum 250, and 26,727 bigrams store a zero 4-bit delta. Associations
  survive; bigram weight strength does not.
* **Not verified**: actual bigram prediction influence/ranking. This would
  require controlled typing, which was excluded. The device-observed
  suggestion behaviour confirms unigram effectiveness, not bigram
  effectiveness.
* **Access limitation**: HeliBoard is non-debuggable and its private data
  directory is denied to the ADB shell, so the on-device copy could not be
  hashed; import recognition was established through HeliBoard’s UI.

## 2026-12-18 — HeliBoard bigram formula correction and optimisation

Full write-up:
[experiments/heliboard-bigram-optimisation-2026-12-18.md](experiments/heliboard-bigram-optimisation-2026-12-18.md).

* **Confirmed (compiler/decoder/native)**: the AOSP v2 4-bit bigram delta is
  relative to the **target** word’s unigram weight, not the source word.
  `Ver2DictEncoder.writeBigrams` passes `target.getProbability()` into
  `makeBigramFlags`; native `ProbabilityUtils::computeProbabilityForBigram`
  reconstructs with the target unigram. The earlier audit used the source
  weight and is corrected.
* **Corrected audit**: the existing export still contains 7,369/7,369 words
  and weights and 27,126/27,126 bigram associations. Exact reconstructed
  bigram weights are 241/27,126 (not 139), mean absolute error 107.779 (not
  115.418), maximum 250; zero-delta remains 26,727.
* **Confirmed (cause of zero deltas)**: 23,330 existing bigrams had a requested
  f at or below the target unigram; another 3,375 fell inside the first
  target-relative quantization bucket. Both conversion and format contribute.
* **Implemented**: `--bigram-mapping context-rank` with rank exponent 0.26.
  For each source context, targets are ranked by raw Apple score; the chosen
  delta minimises the distance to a rank-percentile target after accounting
  for the target unigram.
* **Measured improvement (real data, all locales)**: pairwise within-context
  ranking accuracy 0.614893 → 0.961614; top-1 context match 898/2,374 →
  1,924/2,374; zero-delta 26,727 → 5,315; ties 28,613 → 15,568. Word and
  association retention are unchanged at 7,369 words and 27,126 bigrams.
* **Trade-off**: absolute error against the original exported f rises from
  107.779 to 193.638, because the new f values encode target-relative rank
  rather than remain close to the old global values.
* **Generated**: a separate `apple_personal_opt` export at
  `~/KeyboardMigration-private/heliboard-optimised/`; the existing
  `~/KeyboardMigration-private/heliboard/` export and device installation
  were not modified. All 11 locales passed strict parsing, dicttool
  compilation and header validation.
* **Not verified**: device import or prediction effectiveness of the optimised
  dictionary. No phone changes were made.

## 2026-12-18 — Optimised HeliBoard dictionary device verification

* **Confirmed (device/UI)**: after importing `apple_personal_opt_en.dict`,
  HeliBoard 4.2 lists English (UK) as **Internal main dictionary,
  apple_personal_opt**. The English detail screen lists the standard
  **Internal main dictionary** and, under **Add-on dictionaries**, only
  **apple_personal_opt**. The original `apple_personal` entry is no longer
  listed or active on the device.
* **Confirmed (device/UI)**: the optimised dictionary is additive
  (`apple_personal_opt`, not `main`), so the standard English dictionary
  remains enabled alongside it.
* **Checked (logcat)**: a read-only scan of 12,414 available main/system/crash
  log lines found no HeliBoard, BinaryDictionary, dictionary-factory,
  `apple_personal`, load-failure or AndroidRuntime entries. The crash buffer
  contained only an unrelated older `com.huckleberry_labs.app` crash from
  2026-12-10.
* **Not verified**: private on-device file hash or actual bigram prediction
  effectiveness; the app is non-debuggable and controlled typing was excluded.
* **Unaffected**: the original local export at
  `~/KeyboardMigration-private/heliboard/` and the optimised export at
  `~/KeyboardMigration-private/heliboard-optimised/` were not modified by the
  verification.

## 2026-12-18 — FUTO user-history format and backup assessment

Source-level inspection only; no FUTO installation, backup restore, exporter or
phone change. Full write-up:
[formats/futo_user_history.md](formats/futo_user_history.md).

* **Confirmed (source)**: FUTO user history is a v4 binary dictionary stored as
  `files/UserHistoryDictionary.<locale>.dict/` with `.header` and `.body`
  files. The header forces `USES_FORGETTING_CURVE=1` and
  `HAS_HISTORICAL_INFO=1`.
* **Confirmed (source)**: v4 supports unigram through quadgram entries
  (`MAX_PREV_WORD_COUNT_FOR_N_GRAM = 3`), but default entry caps are 10k
  unigrams and 30k each for bigrams/trigrams/quadgrams; maximum dictionary
  size is 8 MiB.
* **Confirmed (source)**: with historical info enabled, v4 encodes 1-byte
  flags, 4-byte timestamp, 0-byte level and 2-byte count, but not the 8-bit
  probability. JNI adds set level 0/count 1; normal update paths clamp count
  to 0 because `OCCURRENCES_TO_RAISE_THE_LEVEL = 1`. Standard FUTO user
  history is therefore a recency/forgetting-curve store, not an arbitrary
  weighted-ngram store.
* **Confirmed (source)**: FUTO's available `Ver4DictEncoder` has
  `// TODO: Support ngram` and writes only bigrams; native `dicttoolkit`
  `makedict` is an unimplemented stub. No existing tool can author v4
  trigram/quadgram user-history files.
* **Confirmed (source)**: settings restore always calls
  `loadSettings(..., destructive=true)`. It deletes transformer models, ext
  dictionaries, user-history directories, themes, clipboard, Rime and Mozc
  before restoring only what is in the ZIP. A user-history-only backup would
  therefore destroy existing imported dictionaries and neural models;
  built-in APK dictionaries and omitted datastore/shared prefs survive.
* **Quantified (real Apple data)**: 6,362 unigram, 28,970 bigram, 43,651
  trigram, 44,843 quadgram and 41,833 5-gram rows. 123,826 rows (74.75 %) are
  order-compatible with FUTO's 4-gram maximum; default caps reduce the
  practical bound to 95,332 rows (57.5 %); 5-grams and the single empty row
  are impossible.
* **Quantified (actual supported import)**: **0 n-grams** today. The backup
  restore path could copy a valid v4 userdict directory without root, but no
  existing FUTO tool can generate one with trigrams/4-grams, and historical
  weight/count semantics are not a faithful Apple transfer.
* **Not verified**: any FUTO restore or on-device prediction effect. No
  backup was produced or restored.

## 2026-12-18 — FUTO native v4 generation and loading feasibility

Host-side source inspection, upstream native build and private local validation;
no FUTO installation, phone change, restore, synthetic fixture or production
exporter. Full write-up:
[formats/futo_v4_native_feasibility.md](formats/futo_v4_native_feasibility.md).

* **Confirmed (host build)**: the upstream native core at `0e47cda` configures
  with its existing CMake project (`EXT_BUILD=ON`) and builds as
  `jni_latinime_common_static` on macOS. A private host driver using only
  upstream classes authored and re-opened valid v4 directories. No FUTO code
  was copied into this repository.
* **Confirmed (host)**: a non-historical v4 dictionary
  (`HAS_HISTORICAL_INFO=0`, `USES_FORGETTING_CURVE=0`) preserves exact 8-bit
  weights for unigrams, bigrams, trigrams and 4-grams. The English extraction
  produced 7,296 unigrams and 116,404 unique 2- to 4-grams; all round-tripped
  with 0 missing entries and 0 weight mismatches over the full 1–255 range.
  A plain flush body was 2,872,539 B and a GC-flush body 2,829,697 B, below the
  8 MiB limit.
* **Confirmed (source and host)**: with `HAS_HISTORICAL_INFO=1`, the entry
  layout stores flags, timestamp, 0-byte level and 16-bit count, not an 8-bit
  probability. Disabling the forgetting curve does not change that layout.
  Input unigram/4-gram probabilities 255/200 read back as context-derived
  values (`-1` and `7` in the host test), so the proposed historical +
  no-forgetting variant cannot preserve arbitrary weights.
* **Confirmed (source and host)**: v4 is a directory. FUTO's external `.dict`
  resource importer copies a single file, and the native file policy explicitly
  rejects v4 files. A host call with the generated `.header` file returned no
  dictionary. Only internal dynamic dictionaries (`UserHistoryDictionary`) open
  v4 directories; there is no supported non-destructive delivery path.
* **Confirmed (source)**: `DictionaryFactory` adds a custom main dictionary
  without checking `isValidDictionary()` or falling back to the built-in main
  dictionary, so an imported v4 file could shadow the built-in with an invalid
  resource. This was not tested on a device.
* **Confirmed (source and host)**: the native prediction scoring entry point
  (`getWordAttributesInContext`) walks up to three previous words. A host call
  to that exact method returned a stored 4-gram weight exactly (213/213).
  On-device ranking and transformer interaction were not measured.
* **Confirmed (source)**: `AllNgramTypes::ASCENDING` omits `Quadgram`, so
  `QUADGRAM_COUNT` and `MAX_QUADGRAM_ENTRY_COUNT` are never written or read.
  In a decaying dictionary, GC therefore truncates quadgrams against an
  effective maximum of 0. Non-decaying dictionaries skip truncation.
* **Confirmed (host)**: after GC the header's bigram/trigram counts were
  52,818/82,734 although the actual unique counts were 28,223/43,410; GC counts
  intermediate trie prefix nodes. Header counts are not an exact inventory.
* **Quantified (real Apple data)**: 2,021 exact duplicate n-gram rows, 43
  distinct n-gram tokens absent from the vocabulary, maximum word length 43 and
  maximum token length 18. The order-1–4 unique entries fit in the measured
  container; 5-grams and the empty row remain impossible.
* **Not verified**: any device import, destructive restore, or actual
  higher-order prediction effect.

## 2026-12-18 — FUTO non-destructive v4 import design

Local FUTO-specific modification in a separate checkout; no phone install,
backup restore or Apple-repository code change. Full write-up:
[formats/futo_v4_non_destructive_import.md](formats/futo_v4_non_destructive_import.md).

* **Implemented (separate FUTO branch)**: a new imported-v4 resource type,
  manifest ZIP format, transaction extraction, native directory validation,
  additional read-only main-dictionary collection member, per-language settings
  row and independent removal. FUTO branch commit `c658cf7ad`; patch kept
  outside this repository.
* **Confirmed (real dictionary)**: the existing real Apple-derived v4 directory
  was packaged unchanged with a manifest and SHA-256 values. The packaged
  header/body opened through FUTO's native v4 directory loader with format 403,
  `HAS_HISTORICAL_INFO=0`, `USES_FORGETTING_CURVE=0` and locale `en`.
* **Confirmed (JVM test doubles)**: archive inspection, activation, invalid
  replacement rejection with rollback, staging cleanup, directory replacement,
  independent removal, and preservation of unrelated transformer/user-history
  sentinels all passed. The test caught and fixed two real defects: the native
  loader's directory-basename requirement and a leaked staging directory.
* **Confirmed (source)**: imported dictionaries are added beside the built-in
  main dictionary and are never registered as user-history dictionaries, so
  user-history pruning cannot touch them. Removal deletes only the imported
  directory and its two preference keys.
* **Blocked (local build)**: full Android compilation could not complete
  because the checkout lacks the locally supplied `mozc-release`,
  `rime-release` and `futo-swipe-release` AARs. The new manager compiled
  separately; Compose/UI edits were reviewed but not compiled by the full
  Android toolchain.
* **Licensing**: FUTO Source First License 1.1-kb permits non-commercial
  modification with a prominent modification notice and retained upstream
  notices. The separate checkout includes `V4_IMPORT_MODIFICATIONS.md`; no
  FUTO source or patch is committed here.
* **Not verified**: APK build, device activation, removal on device, prediction
  ranking, transformer interaction, or backup inclusion.

## 2026-12-18 — FUTO imported-v4 device verification

Read-only ADB verification after the operator imported `apple-en.v4.zip`. Full
write-up:
[experiments/futo-v4-device-verification-2026-12-18.md](experiments/futo-v4-device-verification-2026-12-18.md).

* **Confirmed (device)**: the imported header/body exist under
  `files/imported_v4/en_GB/…`, with sizes 176 B and 2,829,697 B. Device-retrieved
  SHA-256 hashes matched the original archive byte-for-byte. Hashes are omitted
  from the repository because they are tied to private vocabulary.
* **Confirmed (native decoder)**: 7,296 unigrams, 28,223 bigrams, 43,410
  trigrams and 44,771 4-grams were present: **0 missing and 0 weight mismatches**
  across 123,700 entries.
* **Confirmed (device)**: the running FUTO process had the imported header and
  body mmapped read-only. DataStore contained the imported-v4 directory and name
  keys. The built-in `main_en.dict` remains packaged, no custom main-dictionary
  setting was present, and the separate `UserHistoryDictionary.en_GB.dict`
  remained intact.
* **Confirmed (logcat)**: no package-scoped fatal, JNI, `UnsatisfiedLinkError`,
  `BinaryDictionary` or `DictionaryFactory` errors. The only crash-buffer fatal
  was an unrelated app dated 2026-12-10.
* **Confirmed (source/runtime)**: the imported dictionary is added to the
  `TYPE_MAIN` collection and is mmapped by the running IME; FUTO passes its
  `NgramContext` into main-dictionary suggestions, whose native scoring walks up
  to three previous words.
* **Not measured**: actual prediction effectiveness or ranking against the
  built-in/transformer model. No controlled typing was performed.
* **Access limitation**: `run-as` was denied access to FUTO's external
  app-specific directory by scoped storage; read-only ADB shell retrieval was
  used instead.

## 2026-12-18 — Apple-to-FUTO prediction weight mapping

Offline mapping research using the complete existing English Apple dataset and
the native v4 writer/decoder. Full write-up:
[experiments/futo-weight-mapping-2026-12-18.md](experiments/futo-weight-mapping-2026-12-18.md).

* **Confirmed (aggregate)**: Apple unigram `score_raw` correlates positively with
  `usageCount` (Spearman 0.5076). Usage count correlates better with FUTO's
  standard dictionary `f` (0.4198) than unigram score does (0.1948).
* **Selected mapping**: unigram `usageCount` rank → the standard `main_en.dict`
  `f` distribution; n-grams use `encode_raw_probability(score / (score + 700))`.
  K=700 minimised the pooled median and mean absolute delta against the standard
  dictionary unigram weight of the same target words.
* **Confirmed (native readback)**: the optimised separate archive contains
  7,296 unigrams and 116,404 unique 2- to 4-grams with **0 missing and 0 weight
  mismatches**. Existing archive and phone dictionary were not changed.
* **Measured improvement (offline)**: within-context pairwise ranking rose from
  0.503/0.505/0.515 to 0.970/0.962/0.961; top-1 context match rose to 100 % for
  all orders; global n-gram Spearman rose from 0.0062 to 0.9988; unigram
  Spearman vs usage rose to 0.99999; unigram MAE vs standard `f` fell from 68.83
  to 23.14.
* **Competition**: imported unigram median 116 matches standard median 115.
  Optimised exact n-grams exceeded the standard target `f` for 58.3 % of
  bigrams, 47.8 % of trigrams and 45.6 % of 4-grams.
* **Transformer caveat**: FUTO bundles `ml4_q6_k.gguf` and enables transformer
  prediction by default; `shouldPassThroughToLegacy()` can bypass legacy
  dictionary suggestions. The transformer was not run offline.
* **Not verified**: device import of the optimised archive, controlled typing,
  everyday suggestion quality, or prediction gain while the transformer is
  active. Offline rank agreement is not evidence of better prediction.

## 2026-12-18 — Optimised dictionary device integrity and transformer interaction

Read-only device verification after importing `apple-en-optimised.v4.zip`, plus
source inspection of the transformer merge path. Full write-up:
[experiments/futo-optimised-device-transformer-2026-12-18.md](experiments/futo-optimised-device-transformer-2026-12-18.md).

* **Confirmed (device)**: the optimised header/body are byte-identical to the
  archive (176 B / 2,829,697 B). Native readback found 0 missing entries and 0
  weight mismatches across 7,296 unigrams, 28,223 bigrams, 43,410 trigrams and
  44,771 4-grams.
* **Confirmed (device)**: the running FUTO process has the optimised header/body
  and `ml4_q6_k.gguf` mmapped simultaneously. The separate user-history
  dictionary remains intact. No package-scoped fatal, JNI or dictionary errors
  were observed.
* **Confirmed (source)**: with the transformer enabled, `GeneralIME` computes
  both transformer and dictionary suggestions and
  `LanguageModelFacilitator.processAndMergeSuggestions()` merges them. The
  transformer does not normally erase the dictionary path.
* **Confirmed (source)**: `binary_dict_result_weight` controls merge weighting
  (default 3.4). `NEGATIVE_INFINITY` leaves dictionary only;
  `POSITIVE_INFINITY` leaves transformer only; finite positive values include
  both.
* **Confirmed (source)**: the transformer path is bypassed when
  `pref_key_use_transformer_lm=false`, when no model exists for the locale, after
  more than five consecutive timeouts, for batch/update input styles, email
  fields, disconnected input, or non-QWERTY layouts with
  `allow_transformer_lm_on_non_qwerty=false`.
* **Existing settings**: disabling transformer prediction, lowering transformer
  strength, or using a non-QWERTY layout with the default non-QWERTY setting
  allows imported contextual predictions without app modification. The
  `next_word_prediction` default is true and gates non-composing next-word lookup
  when the transformer is off.
* **Not verified**: actual suggestion ranking, merge outcomes, controlled typing
  or everyday prediction quality. No setting was changed and no controlled test
  was run.

## 2026-12-18 — Production FUTO v4 exporter

Implemented `akm export-futo` with a pinned external FUTO native bridge. Full
write-up: [formats/futo_v4_export.md](formats/futo_v4_export.md).

* **Confirmed (real extraction)**: 11 locale archives generated and
  native-revalidated after ZIP extraction. 7,400 unigrams, 28,247 bigrams,
  43,429 trigrams and 44,785 4-grams; 0 missing and 0 weight mismatches for
  every order. All format 403 with history/decay flags disabled.
* **Excluded**: 41,833 five-gram rows, 1 empty row, 2,002 duplicate n-gram rows
  (1,993 score conflicts), 0 unrepresentable 1- to 4-gram rows.
* **Preserved**: original `vocabulary.jsonl` and `ngrams.jsonl` hashes match the
  extraction manifest; five-grams remain in the private source.
* **Licensing**: only original bridge/glue code is committed. FUTO source is
  built from a pinned external checkout under the FUTO Source First licence and
  is not vendored or distributed.
* **Not verified**: device import of the newly generated archives or everyday
  prediction quality. No phone or FUTO application change was made.

## 2026-12-21 — Hardened release APK and imported dictionary device verification

Read-only verification of FUTO checkout commit `8498ea643` and the installed
`org.futo.inputmethod.latin.appleimport` release. Full write-up:
[experiments/futo-hardened-device-verification-2026-12-21.md](experiments/futo-hardened-device-verification-2026-12-21.md).

* **Confirmed**: installed APK hash matches the local release build, v2
  signature verifies with the local release certificate, no `DEBUGGABLE` flag
  or `application-debuggable`, and no `INTERNET`/`ACCESS_NETWORK_STATE`
  permissions.
* **Confirmed**: the release app is the active IME. Its Languages screen reports
  `Built-in Dictionary`, `Apple personal (en) (Imported)` and the English
  transformer model simultaneously.
* **Confirmed**: no external legacy `imported_v4` residue; private internal
  storage and `/proc/<pid>/maps` were not readable and were not bypassed.
* **Confirmed**: no release-package crash, ANR, JNI, `BinaryDictionary` or
  `DictionaryFactory` errors in the retained diagnostics; crash buffer empty.
* **Confirmed**: the research build remains installed at its original timestamps
  and debug signature; no official FUTO package is installed. The release did
  not update, replace or remove either.
* **Not verified**: private internal file contents, import-time logs after buffer
  rotation, typing performance or prediction quality.

## 2026-12-21 — Public-release audit and preparation

Audited both repositories and their Git history for personal vocabulary,
n-grams, private paths, credentials, signing keys and release artefacts. Full
report: [RELEASE_READINESS.md](RELEASE_READINESS.md).

* **Passed**: 181 Apple Git blobs and 3,281 FUTO working-tree files scanned with
  no exact private-file hashes, known dictionary hashes, sampled long n-grams or
  sampled long vocabulary hits.
* **Passed**: no tracked release keystore/password; expected upstream FUTO debug
  keystore and standard dictionary assets remain. Only gitignored local
  `keystore.properties` and `local.properties` contain machine paths.
* **Passed**: Apple formatting was repaired; `ruff format --check`, `ruff check`,
  `pytest` (135 passed) and `git diff --check` all pass.
* **Passed**: FUTO clean release rebuild at `27cd296b9`, version
  `0.1.30-appleimport-hardened-27cd296b9`, with `SOURCE_REVISION` and
  `UPSTREAM_BASE_COMMIT` in BuildConfig; APK v2 signature and zipalign verified.
* **Licensing**: FUTO Source First 1.1-kb permits free, non-commercial source/APK
  distribution with notices, preserved payment functionality and a prominent
  modification notice. An in-app Credits notice was added.
* **Blocker**: the Apple repository has no `LICENSE` file and still declares
  `LicenseRef-Proprietary`; the operator must choose and add the final licence
  before publication.
* **Not done**: no publish, push, install, dictionary regeneration or Macedonian
  work.

## 2026-12-21 — MIT licence and v0.1.0 release preparation

Independent code is now MIT-licensed. Added `LICENSE`, `THIRD_PARTY_NOTICES.md`,
`CHANGELOG.md`, a public README and a categorised documentation index. Package
metadata is MIT, project URLs and a clean-wheel CI job were added. Previous
licence blocker is resolved.

The full history audit found no personal vocabulary, n-grams, credentials,
private keys, absolute user paths or sensitive tracked files. One personal
author email remains in historical commit metadata; this is documented as an
operator decision before publication. No history rewrite, publish, push, APK
install, dictionary regeneration or Macedonian work was performed.

## 2026-12-21 — History email sanitisation and final publication prep

Rewrote all reachable Git author and committer email addresses to
`91550454+48222@users.noreply.github.com`, preserving commit names, messages and
dates. Verified the full rewritten commit sequence against a pre-rewrite bundle.
Purged local reflogs and unreachable objects. Recreated the annotated `v0.1.0`
tag against the sanitised release commit.

No vocabulary, n-grams, credentials, private keys or absolute user paths were
found. Generic `KeyboardMigration-private` references remain part of the
documented private-output convention. No push, visibility change, GitHub
release, PyPI upload, FUTO modification or Macedonian work was performed in
this step.

## 2026-12-21 — FUTO fork published and Apple docs linked

The hardened FUTO importer source is now public at
<https://github.com/48222/android-keyboard> (default branch `public-fork`).
Apple documentation now links the fork README, reproducible build/installation
guide and compatible v4 archive import procedure. Source availability is
distinguished from APK availability: no public fork APK release is provided,
and users must build/sign from source.

The existing Apple `v0.1.0` tag and GitHub release were not modified.

## Next experiments

* Controlled typing (see `docs/experiments/controlled_typing.md`) to confirm
  count/timestamp semantics.
* A single iPhone experiment (type an invented word on iOS, check whether it
  appears in `dynamic-lexicon.dat` and *not* in iCloud `.cdt`) to upgrade the
  iCloud inference to confirmed.
* Optional spare-device test of Gboard Auto Backup/restore to see whether the
  flag-gated `user_history` provider actually survives a restore; this would
  test Gboard-to-Gboard transfer only, not Apple import.
