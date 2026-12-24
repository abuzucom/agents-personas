"""Test the single report contract that every persona prompt carries.

One positive contract replaces the findings-only rule and the distinct
findings rule. It shows the finding block and one worked example. It
quotes no phrase that the validator rejects, because a quoted phrase can
prime a model toward that phrase. The validator alone keeps those lists.
"""

import json
import unittest

from tests import test_engine_call_model as adapter_fixture
from tests import test_engine_run_review as fixture

envelope = fixture.run_review.envelope
validator = fixture.run_review.check_review_response
call_model = adapter_fixture.call_model
PERSONA_POLICY = "Review code quality."
EXAMPLE_HEADING = "Example of a block:\n\n"
# Phrases that fail validation inside a finding block. The contract text holds none.
REJECTED_PHRASES = ("Same as above", "See above", "Ditto", "No change required", "None required", "not a defect")


def _example_block() -> str:
    """Return the worked finding block that the contract shows."""
    return envelope.REPORT_CONTRACT.split(EXAMPLE_HEADING)[1].rstrip("\n")


class ReportContractPromptTest(unittest.TestCase):
    """The engine hands every adapter a prompt with the contract after the untrusted input rule."""

    setUp = fixture.RunReviewTest.setUp
    script = fixture.RunReviewTest.script
    options = fixture.RunReviewTest.options
    prompts = fixture.RunReviewTest.prompts

    def test_adapter_prompt_holds_contract(self):
        self.script(fixture._reply("APPROVE"))
        fixture.run_review.run_mode(self.options())
        expected = f"{PERSONA_POLICY}\n\n{envelope.FENCE_RULE}\n\n{envelope.REPORT_CONTRACT}\n"
        self.assertEqual(self.prompts(), [expected])

    def test_contract_appended_once(self):
        prompt = envelope.with_report_contract("Persona prompt.")
        self.assertEqual(prompt, f"Persona prompt.\n\n{envelope.REPORT_CONTRACT}\n")
        self.assertEqual(envelope.with_report_contract(prompt), prompt)


class ReportContractTextTest(unittest.TestCase):
    """The contract states what to write and shows a block the validator accepts."""

    def test_contract_shows_block_fields(self):
        for label in validator.REQUIRED_BLOCK_FIELDS:
            with self.subTest(label=label):
                self.assertIn(f"\n  {label} ", envelope.REPORT_CONTRACT)

    def test_contract_allows_clean_report(self):
        self.assertIn("empty findings array is complete and valid", envelope.REPORT_CONTRACT)

    def test_contract_asks_single_block(self):
        self.assertIn("Write one block per defect.", envelope.REPORT_CONTRACT)
        self.assertIn("one findings entry per block", envelope.REPORT_CONTRACT)

    def test_contract_quotes_no_rejected_phrase(self):
        folded = envelope.REPORT_CONTRACT.casefold()
        for phrase in REJECTED_PHRASES:
            with self.subTest(phrase=phrase):
                self.assertNotIn(phrase.casefold(), folded)

    def test_example_block_passes_validation(self):
        block = _example_block()
        finding = {"severity": "HIGH", "file": "app/db.py", "line": 12, "title": "Query built from request text"}
        payload = json.dumps({"mode": "PR", "verdict": "BLOCK", "findings": [finding]})
        reply = (
            f"Mode: PR\nScope: app/db.py\nUnseen: callers\n\n{block}\n\nVERDICT: BLOCK - one\nVERDICT_JSON: {payload}\n"
        )
        self.assertEqual(validator.finding_block_count(reply.split("\n"), None), 1)
        self.assertEqual(validator.validate_response(reply, "PR", require_coverage=True)[0], "BLOCK")

    def test_suffix_leaves_blocks_to_contract(self):
        suffix = call_model.REPORT_FORMAT_SUFFIX
        self.assertNotIn("Finding blocks", suffix)
        self.assertNotIn("A finding block reports", suffix)
        self.assertIn("write only finding blocks and the sections the loaded policy requires", suffix)


if __name__ == "__main__":
    unittest.main()
