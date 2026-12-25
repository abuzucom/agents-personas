"""Test that a verdict below the persona tier minimum rises after the retry.

A persona derives the minimum verdict from the findings and their tiers.
A reply with a milder verdict fails validation and gets the retry. When
the retry reply fails again, the engine raises its verdict to the minimum
that the persona required_verdict hook returns. A raise never weakens a
review. A raised BLOCK still needs its confirmation run. A verdict above
the minimum stays invalid.
"""

import json
import os
import unittest

from tests import engine_loader
from tests import test_engine_run_review as fixture
from tests import test_euler_review_hooks as euler_fixture

run_review = fixture.run_review
validator = run_review.check_review_response
# The persona requires BLOCK for any finding and APPROVE for none.
HOOKS_SOURCE = """def _expected(payload):
    return "BLOCK" if payload["findings"] else "APPROVE"


def validate_reply(payload, response, envelope):
    expected = _expected(payload)
    return [] if payload["verdict"] == expected else [f"verdict conflicts with tiers, expected {expected}"]


def required_verdict(payload, envelope):
    return _expected(payload)
"""
VALIDATE_ONLY_SOURCE = HOOKS_SOURCE.split("def required_verdict", maxsplit=1)[0]
FINDING = {"file": "app.py", "line": 1, "severity": "HIGH", "class": "M14", "title": "t"}
MILD = fixture._reply("NEEDS-HUMAN", [FINDING])
BLOCK = fixture._reply("BLOCK", [FINDING])
RAISE_NOTE = run_review.VERDICT_RAISE_RESULT_NOTE.format(count=1)


class VerdictRaiseTest(unittest.TestCase):
    """The engine raises a verdict that stays below the tier minimum after the retry."""

    script = fixture.RunReviewTest.script
    options = fixture.RunReviewTest.options
    prompts = fixture.RunReviewTest.prompts

    def setUp(self):
        # Hosts without bubblewrap fall back to the plain child. CI sets 1 and keeps the sandbox required.
        if "PERSONAS_REQUIRE_SANDBOX" not in os.environ:
            os.environ["PERSONAS_REQUIRE_SANDBOX"] = "0"
            self.addCleanup(os.environ.pop, "PERSONAS_REQUIRE_SANDBOX", None)
        fixture.RunReviewTest.setUp(self)
        self.write_hooks(HOOKS_SOURCE)

    def write_hooks(self, source: str) -> None:
        (self.root / "reviewers" / "euler" / "review_hooks.py").write_text(source, encoding="utf-8")

    def test_mild_verdict_retried_first(self):
        self.script(MILD, BLOCK, BLOCK)
        result = run_review.run_mode(self.options())
        self.assertEqual((result["verdict"], result["notes"]), ("BLOCK", []))
        self.assertIn("expected BLOCK", self.prompts()[1])

    def test_verdict_raised_after_retry(self):
        self.script(MILD, MILD, BLOCK)
        result = run_review.run_mode(self.options())
        self.assertEqual((result["verdict"], result["notes"]), ("BLOCK", [RAISE_NOTE]))
        self.assertEqual(result["findings"], [FINDING])
        first_run = result["chunk_results"][0]["runs"][0]
        self.assertEqual(first_run["report"], validator.with_verdict(MILD, "BLOCK"))

    def test_raised_block_needs_confirmation(self):
        self.script(MILD, MILD, fixture._reply("APPROVE"))
        result = run_review.run_mode(self.options())
        self.assertEqual(result["verdict"], "NEEDS-HUMAN")
        self.assertTrue(any("BLOCK not confirmed" in reason for reason in result["reasons"]))

    def test_higher_verdict_stays_invalid(self):
        unfounded = fixture._reply("BLOCK")
        self.script(unfounded, unfounded)
        result = run_review.run_mode(self.options())
        self.assertEqual((result["verdict"], result["findings"]), ("NEEDS-HUMAN", []))
        self.assertEqual(result["reasons"], [run_review.INVALID_REPLY_REASON])

    def test_persona_without_hook_unchanged(self):
        self.write_hooks(VALIDATE_ONLY_SOURCE)
        self.script(MILD, MILD)
        result = run_review.run_mode(self.options())
        self.assertEqual((result["verdict"], result["findings"]), ("NEEDS-HUMAN", []))
        self.assertEqual(result["reasons"], [run_review.INVALID_REPLY_REASON])

    def test_unknown_required_verdict_fails(self):
        self.write_hooks(HOOKS_SOURCE.replace('"BLOCK" if', '"REJECT" if'))
        self.script(MILD, MILD)
        with self.assertRaisesRegex(run_review.ReviewError, "required_verdict returned the unknown verdict"):
            run_review.run_mode(self.options())

    def test_list_required_verdict_fails(self):
        # A list is unhashable, so a rank lookup on it would raise TypeError in place of the hook error.
        tail = "def required_verdict(payload, envelope):\n    return _expected(payload)"
        self.write_hooks(HOOKS_SOURCE.replace(tail, tail.replace("_expected(payload)", "[_expected(payload)]")))
        self.script(MILD, MILD)
        with self.assertRaisesRegex(run_review.ReviewError, "required_verdict returned the unknown verdict"):
            run_review.run_mode(self.options())


class VerdictRewriteTest(unittest.TestCase):
    """with_verdict rewrites the final VERDICT line and the VERDICT_JSON verdict."""

    def test_both_lines_carry_new_verdict(self):
        raised = validator.with_verdict(MILD, "BLOCK")
        verdict, payload = validator.validate_response(raised, "PR")
        self.assertEqual((verdict, payload["verdict"], payload["findings"]), ("BLOCK", "BLOCK", [FINDING]))

    def test_report_above_verdict_unchanged(self):
        raised = validator.with_verdict(MILD, "BLOCK")
        self.assertEqual(raised.split("\nVERDICT:")[0], MILD.split("\nVERDICT:")[0])

    def test_verdict_line_names_raise(self):
        line = [text for text in validator.with_verdict(MILD, "BLOCK").split("\n") if text.startswith("VERDICT:")]
        self.assertEqual(line, ["VERDICT: BLOCK - raised from NEEDS-HUMAN by the review engine"])


class EulerRequiredVerdictTest(unittest.TestCase):
    """The euler hook returns the minimum verdict that the QUALITY.md tiers demand."""

    def envelope(self, unreviewed: list[str]) -> dict:
        return {"REVIEW_TARGET": {"files": {"app.py": ""}, "prescan": [], "unreviewed": unreviewed}}

    def required(self, findings: list[dict], unreviewed: list[str] | None = None) -> str:
        payload = json.loads(json.dumps({"verdict": "APPROVE", "findings": findings}))
        with engine_loader.isolated_imports():
            return euler_fixture.hooks.required_verdict(payload, self.envelope(unreviewed or []))

    def test_blocking_class_requires_block(self):
        self.assertEqual(self.required([{"class": "Q1", "severity": "MEDIUM"}]), "BLOCK")

    def test_escalate_class_requires_human(self):
        self.assertEqual(self.required([{"class": "M6", "severity": "MEDIUM"}]), "NEEDS-HUMAN")

    def test_clean_reply_requires_approve(self):
        self.assertEqual(self.required([]), "APPROVE")

    def test_unreviewed_file_requires_human(self):
        self.assertEqual(self.required([], ["image.bin"]), "NEEDS-HUMAN")

    def test_malformed_findings_require_approve(self):
        payload = {"verdict": "APPROVE", "findings": "none"}
        self.assertEqual(euler_fixture.hooks.required_verdict(payload, self.envelope([])), "APPROVE")


if __name__ == "__main__":
    unittest.main()
