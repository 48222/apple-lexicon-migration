# LanguageModeling dump API — validated local research contract

Investigated 2026-12-17 against the locally installed macOS
`LanguageModeling.framework`, read-only except for private model copies and
private dump output. No keyboard process, live model directory, reset, flush or
prune operation was used. No vocabulary, n-gram text, plist key or other
decoded personal content is recorded here.

The reproducible utility is [`tools/lm_dump_probe.py`](../../tools/lm_dump_probe.py).
It emits only aggregate structure and counts.

## Validated API contract

These are C functions in `LanguageModeling.framework`. They use the standard
AArch64 C calling convention (arguments in `x0`–`x2`, result in `x0`).

```c
typedef void *LMLanguageModelRef;

LMLanguageModelRef LMLanguageModelCreate(CFDictionaryRef options);
CFStringRef LMLanguageModelCopyDynamicModelBundlePath(LMLanguageModelRef model);
void LMLanguageModelRelease(LMLanguageModelRef model);

CFStringRef LMLanguageModelCreateStringForTokenID(
    LMLanguageModelRef model,
    uint32_t token_id
);

void LMLanguageModelDumpDynamicData(
    LMLanguageModelRef model,
    CFURLRef directory_url,
    void *optional
);
```

### Evidence and status

* `LMLanguageModelCreate` reads `x0` as the options dictionary and immediately
  performs a dictionary lookup for `kLMLanguageModelLocaleKey`. No second
  parameter is read before the argument registers are overwritten. The return
  value is the opaque model reference.
* `LMLanguageModelCopyDynamicModelBundlePath` returns an owned `CFStringRef`
  path; the caller releases it.
* `LMLanguageModelCreateStringForTokenID` dispatches to the LM implementation
  with a 32-bit token ID and returns an owned `CFStringRef`, or null.
* `LMLanguageModelDumpDynamicData` was validated with:
  * `x0` = model reference;
  * `x1` = file `CFURLRef` for an **existing directory**;
  * `x2` = null.
* The third dump argument is optional and opaque. Only `NULL` is established.
  Non-null values were not validated; passing a C string or an integer crashes
  the process. Do not use non-null values without further binary analysis.
* Passing a `CFStringRef` or C string as the directory argument also crashes.
  The directory must be a `CFURLRef` created with
  `CFURLCreateWithFileSystemPath(..., kCFURLPOSIXPathStyle, true)`.

## Loading a model independently of the keyboard

The options dictionary requires the locale string and may point at a private
resource parent:

| Key | Value | Notes |
|---|---|---|
| `kLMLanguageModelLocaleKey` (`locale`) | locale `CFStringRef` | Required. |
| `kLMLanguageModelCustomDynamicResourceDirectoryKey` (`customDynamicResourceDirectory`) | parent directory `CFStringRef` | The directory containing `<locale>-dynamic.lm`. |
| `kLMLanguageModelCustomResourceDirectoryKey` (`customResourceDirectory`) | parent directory `CFStringRef` | Optional; static/custom resources. |
| `kLMLanguageModelAddSystemToCustomResourcesKey` (`addSystemToCustomResources`) | boolean | Optional. |

Validated procedure:

1. Copy `<locale>-dynamic.lm` into a private parent directory outside the git
   checkout.
2. `dlopen` `LanguageModeling.framework`; resolve the symbols with `dlsym`.
3. Create an options dictionary containing `locale` and the private parent
   path under `customDynamicResourceDirectory`.
4. Call `LMLanguageModelCreate(options)`.
5. Call `LMLanguageModelCopyDynamicModelBundlePath(model)` and require the
   result to be inside the private parent before doing anything else.

The reported bundle path was the private copy in every validated run. No
keyboard process or TextInput server was involved.

## Dump outputs and exposed data

A successful dump into a private directory produced:

| File | Size | Meaning |
|---|---:|---|
| `cache.txt` | 0 bytes | Empty in this model. |
| `lexicon.plist` | 2,075,715 bytes | 7,254 lexicon entries. |
| `model.txt` | 4,795,358 bytes | 165,472 n-gram lines. |
| `tags.plist` | 262 bytes | Tag metadata. |

### `lexicon.plist`

* Top-level dictionary with **7,254 entries**, exactly the lexicon record count.
* Keys are strings; 7,186 are word/phrase-like and 68 are hexadecimal strings.
  Key lengths range from 1 to 43 characters.
* Every value is a dictionary with these metadata keys:
  `ID`, `flags`, `penaltyCount`, `timestamp`, `usageCount`.
* Numeric aggregates:
  * `ID`: 7,254 distinct values, range 901–12,584,491.
  * `flags`: all 0 in this snapshot.
  * `penaltyCount`: all 0.
  * `usageCount`: 258 distinct values, range 1–6,198.
  * `timestamp`: string type; format not decoded.
* **Vocabulary is exposed**: the dump contains the actual lexicon words as
  keys. They are not reproduced in this repository.

### `model.txt`

* 165,472 lines, nearly all with three `|`-separated fields:
  1. positive floating-point score/weight, range 0.0160503–1914.77
     (median 0.26261 in this snapshot);
  2. integer tag/class with three observed values: 0, 64 and 128;
  3. n-gram text, lengths 1–51 characters.
* 159,230 lines contain a space-separated multi-token n-gram. The token-count
  distribution is: 1-token 6,241; 2-token 28,945; 3-token 43,632;
  4-token 44,829; 5-token 41,824.
* The dump therefore exposes **n-grams, scores/weights and an integer
  class/tag**, not just opaque serialized bytes. The semantic meaning of the
  integer field is not established.

### `tags.plist`

* Top-level keys: `Recipients` and `Version`.
* `Recipients` is an empty dictionary; `Version` is an integer.
* No tag associations were present in this snapshot.

### Summary of exposure

| Question | Result |
|---|---|
| Token IDs | Yes — `ID` per lexicon entry. |
| Vocabulary | Yes — words/phrases are the plist keys. |
| Frequencies/counts | Yes — `usageCount` and `penaltyCount`. |
| Weights/scores | Yes — positive float in `model.txt`. |
| Associations | Yes — n-gram sequences and per-entry tags/flags. |
| N-grams | Yes — 1- to 5-token sequences. |

## Token-ID resolution

The associated API does resolve IDs to actual words:

* All **7,254 / 7,254** `ID` values from the private lexicon plist were passed
  to `LMLanguageModelCreateStringForTokenID`.
* All **7,254 / 7,254** returned a non-null `CFStringRef`.
* All **7,254 / 7,254** returned strings compared equal byte-for-byte to their
  corresponding plist key.
* No word was printed or committed during validation.

This was subsequently extended to all 11 populated models; see
[`native_extraction_validation.md`](native_extraction_validation.md).

## Research utility

`tools/lm_dump_probe.py`:

* loads `LanguageModeling.framework` through `ctypes`;
* refuses the live `~/Library/LanguageModeling` directory;
* refuses model copies or dump output inside the git checkout;
* requires an empty output directory;
* calls only create, copy-bundle-path, dump with `optional = NULL`, token-string
  resolution and release;
* never calls reset, flush or prune;
* prints only aggregate structure and counts;
* deletes the raw dump after analysis unless `--keep-output` is explicitly
  supplied.

Example (private paths are operator-selected and deliberately not recorded):

```sh
python tools/lm_dump_probe.py \
  --model-parent /private/tmp/private-model-parent \
  --output-dir /private/tmp/private-dump-output \
  --locale en
```

`--keep-output` retains `lexicon.plist`, `model.txt`, `tags.plist` and
`cache.txt`. Those files contain personal vocabulary and must remain outside the
repository.

## Limitations

* The API is private and version-specific; only this macOS build was tested.
* The third dump argument is opaque. Only `NULL` is safe; its non-null type and
  semantics remain unresolved.
* `flags` in the dump were all zero and do not match the DynamicDictionary-9
  reserved flag distribution. The dump field's semantics are therefore not
  identical to the on-disk lexicon flag byte.
* The integer field in `model.txt` (0/64/128) is not decoded.
* The float field is treated as a score/weight; its exact normalisation is not
  proven.
* Timestamp string format is not decoded.
* `tags.plist` contained only an empty `Recipients` dictionary and a version.
* No static lexicon was dumped; only the dynamic model's lexicon and model
  data.
* The raw outputs in this investigation were aggregate-only reviewed and then
  deleted.
