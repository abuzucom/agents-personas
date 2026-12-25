"""Test envelope.with_review_rules on prompts that already hold rules or end in whitespace.

The helper appends the untrusted input rule and the report contract in that
order. A rule the prompt already holds keeps its place and appears once.
Trailing whitespace of the persona prompt never leaves a blank run before
the first appended rule.
"""

import unittest

from tests import engine_loader

with engine_loader.isolated_imports():
    envelope = engine_loader.load_module("envelope", engine_loader.REPO_ROOT / "engine" / "envelope.py")

RULES = (envelope.FENCE_RULE, envelope.REPORT_CONTRACT)


class ReviewRulesPromptTest(unittest.TestCase):
    """with_review_rules appends each missing rule once, in order."""

    def test_exact_prompt_from_plain_text(self):
        expected = "Persona.\n\n" + "\n\n".join(RULES) + "\n"
        self.assertEqual(envelope.with_review_rules("Persona."), expected)

    def test_existing_rule_kept_once(self):
        for rule in RULES:
            with self.subTest(rule=rule[:30]):
                prompt = envelope.with_review_rules(f"Persona.\n\n{rule}\n")
                for each in RULES:
                    self.assertEqual(prompt.count(each), 1)
                self.assertTrue(prompt.startswith(f"Persona.\n\n{rule}\n"))

    def test_trailing_whitespace_stripped(self):
        for suffix in ("\n", "\n\n\n", "  \n\t\n", " "):
            with self.subTest(suffix=repr(suffix)):
                prompt = envelope.with_review_rules("Persona." + suffix)
                self.assertTrue(prompt.startswith(f"Persona.\n\n{envelope.FENCE_RULE}\n"))
                self.assertNotIn("\n\n\n", prompt)

    def test_earlier_names_hold_contract(self):
        self.assertIs(envelope.FINDINGS_ONLY_RULE, envelope.REPORT_CONTRACT)
        self.assertIs(envelope.DISTINCT_FINDINGS_RULE, envelope.REPORT_CONTRACT)
        self.assertIs(envelope.with_findings_only_rule, envelope.with_report_contract)
        self.assertIs(envelope.with_distinct_findings_rule, envelope.with_report_contract)

    def test_rule_order(self):
        prompt = envelope.with_review_rules("Persona.")
        positions = [prompt.index(rule) for rule in RULES]
        self.assertEqual(positions, sorted(positions))

    def test_idempotent(self):
        prompt = envelope.with_review_rules("Persona.\n")
        self.assertEqual(envelope.with_review_rules(prompt), prompt)


if __name__ == "__main__":
    unittest.main()
