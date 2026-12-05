"""Test when engine/run_review.py calls the canonical_classes hook and how it reports a bad result.

Only a BLOCK confirmation can confirm a BLOCK, so the hook runs only then. A
malformed hook result fails the run with a message that names the expected
and actual entry counts or the offending entry.
"""

import unittest

from tests import test_engine_canonical_class as canonical
from tests import test_engine_run_review as fixture

SHORT_HOOK_SOURCE = """def canonical_classes(findings):
    return []
"""
EMPTY_ENTRY_HOOK_SOURCE = """def canonical_classes(findings):
    return ["T1.1", ""]
"""
_finding = canonical._finding


class CanonicalHookCallTest(unittest.TestCase):
    """The hook runs only for a BLOCK confirmation and names the defect of a bad result."""

    setUp = canonical.CanonicalClassTest.setUp
    restore_sandbox_mode = staticmethod(canonical.CanonicalClassTest.restore_sandbox_mode)
    write_hooks = canonical.CanonicalClassTest.write_hooks
    script = fixture.RunReviewTest.script
    options = fixture.RunReviewTest.options

    def run_block_then(self, confirmation: str) -> dict:
        self.script(fixture._reply("BLOCK", [_finding("T1.1a")]), confirmation)
        return fixture.run_review.run_mode(self.options())

    def test_approve_confirmation_skips_hook(self):
        self.write_hooks(SHORT_HOOK_SOURCE)
        result = self.run_block_then(fixture._reply("APPROVE"))
        self.assertEqual(result["verdict"], "NEEDS-HUMAN")

    def test_needs_human_confirmation_skips_hook(self):
        self.write_hooks(SHORT_HOOK_SOURCE)
        result = self.run_block_then(fixture._reply("NEEDS-HUMAN", [_finding("T1.1")]))
        self.assertEqual(result["verdict"], "NEEDS-HUMAN")
        self.assertEqual(result["findings"], [_finding("T1.1a"), _finding("T1.1")])

    def test_short_result_names_counts(self):
        self.write_hooks(SHORT_HOOK_SOURCE)
        with self.assertRaisesRegex(fixture.run_review.ReviewError, "0 entries for 2 findings"):
            self.run_block_then(fixture._reply("BLOCK", [_finding("T1.1")]))

    def test_empty_entry_names_index(self):
        self.write_hooks(EMPTY_ENTRY_HOOK_SOURCE)
        with self.assertRaisesRegex(fixture.run_review.ReviewError, "entry 2 is ''"):
            self.run_block_then(fixture._reply("BLOCK", [_finding("T1.1")]))


if __name__ == "__main__":
    unittest.main()
