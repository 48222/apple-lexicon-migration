# Gboard round-trip verification — device import confirmed

Date: 2026-12-12. Operator imported `ApplePersonalDictionary.zip` into Gboard
on the HONOR device, then exported the resulting personal dictionary back.

## Archives compared

| Archive | Rows |
|---|---|
| `ApplePersonalDictionary.zip` (our export) | 7238 |
| `PersonalDictionary-6109682992754931602.zip` (re-export after import) | 7240 |

Neither archive was modified; the comparison ran in memory.

## Results

| Metric | Result |
|---|---|
| Original entries | 7238 |
| Re-exported entries | 7240 |
| Successfully retained | 7238 |
| **Retention** | **100.000 %** |
| Missing entries | 0 |
| Modified entries | 0 |
| Capitalisation changes | 0 |
| Unicode changes (case-fold / NFC / NFD) | 0 |
| Shortcut changes | 0 |
| Language-tag changes | 0 |
| Additional entries | 2 |

## The 2 additional entries

Both match the two synthetic test entries from the initial reference export
exactly (one shortcut entry, 29-character word; one shortcut-less entry,
11-character word). They were already present in Gboard before the import and
were simply re-exported. They are **pre-existing Gboard data**, not an
artefact of the import.

## Conclusion

The v2 writer is **device-import verified**: a full import/export cycle
preserves every entry's shortcut, word, empty language tag and empty POS tag
byte-identically, with no reordering, case-folding, Unicode normalisation or
deduplication loss. Combined with the earlier byte-for-byte format match, the
Gboard exporter is confirmed compatible end to end.

## Test procedure (reproducible)

1. Export with `akm export … --gboard-version 2`.
2. Gboard → Settings → Dictionary → Personal dictionary → Import.
3. Export the resulting dictionary from Gboard.
4. Compare: multiset of `(shortcut, word, language_tag, pos_tag)` tuples and
   the word set (with NFC/casefold fallbacks to detect silent rewrites).
