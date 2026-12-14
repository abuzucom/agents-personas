# Project orientation
Repository: `abuzucom/agents-personas`. It holds PR reviewer personas.
Policy source: `abuzucom/agents` at `322dc78` (v2.81.1).

## Commands
- `python scripts/run_tests.py`
- `make lint PYTHON=python`
- `ruff check engine tools/release_personas.py`
- `ruff format --check engine tools/release_personas.py`

Both cover a subset of `make lint-code`. CI runs the full target.
