"""Test that every persona prompt carries the distinct findings rule.

A review model can print one defect many times: as exact copies, as one block
per character or value that the same code path handles, or as later blocks
that read "Same as above". engine/run_review.py appends the distinct findings
rule to every persona prompt before any adapter runs, so every model and
every persona reads it.
"""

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
                self.assertIn(envelope.FINDINGS_ONLY_RULE, prompt)
                self.assertIn(envelope.DISTINCT_FINDINGS_RULE, prompt)

    def test_rule_appended_once(self):
        prompt = envelope.with_distinct_findings_rule("Persona prompt.")
        self.assertEqual(prompt, f"Persona prompt.\n\n{envelope.DISTINCT_FINDINGS_RULE}\n")
        self.assertEqual(envelope.with_distinct_findings_rule(prompt), prompt)

    def test_rule_forbids_rehashed_findings(self):
        rule = envelope.DISTINCT_FINDINGS_RULE
        self.assertIn("Report each defect once", rule)
        self.assertIn("one block", rule)
        self.assertIn("Same as above", rule)


if __name__ == "__main__":
    unittest.main()
