# Project orientation
Repository: `abuzucom/agents-personas`. It holds PR reviewer personas.
Policy source: `abuzucom/agents` at `122dbc7` (v2.92.0).

## Commands
- `python scripts/run_tests.py`
- `make lint PYTHON=python`
- `ruff check engine tools/release_personas.py`
- `ruff format --check engine tools/release_personas.py`

Both cover a subset of `make lint-code`. CI runs the full target.
