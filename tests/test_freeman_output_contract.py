"""Test the VERDICT_JSON examples that the Freeman tests bundle shows the model.

The model copies the example shape. The PR mode examples must pass the reply
validator. Each example finding must name a known check of its class. The
examples must show both check field forms. One form pairs a sub-check ID with
its parent class. The other repeats the class ID of a class without sub-checks.
"""

import json
import unittest

from tests import engine_loader

ENGINE_DIR = engine_loader.REPO_ROOT / "engine"
PERSONA_DIR = engine_loader.REPO_ROOT / "reviewers" / "freeman"
BUNDLE_PATH = PERSONA_DIR / "bundles" / "tests-full.md"
EXAMPLE_PREFIX = "VERDICT_JSON: "
PR_MODE = "PR"
OPTIONS = {"critical_flows": "", "test_layout": "", "include_advisory": False}

with engine_loader.isolated_imports():
    persona_hooks = engine_loader.load_module("persona_hooks", ENGINE_DIR / "persona_hooks.py")
    hooks = persona_hooks.load_review_hooks(PERSONA_DIR)
    freeman_reply = hooks.freeman_reply


def _parse_example(line: str) -> dict | None:
    """Return the JSON payload of one example line, or None for a placeholder line."""
    try:
        payload = json.loads(line.removeprefix(EXAMPLE_PREFIX))
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _pr_examples() -> list[dict]:
    """Return every PR mode VERDICT_JSON example payload in the tests bundle."""
    lines = BUNDLE_PATH.read_text(encoding="utf-8").splitlines()
    payloads = [_parse_example(line) for line in lines if line.startswith(EXAMPLE_PREFIX)]
    return [payload for payload in payloads if payload is not None and payload.get("mode") == PR_MODE]


def _example_findings() -> list[dict]:
    """Return every finding of every PR mode example."""
    return [finding for payload in _pr_examples() for finding in payload["findings"]]


class OutputContractExampleTest(unittest.TestCase):
    """The bundle examples pass the validator and show both check field forms."""

    def test_bundle_has_pr_example(self):
        self.assertTrue(_pr_examples(), f"no PR mode VERDICT_JSON example in {BUNDLE_PATH}")

    def test_examples_pass_validator(self):
        envelope = {"TRUSTED_CONTEXT": {"persona": "freeman", "options": dict(OPTIONS)}}
        for payload in _pr_examples():
            self.assertEqual(hooks.validate_reply(payload, "", envelope), [])

    def test_example_checks_match_classes(self):
        for finding in _example_findings():
            self.assertIn(finding["check"], freeman_reply.KNOWN_CHECKS, finding)
            self.assertEqual(freeman_reply.class_of(finding["check"]), finding["class"], finding)

    def test_examples_show_both_forms(self):
        pairs = [(finding["class"], finding["check"]) for finding in _example_findings()]
        self.assertTrue(any(finding_class != check for finding_class, check in pairs), pairs)
        self.assertTrue(any(finding_class == check for finding_class, check in pairs), pairs)


if __name__ == "__main__":
    unittest.main()
