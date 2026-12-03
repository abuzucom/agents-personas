# Migrate callers to agents-personas

Each persona moves from its own repository to one wrapper workflow here. The
wrappers share `.github/workflows/review.yml`. Callers change the `uses:`
line and the inputs below. Secret names stay unchanged.

Pin `uses:` and `personas_ref` to the same full commit SHA of
`abuzucom/agents-personas`. A tag or branch name fails validation.

## Caller patterns

Two caller files cover the planned workflow:

- `examples/always-on-caller.yml` runs foucault and euler on every pull
  request after CI. Mark `foucault / security` and `euler / quality` as
  required checks.
- `examples/label-caller.yml` runs adorno, generay, havel, and Freeman when
  a maintainer adds a label. These checks stay optional. A repository that
  wants manual scans only uses this pattern for every persona, foucault and
  euler included, and skips the always-on caller.

| Label | Job | Mode |
|---|---|---|
| `adorno-scan-requested` | adorno | default |
| `generay-scan-requested` | generay | default (`time`) |
| `havel-scan-requested` | havel | default |
| `freeman-scan-requested` | freeman | default (`tests`) |

GitHub lets anyone with triage access or higher add or remove any label.
Repository access is the only control on who requests a scan.

A pull request that carries the `<persona>-scan-requested` label also passes
the `paths` filter of that persona. An always-on caller that skips some
files still reviews a labeled pull request.

The `stop-requested` label pauses every persona during a burst of commits.
It wins over every `<persona>-scan-requested` label.

- Each paused review publishes a skipped check titled "Scans stopped".
  Branch protection treats a skipped check as passed.
- `.github/workflows/stop-requested-notice.yml` posts a comment when a
  person adds the label. The comment says to remove the label to review the
  pull request before merge. Copy the file to use the notice.
- Removing the label reviews the current head with each persona that
  applies. A caller needs the `pull_request_target` `unlabeled` trigger for
  that. `examples/label-caller.yml` carries it.

A person adds every label. A new push to a labeled pull request reviews
again.

The `paths` input limits a review to pull requests that touch matching files.
It takes newline-separated globs. `**` crosses directories and `*` stays in
one. A pull request without a matching file gets a skipped check named
`<persona> / <mode>` with the title "No matching files".

```yaml
    with:
      personas_ref: "<sha>"
      paths: |
        src/**
        api/**
```

A pattern that starts with `!` excludes the files it matches. A pull request
that touches only excluded files gets the same skipped check. This caller
skips pull requests that change only the root changelog or README:

```yaml
    with:
      personas_ref: "<sha>"
      paths: |
        !CHANGELOG.md
        !README.md
```

### New personas in the abuzucom organization

A repository in the `abuzucom` organization MUST adopt every new persona at
each pin bump. A change to the pins alone does not satisfy this rule.

- Compare `reviewers/` at the old pin and the new pin. Each directory at the
  new pin that the old pin lacks holds a new persona. `reviewers/_template/`
  holds no persona.
- In the pin-bump pull request, add one job per new persona to the label
  caller `.github/workflows/persona-review-labels.yml`.
- Model the job on the existing label caller jobs. The job calls the persona
  wrapper from the Personas table at the new pin. Its `if:` line names the
  `<persona>-scan-requested` label.
- Set the inputs that the persona README documents.
- Keep the new check optional in branch protection.
- No CI check enforces this rule. The pin-bump reviewer verifies it.

### Required-check caveat

A `workflow_run` caller posts its check on the pull request head SHA after CI
finishes. Branch protection waits for a required check that never arrives:

- A CI run that GitHub skips, for example through a `paths-ignore` filter,
  starts no `workflow_run` event. The review check never appears.
- A `paths` input that matches no changed file posts a `skipped` check.
  GitHub treats a skipped required check as passed.
- A fork pull request without `fork_review: true` posts a `skipped` check.

Give the CI workflow no path filter when branch protection requires a review
check. Keep each check from the label caller optional. A required check from
that caller stops each pull request without the label from merging.

### Trust boundary for pull_request_target callers

A `pull_request_target` caller runs with the base repository token and the
provider secret. `examples/label-caller.yml` uses that trigger. GitHub blocks
that trigger in public repositories by default.
[`actions-event-policy.md`](actions-event-policy.md) allows it
for the label caller and the stop notice only. The engine keeps these
properties:

- The review job checks out the caller base commit and the engine only. Both
  checkouts set `persist-credentials: false`.
- The head arrives as git objects through `git fetch --no-tags`. No step
  checks out or executes the head.
- `MODEL_API_KEY` reaches the `Run review` step only. That step runs engine
  code from `personas_ref`.
- A fork pull request without `fork_review: true` gets a skipped check from
  a job that holds no provider key.

`tests/test_review_workflow_trust_boundary.py` pins each property. Set
`same_repository_only: true` for a structural guard in the caller. The
resolve job then fails on a fork head before any job that receives a
secret. No skipped fork check appears. The guard wins over
`fork_review: true`. The default `false` keeps the fork rule above.

```yaml
    with:
      personas_ref: "<sha>"
      same_repository_only: true
```

## Migration pull request

The pull request that moves a caller to the wrappers runs under the old
callers on the base branch. Green local tests do not cover these hazards:

- Land the caller change alone and small, against the base branch, before
  any large change. The old `workflow_run` callers on the base branch review
  the migration pull request. An old caller with `fail_on_block` also fails
  on NEEDS-HUMAN. A large change stacked on the migration can stop there
  before the new engine runs.
- Keep each vendored adapter directory until no configuration read from the
  base branch names it. The CodeQL default setup reads
  `.github/codeql/config.yml` from the base branch. A path there that names a
  deleted directory aborts the analysis. Remove the directory in a later pull
  request.
- Update rulesets and branch protection for the new check names before the
  merge. The required checks become `foucault / security` and
  `euler / quality`.
- Keep a status function such as `!cancelled()` on a review job that needs a
  job skipped for forks. Without one, GitHub skips the review job too. The
  wrapper then publishes no skipped fork check, and a required check never
  arrives.

### Do not skip a review on an existing check

A caller must not skip a review because a check run with the persona check
name and a `VERDICT:` title already exists on the head. Any workflow with
`checks: write` can publish such a check. The checks API records no producer
that a caller can verify. The `external_id` and `details_url` fields take any
value the publisher sends.

The engine owns the same-head skip. It reuses an earlier check run only when
the run carries the exact review key and concluded `failure`. A planted check
can therefore only fail a review. It never suppresses one. Passing results
always rerun the review. Call the wrapper on every event and drop any caller
prefilter on existing checks.

## foucault

foucault moves from `abuzucom/foucault` to the `foucault` persona.

| Old | New |
|---|---|
| `abuzucom/foucault/.github/workflows/security-review.yml@<sha>` | `abuzucom/agents-personas/.github/workflows/foucault-security-review.yml@<sha>` |
| `audit_ref` | `personas_ref` |
| `model_call_command` (required) | `model_call_command` (optional, empty uses the engine adapter) |
| `pr_comment` | `pr_comment` |
| `fail_on_block` gates BLOCK and NEEDS-HUMAN | `fail_on_block` gates BLOCK. NEEDS-HUMAN warns and concludes neutral |
| `fork_review` | `fork_review` |
| `pr_number`, `base_sha`, `head_sha`, `head_repo_url`, `head_repo_full_name` | the same names |
| none | `modes`, empty selects `security` |
| none | `paths` |

The secret stays `MODEL_API_KEY` with `required: false`. Map it from the
provider secret, for example `OLLAMA_API_KEY`. The `fork-review` environment
name stays unchanged.

The check run name is `foucault / security`. The comment uses the shared
layout with a `## Foucault security review: <VERDICT>` heading.

foucault's File, Piece, and Wholesale modes run locally as the `file`,
`piece`, and `wholesale` modes. `reviewers/foucault/eval/README.md` shows the
commands. `python reviewers/foucault/scripts/check_audit_policy.py` replaces
`make audit-check` for the prompt checks.

## euler

euler moves from `abuzucom/euler` to the `euler` persona.

| Old | New |
|---|---|
| `abuzucom/euler/.github/workflows/quality-review.yml@<sha>` | `abuzucom/agents-personas/.github/workflows/euler-quality-review.yml@<sha>` |
| `quality_ref` | `personas_ref` |
| `pr_number` (number, required) | `pr_number` (string, optional, resolved when empty) |
| `base_sha`, `head_sha` (required) | `base_sha`, `head_sha` (optional, resolved when empty) |
| `pr_title`, `pr_body` | none. The engine reads both from the pull request |
| `fail_on_block` gates BLOCK and NEEDS-HUMAN | `fail_on_block` gates BLOCK. NEEDS-HUMAN warns and concludes neutral |
| `fork_review` | `fork_review` |
| `exclude_paths` | `exclude_paths` |
| `max_chunks` (number, default 20) | `max_chunks` (number, default 20) |
| none | `modes`, empty selects `quality` |
| none | `paths` |
| none | `model_call_command`, `pr_comment`, `head_repo_url`, `head_repo_full_name` |

The secret stays `MODEL_API_KEY` with `required: false`. The `fork-review`
environment name stays unchanged.

The check run name is `euler / quality`. The comment uses the shared layout
with a `## Euler quality review: <VERDICT>` heading.

Two behaviors change with the engine:

- A second invalid reply fails the mode run. The euler workflow recorded
  NEEDS-HUMAN for that chunk.
- The prescan runs in a build step without the provider key. The euler
  workflow ran it in a separate job.

euler's File, Piece, and Wholesale modes run locally as the `file`, `piece`,
and `wholesale` modes. `reviewers/euler/eval/README.md` shows the commands.

## generay

generay moves from `abuzucom/generay` to the `generay` persona.

| Old | New |
|---|---|
| `abuzucom/generay/.github/workflows/time-review.yml@<sha>` | `abuzucom/agents-personas/.github/workflows/generay-time-review.yml@<sha>` |
| `time_ref` | `personas_ref` |
| `pr_number` (number, required) | `pr_number` (string, optional, resolved when empty) |
| `base_sha`, `head_sha` (required) | `base_sha`, `head_sha` (optional, resolved when empty) |
| `pr_title`, `pr_body` | none. The engine reads both from the pull request |
| `fail_on_block` gates BLOCK and NEEDS-HUMAN | `fail_on_block` gates BLOCK. NEEDS-HUMAN warns and concludes neutral |
| `exclude_paths` | `exclude_paths` |
| `max_chunks` (number, default 20) | `max_chunks` (number, default 20) |
| none | `fork_review` |
| none | `modes`, empty selects `time` |
| none | `paths` |
| none | `model_call_command`, `pr_comment`, `head_repo_url`, `head_repo_full_name` |

The secret stays `MODEL_API_KEY` with `required: true`. A fork pull request
without `fork_review: true` posts a `skipped` check. The `fork-review`
environment runs fork reviews after a person approves each run.

The check run name changes from `time-review` to `generay / time`. The
comment drops the `<!-- generay-time-review -->` marker. It uses the shared
layout with a `## Generay time review: <VERDICT>` heading.

The `time` mode sends `TIME.md` and `SYNC.md` as one prompt. The `sync` mode
delivers context only and posts no check. The deterministic prescan
candidates reach the model inside the untrusted review target.

generay's File, Piece, Wholesale, and Contract modes run locally as the
`file`, `piece`, `wholesale`, and `contract` modes.
`reviewers/generay/eval/README.md` shows the commands.

## adorno

adorno moves from `abuzucom/adorno` to the `adorno` persona.

| Old | New |
|---|---|
| `abuzucom/adorno/.github/workflows/ui-review.yml@<sha>` | `abuzucom/agents-personas/.github/workflows/adorno-ui-review.yml@<sha>` |
| `audit_ref` | `personas_ref` |
| `model_call_command` (required) | `model_call_command` (optional, empty uses the engine adapter) |
| `pr_comment` | `pr_comment` |
| `fail_on_block` gates BLOCK and NEEDS-HUMAN | `fail_on_block` gates BLOCK. NEEDS-HUMAN warns and concludes neutral |
| none | `fork_review` |
| none | `modes`, empty selects `ui` |
| none | `paths` |
| none | `pr_number`, `base_sha`, `head_sha`, `head_repo_url`, `head_repo_full_name` |

The secret stays `MODEL_API_KEY` with `required: false`. A fork pull request
without `fork_review: true` posts a `skipped` check.

The check run carries the name `adorno / ui`. The comment uses the shared
layout with a `## Adorno ui review: <VERDICT>` heading.

The `ui` mode sends `bundles/ui-full.md`, the same bundle the adorno workflow
sent. adorno's File, Piece, Wholesale, and Design-spec modes run locally as
the `file`, `piece`, `wholesale`, and `design-spec` modes.
`reviewers/adorno/eval/README.md` shows the commands.

## havel

havel moves from `abuzucom/havel` to the `havel` persona.

| Old | New |
|---|---|
| `abuzucom/havel/.github/workflows/privacy-review.yml@<sha>` | `abuzucom/agents-personas/.github/workflows/havel-privacy-review.yml@<sha>` |
| `audit_ref` | `personas_ref` |
| `regimes` (required) | `regimes` (optional, empty reviews the baseline classes alone) |
| `model_call_command` (required) | `model_call_command` (optional, empty uses the engine adapter) |
| `pr_comment` | `pr_comment` |
| `fail_on_block` gates BLOCK and NEEDS-HUMAN | `fail_on_block` gates BLOCK. NEEDS-HUMAN warns and concludes neutral |
| none | `fork_review` |
| none | `modes`, empty selects `privacy` |
| none | `paths` |
| none | `pr_number`, `base_sha`, `head_sha`, `head_repo_url`, `head_repo_full_name` |

The secret stays `MODEL_API_KEY` with `required: false`. A fork pull request
without `fork_review: true` posts a `skipped` check.

The source workflow put a `DECLARED_SCOPE:` line ahead of the pull request
text. The engine sends the `regimes` value in
`TRUSTED_CONTEXT.options.regimes`. The havel `case_context` hook refuses a
name outside `docs/regimes/scope-profiles.md` before any envelope exists.
A `baseline`, `undeclared`, or empty scope adds a note to the check summary
and the comment. The note says that regime-specific issues may exist that
the run did not check.

The check run carries the name `havel / privacy`. The comment uses the
shared layout with a `## Havel privacy review: <VERDICT>` heading.

## freeman

Freeman starts in this repository. No old workflow exists. A caller pins
`abuzucom/agents-personas/.github/workflows/freeman-tests-review.yml@<sha>`.

| Input | Value |
|---|---|
| `personas_ref` | the same full commit SHA as the `uses:` pin |
| `critical_flows` | optional declared critical flows |
| `test_layout` | optional path globs per test layer |
| `include_advisory` | optional, `false` keeps Advisory classes out of the `tests` mode |
| `paths` | optional test path globs |

The secret is `MODEL_API_KEY` with `required: true`. A fork pull request
without `fork_review: true` posts a `skipped` check.

The engine sends the three options in `TRUSTED_CONTEXT.options`. Pull
request content has no path to these values.

This repository's caller passes test path globs in `paths`. A pull request
that changes no test path gets a skipped check. The `freeman-scan-requested`
label overrides that filter.

The check run carries the name `freeman / tests`. The comment uses the
shared layout with a `## Freeman tests review: <VERDICT>` heading.

