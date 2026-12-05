"""Test the VERDICT_JSON example that the Freeman tests bundle shows the model.

The model copies the example shape. An example that repeats one ID in the
class and check fields hides which field takes the parent class. The
example must pass the reply validator and pair a parent class with one of
its sub-check IDs.
"""

import json
import unittest

from tests import engine_loader

ENGINE_DIR = engine_loader.REPO_ROOT / "engine"
PERSONA_DIR = engine_loader.REPO_ROOT / "reviewers" / "freeman"
BUNDLE_PATH = PERSONA_DIR / "bundles" / "tests-full.md"
EXAMPLE_PREFIX = "VERDICT_JSON: "
OPTIONS = {"critical_flows": "", "test_layout": "", "include_advisory": False}

with engine_loader.isolated_imports():
    persona_hooks = engine_loader.load_module("persona_hooks", ENGINE_DIR / "persona_hooks.py")
    hooks = persona_hooks.load_review_hooks(PERSONA_DIR)


def _example_payload() -> dict:
    """Return the PR mode VERDICT_JSON example from the tests bundle."""
    lines = BUNDLE_PATH.read_text(encoding="utf-8").splitlines()
    examples = [line for line in lines if line.startswith(EXAMPLE_PREFIX) and '"mode": "PR"' in line]
    if len(examples) != 1:
        raise AssertionError(f"expected one PR VERDICT_JSON example in {BUNDLE_PATH}, found {len(examples)}")
    return json.loads(examples[0].removeprefix(EXAMPLE_PREFIX))


class OutputContractExampleTest(unittest.TestCase):
    """The bundle example shows a parent class with a sub-check ID."""

    def test_example_passes_validator(self):
        envelope = {"TRUSTED_CONTEXT": {"persona": "freeman", "options": dict(OPTIONS)}}
        self.assertEqual(hooks.validate_reply(_example_payload(), "", envelope), [])

    def test_example_pairs_parent_subcheck(self):
        finding = _example_payload()["findings"][0]
        self.assertNotEqual(finding["class"], finding["check"])
        self.assertTrue(finding["check"].startswith(finding["class"]), finding)

    def test_bundle_states_class_rule(self):
        text = BUNDLE_PATH.read_text(encoding="utf-8")
        self.assertIn("The `class` field holds the parent class ID", text)


if __name__ == "__main__":
    unittest.main()
