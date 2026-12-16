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
