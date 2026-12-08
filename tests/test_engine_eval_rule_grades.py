"""Test the grades run_eval.apply_review_rules adds for each broken distinct findings rule.

A reply with no finding block, or with blocks that break no rule, adds no
grade. A removed repeat, a back reference, a restated block, and a VERDICT_JSON
entry count that differs from the block count each add one failing grade.
Reported line numbers count lines of the cleaned reply that the eval grades.
"""

import json
import unittest

from tests import test_engine_run_eval as fixture

run_eval = fixture.run_eval
BLOCK = (
    "[HIGH] app.py:3 - The handler skips the tenant filter\n"
    "  What: the query reads every tenant.\n"
    "  Why it matters: one tenant reads another tenant's invoices.\n"
    "  Fix: add the tenant filter."
)
REFERRING = (
    "[HIGH] app.py:9 - The export skips the tenant filter\n"
    "  What: Same as above.\n"
    "  Why it matters: one tenant exports another tenant's invoices.\n"
    "  Fix: add the tenant filter to the export."
)
RESTATED = BLOCK.replace("The handler skips the tenant filter", "The query reads every tenant")
ENTRY_3 = {"severity": "HIGH", "file": "app.py", "line": 3}
ENTRY_9 = {"severity": "HIGH", "file": "app.py", "line": 9}


def _reply(blocks: list[str], findings: list[dict]) -> str:
    payload = {"mode": "PR", "verdict": "BLOCK", "findings": findings}
    report = "\n\n".join(["Mode: PR", *blocks])
    return f"{report}\n\nVERDICT: BLOCK\nVERDICT_JSON: {json.dumps(payload)}\n"


class ApplyReviewRulesTest(unittest.TestCase):
    """Each broken rule adds one failing grade."""

    def test_blockless_reply_adds_nothing(self):
        reply = "Mode: PR\nNo defect found.\n\nVERDICT: APPROVE\nVERDICT_JSON: " + json.dumps({
            "mode": "PR",
            "verdict": "APPROVE",
            "findings": [],
        })
        self.assertEqual(run_eval.apply_review_rules(reply, {}), (reply, []))

    def test_clean_blocks_add_no_grade(self):
        reply = _reply([BLOCK], [ENTRY_3])
        self.assertEqual(run_eval.apply_review_rules(reply, {}), (reply, []))

    def test_grades_match_cleaned_reply(self):
        cleaned, grades = run_eval.apply_review_rules(
            _reply([BLOCK, BLOCK, REFERRING], [ENTRY_3, ENTRY_3, ENTRY_9]), {}
        )
        self.assertEqual(cleaned, _reply([BLOCK, REFERRING], [ENTRY_3, ENTRY_9]))
        self.assertEqual(cleaned.split("\n")[8], "  What: Same as above.")
        self.assertEqual(
            grades,
            [
                (
                    "repeated findings",
                    False,
                    "the engine removed 1 repeated finding block(s) and 1 repeated VERDICT_JSON entries",
                ),
                ("distinct findings", False, "a finding block on cleaned reply line(s) 9 refers to another"),
            ],
        )

    def test_restated_block_grade(self):
        cleaned, grades = run_eval.apply_review_rules(_reply([BLOCK, RESTATED], [ENTRY_3, ENTRY_9]), {})
        self.assertEqual(cleaned.split("\n")[7], "[HIGH] app.py:3 - The query reads every tenant")
        self.assertEqual(
            grades,
            [("restated findings", False, "the finding block on cleaned reply line(s) 8 repeats an earlier one")],
        )

    def test_copies_with_distinct_entries(self):
        cleaned, grades = run_eval.apply_review_rules(_reply([BLOCK, BLOCK], [ENTRY_3, ENTRY_9]), {})
        self.assertEqual(cleaned, _reply([BLOCK], [ENTRY_3, ENTRY_9]))
        self.assertEqual(run_eval.check_review_response.finding_block_count(cleaned.split("\n"), None), 1)
        self.assertEqual(
            grades,
            [
                (
                    "repeated findings",
                    False,
                    "the engine removed 1 repeated finding block(s) and 0 repeated VERDICT_JSON entries",
                ),
                (
                    "entry count",
                    False,
                    "VERDICT_JSON holds 2 entries for 1 finding block(s). Keep one VERDICT_JSON entry per block",
                ),
            ],
        )

    def test_missing_entry_grade(self):
        _cleaned, grades = run_eval.apply_review_rules(
            _reply([BLOCK, REFERRING.replace("Same as above.", "the export reads every tenant.")], [ENTRY_3]), {}
        )
        self.assertEqual(
            grades,
            [
                (
                    "entry count",
                    False,
                    "VERDICT_JSON holds 1 entries for 2 finding block(s). Keep one VERDICT_JSON entry per block",
                )
            ],
        )

    def test_custom_severity_rules_read(self):
        major = REFERRING.replace("[HIGH]", "[MAJOR]")
        mode = {"finding_rules": {"severities": ["MAJOR"]}}
        _cleaned, grades = run_eval.apply_review_rules(_reply([major], [ENTRY_9]), mode)
        self.assertEqual([label for label, _passed, _detail in grades], ["distinct findings"])
        self.assertEqual(run_eval.apply_review_rules(_reply([major], [ENTRY_9]), {})[1], [])


if __name__ == "__main__":
    unittest.main()
