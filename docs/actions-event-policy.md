# Allow agents-personas label reviews under the pull_request_target block

Since December 2, 2026, GitHub blocks the `pull_request_target` event in
public repositories by default. An organization or enterprise policy can
also block the event in any repository. A blocked run still appears in the
**Actions** tab. GitHub fails it with this error:

```text
Event 'pull_request_target' is not allowed to trigger Actions workflows.
```

Two agents-personas files start from `pull_request_target`. This guide adds
one repository policy that allows the event for those files only.

## Check whether this guide applies

### Find the agents-personas files

Open the `.github/workflows/` folder. Open each file. Look for a line that
reads `pull_request_target:` near the top. Record the path of each file
that matches one of these two rows:

| Default path | Copied from | How to recognize a renamed copy |
|---|---|---|
| `.github/workflows/persona-review-labels.yml` | `examples/label-caller.yml` | It contains `uses: abuzucom/agents-personas/` and a `<persona>-scan-requested` label. |
| `.github/workflows/stop-requested-notice.yml` | `.github/workflows/stop-requested-notice.yml` | It posts a comment that names the `stop-requested` label. |

A renamed copy keeps its own name. Record the real path.

Stop here if neither file exists. The always-on caller
`.github/workflows/persona-review.yml` starts from `workflow_run`. The
`pull_request_target` block does not cover it.

### Look for the block error

Open the **Actions** tab. Open the latest run of each recorded file. Use
only a run that started after December 2, 2026. An earlier run predates
the block.

- **The run failed with the error above.** The block applies. Continue to
  "Before starting".
- **The run finished without that error.** No block applies. An
  organization policy may already allow the event. Stop here.
- **The file has no run.** Start one. Add a scan label to a pull request
  for the label caller. Add the `stop-requested` label for the notice.
  Remove both labels after the run appears. Then repeat this check. Still
  no run means a cause outside policy. See "No run appears" under
  Troubleshooting.

## Before starting

- Get the repository administrator role. Only repository administrators,
  organization owners, and enterprise owners can create the policy.
- Keep the list of recorded paths. The policy names those
  paths and no others.

## Why allowing these files is safe

GitHub warns against `pull_request_target` workflows that run pull request
code with secrets. The agents-personas files never run pull request code:

- GitHub reads both files from the repository default branch. A pull
  request cannot edit either file.
- The review checks out the base commit of the pull request and the
  agents-personas engine only. The pull request changes arrive as git
  objects. No step runs that code.
- The provider key `OLLAMA_API_KEY` reaches one engine step only.
- A pull request from a fork gets a skipped check and no key.
- `stop-requested-notice.yml` checks out nothing and holds no secret.

## Create the policy

1. Open the repository on GitHub.
2. Click the **Settings** tab.
3. In the left sidebar, under **Actions**, click **Policies**.
4. Create a new policy.
5. Name the policy `Allow agents-personas label reviews`.
6. Set the enforcement status to **Active**. **Evaluate** records what the
   policy would block. The GitHub docs do not state whether an Evaluate
   policy lifts the default block.
7. Target workflows by path. Add one entry for each path recorded in step
   one. Add no path for a file that does not exist.
8. Under **Restrict events**, allow `pull_request_target`. Allow no other
   event. Both files start from `pull_request_target` alone.
9. Leave **Restrict actors** empty. Labels already limit scan requests to
   people with triage access or higher.
10. Leave **Require lockfile** off. The label caller calls the
    agents-personas review workflows at the job level. That protection
    blocks the caller when a called workflow has no lockfile in its own
    repository.
11. Save the policy.

## Confirm the reviews run

### Choose a test pull request

Pick a pull request that meets all three conditions:

- It comes from a branch in this repository. A fork pull request gets a
  skipped check by design.
- It carries no `stop-requested` label. That label turns every review into
  a skipped "Scans stopped" check.
- It carries no scan label yet.

Pick one scan label for a job in the label caller. The steps below use
`havel-scan-requested`. Use another `<persona>-scan-requested` label if the
label caller has no havel job.

### Test the label caller

Skip this part when the file search found no label caller.

1. Add the `havel-scan-requested` label.
2. Open the **Actions** tab. Open the new `persona-review-labels` run.
3. Confirm the run shows no `pull_request_target` error. A run with the
   error means the block remains. See "The block error remains" under
   Troubleshooting.
4. Wait for the run to finish. The pull request shows a `havel / <mode>`
   check and a havel review comment.

### Test the stop notice

Skip this part when the file search found no stop notice.

1. Add the `stop-requested` label. Keep the havel label on when the label
   caller test ran.
2. Confirm the pull request receives a comment that explains how to
   resume reviews.
3. Confirm the new runs in the **Actions** tab show no
   `pull_request_target` error.
4. Remove the `stop-requested` label.

Two more results appear only when the label caller test ran:

- After step 1, the havel check changes to a skipped "Scans stopped"
  check. The label caller reruns havel on each `stop-requested` change
  while the havel label stays on.
- After step 4, havel reviews the current head again. A new
  `havel / <mode>` check replaces the skipped check.

### Check other workflows

The policy names only the recorded paths. Some other workflows in the
repository may also start from `pull_request_target`. Open the next run of
each one after a pull request event. A run that still fails with the error
shows the policy stayed within its paths. A run without the error has two
possible causes. Another policy allows the event. Alternatively, this
policy reaches past its paths. The GitHub docs do not settle which. Ask an
organization owner which policy applies.

## Troubleshooting

### The block error remains

The error appears on a recorded file in a run that started after the
policy save. Check these causes in order:

1. A policy path differs from the file path. Copy the exact path from the
   `.github/workflows/` folder into the policy.
2. The policy status reads **Evaluate**. Change it to **Active**.
3. The allowed events lack `pull_request_target`. Add it.
4. An organization or enterprise policy blocks the event. The GitHub docs
   describe lower-level policies as adding restrictions to higher-level
   ones. Ask an organization owner to allow `pull_request_target` for the
   same paths.

### No run appears

A blocked run still appears as a failed run. A missing run points to a
cause outside policy:

- The label caller is missing from the default branch. GitHub reads
  `pull_request_target` files from that branch only.
- A person turned the workflow off. The **Actions** tab then shows an
  **Enable workflow** button for it.
- A repository setting turns Actions off. Check **Settings**, then
  **Actions**, then **General**.
- The label name differs from the label in the job `if:` line of the
  label caller.

### The run shows no block error but fails

The policy works. A setup step failed. Open the failed step:

- Check the `OLLAMA_API_KEY` repository secret.
- Check that every `uses:` pin and every `personas_ref` in the label
  caller holds the same full 40-character agents-personas commit SHA. The
  all-zero placeholder from the example fails.

### The check shows a skipped result

| Check title | Cause | Fix |
|---|---|---|
| "Skipped for fork pull request" | The pull request comes from a fork. | None for the policy. Fork reviews need `fork_review: true` and the `fork-review` environment. `docs/migration.md` covers both. |
| "Scans stopped" | The pull request carries the `stop-requested` label. | Remove the label. |

### A new persona or caller file

- A new job inside a recorded file needs no policy change. Give the job a
  matching `<persona>-scan-requested` label in its `if:` line.
- A new file that starts from `pull_request_target` needs its own path in
  the policy. Add the path under step 7.
