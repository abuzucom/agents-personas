"""Test the one-review-per-head cache wiring in .github/workflows/review.yml.

Each review job computes the review key, then looks for a completed check
run from the github-actions app on the same head, name, and key. On a match
the job reuses that conclusion and skips every step that fetches the head,
builds the case, or calls the model. A published check run carries the key
in its external_id.
"""

import unittest
from pathlib import Path

import yaml

WORKFLOW_PATH = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "review.yml"
REVIEW_JOBS = ("review", "fork-review")
HIT = "steps.cached.outputs.hit != 'true'"
SKIPPED_ON_HIT = (
    "Fetch pull request head object",
    "Install bubblewrap",
    "Build review case",
    "Run review",
    "Publish check run",
)


def _steps(job: str) -> list[dict]:
    return yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))["jobs"][job]["steps"]


def _named(job: str) -> dict[str, dict]:
    return {step["name"]: step for step in _steps(job)}


def _code_lines(script: str) -> str:
    """Return the script without full-line // comments, so comment edits never shift a check."""
    return "\n".join(line for line in script.splitlines() if not line.strip().startswith("//"))


def _braced_block(code: str, opener: str) -> str:
    """Return the text between the brace that ends opener and its matching close brace."""
    start = code.index(opener) + len(opener)
    depth = 1
    for index in range(start, len(code)):
        if code[index] == "{":
            depth += 1
        elif code[index] == "}":
            depth -= 1
            if depth == 0:
                return code[start:index]
    raise AssertionError(f"unbalanced block after {opener!r}")


def _find_predicate_terms(code: str) -> set[str]:
    """Return the && conjuncts of the runs.find((run) => ...) predicate."""
    start = code.index("runs.find((run) =>") + len("runs.find((run) =>")
    end = code.index(");", start)
    predicate = " ".join(code[start:end].split())
    if "||" in predicate:
        raise AssertionError(f"lookup predicate contains a disjunction: {predicate}")
    return {term.strip() for term in predicate.split("&&")}


class CacheWiringTest(unittest.TestCase):
    """Both review jobs compute the key and look up an earlier check run first."""

    def test_lookup_precedes_head_fetch(self):
        for job in REVIEW_JOBS:
            names = [step["name"] for step in _steps(job)]
            with self.subTest(job=job):
                self.assertLess(names.index("Set up Python"), names.index("Compute review key"))
                self.assertLess(names.index("Compute review key"), names.index("Find an earlier review"))
                self.assertLess(names.index("Find an earlier review"), names.index("Fetch pull request head object"))

    def test_key_step_passes_key_field(self):
        step = _named("review")["Compute review key"]
        self.assertEqual(step["id"], "key")
        self.assertIn("engine/review_key.py", step["run"])
        self.assertEqual(
            set(step["env"]),
            {
                "PERSONA",
                "MODE",
                "HEAD_SHA",
                "BASE_SHA",
                "PERSONAS_REF",
                "PR_TITLE",
                "PR_BODY",
                "PERSONA_OPTIONS",
                "MAX_CHUNKS",
                "MAX_ENVELOPE_BYTES",
                "MODEL_CALL_COMMAND",
                "FAIL_ON_BLOCK",
            },
        )
        self.assertEqual(step["env"]["PERSONAS_REF"], "${{ inputs.personas_ref }}")
        self.assertEqual(step["env"]["MODEL_CALL_COMMAND"], "${{ inputs.model_call_command }}")
        self.assertEqual(step["env"]["FAIL_ON_BLOCK"], "${{ inputs.fail_on_block }}")
        self.assertNotIn("secrets.", yaml.safe_dump(step))

    def test_lookup_matches_status_key(self):
        step = _named("review")["Find an earlier review"]
        self.assertEqual(step["id"], "cached")
        code = _code_lines(step["with"]["script"])
        self.assertIn("github.rest.checks.listForRef", code)
        self.assertIn('filter: "all"', code)
        # Every condition must hold for a reuse. A dropped or loosened term
        # changes this set.
        self.assertEqual(
            _find_predicate_terms(code),
            {
                'run.app?.slug === "github-actions"',
                'run.status === "completed"',
                "run.external_id === process.env.REVIEW_KEY",
                'run.conclusion === "failure"',
            },
        )
        self.assertIn('core.setOutput("hit", match ? "true" : "false");', code)
        self.assertIn('core.setOutput("conclusion", match ? match.conclusion : "");', code)
        self.assertEqual(step["env"]["REVIEW_KEY"], "${{ steps.key.outputs.key }}")

    def test_lookup_never_reuses_passing_conclusion(self):
        # Any workflow with checks: write can plant a check run with the key.
        # Branch protection passes success and neutral. Reusing only failure
        # means a planted result can never suppress a review.
        script = _named("review")["Find an earlier review"]["with"]["script"]
        self.assertNotIn('"success"', script)
        self.assertNotIn('"neutral"', script)

    def test_cache_hit_skips_steps(self):
        for job in REVIEW_JOBS:
            steps = _named(job)
            for name in SKIPPED_ON_HIT:
                with self.subTest(job=job, step=name):
                    self.assertIn(HIT, str(steps[name].get("if", "")))

    def test_published_check_run_carries_key(self):
        step = _named("review")["Publish check run"]
        self.assertIn("external_id: process.env.REVIEW_KEY", step["with"]["script"])
        self.assertEqual(step["env"]["REVIEW_KEY"], "${{ steps.key.outputs.key }}")

    def test_failure_check_lacks_key(self):
        code = _code_lines(_named("review")["Publish check run"]["with"]["script"])
        rendered_branch = _braced_block(code, "if (fs.existsSync(path)) {")
        failure_branch = _braced_block(code, "} else {")
        create_call = code[code.index("github.rest.checks.create(") :]
        self.assertIn("external_id: process.env.REVIEW_KEY", rendered_branch)
        self.assertIn('conclusion: "neutral"', failure_branch)
        self.assertNotIn("external_id", failure_branch)
        # The create call spreads the branch request and adds no key itself.
        self.assertIn("...request", create_call)
        self.assertNotIn("external_id", create_call)

    def test_gate_step_fails_reused_failure(self):
        step = _named("review")["Fail on a gating verdict"]
        self.assertEqual(step["env"]["CACHED_HIT"], "${{ steps.cached.outputs.hit }}")
        self.assertEqual(step["env"]["CACHED_CONCLUSION"], "${{ steps.cached.outputs.conclusion }}")
        self.assertIn('os.environ.get("CACHED_HIT") == "true"', step["run"])


if __name__ == "__main__":
    unittest.main()
