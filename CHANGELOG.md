# Changelog

This file documents every notable project change.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
One deviation applies. A version heading parenthesizes the release date.
The format uses `## [1.2.3] (2026-01-01)` instead of a spaced hyphen.
The house style bans that hyphen. `scripts/check_ascii.py` enforces the ban on
this file.
All dates are UTC.
Each date has one entry. Every change still advances the version. A same-day
change renames that day's heading to the new version and merges its items
into the entry. Dates never decrease. Ask the active human when a date is in
doubt.
This project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.20.13] (2027-01-02)

### Fixed
- A model reply with an oversized integer or deep nesting in `VERDICT_JSON`
  now gets the retry. Such a reply earlier ended the run without a verdict.
  The euler and generay report parsers state the same problem. Both end a
  line at a newline only, as the engine does.
- Hook output without a result and a malformed `result.json` now end in a
  stated error. The bundle builder refuses an absolute source and sorts a
  file name that holds a superscript digit.
- The impact line check of the engine and nine generay line rules take linear
  time with unchanged matches. The freeman test scan walks each file once. A
  dotfile no longer counts as reached by every relative import.
- The eval graders fail a malformed reply or case in place of an exception.
  `validate_registry.py` returns its named status for an unusable schema or
  file. A reply problem quotes at most 80 characters of a reply value in
  generay and freeman.
- The engine refuses a `VERDICT_JSON` above 50 nesting levels. Python 3.14
  reads deeper nesting than it can write again.
- Add `tests/test_review_reply_edge_cases.py`,
  `tests/test_engine_reply_nesting.py`, and
  `tests/test_generay_rule_cost.py`.

## [1.20.10] (2027-01-01)

### Fixed
- The euler leak check no longer counts a cleanup call inside a nested
  function or lambda. That body may never run. Such a call earlier hid a
  real leak.
- A changed `package.json` above the Python integer or nesting limit now goes
  unreviewed. Such a file earlier counted as empty and hid its unpinned
  dependencies.

## [1.20.9] (2026-12-31)

### Fixed
- One crafted pull request file no longer ends a review without a verdict.
  Four line patterns and four loops in the euler, generay, and freeman
  prescans now take linear time with unchanged matches. Oversized integers
  and deep expressions no longer raise in the euler prescan.
- A check that fails on one file now lists that file as unreviewed. Every
  other check still reports its findings. The parser screen does the same
  for a TOML integer above the Python digit limit. One such file earlier
  marked every changed file unreviewed.
- An euler prescan message quotes at most 200 characters of pull request
  text. One long literal earlier filled the whole review envelope.
- The reason of a narration fallback holds fixed text and line numbers only.
  The mode value of a model reply and the text of a persona rule earlier
  reached the pull request comment outside a fence.
- Add `tests/test_prescan_hostile_files.py` and
  `tests/test_engine_reason_text.py`.

## [1.20.8] (2026-12-29)

### Fixed
- A retry after a blank model reply turns the reasoning channel off. The
  `ollama-large` profile shares one 32768 token cap between reasoning and
  report. On pull requests 84, 85, and 86 reasoning spent the whole cap and
  left no report text. The retry reasoned again and ended the same way. Each
  review recorded NEEDS-HUMAN. The retry now leaves the whole cap for the
  report. A retry after a reply with text keeps the reasoning setting. Add
  `tests/test_engine_retry_without_reasoning.py`.

## [1.20.7] (2026-12-28)

### Added
- Adopt the pi client files of `abuzucom/agents`. `integrations/pi/` holds
  the pinned gate extension. `.pi/settings.json` registers it.
  `scripts/check_pi_extension_pin.py` checks the pin. The `pi-extension`
  job in `sync-check.yml` runs the extension tests. The job uses
  `actions/setup-node` v5.0.0, pinned by commit.
- Add the template tests of the v2.92.0 gates. Add
  `tests/test_security_review_fixes.py` and
  `tests/test_security_verdict_fixes.py`. Both cover adopted gates and were
  absent since the v2.81.1 adoption.
- Add `tests/test_conflict_marker_edge_cases.py`. It covers UTF-16 files,
  replace refs, sparse checkouts, backslash paths, and control characters.
- Add `tests/test_gate_integrity_head_sha.py`. It runs the head SHA guard of
  `gate-integrity.yml` under Node.
- `scripts/report_adoption_status.py` reads a token expiry in the ISO 8601
  form with a `T` separator.

### Changed
- Adopt the `abuzucom/agents` v2.92.0 gate set at commit `122dbc7`. The
  update covers hooks, client registrations, the pi broker, shared scripts,
  skills, policy documents, and gate tests. `docs/project-orientation.md`
  records the new pin.
- Five gate behaviors permit more than v2.81.1:
  - The command gate allows `npm view` lookups.
  - The command gate allows 11 more read-only Git commands.
  - An empty `remote.<name>.mirror` value no longer denies a push.
  - An optional `hooks/mcp-read-servers.local.txt` can list MCP read servers.
    This repository holds no such file.
  - The pi gate reads calls through the `mcp` proxy tool.
- `scripts/trusted_gh.py` accepts valid UTF-8 in comment and body drafts.
- `scripts/prose_bans.txt` gains six entries. Drop one newly banned word from
  `reviewers/freeman/docs/checks/T2.md`, the Freeman bundle, and the 0.17.2
  entry below.
- Take `DRIFT.md` and `adopters/` as shipped in v2.92.0.
- Update 14 existing test files for the new gates. Active human approval
  covers each file.
- Keep the local shard limits, prose file lists, expiry parser, and class pin
  of `tests/test_pi_broker.py`.
- `sync-check.yml` checks dashes and ASCII in the three `.example` files.

### Fixed
- Give two classes of `tests/test_gate_transaction_route.py` the 300 second
  resource limit in `scripts/check_hook_coverage.py`. Both copy a gate root
  and run the real installer. `CandidateRefusalTest` reached the 90 second
  limit on one Windows run. An earlier run took 59 seconds.
- Correct `docs/template-drift.md`. It named v2.50.0 as the template revision.
  It listed `DRIFT.md`, `adopters/`, `plan/`, and
  `test_check_conflict_markers.py` as declined. This repository holds all four.
- `engine/build_pr_case.py` keeps each patch with its own file when a path
  changes its file type. Git writes two patches for such a path. The earlier
  pairing moved every later patch to the wrong file and dropped the last one.
  Any other count difference stops the build.
- The euler, generay, and freeman prescans end a patch line at a newline only.
  A form feed, a line separator, or a lone carriage return in added text no
  longer moves the added line numbers and hides candidates.
- The euler dependency checks warn about a manifest key of an unexpected type
  and skip it. Such a manifest no longer stops the review.
- The freeman prescan tests each Python file in a child process first. A file
  that exhausts the parser becomes unreviewed. An indexed test file of that
  kind marks the test index incomplete.
- The engine removes a note block with field labels in any case. Such a
  retry reply no longer ends the run without a verdict.
- The generay reply rules report a check, severity, or prescan ID that is not
  a string. The reply then gets its retry.
- A narrating retry with a verdict below the persona tier minimum keeps its
  findings under NEEDS-HUMAN. The persona hook receives `allow_narration` in
  the envelope, and euler skips its own narration rule on it.
- The euler hook rejects a finding on a line outside the diff hunks.
- `failure.json` holds the replies rejected before a later failure. The
  failure comment no longer states that the engine rejected every reply.
- The euler prescan reports a lockfile that changed alone on the lockfile. The
  missing-tests finding cites a source file outside `exclude_paths`.
- A BLOCK confirmation names a missing repeated class only when the second run
  blocked.
- `engine/run_review.py` and `engine/build_pr_case.py` refuse a mode argument
  that is not exactly one mode name.
- `engine/reviewers.py` reports an option type that is not a string. The
  sandbox command holds the fixed bubblewrap path only. The adapter runner
  forwards `SYSTEMROOT`. A binary file with an undecodable name counts once as
  unreviewed.
- Remove redundant checks of states that earlier code already rules out. The
  removals cover `engine/call_model.py`, `engine/run_review.py`, and the havel
  `check_regime_refs.py`.
- Add `tests/test_engine_patch_pairing.py`, `tests/test_engine_logic_guards.py`,
  and `tests/test_persona_logic_guards.py`.
- The freeman prescan parses each indexed test once for all changed sources.
  The JavaScript test block scan finds every block end in one pass. A file of
  unclosed blocks no longer costs quadratic time.
- The euler regex scan reads at most 2,000 characters per JavaScript regex
  literal. Many starts on one long line cost quadratic time and memory. A
  longer literal yields a Q3 candidate for its line. An index of line starts
  replaces a newline count per match.
- The euler empty catch scan reads at most 500 characters of a binding.
  Repeated unclosed `catch(` text no longer costs quadratic time. The scan
  also finds a binding with one level of nested calls. Add
  `tests/test_euler_catch_scan.py`.
- The euler and generay prescans filter findings against sets that each run
  builds once.
- Add `tests/test_prescan_scaling.py`. It counts parses, line reads, and set
  builds.

## [1.19.1] (2026-12-26)

### Added
- The resolve script of `.github/workflows/review.yml` asks GitHub for
  the hash algorithm of the caller repository. A `sha1` reply requires
  40-character pull request revisions. A `sha256` reply requires 64. A
  revision of the other length fails the resolve step. A failed lookup
  or an unknown reply writes a warning and keeps the earlier 40 or 64
  character check. `tests/test_review_workflow_resolve_script.py` gains
  six cases and a stub for the request. Active human approval covers the
  edit to that existing test.
- The euler pin check counts a 64-character commit ID as a pin. The D1
  check in `reviewers/euler/scripts/quality_checks/dependencies.py`
  accepts 40 or 64 lowercase hexadecimal characters for an action,
  reusable workflow, or git dependency pin. A branch or tag with a
  64-character hexadecimal name in a SHA-1 repository now passes as a
  pin. Add `tests/test_euler_sha256_pins.py`.
- `tools/release_personas.py` accepts a 40 or 64 character commit for the
  usage block. The resolve script of `.github/workflows/review.yml`
  accepts a `personas_ref` of 40 or 64 characters to match. The engine
  checkout step still requires the checked out commit to equal
  `personas_ref`. Add `tests/test_release_personas_sha256_notes.py`. One
  test checks the printed `personas_ref` against the workflow rule.

### Fixed
- `tests/test_review_workflow_resolve_script.py` follows the wider
  `personas_ref` rule. One case requires the resolve script to accept a
  64-character `personas_ref`. Another requires a rejection of every
  other length. Active human approval covers the edit to that existing
  test.
- `tests/test_complete_gate_adoption_main.py` gives each script run half
  of the shard limit again. The limit less a 5 second reserve let one
  run take 25 of the 30 default seconds. A second run in the class then
  met the shard limit first, and the runner stopped the class without
  the error of the hung run. The 60 second setting on the hook coverage
  step still gives each run 30 seconds. The comment in that test states
  the guarantee for one hung run alone. Active human approval covers
  each edit to that existing test.
- `tests/test_complete_gate_adoption_main.py` gives each script run the
  shard limit less a 5 second reserve again. Half of the limit left a
  Windows run 45 of 90 seconds. `tests/test_gate_transaction_route.py`
  imports that limit. Its `CandidateRefusalTest` class reached the shard
  limit on two of five Windows runs under the half limit. No observed
  Windows run under the earlier limit timed out there. Add
  `tests/test_gate_run_limit.py`. Active human approval covers the edit
  to that existing test.

## [1.17.6] (2026-12-25)

### Added
- Review pull requests of SHA-256 caller repositories. The resolve script
  and the head fetch step of `.github/workflows/review.yml` accept a pull
  request revision of 40 or 64 lowercase hexadecimal characters.
  `engine/build_pr_case.py` reads the object format of the reviewed
  repository and requires a revision of the matching length. The check
  summary of `engine/review_output.py` carries a 64-character base.
- SHA-1 caller repositories keep the earlier behavior. `personas_ref`
  keeps the 40-character check.

### Fixed
- `engine/build_pr_case.py` names Git 2.25 when an older Git prints
  `--show-object-format` back in place of an object format. The earlier
  message called that reply an unknown format. `README.md` states the
  minimum Git version. Add `tests/test_engine_object_format_errors.py`.
- Run the resolve script of `.github/workflows/review.yml` under Node in
  `tests/test_review_workflow_resolve_script.py`. The tests cover both
  revision lengths, malformed values, the `workflow_run` path, and the
  40-character rule of `personas_ref`. A CI run without Node fails. A
  local machine without Node skips the module. A run head that matches
  no pull request head fails the script.
- The object format tests require the one git call that asks for the
  format. The fixture helper test pins the Git 2.29 text and requires
  the error text of git in the failure message.
- The Node harness of the resolve script tests receives an allowlist of
  environment variables. No credential variable of the test process
  reaches it. `tests/git_object_formats.py` states one Git version and
  reports the error text of git before the version note.
- The resolve script tests cover two pull requests that match one run
  head. The script rejects that case. `README.md` states the Git 2.29
  and Node needs of the test suite.
- `tests/test_review_workflow_object_ids.py` drops the test that matched
  the resolve script text and runs the malformed head case for every
  review job. Both SHA-256 fixtures create repositories through
  `tests/git_object_formats.py`. That helper names Git 2.29 on a failed
  init. Active human approval covers each edit to an existing test.
- Raise the subprocess limit of the gate transaction tests.
  `tests/test_complete_gate_adoption_main.py` gives each script run the
  shard limit less a 5 second reserve. The hook coverage step of
  `check-sync` sets a 60 second shard limit. Two runs of that step
  passed the earlier 15 second limit.
  `tests/test_windows_shard_timeout.py` requires that setting on the
  coverage step and keeps the default for every other Linux step.
- Add `tests/test_gate_operand_branches.py`. The hook coverage step of
  `check-sync` reported five unreached statements in
  `hooks/_gate_core.py` and `hooks/reinject_agents_policy.py`. The new
  cases reach every branch of the five named functions. An earlier test
  failure had stopped that step before this report.
- `BrokerStateTest` in `tests/test_pi_broker.py` pins once per class.
  Six tests copy the class pin into a per-test state directory. One pin
  takes about 75 seconds on the Windows runner, and eight pins passed
  the 300 second shard limit in `tests-windows`. The two tests that
  assert on the pin still run a separate pin. No assertion changes.

## [1.16.2] (2026-12-24)

### Added
- The retry request shows the model its rejected reply. The earlier retry
  repeated the first request with one note in the system prompt.
  Temperature 0 with a fixed seed tended to reproduce the reply.
- `engine/run_review.py` writes the rejected reply and the rejection note
  to two files. `REJECTED_REPLY_FILE` and `REJECTION_NOTE_FILE` name the
  files. The engine cuts the reply at 25,000 characters.
- `engine/call_model.py` sends the reply as an assistant turn and the
  note as the final user turn. `call_model_with_usage` takes an optional
  `retry` argument.
- `engine/run_model_command.py` forwards both variables. A caller adapter
  may ignore both.
- Add `tests/test_engine_retry_turns.py`.
- The adapter names a reply that the provider cut at the output token
  limit. `engine/call_model.py` reads the stop reason of each protocol
  and writes `"truncated": true` to the usage file. `engine/run_review.py`
  rejects such a reply with a problem that names the limit. The retry
  asks for a shorter report.
- A reply cut before any report text counts as an invalid reply. The
  adapter returned a provider failure for that case, and the run ended
  without a verdict.
- Add `tests/test_engine_truncated_reply.py`.
- The engine raises a verdict that stays below the persona tier minimum
  after the retry. Three review runs in `abuzucom/agents` ended with
  NEEDS-HUMAN where the Euler tiers required BLOCK. A persona can define
  the `required_verdict(payload, envelope)` hook. The raised reply must
  pass every engine and persona check. A raised BLOCK still gets its
  confirmation run. A verdict above the minimum stays invalid. A result
  note counts the raised replies.
- `engine/check_review_response.py` gains `read_verdict` and
  `with_verdict`. `reviewers/euler/review_hooks.py` defines the hook.
  `engine/run_hook.py` accepts the hook name.
- A truncated reply gets no engine repair.
- Add `tests/test_engine_verdict_raise.py`.
- A provider profile can set `"reasoning": true`. `engine/call_model.py`
  then sends `think: true` to Ollama and reads the reply text alone. The
  reasoning text never joins the report. Only the Ollama protocol accepts
  the setting. Add `tests/test_engine_reasoning_setting.py`.

### Changed
- One report contract replaces the findings-only rule and the distinct
  findings rule in `engine/envelope.py`. The contract states what to
  write and shows one worked finding block. It quotes no phrase that the
  validator rejects. The validator still rejects every such phrase.
- `REPORT_CONTRACT` and `with_report_contract` are the new names.
  `FINDINGS_ONLY_RULE`, `DISTINCT_FINDINGS_RULE`,
  `with_findings_only_rule`, and `with_distinct_findings_rule` stay
  importable and hold the contract.
- The format suffix in `engine/call_model.py` drops three finding block
  bullets that the contract now covers.
- Persona policy files stay unchanged. No eval result backs the new
  wording yet.
- Add `tests/test_engine_report_contract.py`. Six existing tests in four
  files assert the contract text in place of the two rule texts.
- Turn reasoning on for the `ollama-large` profile in
  `engine/model_providers.json`. The report contract forbids
  deliberation in the report, and seven review runs stored notes in
  finding blocks. No eval result backs the setting yet. Each request can
  run longer and spend more output tokens.
- Raise `max_output_tokens` of the `ollama-large` profile in
  `engine/model_providers.json` from 16384 to 32768. Reasoning tokens
  and report tokens share that cap. Add
  `tests/test_engine_output_cap.py`.
- Raise the provider request timeout in `engine/call_model.py` from 180
  to 360 seconds. Four requests and two retry delays still fit the 1800
  second adapter limit. Add `tests/test_engine_request_timeout.py`.

### Fixed
- A `required_verdict` hook result that is no string fails the run with
  the hook error. A list result raised `TypeError` in the rank lookup.
- Apply the `ruff format` layout to `tests/test_engine_output_cap.py`
  and `tests/test_engine_report_contract.py`. The `lint-code` check
  failed on both.
- Remove an unused import from `tests/test_engine_truncated_reply.py`
  and bound one split in `tests/test_engine_verdict_raise.py`. The
  `lint-code` check failed on both.
- Reword one fixture block in
  `tests/test_engine_invalid_reply_verdict.py` that held a phrase from
  the controlled vocabulary list.
- A review reply that stays invalid after its retry ends in a verdict.
  Thirteen recent review runs in `abuzucom/agents` ended with no verdict
  on such a reply.
- `engine/run_review.py` removes note blocks from the retry reply. A note
  block holds a Fix line that requires no change or an impact line that
  calls its finding no defect. The engine drops each such block and its
  VERDICT_JSON entry, and the reply keeps its own verdict when the rest
  passes every check. A result note counts the removed blocks.
  `engine/check_review_response.py` gains `remove_note_findings_counted`.
- Any other reply that stays invalid records NEEDS-HUMAN for its chunk
  with no finding. The chunk report holds the rejection reason and the
  rejected reply inside the comment fence. `result.json` stores each
  rejected reply under the chunk `attempts` key. The run exits 0 and
  writes no `failure.json`.
- A model command failure or a persona hook defect still ends the run
  without a verdict.
- Add `tests/test_engine_invalid_reply_verdict.py`. Twenty-one existing
  tests in eight files assert the NEEDS-HUMAN result in place of the
  failed run.

## [1.11.0] (2026-12-14)

### Changed
- Adopt the `abuzucom/agents` v2.81.1 gate set at commit `322dc78`. The
  update covers hooks, client registrations, shared scripts, skills,
  policy documents, and gate tests. `docs/project-orientation.md` records
  the new pin.
- Take `AGENTS.md`, `adopters/`, `DRIFT.md`, and `SECURITY.md` as
  shipped in v2.81.1.
- Keep the approved `.local-path-allowlist` entry for
  `tests/test_euler_code_quality.py`.
- Keep this repository's persona callers. The v2.81.1 caller workflows,
  `scripts/advance_personas_pin.py`, and the matching tests stay out.
- Keep this repository's newer local work where v2.81.1 lacks it. The
  expiry parsing in `scripts/report_adoption_status.py`, the content
  digest in `scripts/sync.py`, and the priority shard list in
  `scripts/check_hook_coverage.py` merge onto the v2.81.1 files.
  `Makefile`, `.github/workflows/release.yml`,
  `.compliance-tree-exemptions.json`, `.gitignore`, `.claudeignore`,
  `LICENSE`, and `scripts/check_agent_prose_gate.py` keep the local
  versions. `.gitattributes` and `sync-check.yml` merge both sides.
- Leave out the source repository files that this repository removed
  earlier. These cover the `.github` templates, the policy size report
  workflow, two source documents, and the source publishing and policy
  size tests.
- Trim `docs/project-orientation.md` to keep the assembled policy under
  the 65,536 byte limit.

### Fixed
- Rename five Python fragment eval fixtures from `input.py` to
  `input.py.txt`. `broker/pi_broker.py pin` compiles every `.py` file in
  the committed tree, and an indented fragment cannot compile. The havel
  eval extension accepts `input.py.txt`. Add
  `tests/test_havel_fragment_input_name.py`.
- Raise the resource shard timeout floor in
  `scripts/check_hook_coverage.py` from 180 to 300 seconds. The Pi broker
  shards archive and compile the whole tree on every pin and passed 180
  seconds on the Windows runner.
- Set the macOS test shard timeout in `sync-check.yml` to 60 seconds.
  `tests/test_windows_shard_timeout.py` pins the value. The gate
  transaction tests copy and scan every tracked file. One installer run
  passed the 15 second subprocess limit there.

## [1.10.4] (2026-12-13)

### Fixed
- `reviewers/havel/scripts/check_regime_refs.py` compares the Last reviewed
  date against the UTC date. The host-zone date made the future-date
  failure depend on the machine. `main` accepts an injected `today`. Add
  `tests/test_havel_regime_utc_date.py`.
- `scripts/report_adoption_status.py` parses the whole token expiry header
  and converts it to the UTC date. An unreadable header value produces a
  warning instead of a silent drop. Add
  `tests/test_adoption_expiry_parsing.py`.
- Remove a controlled-vocabulary phrase from the
  `tests/test_adoption_expiry_parsing.py` docstring.
- `parse_expiry` in `scripts/report_adoption_status.py` returns an aware
  instant or None. A format without an offset or a label zone parses to
  None. The unreadable expiry warning keeps printable ASCII only and names
  `ADOPTION_REPORT_TOKEN`. Add `tests/test_adoption_expiry_contract.py`.
- Assert the failure text, warning text, and content digest in
  `tests/test_havel_regime_utc_date.py`,
  `tests/test_adoption_expiry_parsing.py`, and
  `tests/test_sync_content_state.py`.
- `scripts/sync.py` adds a SHA-256 content digest to the file state that
  guards the atomic copy. Size and mtime alone missed an equal-size rewrite
  inside one mtime tick. Add `tests/test_sync_content_state.py`.

## [1.10.1] (2026-12-12)

### Fixed
- Drop dismissed finding blocks from every persona reply. A persona with
  tiers can print a cleared candidate as a block with a Class line such as
  `M11 (Advisory, dismissed)`. `remove_dismissed_findings` in
  `engine/check_review_response.py` removes each such block and its
  VERDICT_JSON finding entry. `engine/run_review.py` applies it to each
  reply before validation. The reply no longer fails validation or spends
  the retry on such a block. `engine/run_eval.py` applies the same removal
  and adds a failing `dismissed findings` grade. Add
  `tests/test_engine_dismissed_findings.py` and
  `tests/test_engine_dismissed_run_paths.py`.

## [1.10.0] (2026-12-08)

### Added
- Add `DISTINCT_FINDINGS_RULE` and `with_distinct_findings_rule` to
  `engine/envelope.py`. `engine/run_review.py` appends the rule to every
  persona prompt after the findings-only rule. The rule requires one block
  per defect. It forbids a repeated block, one block per character, value,
  path, or reading of one defect, and a block that refers to another
  block. Add `tests/test_engine_distinct_findings_rule.py`.
- Add `with_review_rules` to `engine/envelope.py`. It appends the
  untrusted input rule, the findings-only rule, and the distinct findings
  rule once. `engine/run_review.py` and `engine/run_eval.py` both build
  the system prompt with it.

### Fixed
- Drop repeated findings from every persona reply.
  `remove_repeated_findings` in `engine/check_review_response.py` keeps
  the first copy of each finding block and each VERDICT_JSON finding
  entry. Indent, trailing spaces, and blank lines never make a copy
  distinct. `engine/run_review.py` applies it to each reply before
  validation. The result, the comment, the annotations, and the failure
  record show each finding once. Add
  `tests/test_engine_repeated_findings.py`.
- Fail a reply when a finding block refers to another block. A block
  title or a What, Why it matters, or Fix field that opens with a pointer
  such as `Same as above`, `See above`, `As above`, `Ditto`, or `Same as
  the previous finding` raises a `ResponseError` in every mode when
  nothing follows the pointer, or when the rest opens with a scope word
  and adds no new clause. `See above, but for the export path` fails.
  `As above, the parser drops the empty part`, `Same as the previous
  check, the guard is missing here`, and `See above in the export path,
  the parser drops the empty part` state a new clause and pass. Text that
  places code, such as `see above the loop`, stays allowed. The header
  title counts with or without a ` - ` separator. A field label with no
  text counts the next line of the block. Add
  `tests/test_engine_finding_back_reference.py`,
  `tests/test_engine_back_reference_scope.py`,
  `tests/test_engine_bare_back_reference.py`, and
  `tests/test_engine_back_reference_coverage.py`.
- Fail a reply when a finding block repeats the What, Why it matters,
  and Fix of an earlier block under another title. Case and inner spacing
  never make the fields distinct. Add
  `tests/test_engine_restated_findings.py`.
- Keep removed repeats visible. The retry note tells the model how many
  repeated blocks the engine removed. result.json gains a note with the
  count. failure.json and its pull request comment count the removed
  blocks per rejected reply. The BLOCK confirmation and the narration
  fallback keep the count. `remove_repeated_findings_counted` returns the
  cleaned reply with the dropped block and entry counts. Add
  `tests/test_engine_repeat_visibility.py` and
  `tests/test_engine_repeat_removal_edges.py`.
- Fail a reply with finding blocks when its VERDICT_JSON entries differ
  from the blocks in number. An extra entry posts an annotation for a
  finding that no block states. A missing entry leaves a stated finding
  without its annotation. A reply without finding blocks passes. Repeat
  removal drops equal entries only until one entry per kept block
  remains. Two findings on one file and line keep both entries. A copy
  that differs only in inner spacing counts as a repeat. The chunk result
  counts the repeats of every attempt. An oversized reply skips removal.
  The size limit then reads the reply the model sent. A field
  label that appears twice in one block joins its texts for the
  restatement key. Add `tests/test_engine_repeat_counting.py`,
  `tests/test_engine_back_reference_shapes.py`,
  `tests/test_engine_repeat_review_edges.py`, and
  `tests/test_engine_repeat_gap_cases.py`. The last file covers a
  VERDICT_JSON line outside the tail, an oversized looping reply, the
  repeat count of each attempt, a narrating reply that refers back, two
  eval grade combinations, a failure record without a count, and a prompt
  that holds two rules.
- Grade eval replies under the shared review rules. A live
  `engine/run_eval.py` run sends the prompt from `with_review_rules`. It
  drops repeated finding blocks before grading. A removed repeat, a back
  reference, a restated block, and an entry count mismatch each add a
  failing grade. Grade details count lines of the cleaned reply. Add
  `tests/test_engine_eval_review_rules.py` and
  `tests/test_engine_eval_rule_grades.py`.
- Document the rule order of `with_review_rules`. Add
  `tests/test_engine_review_rules_prompt.py`.
- Tighten the tests that the persona reviews flagged. Expected values are
  literal text or computed report line numbers. Prompt tests check the
  count and order of each rule. The engine tests load modules through
  `tests/engine_loader.py` and patch the environment per test. Active
  human approval covers each edit to an existing test, including the
  expected prompt in `tests/test_engine_run_eval.py`.
- `render` in `engine/build_bundle.py` refuses a manifest that differs
  from the persona `bundles.json`. `load_build` applies
  `require_every_tier` to every scope of that manifest. A caller cannot
  render a bundle that breaks the rule or that the persona does not
  declare. Add `tests/test_engine_build_bundle_tier_rule.py`.
- `load_manifest` takes only the persona root and always reads
  `bundle_options.json`. A caller cannot pass options that skip the file
  or its checks. The build command reads `bundles.json` first and parses
  `bundle_options.json` once. A broken manifest reports before a broken
  options file. A direct `render` call without `build` reads both files
  once per call.
- `load_build` returns a `Build` with the checked manifest and read-only
  options. `render` takes an optional `build` keyword and no options
  argument. It refuses a `Build` that `load_build` did not create or that
  belongs to another persona directory. Header options come only from
  `bundle_options.json`.
- A build renders every bundle before it writes any. A failed render
  leaves every committed bundle untouched. Every bundle then stages
  beside its destination before any replace. A failed write restores the
  bytes and file mode of each bundle already replaced. The error names
  the failed bundle and every bundle the restore left changed, with a
  recovery action for each. `main` reports any other `OSError` with exit
  code 1.
- `render` applies the `load_manifest` shape checks to the manifest it
  receives. It refuses an unknown tier and a source entry that is not a
  list.
- A scope name with a control character fails with a recovery action. A
  `disclaimer` with a control character or leading or trailing whitespace
  fails. An options path that is a directory, a broken symlink, or holds
  invalid UTF-8 fails with a recovery action. `load_options` reads the
  file once with no prior existence check. Add
  `tests/test_engine_build_bundle_option_source.py`.
- `render` validates `bundle_options.json` with the same checks as
  `load_manifest`. The `disclaimer` option refuses a value of only
  whitespace. Add
  `tests/test_engine_build_bundle_option_checks.py`. It also drives the
  tier refusal through `main`.
- Assert full header text and full error messages in
  `tests/test_engine_build_bundle_options.py`. Pin the literal havel
  disclaimer in `tests/test_havel_build_bundle.py` and
  `tests/test_havel_bundles.py`. Each file asserts that
  `reviewers/havel/bundle_options.json` holds that literal.
  `tests/test_havel_build_bundle.py` also renders a sentinel disclaimer
  from a temporary options file and asserts the full header.
- `tests/test_engine_build_bundle_tier_rule.py` and
  `tests/test_engine_build_bundle_option_checks.py` assert full messages
  and full bundle text.
- Give `bundle_options.json` its own row in
  `reviewers/havel/PROVENANCE.md`. Record the removed persona builder in
  both PROVENANCE files.
- `reviewers/havel/docs/regimes/scope-profiles.md` states that every
  havel bundle includes the file. The 16 havel bundles carry the new
  sentence.
- `tests/test_engine_build_bundle_option_source.py` covers a failed
  build that deletes the bundle it created, and a failed stage that
  removes the files already staged. The `TypeError` tests match the
  rejected `options` keyword in place of the full interpreter wording.
- A `bundle_options.json` symlink to a directory fails with a message
  that names the link. The header refuses a scope name with a control
  character on its own, in addition to the manifest check. A comment on
  the loader token states that the token guards against mistakes and is
  no security boundary.
- New tests cover the `OSError` branch of `main`, an unreadable options
  file, an invalid JSON error after line 1, and the `DECLARED_SCOPE`
  line of a second scope. The failed-restore test asserts the bundle
  text the failure leaves. The read-only options test asserts that the
  value survives the refused write.

## [1.9.0] (2026-12-07)

### Added
- Add optional `bundle_options.json` support to `engine/build_bundle.py`.
  A persona sets `declare_scope`, `disclaimer`, and `require_every_tier`
  in `bundle_options.json`. The first two add a `DECLARED_SCOPE` line and
  a disclaimer line to each bundle header. The third refuses a scope that
  omits a tier. A malformed file fails with a recovery action. Add
  `tests/test_engine_build_bundle_options.py`.

### Changed
- Build the adorno and havel bundles with `engine/build_bundle.py`. Add
  `reviewers/havel/bundle_options.json` to keep the havel header lines and
  the two-tier rule. Each of the 17 bundle headers changes only its
  `Generated by` line. Point `tests/test_adorno_build_bundle.py`,
  `tests/test_adorno_bundles.py`, `tests/test_havel_build_bundle.py`, and
  `tests/test_havel_bundles.py` at the shared builder. Update the persona
  README, eval README, and PROVENANCE files.
- Name only `scripts/check_regime_refs.py` as the reader of
  `reviewers/havel/docs/regimes/scope-profiles.md`. No bundle builder reads
  that table. The 16 havel bundles carry the corrected sentence.

### Removed
- Remove `reviewers/adorno/scripts/build_bundle.py` and
  `reviewers/havel/scripts/build_bundle.py`.

### Fixed
- Warn instead of blocking when a review fails before a verdict.
  `.github/workflows/review.yml` concludes the `Review failed before a
  verdict` check run `neutral`. The `Run review` step sets
  `continue-on-error: true`. The gate step prints a `::warning` and exits
  0 when no rendered verdict exists. The failure comment and the
  `failure.json` artifact still post. The check never reports success
  without a verdict and still carries no review key. The failure
  comment from `engine/review_output.py --failure` states the neutral
  conclusion. Add `tests/test_review_workflow_no_verdict_warning.py` and
  `tests/test_review_output_failure_neutral.py`. Update the
  conclusion assertions in `tests/test_review_workflow_failure_comment.py`
  and `tests/test_review_workflow_cache.py`. Update the matching rules in
  `docs/plans/consolidation.md`.

## [1.8.6] (2026-12-06)

### Added
- Add `FINDINGS_ONLY_RULE` and `with_findings_only_rule` to
  `engine/envelope.py`. `engine/run_review.py` appends the rule to every
  persona prompt before any model adapter runs. A finding block reports
  one defect that needs a change. Notes, observations, reasoning, and
  confirmations stay out of the report. A caller adapter that skips the
  `engine/call_model.py` suffix still hands the rule to its model. Add
  `tests/test_engine_findings_only_rule.py`.
- Reject note blocks in `engine/check_review_response.py` for every
  persona. A Fix line that opens with "No change required" plus
  "unless", "if", "when", "while", "beyond", "except", or "other than"
  fails. A Fix line that opens with "Confirm", "Consider", or
  "Optionally" fails. An impact sentence that opens with "No defect",
  "No vulnerability", or "No violation" fails unless a "but" clause in
  that sentence names a harm. A Fix line that opens with "Verify" still
  passes. Add `tests/test_engine_note_findings.py`.
- Reject a finding that cites a file the mode's `ignore_paths` list
  excludes. `engine/run_review.py` checks each reply with the same glob
  matcher the build stage uses. The model never received such a file. The
  single retry asks the model to remove the block. Add
  `tests/test_engine_ignored_path_findings.py` and
  `tests/test_engine_ignored_path_mixed.py`. A reply that mixes a reviewed
  file and an ignored file names only the ignored file. The
  `MAX_CITED_IGNORED_FILES` constant caps the cited files in the message.
- Add the per-mode `ignore_paths` key to `reviewer.json`. The key holds 1
  to 32 relative glob patterns. `engine/reviewers.py` rejects a blank,
  absolute, `..`, or `!` pattern. `engine/build_pr_case.py` drops every
  matching changed file before the persona hook, the chunker, and the
  envelopes run. The model never receives the path or the patch.
  `manifest.json` lists the dropped paths under `ignored`. An ignored file
  is not unreviewed and never forbids APPROVE. `engine/run_review.py` and
  the builder command line pass the list from the manifest. Add
  `tests/test_engine_ignore_paths.py`.

### Changed
- List `ruff check engine tools/release_personas.py` and `ruff format
  --check engine tools/release_personas.py` in
  `docs/project-orientation.md` and `README.md`. The agent gate runs both
  without a prompt. Both files state that `make lint-code` stays the
  full check.
- Replace the `engine/call_model.py` format suffix line that told the
  model to write every line as a finding. The suffix now limits the
  report body to finding blocks and policy sections. It forbids notes in
  finding blocks and allows an empty findings array.
- Set `ignore_paths` to `**/CHANGELOG.md` on the foucault `security`
  mode. Foucault reported changelog version gaps as findings and
  observations despite the section 8 exclusion.
- Narrow the foucault PR report in section 6 of
  `reviewers/foucault/AUDIT.md`. The report holds only section 2
  findings, coverage lines, and prior-finding statuses. It omits
  observations, non-findings, hygiene or release remarks, change-set
  summaries, and comment on unseen code. Unseen material appears on the
  `Unseen:` line only.
- Widen the section 8 exclusion to changelogs, versions, dates, release
  notes, and digest bookkeeping. A digest that a gate verifies stays in
  scope under 2.7.

### Fixed
- Require actionable, grounded findings in euler, foucault, and
  freeman. euler principle 8 and freeman's evidence and advisory
  rules drop preferences, inferred content, and stretched classes.
  euler section 9 excludes documentation wording and layout and
  routes false documentation to M14. euler section 9 also excludes
  changelog, version, date, version-note, and digest bookkeeping.
  Foucault loads the same
  admission rules from `reviewers/foucault/FINDINGS.md` because
  `AUDIT.md` sits at its size cap.
- Name M14 in euler principle 8 as the one class for documentation
  that misstates code behavior. The foucault README names `AUDIT.md`
  as the file that separates review evidence from trusted context.

## [1.6.2] (2026-12-05)

### Added
- Post a pull request comment when a review fails before a verdict.
  `engine/run_review.py` writes `failure.json` for every error that ends
  a mode without a verdict. The record holds each rejected model reply
  and its rejection reason. `engine/review_output.py --failure` renders
  it as a comment that fences every reply and engine error. The comment
  opens with its own `persona-review-failed` marker. A later successful
  run on the same head still posts its review.
  `.github/workflows/review.yml` renders and posts the comment, and
  uploads `failure.json` as an artifact. The check run stays failed. No
  rejected reply becomes a finding or an annotation. The run still exits
  1 and writes no `result.json`. Add
  `tests/test_engine_failure_record.py`,
  `tests/test_review_output_failure.py`, and
  `tests/test_review_workflow_failure_comment.py`.
- Require `What:`, `Why it matters:`, and `Fix:` in every
  `[SEVERITY] path:line` finding block of every persona reply.
  `engine/check_review_response.py` holds the fixed
  `REQUIRED_BLOCK_FIELDS` list. No manifest key opts in or out.
  The validator fails a reply with a block that lacks one label. The
  retry note names the report line and the missing labels. A block runs
  past blank lines until a fence, a markdown heading, or the next header.
  A declared
  `severities` list selects the header tokens. CRITICAL, HIGH, MEDIUM,
  and LOW apply without a declaration. `allow_narration` never relaxes
  the rule. A bare note under a severity header now fails the reply.
  Foucault reported such notes on code it found unchanged or safe. Add
  `tests/test_engine_finding_block_fields.py`. The test also requires
  every review prompt to name the three labels.
- Give Freeman the shared finding block in section 7 of
  `reviewers/freeman/AUDIT.md`. `Why it matters:` carries the
  consequence. The JSON `consequence` field stays and restates that
  line. Rebuild `bundles/tests-full.md`. Add the same block to
  `reviewers/_template/PROMPT.md`.
- Add the Foucault eval case `security/changelog-same-date-pr`. The
  patch adds a changelog version on the date of the prior version. The
  case expects APPROVE with no finding classes.
- Add the Foucault eval case `security/test-only-pr`. The patch adds
  only a test file with a loose assertion and a mocked helper. The case
  expects APPROVE with no finding classes. The corpus count test in
  `tests/test_foucault_eval_extensions.py` now expects 23 security cases
  and 70 cases in all.
- Add the optional `canonical_classes(findings)` persona hook. The hook
  returns one class per finding of a BLOCK and its confirmation run.
  `engine/run_review.py` runs it in the sandboxed hook child process.
  `finding_classes()` and `merge_findings()` compare these classes in
  place of the raw `class` value. An entry of `null` keeps the raw class.
  A persona without the hook keeps the raw comparison. A canonical list
  with another length than the findings list raises `ValueError`. The
  hook runs only when the confirmation run returns BLOCK. A malformed
  hook result fails the run with a message that names the entry counts
  or the offending entry.
- Add `canonical_classes` to `reviewers/freeman/review_hooks.py`. It maps
  each finding to the parent class of its `check`. A sub-check ID such as
  `T1.1a` and its class `T1.1` then compare equal.
- Add `tests/test_freeman_subcheck_class.py`. It covers the hook rules
  and the engine `validate_reply` path.
- Add a `Base: <40-hex sha>` line to the check run summary that
  `engine/review_output.py` renders. The line follows the `Verdict:` line.
  The line appears only for a full 40 character lowercase hex value. The
  check validates format only. The value comes from the base SHA that the
  `review.yml` resolve job passes to the engine. No caller reads the line
  yet.
- Add `tests/test_freeman_output_contract.py`. The bundle examples must
  pass the reply validator and name a known check of each class. The
  examples must show both check field forms. A malformed JSON example or
  a PR example without a `findings` list fails the test.
- Add `tests/test_freeman_check_field_rules.py`. The validator rejects a
  parent class ID with sub-checks in the check field. A sub-check ID and
  a repeated class ID without sub-checks pass. The `T1.1h` LOW cap still
  applies.

### Changed
- Reject a review reply with a finding that requires no change, for every
  persona. `engine/check_review_response.py` reads each `Fix:` line above
  the final VERDICT line, fenced blocks included. A fix such as "None
  required", "Acceptable", "Acceptable as written", "No change needed",
  "Nothing to fix", "Not required", "Advisory only", or "N/A" fails the
  reply. The engine retry note names the report lines. The note asks the
  model to remove a block that needs no change. For a block that needs a
  change, the note asks the model to remove the block or rewrite its Fix
  line. A second failure ends the review without a verdict. The rule
  applies in every mode. The `validate_response` docstring states that
  `allow_narration` never relaxes it.
- Reject a review reply with a finding that dismisses itself, for every
  persona that writes a `Why it matters:` line. A line such as "not a
  security defect", "not a violation", "more a coupling than a
  defect", or "no security impact" fails the reply. `What:` lines stay unchecked because
  a `What:` line can describe code that misclassifies input. The retry
  note asks the model to remove the block or rewrite the impact line to
  state the concrete harm. Freeman reports use the same block and get
  the same check. Add
  `tests/test_engine_no_action_findings.py`.
- Accept an impact line that names the rule a phrase applies to, such
  as "not a violation of the tenant boundary". The phrase describes
  what the code does to that rule. A bare "not a defect" or "not a
  violation", and "not a vulnerability of any kind", still fail the
  reply. Add `tests/test_engine_self_dismissal_scope.py`.
- Narrow both finding rules to the construction each names. A `Fix:`
  line fails only when its first sentence is a no-action phrase. "Not
  required for the API path, but the CLI path needs a check" stays a
  fix. "None. Add a 401 case." still fails. An impact line fails only
  when it opens with "not a defect" or when "this", "it", "that", or
  "which" plus "is" or "was" precede the phrase. "The handler treats a
  missing token as not a violation" describes the code and passes. Add
  `tests/test_engine_finding_rule_scope.py`.
- End a finding block only at a markdown heading of one to six "#"
  characters and a space. An issue reference such as "#123" or a code
  line such as "#include" stays inside the block. Add
  `tests/test_engine_block_heading_end.py`.
- Tighten the assertions in `tests/test_engine_finding_block_fields.py`.
  Each rejection test names the missing labels. The severity tests read
  the block problem list. An active human approved this test edit under
  Rule 3.
- State in the Freeman `AUDIT.md` output contract that `class` holds the
  parent class ID. The `VERDICT_JSON` example pairs class `T1.1` with
  check `T1.1a`. A second example finding repeats `T1.2` in both fields
  for a class without sub-checks. The contract states that a parent class
  ID with sub-checks is never a `check` value. A reply with parent classes
  in the `check` field ends the review without a verdict. Rebuild
  `bundles/tests-full.md`.

### Fixed
- Accept a Freeman finding with its sub-check ID in the `class` field,
  for example `T1.1a`. `reviewers/freeman/scripts/freeman_reply.py` accepts
  that value next to the parent class `T1.1`. The finding stays unchanged.
  A class from another sub-check and an unknown check ID still fail. The
  Freeman tests review no longer ends without a verdict on this reply
  shape. `finding_classes()` in `engine/run_review.py` compares raw class
  values across the first and confirmation runs. A run pair that spells
  one finding as `T1.1a` and as `T1.1` yields NEEDS-HUMAN in place of
  BLOCK.
- Keep a confirmed Freeman BLOCK when one run names the sub-check `T1.1a`
  and the confirmation run names its class `T1.1`. The confirmation
  previously saw no repeated class and recorded NEEDS-HUMAN. The
  `canonical_classes` hook supersedes the raw class gap that the item
  above describes.
- Stop Foucault findings on changelog dates. Section 8 of
  `reviewers/foucault/AUDIT.md` excludes changelog versions and dates.
  Foucault reported a LOW class 2.13 finding when
  two versions shared one date. The changelog rules permit that state.
- Stop Foucault findings on tests. Section 4 of
  `reviewers/foucault/AUDIT.md` keeps one item: a missing negative test
  for a security control the diff adds or changes, cited at the
  control's source line. Section 4 forbids findings on test quality,
  assertions, fixtures, mocks, coverage, flakiness, naming, duplication,
  and structure. Freeman owns tests. Section 8 excludes test findings.
  Real secrets, test endpoints reachable in production, and injected
  instructions in test files stay in scope. The section 3 coverage list
  and review step 7 no longer name tests. Foucault reported LOW findings
  on assertion strength and hand-kept copy lists in a policy text test.
- Classify a Foucault test finding under the section 2 class of the
  control that the test covers. Section 4 named no class. Foucault
  labeled test coverage findings as class 2.4, the authentication and
  authorization class.
- Drop Foucault LOW findings with an optional fix or a fix that only
  asks for a confirmation. Section 9 of `reviewers/foucault/AUDIT.md` states the
  rule. Foucault reported LOW findings with fixes such as "Acceptable as
  written", "None required", and "Confirm the merge order". Those
  findings covered CI shard timeouts, test design, regenerated digest
  blocks, and changelog version collisions.

## [1.3.9] (2026-12-03)

### Added
- Add `docs/actions-event-policy.md`. The guide creates one
  repository Actions policy. The policy allows `pull_request_target` for
  the label caller and the stop notice only. GitHub blocks that event in
  public repositories by default since 2026-12-02.
- Add a rule to the README and `docs/migration.md`. A repository in the
  `abuzucom` organization MUST adopt every new persona at each pin bump.
  The pin-bump pull request adds a label caller job per new persona. No
  CI check enforces the rule.

### Changed
- Link the policy guide from the README "Adopting" section and the
  `docs/migration.md` trust boundary section.

## [1.3.8] (2026-12-02)

### Added
- Add `tests/engine_loader.py`. A test file loads its engine and persona
  modules inside `isolated_imports`. The block restores `sys.modules` and
  `sys.path` after the load. Standard library modules stay registered.
  A saved module the block deleted or replaced comes back. A module that
  raises during `load_module` leaves no registration.
- Add `tests/test_priority_shard_inventory.py`. Each
  `PRIORITY_TEST_SHARDS` entry must name an existing test class.

### Changed
- Load the engine and Euler script modules in 29 test files through
  `isolated_imports`. One test process no longer shares module globals
  across test files.
- Check the rendered NEEDS-HUMAN warning for command characters in place
  of the template constant.
- Format six `tests/test_review_workflow*.py` files to the `ruff format`
  layout. The change only moves code. No assertion changes.
- Add `tests/test_review_workflow*.py` and `tests/test_persona_*.py` to
  `LINT_TESTS`. `make lint-code` now checks the review workflow and
  persona caller tests.

### Removed
- Remove `test_fail_block_input_names_block`. The test checked the
  wording of a workflow input description.
- Remove the two absent `test_check_conflict_markers.py` classes from
  `PRIORITY_TEST_SHARDS`.

### Fixed
- Close each hook file that `test_every_recorded_function_still_exists`
  reads. The test left ten hook files open. Each open file raised one
  `ResourceWarning`. `tests/test_hook_coverage_file_handles.py` records
  every `ResourceWarning` from that test and fails on any.

## [1.3.4] (2026-12-01)

### Added
- Add `grade_response` and `build_model_input` to the Freeman eval
  extension. A live reply gets grades for its check IDs, its HIGH checks,
  its `Out of scope:` routes, and the `freeman_reply.py` finding rules.
  The case options reach `TRUSTED_CONTEXT.options`.
- Add `grade_response` to the Adorno eval extension. A live reply gets a
  grade for its finding classes against `expected_classes`.
- Add `tests/test_check_conflict_markers.py`. It covers `check_content`
  and the default, `--all`, `--staged`, explicit file, and `--repo`
  `--tree` modes.
- Add `tests/test_conflict_marker_messages.py`. It pins the exact
  violation messages and line ranges of `check_content`.
- Add tests for the OpenAI-compatible and Google replies in
  `engine/call_model.py`. Further tests cover transport faults, response
  bounds, the `Retry-After` cap, and the `call_model` entry point.
- Add tests for the refusal paths of `complete_gate_adoption.main`.

### Changed
- Run the Generay and Havel hook tests under bubblewrap in
  `sandbox-check.yml`.
- Drop the duplicate Windows test step in `sync-check.yml`. Cache pip
  downloads in its Python setup steps.

### Fixed
- Make the sandbox mode check decide `test_writable_file_is_rejected` on
  a non-root runner.
- Require a `gh release edit` line before the draft flag loop. Record the
  real `check_file` calls in the absent file test.
- Pin the review key serialization against a hand-written canonical string.
- Call `comment_header` directly in its test.
- Scope the cache wiring checks to the parsed lookup predicate and the
  failure branch.
- Honor the byte limit in the `_FakeResponse` double.
- Register temporary directory cleanup through `addCleanup` in two test
  fixtures.
- Fail the Freeman check grades on a finding without a string check. Match
  each `Out of scope:` line to exactly one persona token. Fail the route
  grade on a route to an unknown persona.
- Fail the Freeman and Adorno grades on a companion without a findings
  list. The check repeats the `json_companion` contract inside each grader.

## [1.2.1] (2026-11-30)

### Added
- Add `reviewers/freeman/review_hooks.py` and the Freeman prescan. The
  `case_context` hook adds `prescan`, `test_layers`, and `test_index`
  items to `REVIEW_TARGET`. Six scanners cover T1.2, T1.1a, T6.1a, T6.1b,
  T6.2a, and T7.5. The model confirms or dismisses each candidate. The
  prescan refuses a symlink or a path outside the head tree. A test index
  item lists a test only when the test imports the module and names the
  symbol. A `src/` layout source matches its import name. An added JS or
  TS test block with no assertion call gets a T1.2 candidate. The index
  walk keeps at most 2000 paths and counts the rest.
- Add `reviewers/freeman/scripts/freeman_reply.py`. The `validate_reply`
  hook checks check IDs, severity caps, the advisory gate, and the
  consequence field of each finding.
- Add `.github/workflows/freeman-tests-review.yml`. The Freeman wrapper
  forwards the engine inputs and the trusted `critical_flows`,
  `test_layout`, and `include_advisory` options. It requires
  `MODEL_API_KEY`.
- Add `.github/workflows/freeman-tests-review-pr.yml`. It reviews this
  repository's pull requests that change a test path after the Convention
  Sync Check. The `freeman-scan-requested` label overrides the path filter.
- Add a Freeman job to `examples/label-caller.yml`.
- Register Freeman in the `Makefile` lint lists,
  `tools/release_personas.py`, `.compliance-tree-exemptions.json`, the
  README persona table, and `docs/migration.md`.
- Pin the Freeman caller and wrapper digests in
  `.compliance-tree-exemptions.json`. The immutable-compliance scan reads
  the manifest from the base branch only. The entry matches the
  `freeman-tests-review-pr.yml` caller and the `freeman-tests-review.yml`
  wrapper in abuzucom/agents-personas#49.

### Fixed
- Rate euler C3 HIGH when an untested path computes prices, billing
  amounts, or entitlements. Such logic previously rated below HIGH and never
  gave BLOCK. Add the `untested-pricing-pr` euler eval case.

## [1.1.0] (2026-11-29)

### Added
- Add `prompts/vibe-check.md`. It holds the vibe check review rules from
  `abuzucom/vibe-check` at `58fadee`. The rules follow the repository prose
  style.
- Add the Freeman test review persona under `reviewers/freeman/`. The
  `AUDIT.md` hub and nine family files under `docs/checks/` define 25
  classes and 98 checks. Every mode loads `bundles/tests-full.md`.
- Add `engine/build_bundle.py`. It builds a persona bundle from
  `bundles.json` and names the persona in the header. `--check` compares
  without writing.
- Add `reviewers/freeman/scripts/check_audit_policy.py`. It checks the hub
  size cap, sections, tokens, class tiers, detail pointers, encoding, width,
  and prose dashes.
- Add the Freeman eval cases and `reviewers/freeman/eval/extra_checks.py`.
  Every check has a positive case and a negative case.
- Add `docs/plans/freeman.md`. It records the Freeman design decisions.
- Add builder and Freeman checker forms to
  `hooks/workflow-scripts.local.txt`. The bundle write form routes to
  consent.

## [1.0.0] (2026-11-26)

### Added
- Adopt the `abuzucom/agents` template at `e05985f` (v2.50.0). The previous
  template revision was `4797f14` (v2.46.0).
- Add `scripts/plan_template_upgrade.py` and its four forms in the shared
  `hooks/workflow-scripts.txt`.
- Add `hooks/workflow-scripts.local.txt`. It holds the review engine and
  persona script forms unchanged. The shared list matches the template.
- Add the template tests `test_fetch_prune_tags_git.py`,
  `test_fetch_tag_gate.py`, `test_hook_error_paths.py`,
  `test_plan_template_upgrade.py`, `test_reviewed_nonmapping_jobs.py`, and
  `test_trusted_git_no_tags.py`.
- Add `tests/test_compliance_exemption_pins.py`. It checks every digest
  in `.compliance-tree-exemptions.json` against the workflow file in the
  tree and reports the expected digest. It folds CRLF to LF first. A
  Windows checkout then hashes the same bytes as the committed blob.
- Add the `previous-tag` subcommand to `tools/release_personas.py`. It
  prints the highest `vX.Y.Z` tag below a version.
- Add a fixed "Using this version" block to the release notes. It holds
  the pins with a `# vX.Y.Z` comment, the checksum check, and
  `gh attestation verify` with `--signer-workflow` for both assets.
- Append GitHub generated notes to the draft notes in `release.yml`. A
  rerun refreshes the draft notes with `gh release edit --draft`. Add
  `tests/test_release_personas_notes.py`.
- Add the optional `same_repository_only` input to `review.yml` and the
  five persona wrappers. The default `false` keeps the fork rule. `true`
  fails the resolve job on a fork head before any job receives a secret.
- Add `tests/test_review_workflow_trust_boundary.py`. It pins the head
  checkout ban, the `MODEL_API_KEY` scope, and the guard. Add a trust
  boundary section for `pull_request_target` callers to
  `docs/migration.md`.
- Add a migration pull request section to `docs/migration.md`. It covers
  the landing order, vendored adapter directories, ruleset updates, the
  fork job status function, and the ban on a caller skip that trusts an
  existing check run. Mirror the points in `examples/always-on-caller.yml`.
- Adopt the `abuzucom/agents` template at `4797f14` (v2.46.0). The previous
  template revision was `08d88b2` (v2.45.1).
- Add the ten template tests for the compliance tree exemptions, the
  policy line length, and the skill install.
- Add `.compliance-tree-exemptions.json`. It lists the five persona
  `*-review-pr.yml` callers and `stop-requested-notice.yml` with the
  secret name, the write permissions, and the SHA-256 pins. It excludes
  `reviewers/*/eval/cases/` from the Rule 7 scan.

### Fixed
- Format `tests/test_release_personas_notes.py` to the `ruff format`
  layout that `make lint-code` checks.

### Changed
- Version 1.0.0 marks the workflow inputs, engine command line flags, and
  check run names as the stable public API.
- Update `hooks/_gate_core.py`, `hooks/detect_prose_options.py`,
  `hooks/enforce_pr_base.py`, the three `gate-adoption` skill copies,
  `shared-files.json`, `scripts/trusted_git.py`,
  `scripts/check_compliance_tree.py`, `docs/agent-policy/adoption.md`, and
  `docs/agent-policy/github.md` to the template bytes. The shell gates and
  `scripts/trusted_git.py fetch` now refuse local tag writes.
- Update `tests/test_gate_parity.py`, `tests/test_trusted_git_hardening.py`,
  and `tests/test_trusted_git_state.py` to the template bytes. The active
  human approved each edit under Rule 3 on 2026-11-26.
- The shared `hooks/workflow-scripts.txt` drops the four
  `scripts/release.py` forms. `tools/release_personas.py` builds the
  persona assets.
- Keep the version headings in the release notes. The notes hold every
  changelog section newer than the previous stable tag. The release job
  checkout fetches the full history for that tag lookup. The fixed block
  replaces the "Pin this version" block.
- Update `scripts/check_compliance_tree.py`,
  `scripts/check_gate_pr_integrity.py`,
  `scripts/complete_gate_adoption.py`, and `scripts/lint_style.py` to the
  template bytes. Regenerate the policy copies and `shared-files.json`.
- Take the template `AGENTS.md` wrap. The local rewrap of eight long lines
  leaves `docs/template-drift.md`.
- Pin the five wrapper workflow digests in
  `.compliance-tree-exemptions.json` to the `same_repository_only`
  wrapper content from abuzucom/agents-personas#42. The trusted
  `immutable-compliance` scan reads this manifest from `main` only.

### Removed
- Remove `scripts/check_pr_review_response.py`,
  `tests/test_check_pr_review_response.py`, and
  `tests/test_review_response_narration.py`. Template v2.50.0 removed the three files.
  `engine/check_review_response.py` validates each reply. The active human
  approved each delete under Rule 2 on 2026-11-26.

## [0.21.0] (2026-11-25)

### Added
- Add `.github/workflows/release.yml`. A pushed `vX.Y.Z` tag on a `main`
  commit fills a draft with a source archive, its Sigstore bundle, and
  `SHA256SUMS.txt`. The job runs in the `release` environment. A person
  publishes the draft.
- Add `tools/release_personas.py` with the `check-tag`, `archive`,
  `check-assets`, `checksums`, and `notes` subcommands. Two builds of one
  commit give identical archive bytes.
- Add `actions/attest` at `1e69f48acb82d1966a394da916b4c1698aa569d6`
  (v4.2.2). The active human approved the dependency.
- Adopt the `abuzucom/agents` template at `08d88b2` (v2.45.1). The previous
  template revision was `909b937` (v2.28.5).
- Add the template skills under `skills/`, `.claude/skills/`, and
  `.agents/skills/`. Add `docs/enforcement-matrix.md`.
- Add the template hooks for session zones, single questions, GitHub MCP
  writes, prose options, and the pull request base. Add the matching
  shared modules, checkers, and tests.
- Adopt `.github/workflows/immutable-conflict-check.yml` and its six test
  modules. `test_check_conflict_markers.py` stays declined.

### Changed
- Update every taken hook, script, test, client setting, workflow, and
  policy document to the template bytes. Local drift carries over through
  a three-way merge.
- Shorten 447 persona and engine test names to at most five words after
  `test_`. Two test comments drop personal pronouns. Test bodies stay the
  same.
- Rewrap eight template policy lines longer than 120 characters at 80
  columns. The words stay the same.
- Record the new revision, the taken files, and the resolved drift items in
  `docs/template-drift.md`.

## [0.19.4] (2026-11-24)

### Added
- Add `archive/` with the five source persona repositories. It holds Git
  bundles of every branch and tag for foucault, euler, and adorno. It holds
  a `main` tree zip and a JSON export of pull requests, reviews, comments,
  issues, and releases for all five. The generay and havel zips omit eight
  Terraform and Kubernetes eval cases. `archive/README.md` lists each case
  and the restore steps. `archive/SHA256SUMS` lists each file digest.
- Add `reviewers/<name>/README.md` for each persona. Each README adapts the
  source repository README to the engine. It keeps the design position,
  the policy summary, the modes, the coverage, and the customization notes.
  It points the old install and CI sections at the wrapper.
- Expand the root README with the review flow, adoption steps, local use,
  the repository layout, and the verification commands. It links each
  persona README.
- Add `.github/workflows/havel-privacy-review.yml`. It forwards the engine
  inputs and an optional `regimes` input. toJSON escapes the value into
  `persona_options`. `MODEL_API_KEY` stays optional. `docs/migration.md`
  maps the old `privacy-review.yml` inputs.
- Add `.github/workflows/havel-privacy-review-pr.yml`. This repository
  reviews with havel only under the `havel-scan-requested` label, with the
  `baseline` scope. The concurrency group sits on the job.
- Show the `regimes` input in `examples/label-caller.yml`. Extend the
  yamllint paths and the README table to the havel workflows.
- Add the havel persona under `reviewers/havel`. It comes from
  `abuzucom/havel` at `5857143`. `PROVENANCE.md` maps every file. The
  `privacy` mode reviews pull requests with `bundles/all-full.md`. The source
  workflow sent `AUDIT.md` alone, without the scope profiles, class check
  files, regime deltas, or scope boundary the hub points at. The `file`, `piece`, `wholesale`, and
  `data-map` modes run locally. 102 of the 104 source eval cases moved. The
  two cases with Terraform fixtures stay in the source repository, because
  the gates protect Terraform source.
- Declare the trusted `regimes` option. The caller value reaches the model in
  `TRUSTED_CONTEXT.options.regimes`. The `baseline` and `undeclared` values
  carry fixed notes in the check summary and the comment.
- Add `reviewers/havel/review_hooks.py`. A review reply must carry the
  `NOT LEGAL ADVICE:` line directly above its final verdict line.
- Extend `make lint-code` to the havel persona and its tests.

### Changed
- Type the BLOCK confirmation run records. `run_review.RunRecord` names the
  label, verdict, and report fields. `ChunkResult.runs` holds those records.
  `result.json` keeps its shape.
- Fit the havel `AUDIT.md` to the engine in two places. Step 0b names
  `TRUSTED_CONTEXT.options.regimes` as the workflow input and ranks it above
  the bundle header scope line. Section 6 moves the `NOT LEGAL ADVICE:` line
  above the verdict line, because the engine requires `VERDICT_JSON` last.

### Fixed
- Drop inherited `GIT_CONFIG_*` variables in two hook tests. The
  `run_hook_in` helper of `tests/test_block_destructive_bash.py` and
  `test_match_carries_effective_git_context` of
  `tests/test_enforce_branch_name.py` take the upstream
  `abuzucom/agents` isolation. A cloud session exports a config vector.
  The hooks read that vector the way git does. Two tests then failed
  outside GitHub Actions. The hooks and every assertion stay unchanged.
- Start a self-review after the Convention Sync Check only when that run
  succeeds. Each of the five callers checks the `workflow_run`
  conclusion. A failed or cancelled sync run calls no model. Label events
  still start a review at once.
- Name the pull request in each caller lock. Two pull requests on one head
  commit no longer cancel each other. A fork `workflow_run` payload lists
  no pull request. The head branch then stands in for the number.
- Lint the adorno wrapper and caller with yamllint, as the other persona
  workflows. `tests/test_persona_caller_gates.py` requires every persona
  workflow in the yamllint paths.
- Pin down padded havel `regimes` values in
  `tests/test_havel_scope_padding.py`. Each one passes the hook and carries
  the note of its trimmed value.
- Tell maintainers what a havel run without regime deltas left unchecked.
  The `baseline`, `undeclared`, and empty `regimes` notes now state that
  regime-specific issues may exist that the run did not check. The empty
  default carried no note before. `AUDIT.md` step 0b has the report name
  the unchecked regime-specific obligations on its `Unseen:` line under
  those scopes. The bundles carry the rule after the rebuild.
- Check the havel `regimes` option before a review. The `case_context`
  hook refuses a name outside `docs/regimes/scope-profiles.md` and a blank
  list entry. The build then stops before any envelope exists. The empty
  value still declares no scope. The active human approved the two
  assertion updates in the existing `tests/test_havel_persona.py`.

## [0.17.2] (2026-11-23)

### Added
- Add the adorno persona under `reviewers/adorno`. It comes from
  `abuzucom/adorno` at `97a2c84`. `PROVENANCE.md` maps every file. Every
  mode loads the prebuilt `bundles/ui-full.md`. A test rebuilds the bundle
  and requires a byte-for-byte match. The `ui` mode reviews pull requests.
  The `file`, `piece`, `wholesale`, and `design-spec` modes run locally.
  The bundle builder refuses a `bundles/` directory that is a symlink or
  resolves outside the persona root. No write then leaves the root.
- Add `.github/workflows/adorno-ui-review.yml` with an optional
  `MODEL_API_KEY`. `docs/migration.md` maps the old `ui-review.yml` inputs.
- Add `.github/workflows/adorno-ui-review-pr.yml`. This repository reviews
  with adorno only under the `adorno-scan-requested` label.
- Extend `make lint-code` to the adorno persona and its tests.

### Changed
- Show each run of a BLOCK confirmation under its own comment heading.
  `Run 1` and `Run 2 (confirmation)` each carry the run verdict and a
  separate fenced report. One fence with two verdict lines read as a
  single contradictory review. A `chunk_results` entry with a reported
  confirmation gains a `runs` list of label, verdict, and report in
  `result.json`. The combined `report` string keeps its form. Every other
  chunk entry and comment keeps its shape.

### Fixed
- Run persona scans requested together side by side. Every label event
  reached every self-review caller. A caller skipped its job for another
  persona label, but its workflow-level concurrency group still cancelled
  the running review of its own persona. Each caller now holds the group
  on its review job. A skipped job joins no group. The active human
  approved the lookup update in the existing
  `tests/test_scan_request_label.py`.
- Stop reporting a replaced review as a failure. A cancelled review
  posted `Review failed before a verdict`. It now publishes no check run.
  The newer run that replaced it owns the check. A stale check
  never lands after the newer verdict. The gate step skips a cancelled
  job.

## [0.16.0] (2026-11-22)

### Added
- Accept `"trusted": true` on a `reviewer.json` option. The engine places
  each trusted value in `TRUSTED_CONTEXT.options`, under the trusted
  digest. Untrusted options stay out of the envelope. An envelope without
  trusted options keeps its old shape.
- Accept a top-level `option_notes` block in `reviewer.json`. It maps a
  trusted string option value to one fixed note. The engine adds the note
  to the result, the check summary, and the pull request comment.
- List the persona eval runner and the persona checkers in
  `hooks/workflow-scripts.txt`. A structure eval and every persona checker
  run without a prompt. A model eval routes to consent and accepts only the
  engine adapter `engine.call_model:call_model`. The active human approved
  the protected edit under Rule 22.
- Add `make lint-code` and the `Code Lint` workflow. ruff, mypy, and
  yamllint check the engine, the personas, the matching tests, and the
  workflows this repository owns. `requirements-dev.txt` pins ruff 0.17.4, mypy
  2.4.1, and yamllint 1.38.0 by hash. The ruff and yamllint configs come
  from `abuzucom/euler`.

### Changed
- Send provider calls through `http.client`. Any scheme but HTTPS fails
  before a connection opens. HTTPS_PROXY, NO_PROXY, and proxy credentials
  keep the urllib behavior. The active human approved moving the two
  `urlopen` patches in the existing `tests/test_engine_call_model.py`.
- Each engine script adds its own directory to the import path in place
  of the fallback import pair.
- Apply ruff format to the engine, the personas, and the matching tests.
  The active human approved formatting the existing test files. The active
  human also approved five mechanical lint edits in those files.
- Wrap the long lines of the workflows this repository owns. Every
  workflow parses to the same values.

### Fixed
- Require every euler finding to cite a file and line inside the review
  target, as generay does. A pull request line falls inside a hunk of the
  file patch. A local line falls inside the file. The line must be a
  positive integer. The active human approved the expected-value update in
  the existing `tests/test_euler_quality_reply.py`.
- A forced_verdict hook result without two fields raises ReviewError. A
  persona hook file without a module loader raises ValueError.

## [0.14.1] (2026-11-21)

### Added
- Add the generay persona under `reviewers/generay`. It comes from
  `abuzucom/generay` at `309d425`. `PROVENANCE.md` maps every file.
  The `time` mode reviews pull requests. The `sync` mode delivers context
  only. The `file`, `piece`, `wholesale`, and `contract` modes run
  locally. The time prescan places advisory candidates in the review
  target. The reply hook applies the generay reply rules.
- Add `.github/workflows/generay-time-review.yml`. The wrapper requires
  `MODEL_API_KEY` and adds `fork_review`. `docs/migration.md` maps the
  old `time-review.yml` inputs.
- Add `.github/workflows/generay-time-review-pr.yml`. This repository
  reviews with generay only under the `generay-scan-requested` label.
- Accept a list of up to four prompt files per mode. The engine joins the
  files in order.
- Add `json_mode` and `require_coverage` to the template review mode.
- Add the `stop-requested` label. It pauses every persona review on a pull
  request, scan requests included. A paused review publishes a skipped
  check titled "Scans stopped".
- Add `.github/workflows/stop-requested-notice.yml`. It posts a comment
  when a person adds `stop-requested`. The comment says to remove the label
  to review before merge.
- Review the current head when a person removes `stop-requested`. The
  self-review callers and `examples/label-caller.yml` listen to
  `unlabeled`. The active human approved the new trigger types in the
  existing `tests/test_scan_request_label.py` and
  `tests/test_foucault_workflows.py`.
- Accept `!` exclusion patterns in the `paths` input. A pull request that
  touches only excluded files gets a skipped check and no model call. The
  foucault and euler self-reviews exclude the root `CHANGELOG.md` and
  `README.md`.
- Honor a `<persona>-scan-requested` label. A labeled pull request passes
  the `paths` filter of that persona. The foucault and euler self-reviews
  also start when a person adds the matching label.
- Reuse one review per head. `engine/review_key.py` hashes the persona,
  mode, head, base, engine ref, pull request title and body, persona
  options, and chunk caps. Each published check run carries that key in
  its `external_id`. A rerun with the same key reuses an earlier failing
  check run and calls no model. A passing result always reruns. A check run
  that another workflow plants with the key never suppresses a review. The active human approved the edit to the
  existing `tests/test_review_workflow_stages.py` that admits the key step.
- Confirm each chunk BLOCK with one more run. The BLOCK stands only when
  that run blocks with a finding class from the first run. Otherwise the
  chunk records NEEDS-HUMAN. The result keeps the findings and reports of
  both runs. The active human approved the second scripted reply in the
  existing `tests/test_engine_run_review.py`.
- Add `engine/run_eval.py --repeat N`. It sends every case N times and
  reports the share of runs with the most common verdict.
- Record NEEDS-HUMAN with the findings of a retry that fails only on
  process narration or coverage lines. Any other invalid retry still fails
  the run.
- Add the `require_coverage` mode flag. A flagged review reply must open
  with the mode line, a `Scope:` line, and an `Unseen:` line. The mode
  line must name the expected mode. The foucault
  `security` and euler `quality` modes set it. The active human approved
  the opening lines added to the scripted reply in the existing
  `tests/test_euler_review_hooks.py`.
- Add an optional `format_note` to each provider profile. The note joins
  the system prompt of that profile only. The `ollama-large` profile for
  minimax-m3.1-flash carries one.

### Changed
- Drop the generay sync job from `examples/label-caller.yml`. The `sync`
  mode delivers context only. The active human approved the matching edit
  in the existing `tests/test_foucault_workflows.py`.
- Rename the labels in `examples/label-caller.yml` to
  `<persona>-scan-requested`. The file also serves a repository that wants
  manual scans only. The active human approved the new label names in the
  existing `tests/test_foucault_workflows.py`.
- Send a fixed seed to Ollama, OpenAI-compatible, and Google providers. The
  Anthropic Messages API takes no seed.
- Require coverage on two noun-only lines, `Scope:` and `Unseen:`, after the
  `**Mode:**` line. The validator rejects a line outside a code fence that
  opens with Reviewed, Examined, Inspected, Traced, Checked, Analyzed,
  Verified, Looked, Went, Started, Review covered, or The review. The
  rejection uses the existing single retry. The prompt shows the three
  opening lines and names no banned opener.
- End every provider request with a short trusted reminder after the
  review envelope. It names the opening and closing report lines.
- Add the model call command and `fail_on_block` to the review key.
- Require the hook sandbox by default. An empty
  `PERSONAS_REQUIRE_SANDBOX` or `1` fails closed without a trusted
  bubblewrap. Only `0` allows the warned local fallback.
- Run bubblewrap only from `/usr/bin/bwrap`. The engine never searches
  `PATH`. It rejects a symlink, a file not owned by root, and a file that a
  group or other user can write.
- Bind five runtime files from `/etc` in place of the whole directory:
  `ld.so.cache`, `localtime`, `nsswitch.conf`, `passwd`, and `group`.
- Set `PERSONAS_REQUIRE_SANDBOX=0` in the euler engine run test and the
  `/proc` key test only when the variable is unset. CI keeps `1`. The
  active human approved the edit to the existing
  `tests/test_euler_review_hooks.py`.

### Fixed
- Require every generay finding to cite a file and line inside the review
  target. A pull request line falls inside a hunk of the file patch. A
  local line falls inside the file. The line must be a positive integer.
  The active human approved the fixture patch in the existing
  `tests/test_generay_review_hooks.py`.
- Cap the generay registry validator at 64 nesting levels. Deeper input
  returns a validation error instead of a recursion failure.
- Name the generay registry validator's unsupported-schema exit status and
  the doc policy diagnostic excerpt width.
- Diff each review case from the merge base of base and head. A pull
  request behind its base branch no longer shows the newer base commits in
  reverse. euler reviewed a one-file probe as a 12-file change before the
  fix.

## [0.10.0] (2026-11-20)

### Added
- Run every persona hook under bubblewrap on Linux. `engine/sandbox.py`
  builds the sandbox. The hook gets no network, a private PID namespace,
  read-only system paths, Python, engine, and persona, and writable access
  to the empty home and the head tree copy only.
- `PERSONAS_REQUIRE_SANDBOX=1` fails a run closed without bubblewrap. The
  review steps set it. A local run without bubblewrap warns and falls back.
  `off` skips the sandbox for plumbing tests. The active human approved
  that value and one fixture edit in the existing
  `tests/test_engine_review_hooks.py`.
- Install bubblewrap 0.9.0-1ubuntu0.3 in the review jobs. The jobs now run on
  `ubuntu-24.04`. The active human approved the pin under Rule 9.
- Load `engine/apparmor/bwrap` before the sandbox runs. Ubuntu 24.04
  restricts unprivileged user namespaces. The profile grants `userns` to
  `/usr/bin/bwrap` only.
- Add `.github/workflows/sandbox-check.yml`. It runs the sandbox tests on
  every pull request on the pinned image.
- Start each hook with the resolved Python interpreter. uv and the runner
  toolcache reach Python through symlinked directories that the sandbox
  does not bind.
- Add injection cases for a fake prescan array in the body, an approving
  file name, and a regex excerpt that the euler prescan quotes. The excerpt
  case runs the real prescan and checks the envelope placement.
- Record decision 33 in `docs/plans/consolidation.md`.
- Add the euler persona under `reviewers/euler/`. It holds `QUALITY.md`,
  `DATA.md`, `PROVENANCE.md`, the deterministic prescan, and all 41 eval
  cases from `abuzucom/euler` at `9488a8c`. The `quality` mode reviews pull
  requests. The `file`, `piece`, and `wholesale` modes run locally.
- Add persona review hooks in `engine/persona_hooks.py`. A persona's
  `review_hooks.py` can add items to each chunk's `REVIEW_TARGET`, check
  each reply, and force a verdict. Head extraction skips blobs over 1 MiB
  and skips the hook for a tree over 64 MiB. The tree listing streams and
  stops past 100,000 entries or 16 MiB. foucault's self-reviews found these
  risks.
- Move the changed and unreviewed path lists from `TRUSTED_CONTEXT` into
  `REVIEW_TARGET`. An author chooses every path. Trusted metadata keeps the
  counts. The active human approved two skeleton edits in the existing
  `tests/test_engine_build_pr_case.py`.
- Run every persona hook through `engine/run_hook.py` in a child process
  with an allowlisted environment. The engine process never imports the
  hook file in any stage. Each child starts in an empty temporary
  directory. The same directory is its home.
- Record decision 32. Hooks keep network access and read access to the
  runner filesystem. A full sandbox stays a follow-up.
- On Linux, `engine/run_review.py` marks itself non-dumpable. The review
  step runs it through `exec`. A hook child then cannot read
  `MODEL_API_KEY` from `/proc`. The fix also allows the variable macOS
  adds to every process in the environment test.
- The review stage rejects a built case when the base, pull request number,
  caps, or persona options differ. The manifest records each one. The euler prescan, the QUALITY.md reply rules, and BLOCK
  on a blocking prescan finding run as euler hooks.
- Add `persona_options` to `review.yml` and `options` to `reviewer.json`.
  The engine rejects an option the manifest does not declare.
- Split each review into a build step and a review step. Persona hooks run
  in the build step. That step holds no provider key.
- Add the `validate_case` eval hook and the case directory to each eval case.
- Add the euler wrapper `.github/workflows/euler-quality-review.yml`.
- Add the euler self-review caller `.github/workflows/euler-quality-review-pr.yml`.
- Pin LF line endings for `reviewers/euler/QUALITY.md`.
- The euler dependency check warns when a JSON manifest is not an object.
- The euler reply CLI reads the engine envelope layout and the euler eval
  layout.
  A deep array parses on Python 3.14 where the C stack allows it.
- Allow the synthetic `alice` home path in `tests/test_euler_code_quality.py`
  through `.local-path-allowlist`. The active human approved the entry.
- Record decisions 28 to 31 in `docs/plans/consolidation.md`.
- Add the foucault persona under `reviewers/foucault/`. It holds `AUDIT.md`,
  `DATA.md`, `PROVENANCE.md`, and all 68 eval cases from `abuzucom/foucault`
  at `9ec9681`. The `security` mode reviews pull requests. The `file`,
  `piece`, and `wholesale` modes run locally.
- Add `scripts/check_audit_policy.py` to the foucault persona with its tests.
- Pin LF line endings for `reviewers/foucault/AUDIT.md` in `.gitattributes`.
  The policy checker rejects the CRLF checkout that Windows uses otherwise.
- Add `engine/run_eval.py`. It checks the eval cases of every mode and grades
  live replies through `--model-call`. A persona adds checks in
  `eval/extra_checks.py`. foucault adds its report contract, the exact
  `VERDICT_JSON` keys, and the `omit_provenance` input.
- Add local modes to `reviewer.json`. `local: true` marks a mode without CI
  delivery. `verdict_line` and `verdicts` name its verdict form.
- Add `finding_rules` to `reviewer.json` modes. The shared validator checks
  the finding keys, severities, and class prefix.
- Add the `paths` input to `review.yml`. A pull request without a matching
  changed file gets a skipped check named "No matching files".
- Add `.github/workflows/foucault-security-review.yml`, the foucault wrapper.
  Add `.github/workflows/foucault-security-review-pr.yml`, the self-review
  caller after the Convention Sync Check.
- Add `examples/always-on-caller.yml`, `examples/label-caller.yml`, and
  `docs/migration.md`.
- Record decisions 23 to 27 in `docs/plans/consolidation.md`.
- Add `.github/workflows/review.yml`, the reusable engine workflow.
  - One resolve job validates `personas_ref`, the persona, and the cap
    inputs. It resolves the pull request, `same_repository`, the review
    modes, and the earlier review comments.
  - A fork pull request gets a `skipped` check per mode and no secret.
    `fork_review: true` runs every review in the `fork-review` environment.
  - Each mode runs `engine/run_review.py` and publishes a check run with
    annotations, one fenced comment per head SHA, a step summary, and an
    artifact with `result.json`.
  - No step checks out the pull request head. The token reaches only the
    head fetch step. `MODEL_API_KEY` reaches only the review step.
  - The workflow uses the decision 22 action pins and Python 3.14.
- Add `tests/test_review_workflow.py` for the workflow contract, pins,
  checkout credentials, fork rule, secret scope, and script expressions.

### Changed
- `tests/test_review_workflow.py` lists `persona_options` among the optional
  inputs. The active human approved that existing test edit.
- `tests/test_engine_run_eval.py` adds a `validate_case` test and a case
  directory assertion. The active human approved that existing test edit.
- `tests/test_review_workflow.py` lists `paths` among the optional inputs.
  The active human approved that existing test edit.
- NEEDS-HUMAN warns and never blocks CI. `engine/review_output.py` concludes
  `neutral` for NEEDS-HUMAN whatever `fail_on_block` says. The rendered
  output carries a `warning` line. `review.yml` prints it as a `::warning`
  annotation. `fail_on_block` now gates BLOCK only. The active human
  approved the decision 21 change and the existing test edit.
- Every persona comment uses the euler layout. A hidden marker line opens
  the body. A `## <Persona> <mode> review: <VERDICT>` heading follows, then
  the base and head SHAs, the workflow run link, and one
  `### Chunk <n>: <VERDICT>` section per chunk with the fenced report.
  `engine/review_output.py` builds the whole body and takes `--run-url`.
  `engine/run_review.py` records `base_sha` and `chunk_results`. The active
  human approved the decision 15 change and the existing header test edit.
- Add `engine/run_review.py`. It reviews one mode end to end and writes
  `result.json`. The most severe chunk verdict wins. Unreviewed files forbid
  APPROVE. An invalid reply gets one retry with a validation note. A second
  invalid reply fails the run. An adapter capacity exit records
  NEEDS-HUMAN.
- Add `engine/review_output.py`. It renders the check name, the conclusion,
  the annotations, the comment with its header line, and the run metrics.
  With `fail_on_block` off, BLOCK and NEEDS-HUMAN conclude `neutral`.
- Add the optional `json_mode` key to each `reviewer.json` mode. It names
  the `VERDICT_JSON` mode value the persona prompt emits.
- List the review engine scripts in `hooks/workflow-scripts.txt`. The
  command gate allows `check_reviewers.py`, `render_context.py`, and
  `check_review_response.py`. `build_pr_case.py` routes to consent.
  `call_model.py` and `run_model_command.py` stay unlisted. The active
  human approved the change under Rule 22.
- Remove a controlled-vocabulary phrase from an `engine/reviewers.py`
  comment and a `tests/test_engine_reviewers.py` docstring. The active
  human approved the test docstring change.
- Add `engine/envelope.py`. The JSON review envelope places the title,
  body, file names, and patches inside `REVIEW_TARGET` only. The engine
  caps the title and body and records each truncation. `with_fence_rule`
  appends the untrusted input rule to the persona prompt.
- Add `engine/build_pr_case.py`, ported from `abuzucom/euler` without the
  euler prescan. It reads the diff from git objects and splits it into
  chunks under the mode byte budget. Unreviewable files land in the
  manifest.
- Add optional `max_chunks` and `max_envelope_bytes` caps to each
  `reviewer.json` mode. `resolve_caps` lets a caller lower a cap and clamps
  a higher request.
- Add the shared injection corpus in `engine/eval/injection/`. It covers
  the title, body, path, and patch vectors.
- Add `engine/model_providers.json`, the single provider table.
- Add `engine/call_model.py`, ported from `abuzucom/foucault`. It reports
  token usage per request and writes it to `USAGE_FILE`. `MODEL_PROVIDER`
  selects a table entry by name. A transient status gets one retry.
- Add `engine/run_model_command.py`, ported from `abuzucom/foucault`. It
  runs the caller's adapter script without a shell. The script must stay
  inside the caller workspace. The runner refuses backslashes and drive
  prefixes in the command.
- Add `engine/check_review_response.py`, ported from `abuzucom/foucault`.
  It enforces the shared verdict contract, the expected mode, and a file
  and line for each finding.
- Add the persona manifest schema in `engine/reviewers.py`. A manifest
  declares modes with review delivery, context delivery, or both. Exactly
  one mode is the default.
- Add `engine/check_reviewers.py`. It validates every
  `reviewers/<name>/reviewer.json` and the template.
- Add `engine/render_context.py`. It prints one context-delivery mode for
  an agent prompt. The output equals the prompt bytes on every platform.
- Add the `reviewers/_template/` scaffold for a new persona.
- Record decisions 16, 21, and 22 in `docs/plans/consolidation.md`. The
  engine accepts `APPROVE`, `BLOCK`, and `NEEDS-HUMAN`. A non-gating
  verdict sets the mode check to `neutral`. Engine workflows use the euler
  and generay action pins.

### Fixed
- Ignore `.comment-drafts/`. The directory holds comment and pull request
  body drafts for `scripts/trusted_gh.py` and never belongs in commits.
- Disable automatic Git maintenance in the digest index test fixture. The
  fixture copy failed when detached maintenance removed its lock file.

### Added
- Add `docs/plans/consolidation.md`. The plan moves the five PR checker
  repositories into this repository.
- Adopt the agents policy from `abuzucom/agents` at
  `909b93702273befaec9227ee892fe1a2261a4a41`.
- Add `AGENTS.md` and its synchronized client copies.
- Add the complete gate set for claude, codex, gemini, and antigravity.
  The set covers hooks, client registrations, shared modules, checkers,
  tests, and `shared-files.json`.
- Add the local-path checker with an approved `.local-path-allowlist`.
- Add the `sync-check`, `agents-compliance`, `agents-md-compliance`, and
  `gate-integrity` workflows.
- Add `requirements-checkers.txt` with hash-pinned PyYAML 6.0.3.
- Add `docs/project-orientation.md` and `docs/template-drift.md`.
