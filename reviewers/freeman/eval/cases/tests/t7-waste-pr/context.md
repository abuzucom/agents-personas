`tests/data/full_catalog.json` holds 180 MB. Every test in `tests/test_pricing.py` takes `database` and `catalog`,
parametrizes over `CASES`, and writes a report file to disk. The discount rounding logic has tests only in the
Playwright e2e suite. The CI workflow runs the whole suite on one runner with no dependency cache.
