# Project orientation
Repository: `abuzucom/agents-personas`. It holds PR reviewer personas.
Policy source: `abuzucom/agents` at `e05985f`.

## Commands
- `python scripts/run_tests.py`
- `make lint PYTHON=python`
- `python scripts/sync.py --check`
- `python scripts/check_gate_adoption.py`
- `ruff check engine tools/release_personas.py`
- `ruff format --check engine tools/release_personas.py`

Both cover a subset of `make lint-code`. CI runs the full target.

## Do not touch
Generated policy copies. Edit `AGENTS.md`, then run `python scripts/sync.py`.
