# Gboard PersonalDictionary v2 — verified format

Status: **format reference-verified**. A native export produced by the
target device (HONOR, Gboard `Gboard Dictionary version:2`) was captured and
our writer reproduces it **byte-for-byte** (147/147 bytes for the same two
entries).

## Archive

* One member: `dictionary.txt`. ZIP deflate is accepted (the native file uses
  the standard ZIP container); the app reads only that member.
* Exported filename pattern: `PersonalDictionary-<random>.zip`. The name is
  not semantically meaningful; only the contents matter.

## `dictionary.txt`

UTF-8, no BOM, LF line endings, every line (including the last) terminated.

```
# Gboard Dictionary version:2
# Gboard Dictionary format:shortcut\tword\tlanguage_tag\tpos_tag
<shortcut>\t<word>\t<language_tag>\t<pos_tag>
```

* Line 1 and line 2 are mandatory comment headers. Line 2 lists the four
  column names separated by literal TAB characters.
* Column order: `shortcut`, `word`, `language_tag`, `pos_tag`.
* `shortcut` is the trigger; `word` is what it expands to.
* A word with no shortcut has an **empty leading field** (line starts with a
  TAB).
* Empty language/pos tags are **empty fields**, not placeholders. The native
  export left both empty even for the shortcut row.
* Tabs and newlines are field separators; they are invalid inside a field.

## v1

The three-column v1 layout (`shortcut\tword\tlocale`) is not produced by the
captured device (which emits v2). v1 remains best-effort and unverified.

## Import semantics (confirmed from the installed Gboard APK)

The device importer accepts both `application/zip` and `text/plain` through
the system file picker. For ZIP input it iterates **every** member, not only
`dictionary.txt`. It recognises the v2 four-column and three-column headers,
the v1 header, and a legacy headerless two/three-column format (defaulted to
`ja-JP`). The only fields mapped are `shortcut`, `word`, `language_tag` and
`pos_tag`; empty words are skipped and duplicates are collapsed by exact
`word + shortcut + locale`.

There is **no frequency, count, timestamp, score or weight field** in the
import path or in Gboard's `PersonalDictionary.db` schema. Apple usage
counts, prediction scores and n-grams cannot be represented by this format.
See [gboard_personalisation.md](gboard_personalisation.md) for the target-side
storage, backup and access findings.

## Practical limits

The current full export is 7,238 rows / ~75 KB uncompressed and imports as a
single archive; use `split_for_import` only if a device rejects a large
archive. On the investigated HONOR device the imported rows were stored under
**All languages** because every row had an empty `language_tag` and
`pos_tag`; the enabled English (UK) dictionary reported no words.
