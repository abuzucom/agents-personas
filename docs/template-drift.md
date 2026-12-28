# Template drift

This file records local differences from the `abuzucom/agents` template.
The template revision is `122dbc77eb2f087285ae5fbed471e8c2a13a8ca0` (v2.92.0).
The previous revision was `322dc78` (v2.81.1).

## Taken

- `AGENTS.md` and all eight synchronized copies. `scripts/sync.py` generates
  the copies.
- Every file under `scripts/`, `hooks/`, and `tools/hook-trace/` except the
  files listed below.
- `broker/`, `integrations/pi/`, and `.pi/settings.json`.
- Every skill under `skills/`, `.claude/skills/`, and `.agents/skills/`.
- `docs/enforcement-matrix.md` and `docs/gate-internals.md`.
- Every file under `tests/` except the modules listed below.
- `.claude/settings.json`, `.codex/config.toml`, `.codex/hooks.json`,
  `.gemini/settings.json`, and `.agents/hooks.json`.
- `shared-files.json`, `hook-coverage-baseline.json`, and
  `.local-path-allowlist`.
- `.gitattributes`, `.editorconfig`, `.claudeignore`,
  `.pre-commit-config.yaml`, `requirements-checkers.txt`, and `Makefile`.
- `docs/agent-policy/adoption.md`, `enforcement.md`, `clients.md`,
  `github.md`, and `security.md`.
- `.github/workflows/sync-check.yml`, `agents-compliance.yml`,
  `agents-md-compliance.yml`, `gate-integrity.yml`, and
  `immutable-conflict-check.yml`.
- `DRIFT.md`, `adopters/`, `SECURITY.md`, `SECURITY.md.example`,
  `CONTRIBUTING.md.example`, and `plan/HANDOFF.md.example`.

## Declined

- The template `.github/workflows/release.yml`, `policy-size-report.yml`, `security-review-pr.yml`,
  `quality-review-pr.yml`, and `persona-review-labels.yml`. The source
  repository owns these workflows.
- The template `hooks/workflow-scripts.local.txt`. It lists the source
  `scripts/release.py` forms.
- `docs/agent-policy/source-orientation.md`, `docs/gate-threat-model.md`,
  `docs/pr-security-review.md`, `docs/review-read-check-coverage.md`, and
  `policy-digests.json`. These belong to the source repository. Two messages
  in `scripts/check_hook_coverage.py` still name `docs/gate-threat-model.md`.
- `.github/PULL_REQUEST_TEMPLATE.md`, `.github/ISSUE_TEMPLATE.md`, and
  `.github/FUNDING.yml`.
- `scripts/advance_personas_pin.py`. It moves the persona pin of the source
  repository.
- The test modules below read declined files.

| Module | Declined dependency |
|---|---|
| `test_advance_personas_pin*.py` (six modules) | `advance_personas_pin.py` |
| `test_freeman_review_inputs.py` | `quality-review-pr.yml` |
| `test_freeman_review_wiring.py` | `quality-review-pr.yml` |
| `test_freeman_skip_scope.py` | `quality-review-pr.yml` |
| `test_head_sha_guard_execution.py` | three declined workflows |
| `test_sha256_head_sha_wiring.py` | three declined workflows |
| `test_persona_caller_manifest_digest.py` | `persona-review-labels.yml` |
| `test_persona_label_review_wiring.py` | `persona-review-labels.yml` |
| `test_scan_and_hash_wiring.py` | checker installs in declined workflows |
| `test_policy_distribution.py` | source local policy block in `AGENTS.md` |
| `test_policy_marker_names.py` | `source-orientation.md` |
| `test_policy_size_report_hardening.py` | `policy-size-report.yml` |
| `test_policy_size_report_wiring.py` | `policy-size-report.yml` |
| `test_quality_review_wiring.py` | `quality-review-pr.yml` |
| `test_security_review_wiring.py` | `security-review-pr.yml` |
| `test_release_assets.py` | `release.yml`, release assets |
| `test_release_build_target.py` | `release.yml`, release assets |
| `test_release_bundle_signer.py` | `release.yml` |
| `test_release_draft_lookup.py` | `release.yml` |
| `test_release_draft_refresh.py` | `release.yml` |
| `test_release_hardening.py` | `release.yml`, source `README.md` |
| `test_release_latest_stable.py` | `release.yml` |
| `test_release_step_execution.py` | `release.yml` |
| `test_release_workflow_wiring.py` | `release.yml` |
| `test_review_verdict_execution.py` | `security-review-pr.yml`, `quality-review-pr.yml` |
| `test_review_verdict_producer.py` | `security-review-pr.yml`, `quality-review-pr.yml` |
| `test_source_publishing_scripts.py` | source `hooks/workflow-scripts.local.txt` |

## Kept local test files

Each module shares a name with a template file and holds local content.

| Module | Local content |
|---|---|
| `test_adoption_expiry_parsing.py` | tests of the local expiry parser |
| `test_check_conflict_markers.py` | a shorter set of checker tests |
| `test_complete_gate_adoption_main.py` | a larger share of the shard limit per script run |
| `test_pi_broker.py` | one pin per class in `BrokerStateTest` |
| `test_security_checkers.py` | cases for the locally banned model |
| `test_windows_shard_timeout.py` | the macOS and hook coverage limits |

Two local modules cover template cases that the modules above leave out:

- `test_conflict_marker_edge_cases.py` covers UTF-16 files, replace refs,
  sparse checkouts, backslash paths, and control characters.
- `test_gate_integrity_head_sha.py` runs the head SHA guard of
  `gate-integrity.yml`. The module needs Node.

## Current drift

- `.github/workflows/release.yml` is a local workflow. It replaces the
  declined template workflow of the same name. `tools/release_personas.py`
  builds its files. The template `scripts/release.py` stays unused. The
  template `test_release_*.py` modules stay declined.
- `.compliance-tree-exemptions.json` is a local manifest. It lists the
  five `*-review-pr.yml` callers and `stop-requested-notice.yml` for the
  reviewed `pull_request_target` rule set of
  `scripts/check_compliance_tree.py`. Each entry pins the workflow
  SHA-256 and the bound wrapper SHA-256. A caller or wrapper edit needs a
  matching manifest pin. `reviewers/*/eval/cases/` skips the Rule 7 scan.
  The eval cases hold planted defects. The active human approved each
  entry on 2026-11-26.
- 447 persona and engine test names shrink to at most five words after
  `test_`. Two test comments drop personal pronouns. The adopted
  `tests/test_check_all_test_names.py` enforces both rules. Names changed.
  Test bodies and assertions stayed the same. The active human approved the
  renames under Rule 3 on 2026-11-25.
- `AGENTS.md` holds the policy section of `--print-adoptable` output only.
  That output also appends `docs/agent-policy/` and orientation files.
  `scripts/sync.py` appends those files again during copy generation. An
  unmodified copy of the full output exceeds the 64 KiB policy size limit.
- `docs/project-orientation.md` stays below 404 bytes. Assembly appends it to
  the policy. The template policy leaves 403 bytes below the 64 KiB limit.
- `tests/test_adopter_branch_fixtures.py` holds an unchanged copy of the
  portable `CiBranchFixtureTest` class from the adopted
  `test_ci_branch_fixtures.py`.
  That class gives hook coverage of the valid-branch paths in
  `hooks/enforce_branch_name.py`.
- `Makefile` names this repository's prose files in `PROSE_FILES`.
- `Makefile` adds the `lint-code` target. The target runs ruff, mypy, and
  yamllint from `requirements-dev.txt` over the engine, the personas, the
  matching tests, and the workflows this repository owns. `make lint` stays
  standard-library only.
- `hooks/workflow-scripts.local.txt` holds a review engine section and a
  persona section. The active human approved the persona entries under
  Rule 22 on 2026-11-22. The active human approved the move from the shared
  list on 2026-11-26. `tests/test_engine_script_gate.py` and
  `tests/test_persona_script_gate.py` cover both sections.
- `broker/pi_broker.py` reads only the log tail for an append and keeps a
  checkpoint of the verified log. The template parses the whole log twice per
  decision. `decisions.checkpoint.json` sits beside the log and holds the
  SHA-256 digest of the verified part. A difference or an unusable checkpoint
  runs the full scan. The agent's user can forge the checkpoint. The `status`
  command ignores it and checks every record. The shared
  `docs/gate-internals.md` omits the file. `tests/test_pi_broker_log_cost.py`
  covers the change. The active human approved it under Rule 22 on
  2026-12-28.
- `scripts/banned_models.txt` keeps two entries for one locally banned model.
- `scripts/check_agent_prose_gate.py` names the same prose files in
  `TARGET_FILES`. `tests/test_check_agent_prose_gate.py` requires that list
  to match `sync-check.yml`.
- `scripts/check_hook_coverage.py` keeps the 300 second resource shard limit.
  The template uses 180. The priority list omits two shards of the template
  `test_check_conflict_markers.py`. The local module holds neither class. The
  list adds two shards of `test_gate_transaction_route.py`.
- `scripts/report_adoption_status.py` keeps the local expiry parser and its
  warning text. The parser accepts the ISO 8601 form with a `T` separator.
- `sync-check.yml` names this repository's prose files in the prose and
  ASCII steps. The ASCII step for template files names the three `.example`
  files. This repository holds no `.github` template file.
- `sync-check.yml` sets a 60 second shard limit on the macOS test job and on
  the hook coverage step.
- `integrations/pi/README.md` states that the repository adopts no `.pi`
  directory. The template ships `.pi/settings.json`. The README also links to
  `docs/pi-policy.md`. The template holds no such file. `pin.json` pins the
  README bytes. The text stays unchanged for that reason.
- `.gitattributes` adds line ending rules for the persona files.
- `.gitignore` and `LICENSE` keep the local versions.
- `.local-path-allowlist` keeps one approved entry.
- `.claudeignore` drops the JavaScript entries. This repository holds Python
  only.
- `hook-coverage-baseline.json` is the template file without regeneration.
  `--write-baseline` refuses to run as root. The adopting environment ran as
  root. Every file under `hooks/` except `workflow-scripts.local.txt` is
  byte-identical to the template.
