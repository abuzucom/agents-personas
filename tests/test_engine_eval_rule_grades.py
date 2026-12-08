"""Test the grades run_eval.apply_review_rules adds for each broken distinct findings rule.

A reply with no finding block, or with blocks that break no rule, adds no
grade. A removed repeat, a back reference, and a restated block each add one
failing grade. Reported line numbers match the cleaned reply that the eval
grades.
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


def _reply(blocks: list[str]) -> str:
    finding = {"severity": "HIGH", "file": "app.py", "line": 3}
    payload = {"mode": "PR", "verdict": "BLOCK", "findings": [finding]}
    report = "\n\n".join(["Mode: PR", *blocks])
    return f"{report}\n\nVERDICT: BLOCK\nVERDICT_JSON: {json.dumps(payload)}\n"


def _labels(grades: list) -> list[str]:
    return [label for label, _passed, _detail in grades]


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
        reply = _reply([BLOCK])
        self.assertEqual(run_eval.apply_review_rules(reply, {}), (reply, []))

    def test_grades_match_cleaned_reply(self):
        cleaned, grades = run_eval.apply_review_rules(_reply([BLOCK, BLOCK, REFERRING]), {})
        self.assertEqual(cleaned, _reply([BLOCK, REFERRING]))
        self.assertEqual(_labels(grades), ["repeated findings", "distinct findings"])
        self.assertTrue(all(passed is False for _label, passed, _detail in grades))
        line_number = cleaned.split("\n").index("  What: Same as above.") + 1
        self.assertEqual(grades[1][2], f"a finding block on report line(s) {line_number} refers to another")
        self.assertEqual(grades[0][2], "the reply printed 1 finding block(s) more than once")

    def test_restated_block_grade(self):
        cleaned, grades = run_eval.apply_review_rules(_reply([BLOCK, RESTATED]), {})
        header = "[HIGH] app.py:3 - The query reads every tenant"
        line_number = cleaned.split("\n").index(header) + 1
        self.assertEqual(
            grades,
            [("restated findings", False, f"the finding block on report line(s) {line_number} repeats an earlier one")],
        )

    def test_custom_severity_rules_read(self):
        major = REFERRING.replace("[HIGH]", "[MAJOR]")
        mode = {"finding_rules": {"severities": ["MAJOR"]}}
        _cleaned, grades = run_eval.apply_review_rules(_reply([major]), mode)
        self.assertEqual(_labels(grades), ["distinct findings"])
        self.assertEqual(run_eval.apply_review_rules(_reply([major]), {})[1], [])


if __name__ == "__main__":
    unittest.main()
