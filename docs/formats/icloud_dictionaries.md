# iCloud TextInput dictionaries — what this data actually is

Investigated 2026-12-12 on the owner's Mac. Structural only: entity names,
record-kind keys and counts. No phrases, shortcuts, phrases, UUIDs or
hashes of personal content are recorded here.

## Layout

```
Library/Mobile Documents/com~apple~TextInput/Dictionaries/
  .baseline/UserDictionary/<key>/baseline.zip              (full snapshot, 2018)
  mobile~<UUID>/UserDictionary/<key>/receipt.0.cdt          (sync receipt)
  mobile~<UUID>/UserDictionary/<key>/<name>.<n>.cdt         (one change record)
  .cdmetadata/                                             (empty here)
```

On this Mac: **6 `mobile~<UUID>` device directories**, one `.baseline`, and one
`.cdt` change record; the other five device directories contain only
`receipt.0.cdt` receipts.

## `baseline.zip` members (validated)

| Member | Signature | Size |
|---|---|---|
| `metadata` | binary plist | 1178 |
| `model` | unknown binary | 4888 |
| `gcmodel` | binary plist | 3217 |
| `storeFilenameToData` | binary plist | 45392 |
| `storeFilename` | UTF-8 text | 26 |

The member set matches the documented Apple baseline exactly. Members are
**not** extracted; only names, sizes and signatures are reported.

## `.cdt` change record (`contents`, binary plist)

Top-level keys: `cdVersion` (int), `transactionNumber` (int), `entityNames`
(list), `peerIDs` (list), `primaryKeys`, `compressedGlobalIDs`,
`transactionDate`, `modelVersionHash`, `inserted` / `deleted` / `updated`
(dicts of record-id → record).

Observed entity name: **`UserDictionaryEntry`**. Each inserted record:
`phrase`, `shortcut`, `timestamp`, `auxIntValue1..4`.

`receipt.0.cdt` instead contains `date` (8 bytes) and `kv`
(`mobile~<UUID>:<n>`), i.e. a synchronisation receipt, not user data. The
parser correctly reports these as **unsupported** rather than extracting them.

## Does this hold learned iPhone vocabulary, or only synchronised entries?

**It holds synchronised user-dictionary (text-replacement style) entries, not
automatically learned vocabulary.** Evidence:

* The only entity type observed is `UserDictionaryEntry` with
  `phrase`/`shortcut` fields — the same semantic as manual text replacements.
* No learned-lexicon entity (`DynamicLexiconEntry` or similar) appears in any
  of the 6 peers' change records.
* The parser exposes `carries_learned_vocabulary` and reports **false** for
  every local `.cdt`.

## Does it originate from multiple Apple devices?

**Yes, structurally.** Six distinct `mobile~<UUID>` peer directories exist,
each with its own sync receipt; one carries an actual change record. UUIDs
are anonymised as `device_01..device_06` in summaries. This shows iCloud
federated at least six device identities for the dictionary store.

However, the *content* present locally is limited to user-dictionary entries;
absence of learned-lexicon entities in six peers' records is strong evidence
that iCloud dictionary sync does not carry the automatic learned vocabulary
that lives in `*-dynamic.lm/dynamic-lexicon.dat`.

## Confidence

* Layout and entity names: **confirmed** on local sample (single Mac).
* "No learned vocabulary in iCloud sync": **strong inference** from local
  evidence; a single controlled experiment (type an invented word on an iPhone,
  confirm it appears in `dynamic-lexicon.dat` but not in iCloud `.cdt`) would
  upgrade this to confirmed.
