# Apple native implementation of `dynamic.dat` / DynamicDictionary-9

Investigated 2026-12-17 on the local macOS installation, read-only. The goal was
to identify the frameworks that read, write and manage these files, and to test
whether the native implementation exposes the algorithm behind the 16-bit
prefix identifiers, the lexicon-flag relationship, the `0xC0` class, or the
`dynamic.dat` serializer.

No Apple binary, disassembly listing, extracted vocabulary or personal path is
in the repository. Only symbol names, public API names, resource keys and
conclusions are recorded here.

## Method and evidence

* Located candidate images in the local dyld shared cache under
  `/System/Volumes/Preboot/Cryptexes/OS/System/Library/dyld/`.
* Used `dyld_info -all_dyld_cache -exports`, `-objc` and `-disassemble`, plus
  `strings -a` over the cache subfiles and installed SDK `.tbd` stubs.
* Used the installed `Info.plist` files only to confirm resource names and type
  codes. No language-model words were printed.
* Read-only: no system file, SIP state, account, backup or language model was
  modified; no private API was invoked.

## Framework ownership (confirmed by exported symbols and strings)

| Image | Evidence | Role |
|---|---|---|
| `LanguageModeling.framework` | `LMLanguageModel*Dynamic*`, `LMVocabularyGetClassForTokenID`, `LMLexiconIDConverter*`, `LM::DynamicLanguageModel`, `LM::DynamicData`, `LM::DynamicLexiconImpl`, `LM::LegacyDynamicLexicon`, `LMResourceLoader.cpp` | Primary owner of dynamic language-model state, dynamic token IDs, dynamic lexicon and dynamic resource serialization. |
| `Lexicon.framework` | `LXLexiconWrite`, `LXLexiconSerializedSize`, `LXLexiconAddEntryWithTokenID`, `LXLexiconGetTokenIDForUTF8String`, `LXEntryGetTokenID`, `LXCursorHash` | Lexicon storage and serialization layer; dynamic-lexicon file is an `LXLexicon`-style container. |
| `KeyboardServices.framework` | Exact strings `dynamic.dat`, `dynamic.lm`, `DynSize`, `DynDate`, `+[_KSUserWordsInfo filesForLanguage:]` | Path, size, date and cleanup/lifecycle management. It does not expose a parser or serializer for the body. |
| `TextInputCore.framework` | `TIKeyboardInputManager loadDictionaries`, `pathToStaticDictionary`, `DynamicDictionarySpecializations`, `mul-dynamic.lm/dynamic-lexicon-*.dat`, TextInput-family `TITokenID=II` metadata | Input-method integration: selects and loads static/dynamic dictionaries and carries token IDs. |
| `Montreal.framework` | `MRL*` neural-model symbols referenced by LanguageModeling | Inference backend only; not the dictionary file-format owner. |

`TextInput.framework` contains resources and public-facing input metadata, but no
evidence was found that it parses `dynamic.dat`. `DifferentialPrivacy.framework`
is used by token-usage recording APIs and is not a format owner.

## Confirmed findings

### 1. Language-model token IDs are 32-bit, not 16-bit

Disassembly of `LMLanguageModelGetDynamicTokenIDRange` reads two 32-bit fields
from the language-model implementation:

* low dynamic token ID from `+0xb0`;
* high dynamic token ID from `+0xb4`;
* the high value is ORed with `0x80000000` before being returned.

Therefore the dynamic token-ID range is a 32-bit token space whose dynamic range
is marked by the high bit.

TextInput-family debug metadata independently represents `TITokenID` as `{II}`,
two unsigned 32-bit fields. This is a 64-bit composed value, not a 16-bit ID.

**Implication:** the 16-bit `[value]` field in the `dynamic.dat` prefix is not an
`LMLanguageModel` token ID.

### 2. Montreal ID conversion is not the prefix hash

`LMCreateMontrealIDsFromLMTokenIDSequence` allocates an output array sized
`input_count * output_element_size`, then calls a virtual Montreal ID mapper for
each 32-bit LM token ID. The mapper writes 32-bit Montreal IDs. It does not
generate the 16-bit prefix field.

### 3. Vocabulary class lookup is table/map lookup, not a word hash

`LMVocabularyGetClassForTokenID` dispatches into `VocabularyImpl`. The internal
routine performs a lookup in the vocabulary's token map and returns the class
stored in the associated class table. No exported API named or shaped like a
16-bit vocabulary-ID generator was found.

This establishes the native notion of a **token class**, but it does not expose
the `dynamic.dat` prefix code as that class.

### 4. Lexicon cursor hash is 64-bit and path-based

`LMLexiconCursorHash` calls a virtual cursor hash and XORs the per-cursor
results over the cursor stack. It is a 64-bit lexicon-cursor hash, not a 16-bit
vocabulary identifier and not the prefix key.

### 5. `Lexicon.framework` owns lexicon serialization

* `LXLexiconWrite` and `LXLexiconSerializedSize` are thin virtual-dispatch
  wrappers: they load a method from the concrete lexicon vtable
  (`+0x18` for write, `+0x20` for serialized size) and tail-call it.
* `LXEntryGetTokenID` reads a 32-bit token ID from the concrete entry.
* `LXLexiconAddEntryWithTokenID` and related APIs confirm that token IDs are
  supplied/stored as 32-bit values.
* Strings in `LanguageModeling` reference dynamic lexicon trie initialization,
  `DynamicLexiconImpl`, and `dynamicids` version/range/limit checks.

The concrete `LexiconImpl` serializer is an internal, non-exported
implementation. Its exact byte layout is not recoverable from exported symbols
alone.

### 6. `dynamic.dat` is the `DynamicData` resource, not the dynamic lexicon

The installed bundle metadata consistently declares four resources:

| Resource name | Type | File |
|---|---:|---|
| `dynamic-lexicon` | 36 | `dynamic-lexicon.dat` |
| `dynamic` | 3 | `dynamic.dat` |
| `tags` | 8 | `tags.dat` |
| `meta` | 9 | `meta.dat` |

Validation across the locally installed bundles:

* 27 `Info.plist` files inspected;
* 25 have the exact resource signature above (two differ only in array order);
* 25 declare `LexiconMigrationStage = 1`; two omit it;
* 11 bundles contain all four `.dat` files;
* 15 additional bundles contain `dynamic.dat`, `meta.dat` and `tags.dat` but no
  `dynamic-lexicon.dat`; one bundle contains only `Info.plist`.

This confirms that `dynamic.dat` is the `dynamic` resource, not the
`dynamic-lexicon` resource.

### 7. Reachable serialization layers

`LanguageModeling.framework` exports the public control surface:

* `LMLanguageModelFlushDynamicData`
* `LMLanguageModelResetDynamicData`
* `LMLanguageModelGetDynamicDataSize`
* `LMLanguageModelDumpDynamicData`
* `LMLanguageModelCopyDynamicModelBundlePath`

The flush entry point calls the internal `LM::LanguageModel::flushDynamicData`.
Class metadata and strings identify the associated internal types:

* `LM::DynamicData`
* `LM::DynamicLanguageModel`
* `LM::DynamicLanguageModelMetadata`
* `LM::DynamicLexicon`
* `LM::DynamicLexiconImpl`
* `LM::LegacyDynamicLexicon`
* `LM::DynamicLanguageModelPredictionEnumerator`

`LMResourceLoader` contains the resource key `DynamicData` and the errors
`dynamic resource serialization failed: %@` / `...: %d (%s)`. Its string
neighbourhood also contains `dynamic.lm`, `lexicon.plist`, `model.txt`,
`cache.txt`, `recency.txt` and the resource-container key `resources`.

The dynamic-language-model state is therefore serialized through the internal
`LM::DynamicData` / resource-loader path. `dynamic-lexicon.dat` is separately
written through the `LXLexicon` layer (`LXLexiconWrite`,
`LXLexiconSerializedSize`).

The exact `dynamic.dat` byte grammar and the serializer function bodies are not
exported and were not recovered from the stripped shared cache.

## Answers to the specific questions

### 16-bit vocabulary identifier generation algorithm

**Not identified.** The native APIs found use 32-bit LM token IDs and 64-bit
composed `TITokenID` values. No exported or string-named 16-bit hash/ID
generator was found. The prefix field therefore belongs to a different,
serialized identifier space than the native LM token IDs.

Data-level density measurements do not support a single uniform hash:

* `en` `0xC0`: 1010 values spanning 1..1579, 734 consecutive steps, fill 0.640;
* `en` other classes: 4250 values, 4201 distinct, values spread over the full
  16-bit range;
* small models: non-`0xC0` entries are nearly all distinct; `0xC0` values are
  small and sometimes fully dense (e.g. 1,2 in `de`; 1 in `nl`).

This is consistent with `0xC0` carrying allocated/range-local IDs while other
classes carry wider distributed keys, but no native algorithm confirms that
interpretation.

### Relationship between lexicon flags and language-model identifier classes

**Data-level relationship confirmed previously; native symbol-level rule not
found.** Prefix code populations match DynamicDictionary-9 record-flag
populations exactly for every non-zero class in the ten small models, and use
the same alphabet at about 72.5% class coverage in `en`. The native code proves
that LM token classes exist and are looked up per token ID, but it does not
expose a mapping from the serialized prefix byte to the lexicon record flag
byte.

### Special `0xC0` identifier class

**Not identified natively.** No `0xC0` class constant, symbol, enum name or
branch was found in the LanguageModeling disassembly. Strings do not name a
`0xC0` token class. The data-level properties (small dense values, unique
24-bit entries, the same code alphabet as lexicon flags) remain the only
evidence.

### `dynamic.dat` serialization and deserialization routines

**Identified at the layer/class level, not at byte-layout level.**

* Public triggers: `LMLanguageModelFlushDynamicData`,
  `LMLanguageModelResetDynamicData`, `LMLanguageModelGetDynamicDataSize`,
  `LMLanguageModelDumpDynamicData`.
* Internal state/type: `LM::DynamicData`,
  `LM::DynamicLanguageModel`, `LM::DynamicLanguageModelMetadata`.
* Resource layer: `LMResourceLoader` with key `DynamicData` and serialization
  error strings.
* Separate lexicon layer: `LXLexiconWrite` / `LXLexiconSerializedSize` and
  `LM::DynamicLexiconImpl` / `LM::LegacyDynamicLexicon`.

The actual serializer body is virtual/internal and not named by an exported
symbol. Exact serialization grammar remains unresolved.

## Rejected hypotheses

* **Prefix 16-bit value = LM token ID** — rejected: native token IDs are 32-bit;
  dynamic token IDs use a 32-bit high-bit-marked range; `TITokenID` is two
  32-bit words.
* **Prefix 16-bit value = Montreal ID** — rejected: Montreal conversion maps
  32-bit LM token IDs to 32-bit Montreal IDs.
* **Prefix 16-bit value = `LMLexiconCursorHash`** — rejected: cursor hash is a
  64-bit XOR over cursor-path hashes.
* **`0xC0` is an exported/named LM token class** — no supporting symbol,
  constant or string was found.
* **KeyboardServices owns the dynamic.dat parser/writer** — rejected: its
  strings and API surface cover path, size, date and cleanup only.
* **`dynamic-lexicon.dat` and `dynamic.dat` share a writer** — rejected at the
  layer level: the former goes through `LXLexicon`, the latter through the
  dynamic-model resource data path.

## Limitations

* The shared cache is stripped of local C++ symbols. Most concrete
  implementations (`LexiconImpl`, dynamic-data serializer) are only reachable
  through virtual dispatch and have no exported names.
* No private API was called, so no runtime tracing, breakpointing or
  instrumentation was used.
* No Apple binary or disassembly is stored in the repository.
* No identifier algorithm was accepted or implemented; existing strict parsers
  remain unchanged.
* The `en` 387-entry count difference and the exact `dynamic.dat` body grammar
  remain unresolved.

The dump/load API was subsequently validated against a private model copy; see
[`lm_dump_api.md`](lm_dump_api.md) for the established signatures, documented
dump contents and aggregate-only utility.

## Recommended next research

1. Recover the concrete `LexiconImpl` and dynamic-data serializer boundaries
   using symbolication/local diagnostics, without publishing Apple code.
2. Determine whether the `dynamic` Type 3 resource loader appends `.dat`
   directly and whether it uses a generic archive format.
3. Test the allocated-ID interpretation of `0xC0` against record insertion
   order and dynamic token-ID limits, using aggregate-only statistics.
4. Decode `TITokenID`'s two 32-bit fields in TextInputCore to see whether either
   field relates to the 24-bit prefix values.
