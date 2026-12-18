# Artefact coverage matrix

Every discovered format, its purpose, parsing support, recoverable
information, and outstanding research. "Support" describes what the code
does **today**, not what is possible in principle. Skipped research artefacts
are **not** marked as extracted.

| Artefact | Purpose | Support | Recoverable now | Outstanding research |
|---|---|---|---|---|
| `*-dynamic.lm/dynamic-lexicon.dat` | Learned words, counts, timestamps | **Parsed** (strict) | Exact words, byte offset, prefix class, count, timestamp | Prefix byte meaning; count encoding; timestamp epoch |
| `*-dynamic.lm/Info.plist` | Model metadata | **Validated** (plist) | plist load + key/type list | Which keys carry version/locale/architecture |
| `*-dynamic.lm/dynamic.dat` | Dynamic n-gram/context model | **Header parsed** (strict); body structurally mapped, unparsed | Signature, version, declared size, entry count; body = 3×(count+1) prefix + 12+4k-byte records + 9-byte trailer | Record-cell semantics, prefix indexing, missing `en` record starts, word/ID mapping, weights/n-grams |
| `*-dynamic.lm/meta.dat` | Model metadata | **Unsupported** (classified only) | Signature + size | Structure |
| `*-dynamic.lm/tags.dat` | POS / tag data | **Unsupported** (classified only) | Signature + size | Structure, tag vocabulary |
| `Spelling/dynamic-counts.dat` | Per-locale usage counters | **Parsed** (binary plist) | Locale→integer counters, total | Counter unit (keystrokes vs. words) |
| `Spelling/LocalDictionary` | User spelling words | **Parsed** (UTF-8 lines) | Words, line numbers | — (empty on sample) |
| `KeyboardServices/TextReplacements.db` | Text replacements | **Parsed** (SQLite, schema-discovered) | phrase, shortcut, row id (WAL-safe) | Apple ORM schema variants |
| iCloud Dictionaries `.baseline/.../baseline.zip` | Full dictionary snapshot | **Structurally parsed** (member signatures) | member list, member types, sizes | `model`/`gcmodel`/`storeFilenameToData` semantics |
| iCloud `mobile~<UUID>/.../*.cdt` (change) | Change record | **Parsed** (contents plist) | inserted/deleted/updated user-dictionary entries, peers, transaction | Whether any device emits learned-lexicon entities |
| iCloud `.../receipt.0.cdt` | Sync receipt | **Unsupported** (correctly) | date, kv (receipt marker) | Whether receipts ever carry payload |
| iCloud `.cdmetadata` | Dirs per peer | Discovered | presence | Meaning |
| AppleSpell container (`Containers/com.apple.AppleSpell`) | Spelling service state | **Discovered only** | presence/size | Present only when SpellingService runs; contents uncharted |
| iOS user-supplied files | iPhone artefacts | Research only (`--root`) | classification | Requires operator-provided copies |

## Verdict on "skipped research artefacts"

`dynamic.dat` bodies, `meta.dat`, `tags.dat`, and the AppleSpell container are
**not extracted**. They are classified, sized, and reported as research
targets; `dynamic.dat` additionally gets a strict 24-byte header summary.
They do not contribute records and do not mark the extraction complete
vacuously. Only `dynamic-lexicon.dat`, `TextReplacements.db`,
`LocalDictionary`, `dynamic-counts.dat` (counters, not vocabulary) and iCloud
`.cdt` change records produce structured output.

## Gboard destination support (target-side, 2026-12-18)

| Target store | Support | What can cross | Limits |
|---|---|---|---|
| Gboard Personal Dictionary (`PersonalDictionary.db`) | **Import/export verified** | `word`, `shortcut`, `language_tag`, `pos_tag` | No frequency, timestamp, score, weight, token ID or n-gram columns |
| Gboard v1/v2 ZIP importer | **APK-confirmed** | Same four fields; ZIP or plain text | Every ZIP member is parsed; no weighted fields |
| Gboard learned user history (`DynamicLm`) | **Internal only** | Nothing via a user import | Native protobuf cache populated by typing; no public/exported import API found |
| Gboard Android backup (`BackupAgent`) | **Provider-confirmed; payload inferred** | Gboard's own `personal_dictionary`, `user_history`, `theme`, `blocklist`, `clipboard`, `expression_history` | Cloud/D2D restore only; no local file; flag-gated; 5/25 MiB quota; not an Apple-data import path |

See [gboard_personalisation.md](gboard_personalisation.md) for device
evidence, access constraints and the realistic migration matrix.

## HeliBoard / FUTO destination support (source-level, 2026-12-18)

| Target store | Support | What can cross | Limits |
|---|---|---|---|
| HeliBoard combined wordlist | **Device import confirmed; binary-audited; optimised export device-imported (2026-12-18)** | 7,323 native words + 46 support words, 27,126 bigrams across 11 locales; all 7,369 words/weights and all 27,126 bigram associations present in compiled dictionaries. Optimised `apple_personal_opt` raises within-context ranking accuracy 0.615→0.962. | Bigrams only; 8-bit unigram and 4-bit bigram delta; target-relative audit gives 241/27,126 exact weights; original zero-delta 26,727, optimised 5,315; 4 words + 1,152 bigrams quarantined; 136,690 n-gram rows not representable |
| HeliBoard binary `.dict` | **Source-confirmed** | AOSP v2 dictionary with unigrams and bigrams | Same quantisation; higher-order n-grams unsupported |
| HeliBoard personal dictionary | **Source-confirmed** | Word, shortcut, locale, weight 0–255 | Manual entry; no general bulk file import; weight scaled 250→160 |
| HeliBoard user-history backup | **Internal snapshot** | Its own v4 user-history files (up to 4-grams) | Not a public import format; whole-profile restore |
| FUTO compiled `.dict` | **Source-confirmed, `.dict` only** | AOSP v2/v4 dictionary with unigrams and bigrams | Rejects `.combined`; one custom main dictionary per locale; no higher-order n-grams |
| FUTO personal dictionary | **Source-confirmed** | Word, shortcut, locale, frequency 0–255 | Manual entry or crafted settings backup; normal file import is Japanese-only |
| FUTO settings backup | **Internal snapshot** | `userdictionary.json`, `ext/*.dict`, `userdict/` user history, transformer models | Destructive restore; internal formats; not a documented public interchange format |
| FUTO user-history v4 | **Format inspected; no writer** | Theoretically 1–4-grams; 123,826 Apple rows order-compatible, 95,332 under default caps | Historical/forgetting-curve entries do not persist arbitrary probabilities/counts; no existing 3/4-gram writer; 5-grams impossible; no supported import today |
| FUTO transformer `.gguf` | **Separate model channel** | Trained per-locale transformer model | Not an Apple n-gram importer; training/authoring is separate |

Recommendation and full evidence:
[heliboard_futo_dictionaries.md](heliboard_futo_dictionaries.md). Export methodology and real-data counts:
[heliboard_export.md](heliboard_export.md). Device import and binary retention:
[../experiments/heliboard-device-import-2026-12-18.md](../experiments/heliboard-device-import-2026-12-18.md).
Bigram formula correction and optimised export:
[../experiments/heliboard-bigram-optimisation-2026-12-18.md](../experiments/heliboard-bigram-optimisation-2026-12-18.md).
FUTO user-history and backup details:
[../formats/futo_user_history.md](../formats/futo_user_history.md).
