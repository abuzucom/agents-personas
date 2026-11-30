"""Test the Freeman wrapper and the Freeman self-review caller.

The wrapper forwards the engine inputs and the three trusted Freeman
options. The self-review caller reviews pull requests that change a test
path after the Convention Sync Check, and any pull request under the
freeman-scan-requested label. A BLOCK fails the check.
"""

import json
import unittest
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = REPO_ROOT / ".github" / "workflows"
WRAPPER = WORKFLOWS / "freeman-tests-review.yml"
SELF_CALLER = WORKFLOWS / "freeman-tests-review-pr.yml"
ENGINE = WORKFLOWS / "review.yml"
MANIFEST = REPO_ROOT / "reviewers" / "freeman" / "reviewer.json"
FORWARDED_INPUTS = {
    "personas_ref",
    "modes",
    "pr_number",
    "base_sha",
    "head_sha",
    "head_repo_url",
    "head_repo_full_name",
    "model_call_command",
    "pr_comment",
    "fail_on_block",
    "fork_review",
    "same_repository_only",
    "paths",
}
OPTION_INPUTS = {"critical_flows": "string", "test_layout": "string", "include_advisory": "boolean"}
TEST_PATH_GLOBS = [
    "**/test_*.py",
    "**/*_test.py",
    "**/tests/**",
    "**/__tests__/**",
    "**/*.test.*",
    "**/*.spec.*",
    "**/*_test.go",
]
REVIEW_PERMISSIONS = {"checks": "write", "contents": "read", "pull-requests": "write"}
HEAD_EXPRESSIONS = ("github.event.workflow_run.head_sha", "github.event.pull_request.head.sha")


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _trigger(workflow: dict) -> dict:
    # PyYAML reads the bare key "on" as the boolean True.
    return workflow.get("on", workflow.get(True))


class WrapperTest(unittest.TestCase):
    """The wrapper fixes the persona, forwards engine inputs, and passes the options."""

    def setUp(self):
        self.workflow = _load(WRAPPER)
        self.call = _trigger(self.workflow)["workflow_call"]
        self.job = self.workflow["jobs"]["review"]

    def test_wrapper_declares_inputs_and_options(self):
        self.assertEqual(set(self.call["inputs"]), FORWARDED_INPUTS | set(OPTION_INPUTS))
        engine_inputs = _trigger(_load(ENGINE))["workflow_call"]["inputs"]
        for name in FORWARDED_INPUTS:
            with self.subTest(input=name):
                self.assertEqual(self.call["inputs"][name]["type"], engine_inputs[name]["type"])

    def test_option_inputs_match_manifest(self):
        options = json.loads(MANIFEST.read_text(encoding="utf-8"))["options"]
        for name, kind in OPTION_INPUTS.items():
            with self.subTest(option=name):
                declared = self.call["inputs"][name]
                self.assertEqual(
                    (declared["type"], declared["required"], declared["default"]),
                    (kind, False, options[name]["default"]),
                )

    def test_wrapper_forwards_input_fixes_persona(self):
        self.assertEqual(self.job["uses"], "./.github/workflows/review.yml")
        self.assertEqual(self.job["with"]["persona"], "freeman")
        for name in FORWARDED_INPUTS:
            with self.subTest(input=name):
                self.assertEqual(self.job["with"][name], f"${{{{ inputs.{name} }}}}")

    def test_options_reach_engine_escaped(self):
        options = self.job["with"]["persona_options"]
        for name in OPTION_INPUTS:
            with self.subTest(option=name):
                self.assertIn(f'"{name}"', options)
                self.assertIn(f"toJSON(inputs.{name})", options)

    def test_wrapper_requires_model_key(self):
        self.assertEqual(set(self.call["secrets"]), {"MODEL_API_KEY"})
        self.assertIs(self.call["secrets"]["MODEL_API_KEY"]["required"], True)
        self.assertEqual(self.job["secrets"], {"MODEL_API_KEY": "${{ secrets.MODEL_API_KEY }}"})

    def test_wrapper_grants_the_engine_permissions(self):
        self.assertEqual(self.job["permissions"], REVIEW_PERMISSIONS)
        self.assertEqual(self.workflow["permissions"], {"contents": "read"})


class SelfCallerTest(unittest.TestCase):
    """This repository reviews test changes with Freeman and any labeled pull request."""

    def setUp(self):
        self.workflow = _load(SELF_CALLER)
        self.job = self.workflow["jobs"]["freeman"]

    def test_caller_filters_on_test_paths(self):
        self.assertEqual(self.job["with"]["paths"].split(), TEST_PATH_GLOBS)

    def test_caller_keeps_blocking_on(self):
        self.assertNotIn("fail_on_block", self.job["with"])

    def test_caller_passes_inputs_wrapper_declares(self):
        declared = set(_trigger(_load(WRAPPER))["workflow_call"]["inputs"])
        self.assertLessEqual(set(self.job["with"]), declared)

    def test_caller_starts_ci_completion_labels(self):
        trigger = _trigger(self.workflow)
        self.assertEqual(trigger["workflow_run"], {"workflows": ["Convention Sync Check"], "types": ["completed"]})
        self.assertEqual(trigger["pull_request_target"], {"types": ["labeled", "unlabeled"]})
        condition = " ".join(self.job["if"].split())
        self.assertIn("github.event.workflow_run.event == 'pull_request'", condition)
        self.assertIn("github.event.workflow_run.conclusion == 'success'", condition)
        self.assertIn("github.event.label.name == 'freeman-scan-requested'", condition)
        self.assertIn("github.event.action == 'unlabeled' && github.event.label.name == 'stop-requested'", condition)

    def test_caller_holds_job_group(self):
        self.assertNotIn("concurrency", self.workflow)
        concurrency = self.job["concurrency"]
        self.assertTrue(concurrency["group"].startswith("freeman-tests-review-"))
        for expression in HEAD_EXPRESSIONS:
            self.assertIn(expression, concurrency["group"])
        self.assertIs(concurrency["cancel-in-progress"], True)

    def test_caller_uses_default_engine_key(self):
        self.assertEqual(self.job["uses"], "./.github/workflows/freeman-tests-review.yml")
        self.assertEqual(self.job["with"]["personas_ref"], "${{ github.sha }}")
        self.assertEqual(self.job["secrets"], {"MODEL_API_KEY": "${{ secrets.OLLAMA_API_KEY }}"})
        self.assertEqual(self.job["permissions"], REVIEW_PERMISSIONS)


if __name__ == "__main__":
    unittest.main()
