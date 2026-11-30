# Add the Freeman test review persona

## Context

Five personas review security, code quality, interfaces, time, and privacy. No persona reviews a whole test suite.
euler C2 flags tests weakened in a diff. euler C3 flags changed code with no test. Freeman reviews whether existing
tests are sound. Freeman also finds missing tests.

Intent:

- Freeman checks that existing tests guide and protect development.
- Freeman surfaces bad tests and missing tests.
- Freeman does not nitpick.

Status (2026-11-29):

- Branch: `feat/add-test-quality-persona`.
- No persona files exist yet.

## Decisions (2026-11-29)

| # | Topic | Decision |
|---|---|---|
| 1 | Name | Freeman. Directory `reviewers/freeman/`. Check run `freeman / tests`. Wrapper `freeman-tests-review.yml`. |
| 2 | Numbering | Classes use `T<family>.<n>` across nine families. Sub-checks add a letter, for example `T3.1e`. |
| 3 | Prompt layout | An `AUDIT.md` hub. One `docs/checks/T<f>.md` file per family. A generated `bundles/tests-full.md`. A rebuild test compares the bundle byte for byte. |
| 4 | Advisory in PR mode | The `tests` mode omits Advisory sub-checks. The `include_advisory` option adds Advisory sub-checks. File, piece, and wholesale modes always include Advisory sub-checks. |
| 5 | Advisory cap | A report lists at most ten Advisory findings by blast radius. A count covers the rest. |
| 6 | Trigger | The review runs on every pull request that changes a test path. It also runs under the `freeman-scan-requested` label. A labeled run passes an empty `paths` input. |
| 7 | Blocking | `fail_on_block` stays true from the start. |
| 8 | Test layout | A trusted `test_layout` option maps path globs to the unit, integration, and e2e layers. An empty value falls back to the classifier. |
| 9 | Chunking | The `case_context` hook adds a test-to-symbol index to each chunk. The shared engine stays unchanged. |
| 10 | Languages | Python uses the standard library `ast` module. JS and TS use simple token patterns. Other languages get model review alone. No new dependency enters. |
| 11 | Flow tier | Critical flow findings use the Escalate tier. Each gives `NEEDS-HUMAN`. |
| 12 | Critical flows | A trusted `critical_flows` option declares flows. Inferred flows carry an `inferred` label. An inferred flow caps at Escalate. |
| 13 | Coverage data | Version one uses static analysis alone. Coverage reports in the head tree count as untrusted. |
| 14 | euler M5, M10, M11, M17 | Freeman defers to euler on these classes. Freeman keeps only the parts euler leaves uncovered. |
| 15 | euler C3 gap | Untested pricing logic never rates HIGH under C3. The euler C3 change stays outside this plan. |
| 16 | Provider key | The wrapper requires `MODEL_API_KEY`. |
| 17 | Overlap | Domain personas judge whether a domain requirement has a test. Freeman owns test construction and generic coverage. |
| 18 | Deferred domain checks | generay C25.3 keeps boundary date fixtures. adorno section 4 keeps automated accessibility checks. havel section 4 keeps personal data in fixtures. |
| 19 | Consolidation | 25 classes hold 98 checks. T1.2, T4.3, T4.4, and T7.5 carry no letters and count as one check each. Each check keeps its original tier and eval cases. |
| 20 | Efficiency | T7.6 uses the Graded tier with a MEDIUM cap. T7.6 findings appear on pull requests. A T7.6 finding never gives BLOCK. |
| 21 | Outside sources | Persona files name no outside catalog, author, or link. Class titles use descriptive names. |
| 22 | euler Q5 | T1.2 keeps unreachable assertions. A narrow duplicate with Q5 remains on that case. |
| 23 | Prose style | Every Freeman prompt file follows the repository prose conventions. |
| 24 | Pull request count | Two draft pull requests deliver Freeman. Both exceed the 10-file and 400-line split rule. The active human approved that exception on 2026-11-29. |

## Prompt prose conventions

The hub and every check file follow these rules:

- Omit needless words.
- Use one independent clause per sentence.
- Move explanations into separate sentences.
- Join no clauses with commas, coordinating conjunctions, colons, or semicolons.
- Avoid `, so` and `, which`.
- Build no punctuation chains.
- Put long enumerations in bullet lists.
- End the line that introduces a list after the colon.
- Allow short dependent clauses for conditions, exceptions, time, and scope.
- Allow serial lists and compound predicates that share a subject.
- Write Freeman with a capital letter in prose.
- State facts, requirements, results, and concrete effects.
- Omit hedging, fluff, self-justification, self-narration, and tutorial narration.
- Omit ownership deflections, conversational provenance, framing as temporary work, and attributed intent.
- Assign no wants, preferences, expectations, needs, or requirements to a person.
- Explain design choices through observable constraints and mechanisms.

The Freeman policy checker runs the repository prose checks on every prompt file. The rules cut context load. The rules
change no meaning, function, or capability.

## Review principles

The `AUDIT.md` hub states each principle once.

- **Consequence rule.** A finding states one concrete consequence. A protection consequence names a regression the
  test lets through. A guidance consequence names how the test misleads a developer. It can also name how the test
  raises the cost of a correct change. A finding with no consequence stays out of the report.
- **Anchor rule.** A finding cites a test file, a fixture, a runner config, or a CI test step. A missing test finding
  cites the production symbol it concerns. Freeman reports no production code defect.
- **Domain rule.** foucault, havel, adorno, and generay judge whether tests cover each domain requirement.
- **Weakening rule.** euler C2 owns weakening added in the diff. Freeman covers existing weakening in the file and
  wholesale modes.
- **Untested change rule.** euler C3 owns changed code with no test. Freeman covers partial coverage.
- **Out of scope line.** A finding for another persona appears as one line naming that persona. The line carries no
  class and no severity.
- **Anti-nitpick rules.** Freeman reports nothing a configured formatter or linter catches. A count of lines,
  assertions, or mocks needs a consequence. One root cause in one test yields one finding.
- **Green is not proof.** Freeman never approves because the suite passes. Changed tests can make a suite green.
- **Zero-finding baseline.** A test that reads clearly, runs fast, tests one behavior, avoids duplication, and stays
  maintained yields no finding.
- **Severity rules.** Declared critical flows, data mutation, payments, and auth flows raise a finding to HIGH.
  Refactor churn raises a brittleness finding. Brittle tests stop getting updated. Stale tests then break. Broken
  tests then stop running.
- **Full coverage.** One automated test drives a flow from its real entry point. It crosses the flow boundaries with
  real or sandbox services. It asserts the final observable outcome.
- **Layer classification.** Each test gets the unit, integration, or e2e layer before any class applies. The
  `test_layout` option wins over the classifier. An unclear layer goes on the `Unseen:` line.

| Rule | Unit | Integration | E2E |
|---|---|---|---|
| External services and state isolated (T6.1, T6.3) | required | exempt | exempt |
| Real boundaries (T5.1) | exempt | required | required |
| One unit at a time (T7.3c, T7.3f) | required | exempt | exempt |

## Classes

Each class lists its tier and its sub-checks.

### T1 Assertion reliability

**T1.1 Core behavior not verified.** Graded.

- a. Weak oracle:
  - truthy, defined, or not-null checks alone
  - length without contents
  - existence without shape
  - existing tolerances wider than the behavior needs
  - checks that fail only on a crash or a missing selector
  - tests that exist for coverage alone
- b. Tautological expected value:
  - a value built by the code under test or its helpers
  - setup and assertion that share one object
- c. Wrong target:
  - the named unit stays uncalled or runs as a stub
  - a helper receives the subject and asserts through a fixed implementation
- d. Mock-only checks:
  - only mocks run
  - a mock returns the asserted literal
  - an assertion targets a mocked element such as a `*-mock` test ID
  - a mock swallows a side effect the assertion relies on
- e. Side effects asserted while core behavior goes unchecked.
- f. An assertion placed before the action. A precondition checked after the action already ran.
- g. Source-text tests:
  - a grep of a script or document in place of running it or its consumer
  - a check that a removed symbol stays absent
  - an assertion on the content of human prose
  - The fix for an agent instruction document is a behavior eval.
- h. Framework and trivial member tests, capped at LOW:
  - tests that stay meaningful with the project code removed
  - tests of constructors, getters, constants, or forwarding with no validation, defaults, derivation, or side effects

**T1.2 Tests that cannot fail.** Blocking.

- Empty bodies.
- `expect` with no matcher.
- Commented-out assertions.
- Unreachable assertions after a `return`, `raise`, `throw`, `break`, or fail call.
- Swallowed assertion errors and lost stack traces.
- Assertions that hold against the base code.
- Always-true assertions on impossible states, such as `len(x) >= 0`.
- Assertions behind a branch that some paths skip.

**T1.3 Results masked or accepted unreviewed.** Escalate.

- a. Large snapshots. Snapshot updates far beyond the source change.
- b. Retry, flaky, and xfail markers.
- c. An exact expected value changed with its code in one pull request. The pull request shows no derivation.
  - The fix re-derives the value.
  - A wrong test gets its fix in a separate, explained change.

**T1.4 Test cannot distinguish the regression.** Graded.

- a. Masking input. The legitimate input is always present. It hides a fallback to the ignored input.
- b. Zero-valued fixture. The initial value equals the regressed value.
- c. Indistinguishable fallback. The fallback returns the same value as the real call.
- d. Setup that misses the named branch. An earlier guard satisfies the assertion.
- e. Masked strictness cascade. A lenient level returns the same answer as a broken strict level.
- f. Self-healing state. Later operations repair the violation before the assertion.
- g. Global-only pollution check. The result prototype stays unchecked.
- h. Permissive or shared doubles:
  - a fake accepts any argument where arguments form the contract
  - one fixture serves every branch

### T2 End-to-end flows

**T2.1 Critical flow without full E2E.** Escalate.

- a. Core user flow:
  - signup, onboarding, and primary feature use
  - multi-page flows tested only as isolated steps
- b. Revenue flow:
  - checkout and payment against a sandbox provider
  - subscription create, upgrade, downgrade, and cancel
- c. Auth user flow:
  - login, logout, session expiry, and token refresh
  - SSO redirect and callback in a real browser
  - MFA steps
- d. Multi-step chain:
  - wizard progress, back navigation, and saved state
  - approval across roles
  - import through download as one chain
- e. System flow:
  - webhooks, queue chains, scheduled jobs, and event chains across services
  - notifications, service calls, and data sync

**T2.2 E2E matrix gaps.** Graded.

- a. A single browser engine.
- b. No mobile or responsive viewport for mobile-critical flows.

### T3 Edge inputs

**T3.1 Untested input categories.** Graded. A sub-check applies only when the changed code handles that category.

- a. Empty and missing values.
- b. Boundary values:
  - first and last index, index -1, and length + 1
  - integer limits
  - one unit past each side of every contract limit
- c. Large and deep inputs.
- d. Concurrent modification of one resource.
- e. Text with emoji, RTL, zero-width, and combining marks.
- f. Numeric zero divisors, negatives, NaN, infinity, and float precision.

### T4 Failure and recovery

**T4.1 Untested failure paths.** Graded.

- a. Handlers and fallbacks no test triggers.
- b. Custom error classes no test asserts.
- c. Promise rejections and async failures no test fires.
- d. Validation rejection with invalid fixtures.
- e. Unique, foreign key, and check constraint violations against a real database.

**T4.2 Untested dependency faults.** Graded.

- a. Network faults:
  - connection refused, DNS failure, and dropped connections
  - partial or malformed bodies
  - unexpected status codes
- b. Simulated timeouts, retry exhaustion, and circuit breaker states.

**T4.3 Untested partial failure and recovery.** Graded.

- Failure between steps.
- Compensation.
- Hidden partial state.
- A single effect on redelivery.
- Resume after a crash.

**T4.4 Untested exhaustion and slow dependencies.** Advisory.

- Disk full and memory exhaustion.
- Pool and descriptor limits.
- Slow dependencies and cascading timeouts.

### T5 Integration

**T5.1 Seam never exercised for real.** Graded.

- a. Endpoint request and response cycle across methods, status codes, and content types.
- b. Data access against a real database, including joins, aggregations, and CTEs.
- c. Transaction boundaries and rollback.
- d. Third-party providers through a contract test, a sandbox, or a recorded exchange.
- e. Webhook handlers with realistic synthetic payloads and signature headers.
- f. Queue consumers with a broker, a serialization round trip, and schema compatibility.
- g. Error-handling middleware and middleware order.
- h. Mock responses or doubles that omit or reshape fields, methods, or interfaces of the real dependency. The fix
  names spec-bound mocks.

### T6 Determinism

**T6.1 Uncontrolled inputs.** Graded.

- a. Live clock reads and assertions on live clock values.
- b. Unseeded randomness.
- c. Real filesystem state and absolute paths.
- d. Live network in the default suite.
- e. Environment and platform dependence:
  - variables, line endings, path separators, and case sensitivity
  - OS commands
  - fallbacks that swap the backing service, such as a fallback database
- f. Order assertions on unordered collections.

**T6.2 Timing and synchronization.** Graded.

- a. Sleeps and fixed waits.
- b. Unsynchronized async:
  - missing `await`
  - unreturned `.then`
  - unused `done` callbacks
  - assertions before an event fires

**T6.3 Isolation between tests.** Graded.

- a. Order dependence and ordering markers.
- b. Shared mutable state, statics without reset, and data assumed from another test.
- c. Resource leaks and contention under parallel runs.

### T7 Maintainability and efficiency

**T7.1 Over-specified tests.** Graded.

- a. Structural selectors, exact message strings, and full output comparison.
- b. Call counts, call order, implementation data structures, and library internals.
- c. Redundant assertions:
  - assertions beyond the behavior under test
  - one behavior asserted in many tests
  - states that setup or earlier assertions already rule out

**T7.2 Unclear tests.** Advisory.

- a. Names and grouping that hide the behavior or the bug the test catches.
- b. Unexplained literals.
- c. Several scenarios in one test.
- d. Poor failure output:
  - assertions that explain a failure poorly
  - hand-rolled comparisons in place of framework assertions
  - values used before a precondition check, such as an index into a result of unchecked length
- e. Hidden expectations:
  - loops, conditionals, builders, or helpers that build expected values where a literal, a matcher, or
    parametrization states the intent
  - parametrized tables with a single case

**T7.3 Test structure.** Advisory.

- a. Private internals.
- b. Missing builders and factories.
- c. A collaborator tested inside another unit suite. Several real units chained in a unit test.
- d. Oversized tests.
- e. Excessive or unrelated setup, including mock setup over half the test. The fix names an integration test with
  real components.
- f. Units that resist isolation.
- g. Mocks at the wrong level or without a reason:
  - an internal method with side effects the behavior relies on
  - a mock with no slow or external cause

**T7.4 Suite hygiene.** Advisory.

- a. Log chatter beyond print and debugger calls.
- b. Tests that restate configuration or constant values. The fix tests the behavior that depends on the value.
- c. Fixtures that cannot occur in production.
- d. Unused test helpers, fixtures, and builders.
- e. Production symbols that only tests reference. Such tests keep dead code alive. Test-only reset and cleanup hooks
  belong in test utilities.

**T7.5 Stale or unrun tests.** Graded.

- Files outside runner discovery.
- Directories excluded from CI.
- `continue-on-error`, `allow_failure`, and `|| true` on test steps.
- `--passWithNoTests`.
- Selection filters such as `-k "not ..."`, `--deselect`, `--ignore`, and `testPathIgnorePatterns`.
- References to removed symbols.
- Existing skips.
- Deprecated runner APIs.
- Fixtures out of step with the current schema.

**T7.6 Wasteful test execution.** Graded with a MEDIUM cap.

- a. Slow tests.
- b. Expensive fixtures created per test.
- c. Non-critical logic tested only at higher layers. One behavior tested in full at several layers.
- d. Parametrization far beyond the distinct input classes.
- e. Large fixture data loaded per test.
- f. CI waste:
  - no sharding or caching
  - duplicate matrix runs
  - multiplied retries
- g. Costly code in test helpers, fixtures, and setup:
  - quadratic nested loops
  - repeated or constant work inside loops
  - hidden expensive calls in loops
  - string concatenation in loops
  - regular expressions compiled in loops
  - N+1 inserts or queries

### T8 Unit coverage

**T8.1 Untested public surface.** Graded.

- a. Exported functions and public methods.
- b. Shared utilities. Advisory below the fan-in threshold.

**T8.2 Partially covered logic.** Graded.

- a. Branches, guard clauses, early returns, and single flag states.
- b. Domain rules and state transitions, including invalid transitions.

**T8.3 Unverified computations.** Graded.

- a. Formulas, statistics, financial math, and sort, filter, and rank code without reference values or invariants. A
  contract that names a reference implementation gets a comparison over a corpus covering each input class.
- b. A property-based tool hint, capped at LOW.

### T9 Performance and resilience suites

**T9.1 Missing performance and resilience suites.** Advisory.

- a. Benchmarks and budget assertions in CI.
- b. Load, stress, and soak profiles with thresholds.
- c. System fault experiments.

## Shared exemptions

- A fake that only injects a failure counts as a correct test double.
- Go tests in the same package and Rust `#[cfg(test)]` modules follow the language idiom.
- Parametrized and table-driven tests count as one test per row.
- A message that forms a public contract may get an exact assertion.
- A call count that defines the behavior may get an exact assertion.
- A test that relies on a raised exception to fail gets an Advisory note. It never counts under T1.2.
- Role, label, and `data-testid` queries count as the correct selector fix.
- A sleep inside a fake clock or a fault injector is not a synchronization wait.
- A text check counts as a behavior check when code parses the text. Examples include section markers, verdict
  tokens, and a generated bundle compared byte for byte. T1.1g skips it.
- One narrow characterization test that names a surprising upstream assumption is not a T1.1h finding.
- An unreachable production branch gets no T8.1 or T8.2 finding. The report adds an out of scope line for euler Q5.
- A Python `re` call with a literal pattern inside a loop is not a T7.6g finding. The `re` module caches compiled
  patterns.

## Cross-class precedence

| Overlap | Rule |
|---|---|
| T1.1 and T1.2 | A weak assertion counts under T1.1. A test with no assertion that can fail counts under T1.2. |
| T1.1 and T1.4 | A weak or misdirected assertion counts under T1.1. A precise assertion with a fixture that hides the regression counts under T1.4. |
| T1.1b and T7.2e | An expected value computed like the code counts under T1.1b. Logic that hides intent without repeating the implementation counts under T7.2e. |
| T1.1d and T7.1b | A mock call as the only assertion counts under T1.1. Call details pinned beside behavior assertions count under T7.1. |
| T1.1d and T7.3g | A mock that removes behavior the assertion relies on counts under T1.1d. A mock with no slow or external cause counts under T7.3g. |
| T1.4c and T7.1b | A call count is correct when the contract forbids the call. |
| T1.4h and T7.1b | Unasserted contract arguments, counts, or order count under T1.4h. Pinned details outside the contract count under T7.1b. |
| T1.4d and T8.2a | A branch with no test counts under T8.2a. A test that names a branch and misses it counts under T1.4d. |
| T5.1 and T6.1d | Live calls in a marked integration suite satisfy T5.1. Live calls in the default suite count under T6.1d. |
| T6.2a and T4.2 | A sleep inside a fault injector counts under neither class as a wait. |
| T7.6 and T6.2a | A sleep gets one finding under T6.2a. That finding names the time cost. |
| T7.6a, T7.6e, and T7.6g | Real file or network access where a fake suffices counts under T7.6a. Oversized data per test counts under T7.6e. Test code cost that grows with scale counts under T7.6g. |
| T7.6c and T2.1 | E2E coverage of a critical flow is not waste. |
| T7.6c and T5.1 | Integration tests of a real seam are not waste. |
| T7.6c and T7.1c | The main consequence decides the class. Brittleness goes to T7.1c. Runtime cost goes to T7.6c. |
| T7.6f and T1.3b | Markers that hide failures count under T1.3b. CI reruns that multiply cost count under T7.6f. |

## Routing to other personas

| Freeman area | Owning persona | Split |
|---|---|---|
| Weakening added in the diff | euler C2 | Freeman covers existing weakening in the file and wholesale modes. An equally strict expectation changed with no derivation counts under T1.3c. |
| CI suppressions added in the diff | euler M13 | Freeman covers existing suppressions under T7.5. |
| Changed code with no test | euler C3 | Freeman covers partial coverage. |
| Duplication, magic numbers, debug leftovers | euler M10, M11, M17 | Freeman keeps builders, non-numeric literals, and log chatter. |
| Needlessly verbose code | euler M5 | Freeman keeps hand-rolled comparisons under T7.2d and hidden expectations under T7.2e. |
| Unreachable dead code | euler Q5 | Freeman keeps unreachable assertions under T1.2. Q5 takes every other dead statement. Both report unreachable assertions. |
| Performance drains in production code | euler Q6 | Freeman applies the same rules to test code under T7.6g. |
| Contradictory or impossible logic in production code | euler Q1, foucault | Freeman applies the same path tracing to test code. |
| Production defects behind T3, T4, T6 | euler Q4, Q9, Q10, Q13, Q14 | euler flags the defect. Freeman flags the missing test. |
| Made-up APIs, god objects, dependency design | euler Q12, Q7 | Freeman emits the out of scope line. |
| Security negative tests, metacharacter tests, auth and CORS middleware tests | foucault section 4 | Freeman keeps user flows and error middleware. Freeman judges under T1.4 whether an existing security test can detect the regression. |
| Accessibility checks in tests | adorno section 4 | Freeman keeps browser and viewport matrix gaps. |
| Personal data in fixtures | havel section 4 | Freeman keeps fixture realism. |
| Injectable clocks and boundary date fixtures | generay C25.1, C25.3 | Freeman keeps T6.1a, T6.2a, and T6.1e. |

generay rates test-only code LOW. A T6.1a duplicate therefore cannot yield a second BLOCK. The duplicate appears only
under the `generay-scan-requested` label.

adorno, havel, and generay each run only under a persona label. Checks deferred to those personas stay unchecked on
unlabeled pull requests. foucault and euler run on every pull request.

## Modes

| Mode | Runs | Final line |
|---|---|---|
| `tests` | pull request review, the default, coverage lines required | `VERDICT: APPROVE`, `BLOCK`, or `NEEDS-HUMAN` |
| `file` | local | `RISK: HIGH` to `NONE-FOUND` |
| `piece` | local | `RISK (partial): <level>` or `NEEDS-HUMAN` |
| `wholesale` | local | `RISK: HIGH` to `NONE-FOUND` |
| `contract` | local | `CONTRACT: COMPLETE`, `GAPS`, or `NEEDS-HUMAN` |
| `triage` | local | `FAILURE: FLAKY`, `CONSISTENT`, `REGRESSION`, `PERFORMANCE`, or `NEEDS-HUMAN` |

- The contract mode checks declared critical flows or a test plan against the tests.
- The triage mode classifies one failing test output. It takes the log, the test file, and an optional diff.
- The triage mode also accepts two optional result files from clean base and head runs. It labels each failure as
  introduced, pre-existing, fixed, or environment-dependent.
- The `tests` mode states on the `Unseen:` line that no suite run took place.
- File and wholesale modes add one advisory note on mutation testing. The `Unseen:` line states that no mutation run
  took place.

## Options

| Option | Type | Trusted | Purpose |
|---|---|---|---|
| `critical_flows` | string | yes | Declared critical flows |
| `test_layout` | string | yes | Path globs per test layer |
| `include_advisory` | boolean | yes | Advisory sub-checks in the `tests` mode |

The engine sends only trusted option values to the model in `TRUSTED_CONTEXT.options`. All three options need the
trusted flag to reach the prompt.

## Report structure

- The report opens with the mode line, `Scope:`, and `Unseen:`.
- A **Bad tests** section holds T1, T6, and T7 findings.
- A **Missing tests** section holds T2, T3, T4, T5, T8, and T9 findings. The section ranks findings by the regression
  each lets through.
- Each finding carries its class, sub-check letter, consequence, and evidence.
- `finding_rules.keys` declares a `check` key for the sub-check letter. The shared validator enforces the key set.
- Each flow carries a `declared` or `inferred` label.

## Prescan

- One parse per file feeds a shared model.
- The shared model holds the layer classifier, the flow inventory, the test-to-symbol index, and the mock index.
- Each scanner reads the shared model.
- The engine executes no pull request code (decision 28 of `consolidation.md`).
- Scanners ship in precision order:
  1. near-certain scanners for T1.2, T1.1a, T6.1a, T6.1b, T6.2a, and T7.5
  2. inventory scanners for layers, flows, and the test-to-symbol index
  3. heuristic scanners, each gated by a measured false-positive rate
- Token patterns avoid nested quantifiers.
- Token patterns cover skip markers in other languages, such as `#[ignore]`, `@Disabled`, `@Ignore`, and `t.Skip(`.
- Wholesale inventories stay inside the head tree limits from decision 28. An oversized tree goes on the `Unseen:`
  line.

## Data handling

`reviewers/freeman/DATA.md` lists the content sent to the provider:

- fenced pull request content and the persona prompt
- head tree file names and config excerpts from the inventory, inside `REVIEW_TARGET`
- the test-to-symbol index, inside `REVIEW_TARGET`
- the failing test log in the triage mode
- the optional base and head result files in the triage mode

Freeman sends the triage log unchanged. Redaction precedes the run.

## Repository constraints

- Rule 22 requires fresh consent before an edit to scanner command forms in `hooks/workflow-scripts.local.txt`.
- Rule 3 requires consent per edit to an existing test. Examples include `tests/test_engine_reviewers.py` and
  `tests/test_persona_script_gate.py`.
- Rule 23 reserves label work for a person. A person creates the `freeman-scan-requested` label.
- Rule 15 keeps Kubernetes manifests out of the T9.1c eval fixtures. The fixtures use Toxiproxy JSON and code hooks.
- `scripts/check_local_paths.py` requires placeholder paths in T6.1c fixtures, such as `/home/example/`.
- The ASCII rule allows real Unicode in T3.1e test data. Prompt prose names characters by code point, for example
  U+200B.
- Every class title and sub-check passes `scripts/prose_bans.txt`.
- A one-line `PROVENANCE.md` states that every file starts in this repository. The file stays out when no check
  requires it.

## Delivery

Rule 5 requires a stable base for every pull request. Each pull request starts from `main` after the previous merge.

| PR | Content |
|---|---|
| A | This plan, `reviewer.json`, the `AUDIT.md` hub, nine family check files, `engine/build_bundle.py`, the bundle and its build config, `DATA.md`, the persona README, the policy checker, `.gitattributes`, the builder and checker command forms, tests, every eval case, and a CHANGELOG entry |
| B | Prescan and `review_hooks.py` with tests, scanner command forms, wrapper, self-review caller, `examples/label-caller.yml` job, `Makefile`, `tools/release_personas.py`, `.compliance-tree-exemptions.json`, the root README, and a CHANGELOG entry |

Tests come first in each pull request. Both pull requests hold a Rule 22 edit to `hooks/workflow-scripts.local.txt`.
PR B holds the Rule 3 caller-test edit.

The active human approved the PR A Rule 22 edit on 2026-11-29. The edit appends builder and checker command forms
alone.

## Evaluation

- Each sub-check gets one positive case and one negative case.
- Each precedence rule gets a paired case.
- Each neighbor persona gets one cross-persona case. The case runs both personas on one diff. It asserts no duplicate
  finding.
- A clean case with all five baseline qualities expects `APPROVE` and no findings.
- A nitpick case with minor style flaws in sound tests expects `APPROVE` and no findings.
- A case with Advisory candidates and no consequence expects no reported finding.
- `engine/run_eval.py --repeat N` measures agreement on the Blocking and Graded classes. The agreement rate gates the
  wrapper merge.

## Verification

- `python scripts/run_tests.py`
- `make lint PYTHON=python`
- `python engine/run_eval.py --persona freeman`
- `python scripts/sync.py --check`
- `python scripts/check_gate_adoption.py`

## Open items

- The purpose line has no final wording.
- PR A checks whether `check_reviewers.py` or a test requires `PROVENANCE.md`.
- The euler C3 HIGH rule for pricing logic stays outside this plan.
