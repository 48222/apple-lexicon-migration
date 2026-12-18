# Gboard personalisation, import and backup — target-side investigation

Status: **research note**, 2026-12-18. Read-only investigation on the
operator's HONOR Magic6 Pro. No Gboard data was modified, no import was
attempted, no root was used and no vocabulary is reproduced here.

## Scope

The question was whether Gboard can import personalised language-model data
beyond its standard personal dictionary: learned word frequencies, n-grams,
prediction scores, timestamps or model weights recovered from Apple's
keyboard. The investigation covered:

* Gboard's internal personal-dictionary store and its import/export code;
* the learned user-history / dynamic language-model path;
* Android backup and restore providers exposed by Gboard;
* non-root access through ADB, Shizuku and exported content providers.

## Device and application under test

| Item | Value |
|---|---|
| Device | HONOR Magic6 Pro (`BVL-N49`), `arm64-v8a` |
| Android | 17 / SDK 37, `user` build, `ro.debuggable=0` |
| Gboard package | `com.google.android.inputmethod.latin` |
| Gboard version | `18.8.4.1022711984-release-arm64-v8a`, versionCode `176125094` |
| Target SDK | 37 |
| Install type | system app updated by Play Store |
| App flags | `SYSTEM HAS_CODE ALLOW_CLEAR_USER_DATA UPDATED_SYSTEM_APP ALLOW_BACKUP RESTORE_ANY_VERSION` |
| Gboard app data | 285,577,216 bytes (aggregate, `dumpsys diskstats`) |
| Shizuku | 13.6.0 installed, not running during the investigation |

The APK was pulled to a temporary directory and inspected statically with
`aapt2` and `jadx`; it was not committed or redistributed. Temporary artefacts
and any extracted app data were kept outside the repository.

## Findings at a glance

| Question | Finding | Confidence |
|---|---|---|
| Does Gboard's personal dictionary carry weights/counts/timestamps? | No. The database has only `word`, `shortcut`, `locale` and an optional Japanese `pos_tag`. | **Confirmed** from APK code |
| Does the v1/v2 importer accept extra columns? | No. It recognises exactly the documented columns; unknown/extra fields are not mapped to weights. | **Confirmed** from APK code |
| Is there any import path for n-grams, scores or token IDs? | No public or exported import path was found. | **Confirmed absence** on this build; see limitations |
| Does Gboard learn and store n-grams internally? | Yes. A native `DynamicLm` user-history model supports get/set/increment/iterate and stores usage statistics. | **Confirmed** from APK/native strings |
| Is that internal model user-exportable? | No supported user-facing export. It is app-private. | **Confirmed** on this build |
| Does Gboard's Android backup include user history? | Yes, a `user_history` file-backup provider is registered, alongside `personal_dictionary`, `theme`, `blocklist`, `clipboard` and `expression_history`. Activation is flag-gated. | **Confirmed** provider list; payload **inferred** |
| Can `adb backup` extract it? | No. On this Android 17 / targetSdk 37 build, `adb backup` produced only a 1 KB header with no app payload. | **Confirmed** on this device |
| Can Shizuku read Gboard's private data? | No. ADB-mode Shizuku is UID 2000 and is subject to the same app sandbox. | **Confirmed** by UID/`run-as` tests and documented Shizuku behaviour |

## 1. Personal dictionary storage

### 1.1 Database

Gboard's personal dictionary is an app-private SQLite database named
`PersonalDictionary.db` (normally under
`/data/user/0/com.google.android.inputmethod.latin/databases/`). The schema
observed in the installed APK is:

```sql
CREATE TABLE entry(
    _id INTEGER PRIMARY KEY,
    word TEXT,
    shortcut TEXT,
    locale TEXT
);
```

A second table stores a part-of-speech tag keyed by the same `_id`. For
Japanese the table is named `ja-JP_ext`; the generic code refers to it as
`<locale>_ext`:

```sql
CREATE TABLE <locale>_ext(
    _id INTEGER PRIMARY KEY,
    pos_tag TEXT
);
```

There is **no frequency, usage-count, timestamp, score, weight, source-token
ID or n-gram column**. Entries are deduplicated by exact
`word + shortcut + locale`; the insert/update code does not carry a numeric
weight. This is the strongest structural evidence that the standard personal
dictionary cannot represent Apple's recovered counts or prediction scores.

### 1.2 Import behaviour

The importer class (`PersonalDictionaryImporter`) accepts:

| Input | Behaviour |
|---|---|
| `application/zip` | Opens the ZIP and iterates **every** entry, not only `dictionary.txt`. Each entry is parsed as the same text format. |
| `text/plain` | Parses the stream directly. |

The parser recognises:

1. `# Gboard Dictionary version:2`, followed by a format line naming either
   `shortcut`, `word`, `language_tag` (three-column v2 variant) or
   `shortcut`, `word`, `language_tag`, `pos_tag` (four-column v2 variant).
2. `# Gboard Dictionary version:1` (three columns).
3. A legacy headerless two- or three-column format, defaulted to `ja-JP`.

Only these fields are read: `shortcut`, `word`, `language_tag`, `pos_tag`.
Empty `word` rows are skipped; malformed rows raise a parse error. Columns
that are not in the recognised header are not interpreted as weights. There
is no count, timestamp, score or token-ID handling anywhere in the importer.

### 1.3 Export behaviour

The exporter writes a ZIP containing `dictionary.txt` with:

```text
# Gboard Dictionary version:2
# Gboard Dictionary format:shortcut\tword\tlanguage_tag\tpos_tag
<shortcut>\t<word>\t<language_tag>\t<pos_tag>
```

The row writer uses exactly four values from the cursor: shortcut, word,
locale and POS tag. The previously captured native export and the local
review export agree with this (see
[gboard_personal_dictionary.md](gboard_personal_dictionary.md)). Export is
therefore a lossless round-trip of the personal dictionary, but it is not a
lossless round-trip of Gboard's learned user history.

### 1.4 Observed import result on the device

The current Gboard installation contains the previously imported Apple
vocabulary under **All languages**, not under the enabled English (UK) or
Macedonian dictionaries. The UI reports no English (UK) personal-dictionary
words, while the All-languages list is populated. This is consistent with the
current archive, in which all 7,238 rows have empty `language_tag` and empty
`pos_tag` and no shortcuts. The prior round-trip experiment recorded 100 %
retention of all 7,238 rows.

## 2. Learned vocabulary, n-grams and prediction storage

### 2.1 Two different stores

Gboard keeps two distinct personalisation stores:

| Store | Contents | Exposure |
|---|---|---|
| `PersonalDictionary.db` | Explicit words and shortcuts, locale, optional POS tag | User-facing import/export |
| Native `DynamicLm` user history | Learned n-grams, usage statistics, timestamps and model state | Internal; no user import/export API found |

The personal dictionary is an explicit user list. The learned language model
is a separate native cache loaded as the `USER_HISTORY` model type. It is not
the same data and is not reconstructed from `PersonalDictionary.db`.

### 2.2 Native `DynamicLm`

Static inspection of the APK and the native decoder library identified:

* `com.google.android.keyboard.client.delight5.DynamicLm`, a Java wrapper that
  serialises protobuf requests and calls native methods:
  `openDynamicLmNative`, `closeDynamicLmNative`, `flushDynamicLmNative`,
  `clearDynamicLmNative`, `getNgramFromDynamicLmNative`,
  `setNgramInDynamicLmNative`, `incrementNgramInDynamicLmNative`,
  `iterateOverDynamicLmNative`, `getDynamicLmStatsNative`,
  `pruneDynamicLmIfNeededNative`, `validateDynamicLmNative`.
* Native classes `keyboard::decoder::lm::DynamicLm`,
  `DynamicLmWordPredictor`, `DynamicLmMultiWordPredictor` and
  `DynamicLmFeatureProducer`.
* Native diagnostics including `DynamicLm.writeFile-time`,
  `DynamicLm.copyFile-time`, `Cannot write DynamicLm to`,
  `Cannot read DynamicLm, buffer too small`, `Cannot FlushDynamicLm, unknown
  lm_filename`, and `Failed to flush user_history_learner_`.
* Statistics such as `DynamicLm.USER_HISTORY.loadSize`,
  `DynamicLm.USER_HISTORY.pruneSize`, `USER_HISTORY_SIZE_BEFORE_PRUNE`,
  `final_word_unigram_count_in_user_history` and
  `ngram_timestamp_secs_in_user_history`.

This confirms that the internal model stores learned n-grams with counts and
timestamps. The wire format is protobuf, not Apple's DynamicDictionary-9. The
exact on-disk filename and protobuf schema were **not** established: the
relevant Java classes are obfuscated and the app-private files could not be
read non-root.

### 2.3 Other model stores

The installed APK also contains static/model artefacts such as
`language_model.tflite`, `nwp.int8.mmap.tflite`,
`capitalization_model.tflite`, `punctuation_model.tflite` and
`trainingcachev*.db`. These are either read-only model assets or internal
training/federated-learning caches. None is a user-import format for Apple
probabilities or n-grams. The Gboard privacy screen describes the learned
data as saved on the device and deletable via **Delete learned words and
data**; it offers no export.

## 3. Backup and restoration

### 3.1 Gboard's Android backup agent

Gboard declares `android:allowBackup="true"`, `RESTORE_ANY_VERSION` and a
custom `com.google.android.libraries.inputmethod.backup.BackupAgent`. Its
file-backup provider list is:

```text
personal_dictionary
user_history
theme
blocklist
clipboard
expression_history
```

`user_history` is therefore part of Gboard's Android backup contract, in
addition to the explicit personal dictionary. APK strings also identify
`Delight5UserHistoryBackupProviderModule`,
`Delight5BlocklistBackupProviderModule`, and the flags
`enable_backup_delight5_personalized_data` and
`enable_hmm_user_history_backup`. The runtime value of those flags on this
device was not observable, so whether the current Google backup actually
contains user history remains **inferred**.

The backup agent's file quota is 5 MiB, or 25 MiB when client-side encryption
or device-to-device transfer is active. Gboard's app data is ~286 MB, so a
backup is necessarily selective; the user-history provider must prune or
compress to fit.

### 3.2 What kind of backup is it?

`dumpsys backup` on the device showed:

* Auto Backup enabled and auto-restore enabled;
* the active transport is Google's `BackupTransportService` for the signed-in
  account;
* a Google device-to-device transport is also present;
* Gboard appears in the backup set with 304 state bytes and a pending backup
  request.

This is a **cloud/account or device-transfer** mechanism. There is no
user-visible Gboard backup file to copy to the Mac and no Gboard setting to
import a learned-model archive. Restore happens during Android setup or
Google restore, not through Gboard's dictionary importer.

### 3.3 `adb backup` is blocked on this build

The operator approved a package-scoped read-only `adb backup`. Results:

| Command | Result |
|---|---|
| `adb backup -f /tmp/gboard-backup.ab -nocompress com.google.android.inputmethod.latin` | 1.0 KB file: `ANDROID BACKUP` header plus zero padding; no tar payload |
| `adb exec-out bu backup -nocompress -noapk -noshared -keyvalue com.google.android.inputmethod.latin` | 0 bytes |

This matches Android's documented Android 12+ behaviour: for apps targeting
API 31 or later, `adb backup` is restricted to `android:debuggable="true"`
apps (`RESTRICT_ADB_BACKUP`). Gboard is not debuggable. The empty archive is
therefore expected and is **not** evidence that Gboard has no data; it is
evidence that this non-root route cannot read it.

### 3.4 Gboard's own deletion/reset path

The Privacy screen exposes **Delete learned words and data**, described as
clearing "all on-device data that Gboard has saved to improve your typing and
voice typing experience." This is the only user-facing control over the
learned model that was found. It is destructive, not an export/import path.

## 4. Non-root access matrix

| Route | Result |
|---|---|
| `adb shell ls /data/data/com.google.android.inputmethod.latin` | `Permission denied` (shell UID 2000) |
| `adb shell run-as com.google.android.inputmethod.latin` | `package not debuggable` |
| `/sdcard/Android/data/com.google.android.inputmethod.latin` | Does not exist |
| `content://user_dictionary/words` | Provider exists; query returned no rows. Gboard holds `READ/WRITE_USER_DICTIONARY`, but this is not Gboard's personal-dictionary store. |
| Gboard `WebDebugBridgeContentProvider` (`...latin.wdb`) | Exported, but query returned `No result found`; no data-export interface observed |
| Gboard `tracing` provider | Not exported; `SecurityException` for shell |
| Gboard `clipboard_content` provider | Not exported; `SecurityException` for shell |
| Gboard file providers | Not exported |
| `adb backup` / `bu backup` | No app payload on this targetSdk 37 build |
| Shizuku (ADB mode) | Installed but not running. ADB-mode Shizuku runs as UID 2000; it can use shell APIs but cannot read another app's `/data/user/0` sandbox without root. Root mode was explicitly out of scope. |
| UI automation (`uiautomator`) | Can read the visible personal-dictionary list and menu options, but not the native user-history model or scores. Bulk extraction of 7k rows this way would be slow, lossy and still weightless. |

## 5. Realistic migration assessment

### 5.1 What can be migrated now

| Data | Mechanism | Status / limits |
|---|---|---|
| Learned words (7,327 records) | Gboard Personal Dictionary v2 import | Device-verified in the earlier round-trip: 7,238 unique rows retained 100 %. Current archive carries all rows under **All languages**. |
| Explicit shortcuts, if present | Same v2 import | Supported by the importer; not exercised by the current Apple vocabulary archive (0 shortcut rows). |
| Locale hint / POS tag | v2 `language_tag` and `pos_tag` | Supported fields. Apple model directory names are hints, not confirmed BCP-47 classifications; the current export deliberately leaves them empty. POS tags are only persisted for Japanese in Gboard's DB. |

### 5.2 What cannot be migrated through a supported mechanism

| Data | Why |
|---|---|
| Usage counts / frequencies | No column in `PersonalDictionary.db`; no field in the importer. |
| Timestamps / recency | Same. Apple timestamps are preserved only in the private research JSONL. |
| Prediction scores / weights | Personal dictionary has no weight field. Gboard's native `DynamicLm` weights are internal and not user-writable. |
| 165,660 n-grams and context data | No import API, provider or file format. Gboard's user-history model is populated by typing, not by dictionary import. |
| Apple token IDs | Gboard uses a different tokenizer/model; IDs are not portable. |
| Apple model files (`dynamic.dat`, etc.) | Gboard has its own `DynamicLm` protobuf format; no compatibility. |

### 5.3 Gboard-to-Gboard backup, not Apple-to-Gboard import

Gboard's `user_history` backup provider means Android Auto Backup or
device-to-device transfer may carry a Gboard user-history model to another
Android device. That is a **Gboard-to-Gboard** mechanism:

* it is not a user-accessible file format;
* it is not a route for injecting Apple n-grams or weights;
* it is flag-gated and quota-limited (5/25 MiB);
* restore is controlled by Android/Google, not Gboard's dictionary importer.

A future controlled experiment could check whether a Google backup/restore
actually retains user history, but it would say nothing about Apple data
portability.

## 6. Unknowns and next research

1. **Exact `DynamicLm` on-disk location and protobuf schema.** Obfuscated
   classes and app-private storage prevent non-root inspection. A rooted
   spare device or a legitimate app-data export would be required; both are
   outside the current rules.
2. **Whether `enable_backup_delight5_personalized_data` is enabled on this
   device.** The provider exists, but its runtime activation was not
   observable.
3. **Whether imported personal-dictionary words receive a default
   personalisation weight and how they interact with user history.** A
   controlled-typing experiment on a spare device could measure suggestion
   ranking, but would not transfer Apple weights.
4. **Whether Gboard's Android user-dictionary auto-import can carry a
   frequency.** Gboard requests `READ/WRITE_USER_DICTIONARY` and contains
   auto-import strings, but the system provider was empty and no import was
   attempted. This is an untested hypothesis, not a supported route.
5. **Locale mapping.** Whether to map Apple model directory hints (`en`,
   `mk`, …) to Gboard BCP-47 tags, or keep everything under All languages.
   The current device-verified archive uses empty tags.

## 7. Privacy and evidence handling

* No vocabulary, n-grams, personal paths, account identifiers, device serial
  numbers or network addresses are recorded in this document.
* The APK, decompiled classes and temporary UI dumps were kept in `/tmp` and
  deleted after the investigation. No app data archive was obtained.
* The only device commands used were read-only metadata queries, a
  package-scoped `adb backup` that produced no payload, provider queries, and
  UI inspection. No Gboard setting was changed and no import was attempted.
* Static inspection of a proprietary APK is documented for interoperability
  research; no third-party code is copied into this repository.

## 8. References

* Android 12 behaviour change, `RESTRICT_ADB_BACKUP`:
  <https://developer.android.com/about/versions/12/behavior-changes-12>
* Android 12 compatibility framework changes:
  <https://developer.android.com/about/versions/12/reference/compat-framework-changes>
* Android Auto Backup:
  <https://developer.android.com/identity/data/autobackup>
* Shizuku API (ADB mode is UID 2000; cannot read other apps' private data):
  <https://github.com/RikkaApps/Shizuku-API>
* Shizuku setup:
  <https://shizuku.rikka.app/guide/setup/>
* Project format notes:
  [gboard_personal_dictionary.md](gboard_personal_dictionary.md),
  [../experiments/gboard-roundtrip-2026-12-12.md](../experiments/gboard-roundtrip-2026-12-12.md)
