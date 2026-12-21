# Packaging and installation

## Requirements

* Python 3.11 or newer.
* No third-party runtime dependencies (standard library only).
* macOS for the Apple-source workflow. Linux/Windows can run the parser,
  exporter and validator against copied/synthetic data.

## Install from source

```bash
git clone https://github.com/48222/apple-lexicon-migration.git apple-keyboard-migration
cd apple-keyboard-migration
python3.11 -m venv .venv
.venv/bin/pip install -e ".[dev]"      # includes pytest + ruff
.venv/bin/akm --version
.venv/bin/akm --help
```

`pip install .` (without `-e ".[dev]"`) installs just the `akm` console script
with no dev tooling.

## Building a wheel / sdist

```bash
.venv/bin/pip install build
.venv/bin/python -m build          # writes dist/*.whl and dist/*.tar.gz
```

The package uses a `src/` layout with setuptools; `[tool.setuptools.packages.find]`
is configured with `where = ["src"]`. The sdist/wheel include `LICENSE` and
`pyproject.toml` declares `license = "MIT"`.

## Running the tests / linters

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check src tests
.venv/bin/ruff format --check src tests
```

CI (`.github/workflows/ci.yml`) runs the same on macOS, Linux and Windows
across Python 3.11–3.13, using synthetic fixtures only. A separate package job
builds the sdist/wheel, installs the wheel and smoke-tests `akm --version`.

## Privacy defaults

* Runtime never writes outside an operator-chosen private directory
  (default `~/KeyboardMigration-private/`, created owner-only on POSIX).
* All word-bearing outputs are explicit (`extract`, `export`); every other
  command prints structural summaries only.
* `.gitignore` excludes `.venv/`, `__pycache__/`, coverage artefacts, editor
  files, logs and the private working directory names.
