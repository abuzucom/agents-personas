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
JSON_OBJECT_START = "{"
PR_MODE = "PR"
OPTIONS = {"critical_flows": "", "test_layout": "", "include_advisory": False}

with engine_loader.isolated_imports():
    persona_hooks = engine_loader.load_module("persona_hooks", ENGINE_DIR / "persona_hooks.py")
    hooks = persona_hooks.load_review_hooks(PERSONA_DIR)
    freeman_reply = hooks.freeman_reply


def _parse_example(line: str) -> dict | None:
    """Return the JSON payload of one example line, or None for a placeholder line.

    A line body that starts with an opening brace is a JSON example. A parse
    failure or a non-object payload raises AssertionError with the line body.
    """
    body = line.removeprefix(EXAMPLE_PREFIX)
    if not body.startswith(JSON_OBJECT_START):
        return None
    try:
        payload = json.loads(body)
    except json.JSONDecodeError as error:
        raise AssertionError(f"malformed VERDICT_JSON example ({error}): {body}") from error
    if not isinstance(payload, dict):
        raise AssertionError(f"VERDICT_JSON example is not a JSON object: {body}")
    return payload


def _pr_examples() -> list[dict]:
    """Return every PR mode VERDICT_JSON example payload in the tests bundle."""
    lines = BUNDLE_PATH.read_text(encoding="utf-8").splitlines()
    payloads = [_parse_example(line) for line in lines if line.startswith(EXAMPLE_PREFIX)]
    return [payload for payload in payloads if payload is not None and payload.get("mode") == PR_MODE]


def _example_findings() -> list[dict]:
    """Return every finding of every PR mode example."""
    return [finding for payload in _pr_examples() for finding in payload.get("findings", [])]


class OutputContractExampleTest(unittest.TestCase):
    """The bundle examples pass the validator and show both check field forms."""

    def test_bundle_has_pr_example(self):
        examples = _pr_examples()
        self.assertTrue(examples, f"no PR mode VERDICT_JSON example in {BUNDLE_PATH}")
        for payload in examples:
            self.assertIsInstance(payload.get("findings"), list, payload)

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
