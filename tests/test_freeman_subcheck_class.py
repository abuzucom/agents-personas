"""Test that a Freeman finding with the sub-check ID in its class field passes.

The model sometimes fills `class` with the sub-check ID, for example T1.1a,
where AUDIT.md shows the parent class T1.1. The reply validator accepts that
value and leaves the finding unchanged. The engine payload and in-process
callers then hold the same class. A class from another sub-check still fails.
An unknown check ID still fails.
"""

import json
import os
import tempfile
import unittest
from pathlib import Path

from tests import engine_loader

ENGINE_DIR = engine_loader.REPO_ROOT / "engine"
PERSONA_DIR = engine_loader.REPO_ROOT / "reviewers" / "freeman"
FINDING_RULES = {
    "keys": ["severity", "class", "check", "file", "line", "title", "consequence"],
    "severities": ["HIGH", "MEDIUM", "LOW"],
}
OPTIONS = {"critical_flows": "", "test_layout": "", "include_advisory": False}

with engine_loader.isolated_imports():
    persona_hooks = engine_loader.load_module("persona_hooks", ENGINE_DIR / "persona_hooks.py")
    run_review = engine_loader.load_module("run_review", ENGINE_DIR / "run_review.py")
    hooks = persona_hooks.load_review_hooks(PERSONA_DIR)


def _finding(check: str, finding_class: str) -> dict:
    return {
        "severity": "HIGH",
        "class": finding_class,
        "check": check,
        "file": "tests/test_fee.py",
        "line": 1,
        "title": "Assertion accepts any fee",
        "consequence": "A wrong fee passes the suite.",
    }


def _envelope() -> dict:
    return {"TRUSTED_CONTEXT": {"persona": "freeman", "options": dict(OPTIONS)}}


def _payload(findings: list) -> dict:
    return {"mode": "PR", "verdict": "BLOCK", "findings": findings}


class SubcheckClassHookTest(unittest.TestCase):
    """validate_reply accepts the sub-check ID as the class and leaves the finding unchanged."""

    def test_subcheck_class_passes(self):
        payload = _payload([_finding("T1.1a", "T1.1a"), _finding("T1.4b", "T1.4b")])
        self.assertEqual(hooks.validate_reply(payload, "", _envelope()), [])

    def test_subcheck_class_stays_unchanged(self):
        payload = _payload([_finding("T1.1a", "T1.1a")])
        hooks.validate_reply(payload, "", _envelope())
        self.assertEqual(payload["findings"][0], _finding("T1.1a", "T1.1a"))

    def test_parent_class_passes(self):
        payload = _payload([_finding("T1.1a", "T1.1")])
        self.assertEqual(hooks.validate_reply(payload, "", _envelope()), [])

    def test_mixed_payload_keeps_classes(self):
        payload = _payload([_finding("T1.1a", "T1.1a"), _finding("T1.4b", "T1.4")])
        self.assertEqual(hooks.validate_reply(payload, "", _envelope()), [])
        self.assertEqual([item["class"] for item in payload["findings"]], ["T1.1a", "T1.4"])

    def test_other_subcheck_class_fails(self):
        payload = _payload([_finding("T1.1a", "T1.1b")])
        problems = hooks.validate_reply(payload, "", _envelope())
        self.assertEqual(problems, ["finding 1 check T1.1a belongs to class T1.1, not T1.1b."])

    def test_unknown_check_still_fails(self):
        payload = _payload([_finding("T1.1z", "T1.1z")])
        problems = hooks.validate_reply(payload, "", _envelope())
        expected = "finding 1 check 'T1.1z' is not an AUDIT.md check. Use a check ID such as T1.1a."
        self.assertEqual(problems, [expected])
        self.assertEqual(payload["findings"][0]["class"], "T1.1z")


class SubcheckClassEngineTest(unittest.TestCase):
    """engine/run_review.py returns a verdict for a reply with sub-check classes."""

    def setUp(self):
        # Hosts without bubblewrap fall back to the plain child. CI sets 1 and keeps the sandbox required.
        if "PERSONAS_REQUIRE_SANDBOX" not in os.environ:
            os.environ["PERSONAS_REQUIRE_SANDBOX"] = "0"
            self.addCleanup(os.environ.pop, "PERSONAS_REQUIRE_SANDBOX", None)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.case_path = Path(self.temp.name) / "case.json"
        self.case_path.write_text(json.dumps(_envelope()), encoding="utf-8")

    def test_engine_reply_reaches_verdict(self):
        payload = _payload([_finding("T1.1a", "T1.1a"), _finding("T1.4b", "T1.4b")])
        response = f"""VERDICT: BLOCK
VERDICT_JSON: {json.dumps(payload)}
"""
        verdict, result = run_review.validate_reply(response, self.case_path, "PR", FINDING_RULES, PERSONA_DIR)
        self.assertEqual(verdict, "BLOCK")
        self.assertEqual([item["check"] for item in result["findings"]], ["T1.1a", "T1.4b"])
        self.assertEqual([item["class"] for item in result["findings"]], ["T1.1a", "T1.4b"])


if __name__ == "__main__":
    unittest.main()
