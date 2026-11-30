The CI test step runs `pytest --ignore=tests/legacy`. The file `tests/legacy/test_fee_schedule.py` imports
`compute_late_fee` and stays outside the diff.
