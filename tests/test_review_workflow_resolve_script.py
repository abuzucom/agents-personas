"""Run the resolve script of .github/workflows/review.yml under Node.

actions/github-script wraps the script in an async function with github,
context, and core arguments. The harness below does the same with stub
objects. Each test then reads the outputs or the thrown error. A text
match on the script source cannot show that a check still guards the
value it names.

The tests need Node. GitHub runner images ship it. A local machine without
Node skips this module. A CI run without Node fails.
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests import test_review_workflow as fixture

SHA1_HEX_LENGTH = 40
SHA256_HEX_LENGTH = 64
OTHER_LENGTHS = (SHA1_HEX_LENGTH - 1, SHA1_HEX_LENGTH + 1, SHA256_HEX_LENGTH - 1, SHA256_HEX_LENGTH + 1)
REPOSITORY = "example-owner/example"
PERSONAS_REF = "c" * SHA1_HEX_LENGTH
PULL_NUMBER = 7
NODE_TIMEOUT_SECONDS = 30
# Node needs these to start and to find its temporary directory. SystemRoot
# is a Windows requirement. No other variable of the test process reaches
# the harness, so no credential does.
PASSED_VARIABLES = ("PATH", "HOME", "USERPROFILE", "TMPDIR", "TEMP", "TMP", "SystemRoot")
CI_VARIABLE = "CI"
HARNESS_NAME = "resolve_harness.js"
HARNESS = """\
const AsyncFunction = (async () => {}).constructor;
const pull = JSON.parse(process.env.STUB_PULL);
const payload = JSON.parse(process.env.STUB_PAYLOAD);
const outputs = {};
const quiet = () => {};
const core = {
  setOutput: (name, value) => { outputs[name] = value; },
  warning: (message) => { console.error(`warning: ${message}`); },
  info: quiet, notice: quiet, debug: quiet,
};
const context = { repo: { owner: "example-owner", repo: "example" }, payload };
const HASH_ALGORITHM_ROUTE = "GET /repos/{owner}/{repo}/hash-algorithm";
const github = {
  paginate: async () => Array(Number(process.env.STUB_MATCH_COUNT)).fill(pull),
  // An empty STUB_HASH_ALGORITHM or any other route answers like a missing
  // endpoint. A script that asks another route then gets no object format.
  request: async (route) => {
    const algorithm = process.env.STUB_HASH_ALGORITHM;
    if (route !== HASH_ALGORITHM_ROUTE || !algorithm) {
      throw Object.assign(new Error("Not Found"), { status: 404 });
    }
    return { data: { hash_algorithm: algorithm } };
  },
  rest: {
    pulls: { get: async () => ({ data: pull }) },
    repos: { listPullRequestsAssociatedWithCommit: null },
  },
};
const run = new AsyncFunction("github", "context", "core", process.env.RESOLVE_SCRIPT);
run(github, context, core).then(
  () => { console.log(JSON.stringify(outputs)); },
  (error) => { console.error(error.message); process.exitCode = 1; },
);
"""


def _resolve_script() -> str:
    steps = {step["name"]: step for job, step in fixture._steps(fixture._workflow()) if job == "resolve"}
    return steps["Resolve pull request"]["with"]["script"]


def _pull(base: str, head: str) -> dict:
    """Return the pull request the stubbed API serves."""
    return {
        "number": PULL_NUMBER,
        "title": "Title",
        "body": "Body",
        "labels": [],
        "base": {"sha": base, "repo": {"full_name": REPOSITORY}},
        "head": {
            "sha": head,
            "repo": {"full_name": REPOSITORY, "clone_url": f"https://github.com/{REPOSITORY}.git"},
        },
    }


class ResolveScriptTest(unittest.TestCase):
    """The resolve script accepts full SHA-1 and SHA-256 revisions and rejects every other value."""

    @classmethod
    def setUpClass(cls):
        cls.node = shutil.which("node")
        if cls.node is None and os.environ.get(CI_VARIABLE):
            raise AssertionError("node is missing on CI. Install Node so the resolve script tests run.")
        if cls.node is None:
            raise unittest.SkipTest("node is not installed. Install Node to run the resolve script tests.")
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.harness = Path(cls.temp.name) / HARNESS_NAME
        cls.harness.write_text(HARNESS, encoding="utf-8")

    def resolve(
        self,
        base: str,
        head: str,
        payload: dict | None = None,
        personas_ref: str = PERSONAS_REF,
        match_count: int = 1,
        hash_algorithm: str = "",
    ):
        """Run the resolve script against one stubbed pull request.

        The commit lookup of the workflow_run path returns match_count copies of it.
        The hash-algorithm request returns hash_algorithm. An empty value fails
        that request with status 404.
        """
        environment = {name: os.environ[name] for name in PASSED_VARIABLES if name in os.environ}
        environment.update({
            "INPUT_PERSONAS_REF": personas_ref,
            "INPUT_PERSONA": "euler",
            "RESOLVE_SCRIPT": _resolve_script(),
            "STUB_PULL": json.dumps(_pull(base, head)),
            "STUB_PAYLOAD": json.dumps(payload or {"pull_request": {"number": PULL_NUMBER}}),
            "STUB_MATCH_COUNT": str(match_count),
            "STUB_HASH_ALGORITHM": hash_algorithm,
        })
        return subprocess.run(
            [self.node, str(self.harness)],
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=NODE_TIMEOUT_SECONDS,
            check=False,
        )

    def assert_resolves(self, completed: subprocess.CompletedProcess, base: str, head: str):
        self.assertEqual(completed.returncode, 0, completed.stderr)
        outputs = json.loads(completed.stdout)
        self.assertEqual((outputs["base_sha"], outputs["head_sha"]), (base, head))

    def assert_rejects(self, completed: subprocess.CompletedProcess, message: str):
        self.assertNotEqual(completed.returncode, 0, completed.stdout)
        self.assertIn(message, completed.stderr)

    def test_sha256_pull_revisions_resolve(self):
        base, head = "b" * SHA256_HEX_LENGTH, "a" * SHA256_HEX_LENGTH
        self.assert_resolves(self.resolve(base, head), base, head)

    def test_sha1_pull_revisions_resolve(self):
        base, head = "b" * SHA1_HEX_LENGTH, "a" * SHA1_HEX_LENGTH
        self.assert_resolves(self.resolve(base, head), base, head)

    def test_malformed_head_is_rejected(self):
        base = "b" * SHA256_HEX_LENGTH
        for length in OTHER_LENGTHS:
            with self.subTest(length=length):
                self.assert_rejects(self.resolve(base, "a" * length), "pull request revisions are invalid")

    def test_malformed_base_is_rejected(self):
        head = "a" * SHA256_HEX_LENGTH
        for length in OTHER_LENGTHS:
            with self.subTest(length=length):
                self.assert_rejects(self.resolve("b" * length, head), "pull request revisions are invalid")

    def test_uppercase_revision_is_rejected(self):
        completed = self.resolve("b" * SHA256_HEX_LENGTH, "A" * SHA256_HEX_LENGTH)
        self.assert_rejects(completed, "pull request revisions are invalid")

    def test_personas_ref_accepts_sha256_length(self):
        base, head = "b" * SHA256_HEX_LENGTH, "a" * SHA256_HEX_LENGTH
        completed = self.resolve(base, head, personas_ref="c" * SHA256_HEX_LENGTH)
        self.assert_resolves(completed, base, head)

    def test_malformed_personas_ref_is_rejected(self):
        base, head = "b" * SHA256_HEX_LENGTH, "a" * SHA256_HEX_LENGTH
        for length in OTHER_LENGTHS:
            with self.subTest(length=length):
                completed = self.resolve(base, head, personas_ref="c" * length)
                self.assert_rejects(completed, "personas_ref must be a full commit SHA of 40 or 64 characters")

    def test_workflow_run_head_resolves(self):
        base, head = "b" * SHA256_HEX_LENGTH, "a" * SHA256_HEX_LENGTH
        completed = self.resolve(base, head, payload={"workflow_run": {"head_sha": head}})
        self.assert_resolves(completed, base, head)

    def test_unmatched_run_head_is_rejected(self):
        base, head = "b" * SHA256_HEX_LENGTH, "a" * SHA256_HEX_LENGTH
        payload = {"workflow_run": {"head_sha": "d" * SHA256_HEX_LENGTH}}
        completed = self.resolve(base, head, payload=payload)
        self.assert_rejects(completed, "expected one pull request for the run head, found 0")

    def test_two_run_matches_are_rejected(self):
        base, head = "b" * SHA256_HEX_LENGTH, "a" * SHA256_HEX_LENGTH
        payload = {"workflow_run": {"head_sha": head}}
        completed = self.resolve(base, head, payload=payload, match_count=2)
        self.assert_rejects(completed, "expected one pull request for the run head, found 2")

    def test_malformed_run_head_is_rejected(self):
        base, head = "b" * SHA256_HEX_LENGTH, "a" * SHA256_HEX_LENGTH
        for length in OTHER_LENGTHS:
            with self.subTest(length=length):
                payload = {"workflow_run": {"head_sha": "a" * length}}
                self.assert_rejects(self.resolve(base, head, payload=payload), "workflow run head SHA is invalid")

    def test_sha256_repository_accepts_sha256_revisions(self):
        base, head = "b" * SHA256_HEX_LENGTH, "a" * SHA256_HEX_LENGTH
        completed = self.resolve(base, head, hash_algorithm="sha256")
        self.assert_resolves(completed, base, head)
        self.assertNotIn("warning:", completed.stderr)

    def test_sha1_repository_accepts_sha1_revisions(self):
        base, head = "b" * SHA1_HEX_LENGTH, "a" * SHA1_HEX_LENGTH
        completed = self.resolve(base, head, hash_algorithm="sha1")
        self.assert_resolves(completed, base, head)
        self.assertNotIn("warning:", completed.stderr)

    def test_sha1_repository_rejects_sha256_revisions(self):
        base, head = "b" * SHA256_HEX_LENGTH, "a" * SHA256_HEX_LENGTH
        completed = self.resolve(base, head, hash_algorithm="sha1")
        self.assert_rejects(completed, "pull request revisions do not match the sha1 object format")

    def test_sha256_repository_rejects_sha1_revisions(self):
        base, head = "b" * SHA1_HEX_LENGTH, "a" * SHA1_HEX_LENGTH
        completed = self.resolve(base, head, hash_algorithm="sha256")
        self.assert_rejects(completed, "pull request revisions do not match the sha256 object format")

    def test_failed_lookup_keeps_length_check(self):
        for length in (SHA1_HEX_LENGTH, SHA256_HEX_LENGTH):
            with self.subTest(length=length):
                base, head = "b" * length, "a" * length
                completed = self.resolve(base, head)
                self.assert_resolves(completed, base, head)
                self.assertIn("warning: hash algorithm lookup failed with status 404", completed.stderr)

    def test_unknown_algorithm_keeps_length_check(self):
        for length in (SHA1_HEX_LENGTH, SHA256_HEX_LENGTH):
            with self.subTest(length=length):
                base, head = "b" * length, "a" * length
                completed = self.resolve(base, head, hash_algorithm="sha3")
                self.assert_resolves(completed, base, head)
                self.assertIn("warning: hash algorithm lookup returned an unknown value", completed.stderr)


if __name__ == "__main__":
    unittest.main()
