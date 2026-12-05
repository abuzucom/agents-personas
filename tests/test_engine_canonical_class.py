"""Test canonical finding classes in the BLOCK confirmation of engine/run_review.py.

A persona can accept two class spellings for one finding. Freeman accepts the
sub-check ID T1.1a and its parent class T1.1. The optional canonical_classes
hook maps each finding to one class. The confirmation then compares those
classes. A persona without the hook keeps the raw class comparison.
"""

import os
import unittest
from pathlib import Path

from tests import test_engine_run_review as fixture

REPO_ROOT = Path(__file__).resolve().parent.parent
FREEMAN_DIR = REPO_ROOT / "reviewers" / "freeman"
SANDBOX_VARIABLE = "PERSONAS_REQUIRE_SANDBOX"
# The fixture hook strips trailing lowercase letters from the check ID. That
# mirrors class_of in reviewers/freeman/scripts/freeman_reply.py.
CANONICAL_HOOK_SOURCE = """import string


def canonical_classes(findings):
    return [item["check"].rstrip(string.ascii_lowercase) for item in findings]
"""
NONE_HOOK_SOURCE = """def canonical_classes(findings):
    return [None for item in findings]
"""
SHORT_HOOK_SOURCE = """def canonical_classes(findings):
    return []
"""
OTHER_HOOK_SOURCE = """def validate_reply(payload, response, envelope):
    return []
"""


def _finding(finding_class: str, check: str = "T1.1a") -> dict:
    return {"file": "app.py", "line": 1, "severity": "HIGH", "class": finding_class, "check": check, "title": "t"}


class CanonicalClassTest(unittest.TestCase):
    """The confirmation compares the classes that the persona hook returns."""

    script = fixture.RunReviewTest.script
    options = fixture.RunReviewTest.options

    def setUp(self):
        fixture.RunReviewTest.setUp(self)
        # These tests cover hook plumbing. tests/test_engine_hook_sandbox.py
        # covers the sandbox.
        previous_mode = os.environ.get(SANDBOX_VARIABLE)
        os.environ[SANDBOX_VARIABLE] = "off"
        self.addCleanup(self.restore_sandbox_mode, previous_mode)
        self.persona_dir = self.root / "reviewers" / "euler"

    @staticmethod
    def restore_sandbox_mode(previous_mode: str | None) -> None:
        if previous_mode is None:
            os.environ.pop(SANDBOX_VARIABLE, None)
            return
        os.environ[SANDBOX_VARIABLE] = previous_mode

    def write_hooks(self, source: str) -> None:
        (self.persona_dir / "review_hooks.py").write_text(source, encoding="utf-8")

    def run_subcheck_then_parent(self) -> dict:
        self.script(fixture._reply("BLOCK", [_finding("T1.1a")]), fixture._reply("BLOCK", [_finding("T1.1")]))
        return fixture.run_review.run_mode(self.options())

    def test_subcheck_then_parent_confirms_block(self):
        self.write_hooks(CANONICAL_HOOK_SOURCE)
        result = self.run_subcheck_then_parent()
        self.assertEqual(result["verdict"], "BLOCK")
        self.assertEqual(result["findings"], [_finding("T1.1a")])

    def test_canonical_class_merges_findings(self):
        self.write_hooks(CANONICAL_HOOK_SOURCE)
        self.script(
            fixture._reply("BLOCK", [_finding("T1.1a")]),
            fixture._reply("BLOCK", [_finding("T1.1"), _finding("T2.1", "T2.1")]),
        )
        result = fixture.run_review.run_mode(self.options())
        self.assertEqual(result["findings"], [_finding("T1.1a"), _finding("T2.1", "T2.1")])

    def test_hookless_persona_compares_raw_class(self):
        result = self.run_subcheck_then_parent()
        self.assertEqual(result["verdict"], "NEEDS-HUMAN")
        self.assertEqual(result["findings"], [_finding("T1.1a"), _finding("T1.1")])

    def test_absent_canonical_hook_compares_raw(self):
        self.write_hooks(OTHER_HOOK_SOURCE)
        self.assertEqual(self.run_subcheck_then_parent()["verdict"], "NEEDS-HUMAN")

    def test_none_entry_keeps_raw_class(self):
        self.write_hooks(NONE_HOOK_SOURCE)
        self.assertEqual(self.run_subcheck_then_parent()["verdict"], "NEEDS-HUMAN")

    def test_short_canonical_result_fails_run(self):
        self.write_hooks(SHORT_HOOK_SOURCE)
        with self.assertRaisesRegex(fixture.run_review.ReviewError, "canonical_classes"):
            self.run_subcheck_then_parent()

    def test_freeman_hook_returns_parent_class(self):
        findings = [_finding("T1.1a"), _finding("T1.1"), _finding("T1.2", "T1.2")]
        present, classes = fixture.run_review.call_hook(FREEMAN_DIR, "canonical_classes", [findings])
        self.assertTrue(present)
        self.assertEqual(classes, ["T1.1", "T1.1", "T1.2"])


if __name__ == "__main__":
    unittest.main()
