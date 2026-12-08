"""Test remove_repeated_findings on VERDICT_JSON lines of every shape.

The helper rewrites the last VERDICT_JSON line only to drop a repeated
entry. A line without a repeat, a line that is not valid JSON, and a payload
without a findings list stay byte for byte. A trailing line after the
VERDICT_JSON line stays in place, and the JSON line still loses its repeats.
"""

import json
import unittest

from tests import engine_loader

with engine_loader.isolated_imports():
    validator = engine_loader.load_module(
        "check_review_response", engine_loader.REPO_ROOT / "engine" / "check_review_response.py"
    )

SEVERITY_RULES = {"severities": ["CRITICAL", "HIGH", "MEDIUM", "LOW"]}
BLOCK = (
    "[HIGH] app.py:3 - The handler skips the tenant filter\n"
    "  What: the query reads every tenant.\n"
    "  Why it matters: one tenant reads another tenant's invoices.\n"
    "  Fix: add the tenant filter."
)
ENTRY = '{"severity": "HIGH", "file": "app.py", "line": 3}'


def _reply(json_line: str, trailing: str = "") -> str:
    return f"{BLOCK}\n\nVERDICT: BLOCK\n{json_line}\n{trailing}"


class VerdictJsonShapeTest(unittest.TestCase):
    """Only a repeated entry changes the VERDICT_JSON line."""

    def test_trailing_line_after_json(self):
        repeated = f'VERDICT_JSON: {{"mode": "PR", "verdict": "BLOCK", "findings": [{ENTRY}, {ENTRY}]}}'
        cleaned = validator.remove_repeated_findings(_reply(repeated, "trailing note\n"), SEVERITY_RULES)
        expected_json = f'VERDICT_JSON: {{"mode": "PR", "verdict": "BLOCK", "findings": [{ENTRY}]}}'
        self.assertEqual(cleaned, _reply(expected_json, "trailing note\n"))

    def test_malformed_json_unchanged(self):
        reply = _reply('VERDICT_JSON: {"findings": [' + ENTRY + ", " + ENTRY)
        self.assertEqual(validator.remove_repeated_findings(reply, SEVERITY_RULES), reply)

    def test_payload_without_findings_unchanged(self):
        for line in (
            'VERDICT_JSON: {"mode": "PR", "verdict": "BLOCK"}',
            'VERDICT_JSON: {"mode": "PR", "verdict": "BLOCK", "findings": "none"}',
            "VERDICT_JSON: [1, 1]",
        ):
            with self.subTest(line=line):
                reply = _reply(line)
                self.assertEqual(validator.remove_repeated_findings(reply, SEVERITY_RULES), reply)

    def test_spacing_kept_without_repeat(self):
        line = 'VERDICT_JSON:{"findings":[' + ENTRY + '],"verdict":"BLOCK","mode":"PR"}'
        reply = _reply(line)
        self.assertEqual(validator.remove_repeated_findings(reply, SEVERITY_RULES), reply)

    def test_key_order_kept_with_repeat(self):
        line = 'VERDICT_JSON: {"findings": [' + ENTRY + ", " + ENTRY + '], "verdict": "BLOCK", "mode": "PR"}'
        cleaned = validator.remove_repeated_findings(_reply(line), SEVERITY_RULES)
        json_line = next(item for item in cleaned.split("\n") if item.startswith("VERDICT_JSON:"))
        self.assertEqual(list(json.loads(json_line[len("VERDICT_JSON:") :])), ["findings", "verdict", "mode"])
        self.assertEqual(json_line.count('"line": 3'), 1)

    def test_only_last_json_line_rewritten(self):
        earlier = 'VERDICT_JSON: {"findings": [' + ENTRY + ", " + ENTRY + "]}"
        last = 'VERDICT_JSON: {"mode": "PR", "verdict": "BLOCK", "findings": [' + ENTRY + ", " + ENTRY + "]}"
        reply = f"{BLOCK}\n\nVERDICT: BLOCK\n{earlier}\n{last}\n"
        cleaned = validator.remove_repeated_findings(reply, SEVERITY_RULES).split("\n")
        json_lines = [line for line in cleaned if line.startswith("VERDICT_JSON:")]
        self.assertEqual(len(json_lines), 2)
        self.assertEqual(json_lines[0], earlier)
        self.assertEqual(json_lines[0].count('"line": 3'), 2)
        self.assertEqual(json_lines[1].count('"line": 3'), 1)

    def test_json_above_verdict_unchanged(self):
        early = 'VERDICT_JSON: {"mode": "PR", "verdict": "BLOCK", "findings": [' + ENTRY + ", " + ENTRY + "]}"
        reply = f"{BLOCK}\n\n{early}\nVERDICT: BLOCK\n"
        cleaned = validator.remove_repeated_findings_counted(reply, SEVERITY_RULES)
        self.assertEqual(cleaned, (reply, 0, 0))
        with self.assertRaisesRegex(validator.ResponseError, "VERDICT_JSON must be the final report line"):
            validator.validate_response(cleaned.response, "PR", SEVERITY_RULES)


class FindingBlockCountTest(unittest.TestCase):
    """finding_block_count counts the blocks above the final VERDICT line."""

    def test_counts_blocks_before_verdict(self):
        reply = f"{BLOCK}\n\n{BLOCK}\n\nVERDICT: BLOCK\n{BLOCK}\n"
        self.assertEqual(validator.finding_block_count(reply.split("\n"), SEVERITY_RULES), 2)
        cleaned = validator.remove_repeated_findings(reply, SEVERITY_RULES)
        self.assertEqual(validator.finding_block_count(cleaned.split("\n"), SEVERITY_RULES), 1)


if __name__ == "__main__":
    unittest.main()
