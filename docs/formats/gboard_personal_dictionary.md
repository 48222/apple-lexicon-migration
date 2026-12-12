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

## Practical limits

Not yet measured on-device. The current full export is ~7.2k rows / 75 KB
uncompressed and imports as a single archive; use `split_for_import` only if
a device rejects a large archive.
