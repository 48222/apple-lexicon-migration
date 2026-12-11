# Agent instructions

Read `README.md`, `docs/PROJECT_PLAN.md`, `docs/FORMAT_RESEARCH.md`, and `docs/PRIVACY.md` before implementing anything. Work in small, tested increments. This is a research-first, offline migration utility, not a finished decoder.

## First assignment
1. Initialise a Python 3.11+ package with a `src/` layout, standard-library runtime dependencies, pytest, and ruff. Add CI for macOS, Linux and Windows using synthetic fixtures only.
2. Implement read-only `discover` and `inspect` commands as specified in the plan. Report relative source IDs, file sizes, format signatures and aggregate counts; never print words by default. Discover all language directories, not just English. Do not request a full iPhone backup or elevated permissions.
3. Implement a synthetic fixture generator and a strict experimental DynamicDictionary-9 parser. Validate its hypotheses against local owner-provided samples; do not assume the header integer is an entry count. Resolve ambiguous boundaries before declaring success. Preserve unknown metadata verbatim only in private local outputs. Document every confirmed/inferred/unknown field.
4. Implement normalised records, CSV/JSONL review export, and Gboard v1/v2 writers. Ask the operator for a locally exported, synthetic Gboard reference ZIP, and verify exact format and actual device import before calling either writer compatible. A ZIP must not be produced from a failed parse by default.
5. Run tests and the local discovery command. Return a summary of aggregate findings, commands, test results, blockers and next research steps, never the actual learned vocabulary. Do not publish or push anything without explicit approval.

## Rules
- Original files are read-only. No changes to system language models, no disabling system protections, no automatic privileged access.
- Never upload or commit real dictionaries, database contents, backup files, personal paths, hex dumps from real files or extracted vocabulary. Keep input samples and outputs outside the git checkout; use invented words for all public fixtures. Do not read or send real personal content to cloud agents; use a deterministic local program and return only sanitised structural results. If more local evidence is necessary, provide a local diagnostic and explain its output.
- Preserve UTF-8, case, script and source provenance. Do not silently turn transliteration into another script, guess a language, invent weights, or filter legitimate technical tokens. Never mistake byte-string carving for a verified parser.
- Document incomplete support; unknown formats fail safely. Prefer deterministic parsing and explicit bounds checks over regex/string extraction. Best-effort carving is an explicitly requested diagnostic only, labelled low confidence.
- Do not access an Apple account, download cloud data, create a backup, or send data to external services automatically. No telemetry.
- Use synthetic fixtures with known expected outputs; include malformed and adversarial inputs. Do not copy third-party implementation code without checking its licence and attribution requirements.
- The operator chooses the final repository name, licence and publication timing. No claims of official affiliation or complete prediction-model transfer.
