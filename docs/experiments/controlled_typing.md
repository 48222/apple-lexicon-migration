# Controlled typing experiments

Goal: confirm the *semantics* of the DynamicDictionary-9 fields (count,
timestamp, prefix bytes) by observing the lexicon before and after controlled
typing. The record layout is already validated; this answers "what does each
field mean".

## Why not type into Terminal?

Typing into the terminal does **not** reliably reach Apple's keyboard learning
path. Input sent to a terminal program is consumed by that program and does not
run through the same text-input / language-model pipeline as a normal app. Use a
**native GUI text field** instead:

* Notes, TextEdit, or the Messages compose box.
* The native on-screen keyboard, or a real physical keyboard, with the target
  language as the active input source.

## Workflow (needs physical interaction — operator drives)

1. Start a scenario (captures a baseline of every lexicon's words to a private
   file, and prints instructions):

   ```bash
   akm experiment start --scenario repeated_usage
   ```

   This writes `baseline_words.json`, `scenario.json` and `instructions.txt`
   to `~/KeyboardMigration-private/experiments/` (owner-only permissions).

2. Follow the printed instructions exactly: open a native app, type each
   invented marker the indicated number of times, commit with space/Return,
   and wait a few minutes so the language model service flushes to disk.

3. Capture the aftermath and diff:

   ```bash
   akm experiment finish
   ```

   The report shows, per lexicon: records before/after, how many words were
   added/removed, whether the *typed markers* appeared, and per-word changes to
   the count and timestamp fields (values only for words present in both
   snapshots).

## Scenarios

| Scenario | What it tests |
|---|---|
| `repeated_usage` | Does typing a word N times increase a counter? (count-field semantics) |
| `capitalisation` | Does a capitalised form fold into one record or create a new one? |
| `multilingual` | With a second input source active, does the marker land in that language's lexicon? |

## Interpreting results

* Marker appears, count-field unchanged, timestamp unchanged → count is not a
  plain usage counter, or updates lazily.
* Marker appears and count-field changes monotonically with repeat count →
  strong evidence the count field is a usage counter (upgrade hypothesis →
  confirmed).
* Marker appears in a *different* language directory than expected → the
  record carries a language association elsewhere (prefix bytes?).

Results are written to private files; only aggregate/structural summaries
belong in the public research log.
