"""Test that every persona prompt carries the findings-only rule.

A caller can run its own model adapter, which never adds the
engine/call_model.py format suffix. engine/run_review.py therefore appends
the findings-only rule to the persona prompt before any adapter runs, so
every model and every persona reads it.
"""

import unittest

from tests import test_engine_run_review as fixture

envelope = fixture.run_review.envelope
# The fixture persona prompt file holds this text.
PERSONA_POLICY = "Review code quality."


class FindingsOnlyRuleTest(unittest.TestCase):
    """The engine hands every adapter a prompt with the findings-only rule."""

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
                # The persona policy and the untrusted input rule survive
                # beside the findings-only rule.
                self.assertTrue(prompt.startswith(PERSONA_POLICY))
                self.assertIn(envelope.FENCE_RULE, prompt)
                self.assertIn(envelope.FINDINGS_ONLY_RULE, prompt)

    def test_rule_appended_once(self):
        prompt = envelope.with_findings_only_rule("Persona prompt.")
        self.assertEqual(prompt, f"Persona prompt.\n\n{envelope.FINDINGS_ONLY_RULE}\n")
        self.assertEqual(envelope.with_findings_only_rule(prompt), prompt)

    def test_rule_forbids_note_blocks(self):
        rule = envelope.FINDINGS_ONLY_RULE
        self.assertIn("Write a block only for a defect with a required change.", rule)
        self.assertIn("remarks that need no change", rule)
        self.assertIn("empty findings array", rule)


if __name__ == "__main__":
    unittest.main()
