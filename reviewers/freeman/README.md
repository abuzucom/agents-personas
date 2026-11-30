# Freeman

Freeman reviews test suites. Freeman checks that existing tests guide and protect development. Freeman surfaces bad
tests and missing tests. Freeman does not nitpick.

Every Freeman file starts in this repository.

## Policy

[`AUDIT.md`](AUDIT.md) is the hub. Each class entry ends with a pointer to its family file under `docs/checks/`. The
bundle `bundles/tests-full.md` joins the hub and the nine family files. Every mode sends the bundle as the system
prompt.

| Family | Classes | File |
|---|---|---|
| T1 Assertion reliability | T1.1 to T1.4 | `docs/checks/T1.md` |
| T2 End-to-end flows | T2.1 and T2.2 | `docs/checks/T2.md` |
| T3 Edge inputs | T3.1 | `docs/checks/T3.md` |
| T4 Failure and recovery | T4.1 to T4.4 | `docs/checks/T4.md` |
| T5 Integration | T5.1 | `docs/checks/T5.md` |
| T6 Determinism | T6.1 to T6.3 | `docs/checks/T6.md` |
| T7 Maintainability and efficiency | T7.1 to T7.6 | `docs/checks/T7.md` |
| T8 Unit coverage | T8.1 to T8.3 | `docs/checks/T8.md` |
| T9 Performance and resilience suites | T9.1 | `docs/checks/T9.md` |

| Tier | Effect |
|---|---|
| Blocking | Any finding gives BLOCK. |
| Escalate | Any finding gives NEEDS-HUMAN. |
| Graded | Freeman rates each finding. HIGH gives BLOCK. |
| Advisory | Always LOW. The verdict stays unchanged. |

## Modes

| Engine mode | Runs | Final line |
|---|---|---|
| `tests` | pull request review, the default | `VERDICT: APPROVE`, `BLOCK`, or `NEEDS-HUMAN` |
| `file` | local | `RISK: HIGH` to `NONE-FOUND` |
| `piece` | local | `RISK (partial): <level>` or `NEEDS-HUMAN` |
| `wholesale` | local | `RISK: HIGH` to `NONE-FOUND` |
| `contract` | local | `CONTRACT: COMPLETE`, `GAPS`, or `NEEDS-HUMAN` |
| `triage` | local | `FAILURE: FLAKY`, `CONSISTENT`, `REGRESSION`, `PERFORMANCE`, or `NEEDS-HUMAN` |

## Options

| Option | Type | Purpose |
|---|---|---|
| `critical_flows` | string | Declared critical flows |
| `test_layout` | string | Path globs per test layer |
| `include_advisory` | boolean | Advisory classes in the `tests` mode |

The manifest marks all three options trusted. The engine places the values in `TRUSTED_CONTEXT.options`.

## Editing the prompt

Edit `AUDIT.md` or a file under `docs/checks/`. Then rebuild the bundle:

```bash
python engine/build_bundle.py reviewers/freeman
```

## Verifying changes

- `python engine/build_bundle.py reviewers/freeman --check` fails when the bundle differs from its sources.
- `python reviewers/freeman/scripts/check_audit_policy.py reviewers/freeman` checks the hub and the family files.
- `python engine/run_eval.py --persona freeman` checks the eval case structure.
- `tests/test_freeman_persona.py` runs `scripts/check_hedging.py` on every prompt file and requires no finding.
- `tests/test_freeman_eval_coverage.py` requires a positive case and a negative case for every check.
