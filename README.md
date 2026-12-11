# Apple Keyboard Migration

**Research-stage project — implementation pending.**

A proposed offline, open-source utility for recovering personalised Apple keyboard vocabulary and text replacements and exporting them to portable formats, starting with Gboard on Android.

The project investigates learned dictionaries and language model artefacts on macOS and, where lawfully accessible, iOS. It is not a tool for the macOS Dictionary application's built-in word-definition dictionaries. It does not claim to migrate Apple's prediction engine or all of a user's iPhone typing history.

## Goals
- No jailbreak or full phone backup required for the initial macOS workflow.
- Discover all available language models and supported sources, with explicit optional iOS inputs.
- Decode binary formats with documented evidence rather than blindly carving strings.
- Preserve multilingual, transliterated and technical vocabulary.
- Review and selectively export local data to Gboard, JSONL, CSV and plain text.
- Keep private keyboard history on the user's device.

## Start here
- [Project plan](docs/PROJECT_PLAN.md)
- [Initial binary-format findings and research protocol](docs/FORMAT_RESEARCH.md)
- [Privacy and publication rules](docs/PRIVACY.md)
- [Coding agent instructions](AGENTS.md)

All CLI examples in the plan describe the target interface, not currently working commands. No parser, release or public GitHub repository has been created by this planning bundle. Suggested licence: MIT, subject to maintainer approval. Apple and Gboard are trademarks of their respective owners; this project is independent.
