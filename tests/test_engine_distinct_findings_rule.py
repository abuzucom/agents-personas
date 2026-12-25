"""Test that every persona prompt carries the distinct findings rule.

A review model can print one defect many times: as exact copies, as one block
per character or value that the same code path handles, or as later blocks
that read "Same as above". engine/run_review.py appends the report contract
to every persona prompt before any adapter runs, so every model and every
persona reads it. The contract asks for one block per defect and quotes no
pointer phrase. DISTINCT_FINDINGS_RULE is an earlier name of the contract.
"""

import json
import unittest

from tests import test_engine_run_review as fixture

envelope = fixture.run_review.envelope
PERSONA_POLICY = "Review code quality."


class DistinctFindingsRuleTest(unittest.TestCase):
    """The engine hands every adapter a prompt with the distinct findings rule."""

    setUp = fixture.RunReviewTest.setUp
    tearDown = fixture.RunReviewTest.tearDown
    script = fixture.RunReviewTest.script
    options = fixture.RunReviewTest.options
    prompts = fixture.RunReviewTest.prompts

    def test_adapter_prompt_holds_rule(self):
        self.script(fixture._reply("APPROVE"))
        fixture.run_review.run_mode(self.options())
        self.assertTrue(self.prompts())
        for prompt in self.prompts():
            with self.subTest(prompt=prompt[:40]):
                self.assertTrue(prompt.startswith(PERSONA_POLICY))
                self.assertEqual(prompt.count(envelope.FENCE_RULE), 1)
                self.assertEqual(prompt.count(envelope.FINDINGS_ONLY_RULE), 1)
                self.assertEqual(prompt.count(envelope.DISTINCT_FINDINGS_RULE), 1)
                # One report contract holds both earlier rules. It follows the untrusted input rule.
                self.assertIs(envelope.FINDINGS_ONLY_RULE, envelope.DISTINCT_FINDINGS_RULE)
                self.assertLess(prompt.index(envelope.FENCE_RULE), prompt.index(envelope.DISTINCT_FINDINGS_RULE))

    def test_rule_appended_once(self):
        prompt = envelope.with_distinct_findings_rule("Persona prompt.")
        self.assertEqual(prompt, f"Persona prompt.\n\n{envelope.DISTINCT_FINDINGS_RULE}\n")
        self.assertEqual(envelope.with_distinct_findings_rule(prompt), prompt)

    def test_rule_forbids_rehashed_findings(self):
        rule = envelope.DISTINCT_FINDINGS_RULE
        # The contract states each requirement as what to write.
        for requirement in (
            "Write one block per defect.",
            "One cause with one required change is one defect",
            "Name the affected variants inside that one block.",
            "Each block states its own What, Why it matters, and Fix in full.",
            "VERDICT_JSON holds one findings entry per block.",
        ):
            with self.subTest(requirement=requirement):
                self.assertIn(requirement, rule)

    def test_rule_phrases_fail_validation(self):
        validator = fixture.run_review.check_review_response
        block = (
            "[HIGH] app.py:1 - The parser drops the empty part\n"
            "  What: the parser drops the empty part.\n"
            "  Why it matters: a list runs as two commands.\n"
            "  Fix: reject the empty part."
        )
        finding = {"severity": "HIGH", "file": "app.py", "line": 1}
        payload = {"mode": "PR", "verdict": "NEEDS-HUMAN", "findings": [finding, {**finding, "line": 2}]}
        for phrase in ("Same as above.", "See above.", "Ditto."):
            with self.subTest(phrase=phrase):
                # The contract quotes no pointer phrase. The validator alone rejects each one.
                self.assertNotIn(phrase.rstrip("."), envelope.DISTINCT_FINDINGS_RULE)
                referring = block.replace("  What: the parser drops the empty part.", f"  What: {phrase}")
                reply = (
                    f"{block}\n\n{referring}\n\nVERDICT: NEEDS-HUMAN - findings\nVERDICT_JSON: {json.dumps(payload)}\n"
                )
                lines = reply.split("\n")
                self.assertEqual(validator.back_reference_lines(lines, None), [lines.index(f"  What: {phrase}") + 1])
                with self.assertRaisesRegex(validator.ResponseError, "refers to another finding"):
                    validator.validate_response(reply, "PR")


if __name__ == "__main__":
    unittest.main()
