# Hardened FUTO release APK and imported dictionary device verification

Status: **read-only device verification**, 2026-12-21.
No phone setting, dictionary or application data was modified. No synthetic data
was generated.

Related implementation: FUTO checkout commit
`8498ea643` (`Harden imported v4 storage, validation and release build`).

> Historical verification: this record covers an earlier locally issued build.
> The later release-preparation FUTO commit is `27cd296b9`, versioned
> `0.1.30-appleimport-hardened-27cd296b9`. The modified FUTO fork source is now
> public at <https://github.com/48222/android-keyboard>.

## Installed release identity

| Check | Result |
|---|---|
| Package | `org.futo.inputmethod.latin.appleimport` |
| Version | `0.1.30-26-gb21586126-appleimport` |
| Version code | `11771` |
| min / target SDK | 24 / 35 |
| Code path | `/data/app/.../org.futo.inputmethod.latin.appleimport-.../base.apk` |
| First install | 2026-12-21 11:07:50 |
| Last update | 2026-12-21 11:07:50 |
| Package flags | no `DEBUGGABLE` flag |
| Installed APK SHA-256 | `6d8951d523e4870521e3badd8d2080e51806e918b339b6b82534d816ddb5c430` |

The installed APK hash is identical to the locally built release APK.

Signature verification of the pulled APK:

```text
Verified using v2 scheme (APK Signature Scheme v2): true
Number of signers: 1
Signer #1 certificate SHA-256:
904aa4a45798fc5df1eabb87da045da173b26c53421577a3a60205135c39cd53
```

`application-debuggable` was absent from `aapt dump badging`. The release
package has no `DEBUGGABLE` package flag.

## Runtime state

| Check | Result |
|---|---|
| Current default IME | `org.futo.inputmethod.latin.appleimport/org.futo.inputmethod.latin.LatinIME` |
| IME bound | yes (`mBoundToMethod=true`) |
| IME process | running as `u0_a385` |
| External legacy `files/imported_v4` | absent (`No such file or directory`) |

The absence of external app-specific `imported_v4` residue is consistent with
the hardened manager using internal storage and migrating/deleting the legacy
external copy.

The release app's private data directory and `/proc/<pid>/maps` were not
readable by the `shell` user. `run-as`, root and other private-storage bypasses
were **not** attempted.

## Dictionary and transformer activation

The release app's Languages settings screen was opened read-only through its
exported `navDest=languages` entry point. The UI hierarchy was dumped to a
temporary system path, filtered only for dictionary/transformer labels, and the
temporary file was removed. No setting was changed.

The screen reported all three resources simultaneously for English:

```text
English (UK)
Built-in Dictionary
Imported v4 dictionary
Apple personal (en) (Imported)
Transformer Model
English v1
```

This confirms:

- the imported Apple-derived v4 dictionary is active;
- the standard built-in dictionary remains active alongside it;
- the transformer model remains active alongside both;
- the imported dictionary is stored without replacing the standard or
  transformer data.

The release APK also contains the standard dictionary assets and the
30,662,880-byte transformer model (`res/JY.gguf` in the obfuscated resource
table) plus `lib/arm64-v8a/libjni_latinime.so`.

## Declared permissions

`aapt dump permissions` and `dumpsys package` report:

```text
POST_NOTIFICATIONS
READ_USER_DICTIONARY
RECEIVE_BOOT_COMPLETED
VIBRATE
WRITE_USER_DICTIONARY
RECORD_AUDIO
WAKE_LOCK
FOREGROUND_SERVICE
FOREGROUND_SERVICE_SPECIAL_USE
READ_EXTERNAL_STORAGE (maxSdkVersion=32)
READ_MEDIA_IMAGES
DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION
```

`INTERNET` and `ACCESS_NETWORK_STATE` are **absent** from the installed release
APK.

## Crash and dictionary-loading diagnostics

| Diagnostic | Result |
|---|---|
| `dumpsys activity exit-info` entries for release package | none |
| Crash buffer readable entries | 0 |
| `FATAL EXCEPTION` lines for release package | 0 |
| JNI / `UnsatisfiedLinkError` lines for release package | 0 |
| `BinaryDictionary` / `DictionaryFactory` error lines | 0 |
| Release app process currently running | yes |

The retained `main/system/crash` log buffers contained no release-package lines;
the buffer is small (256 KiB) and had rotated, so this is not a claim that no
line was ever emitted. It is consistent with the absence of crash/exit records
and the successful UI activation state.

No vocabulary, n-grams, display names or private paths from the imported
dictionary were read or copied during this verification.

## Existing FUTO and research installations

| Installation | State |
|---|---|
| Official `org.futo.inputmethod.latin` | not installed |
| Research `org.futo.inputmethod.latin.unstable.appleimport` | installed, unchanged |
| Research first install | 2026-12-18 19:18:03 |
| Research last update | 2026-12-18 19:26:24 |
| Research flags | `DEBUGGABLE` (expected research build) |
| Release package is distinct | yes |
| Release signing certificate is distinct | yes |

The release installation did not update, replace or remove the research build.
No official FUTO package was present to affect.

## Limitations

- Private internal storage was intentionally not inspected.
- Activation/coexistence is confirmed through the release app's own Languages
  screen, active IME state, packaged resources and absence of crash/load errors.
- Logcat history had rotated, so no import-time log line was available.
- No typing-performance or prediction-quality test was performed.
- No setting was changed and no dictionary was imported again during this
  verification.
