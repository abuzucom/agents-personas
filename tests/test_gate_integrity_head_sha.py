#!/usr/bin/env python3
"""The head SHA guard of gate-integrity.yml runs under Node.js.

The `actions/github-script` step tests the head SHA before any API call. The
tests execute the real step script with stand-in objects. A valid head SHA
reaches the first API call with no failure. A malformed head SHA records the
failure message and returns before any API call.
"""
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW_PATH = ROOT / ".github" / "workflows" / "gate-integrity.yml"
GUARD_MESSAGE = "pull request head SHA is invalid"
FIRST_API_CALL = "github.paginate"
CI_VARIABLE = "CI"
# Node receives only these variables. No credential of the test process
# reaches the step script.
NODE_ENVIRONMENT_NAMES = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR")
SHA1_HEX_LENGTH = 40
SHA256_HEX_LENGTH = 64
NODE_TIMEOUT_SECONDS = 60
VALID_HEAD_SHAS = ("a1" * (SHA1_HEX_LENGTH // 2), "a1" * (SHA256_HEX_LENGTH // 2))
MALFORMED_HEAD_SHAS = (
    "a" * (SHA1_HEX_LENGTH - 1), "a" * (SHA1_HEX_LENGTH + 1),
    "a" * (SHA256_HEX_LENGTH - 1), "a" * (SHA256_HEX_LENGTH + 1),
    "A" * SHA256_HEX_LENGTH, "g" * SHA1_HEX_LENGTH, "", None,
)
# The harness gives the step script the names that actions/github-script
# provides. `core` records each failure message. Every call on `github`
# records its name and stops the script. No request leaves the machine.
HARNESS = r"""
const input = JSON.parse(require("fs").readFileSync(0, "utf8"));
const failures = [];
const apiCalls = [];
const reached = new Error("reached the API");
const core = { setFailed: (message) => failures.push(String(message)) };
const makeEndpoint = (path) => new Proxy(function () {}, {
  get: (_target, name) => makeEndpoint(`${path}.${String(name)}`),
  apply: () => {
    apiCalls.push(path);
    throw reached;
  },
});
const head = input.headSha === null ? {} : { sha: input.headSha };
const context = {
  payload: { pull_request: { number: 1, head } },
  repo: { owner: "example-owner", repo: "example-repository" },
};
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
const step = new AsyncFunction("core", "context", "github", "require", "process", input.script);
step(core, context, makeEndpoint("github"), require, process).then(
  () => "returned",
  (error) => (error === reached ? "api" : `error: ${error.message}`),
).then((outcome) => {
  process.stdout.write(JSON.stringify({ outcome, failures, apiCalls }));
});
"""


def read_guard_script() -> str:
    """Return the one step script of the workflow that holds the head SHA guard."""
    document = yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))
    steps = [step for job in document["jobs"].values() for step in job.get("steps", ())]
    scripts = [(step.get("with") or {}).get("script", "") for step in steps]
    guarded = [script for script in scripts if GUARD_MESSAGE in script]
    if len(guarded) != 1:
        raise ValueError(f"{WORKFLOW_PATH.name} holds {len(guarded)} head SHA guard steps. Expected one")
    return guarded[0]


def run_guard_step(node: str, script: str, head_sha: str | None) -> dict:
    """Run the step script under Node.js and return the harness report."""
    environment = {name: os.environ[name] for name in NODE_ENVIRONMENT_NAMES if name in os.environ}
    result = subprocess.run(
        [node, "-e", HARNESS], input=json.dumps({"script": script, "headSha": head_sha}),
        capture_output=True, text=True, encoding="utf-8", env=environment,
        timeout=NODE_TIMEOUT_SECONDS, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Node.js could not run the step script: {result.stderr.strip()}")
    return json.loads(result.stdout)


class GateIntegrityHeadShaTest(unittest.TestCase):
    """The step accepts both full object ID lengths and no other value."""

    @classmethod
    def setUpClass(cls):
        cls.node = shutil.which("node")
        if cls.node is None and os.environ.get(CI_VARIABLE):
            raise AssertionError("node is missing on CI. Install Node to run the head SHA guard tests.")
        if cls.node is None:
            raise unittest.SkipTest("node is not installed. Install Node to run the head SHA guard tests.")
        cls.script = read_guard_script()

    def test_valid_head_sha_accepted(self):
        for head_sha in VALID_HEAD_SHAS:
            with self.subTest(length=len(head_sha)):
                report = run_guard_step(self.node, self.script, head_sha)
                self.assertEqual(report, {"outcome": "api", "failures": [], "apiCalls": [FIRST_API_CALL]})

    def test_malformed_head_sha_rejected(self):
        for head_sha in MALFORMED_HEAD_SHAS:
            with self.subTest(head_sha=head_sha):
                report = run_guard_step(self.node, self.script, head_sha)
                self.assertEqual(report, {"outcome": "returned", "failures": [GUARD_MESSAGE], "apiCalls": []})


if __name__ == "__main__":
    unittest.main()
