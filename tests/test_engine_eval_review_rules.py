"""Test that eval runs apply the shared review rules of engine/run_review.py.

A live eval run sends every case with the same rule-bearing prompt as a pull
request review: the untrusted input rule, the findings-only rule, and the
distinct findings rule. Each reply loses its repeated finding blocks before
grading. A reply whose finding block refers to another block gets a failing
distinct findings grade.
"""

import io
import json
import re
import tempfile
import unittest
from contextlib import redirect_stdout

from tests import test_engine_run_eval as fixture

run_eval = fixture.run_eval
envelope = run_eval.envelope

BLOCK = (
    "[HIGH] app.py:3 - The handler skips the tenant filter\n"
    "  What: the query reads every tenant.\n"
    "  Why it matters: one tenant reads another tenant's invoices.\n"
    "  Fix: add the tenant filter."
)
BACK_REFERENCE_BLOCK = (
    "[HIGH] app.py:9 - The export skips the tenant filter\n"
    "  What: Same as above.\n"
    "  Why it matters: one tenant exports another tenant's invoices.\n"
    "  Fix: add the tenant filter to the export."
)


LINE_BY_BLOCK = {BLOCK: 3, BACK_REFERENCE_BLOCK: 9}


def _reply(blocks: list[str]) -> str:
    """Return a BLOCK reply that holds blocks and one VERDICT_JSON entry per block."""
    findings = [{"severity": "HIGH", "file": "app.py", "line": LINE_BY_BLOCK[block]} for block in blocks]
    payload = {"mode": "PR", "verdict": "BLOCK", "findings": findings}
    report = "\n\n".join(blocks)
    return "\n".join([report, "", "VERDICT: BLOCK", "VERDICT_JSON: " + json.dumps(payload)]) + "\n"


def _run(reply: str, extension: str | None = None) -> tuple[list, str]:
    """Run one review case against a fixed reply. Return the model calls and the printed output."""
    calls, output, _failures = _run_counted(reply, extension)
    return calls, output


def _run_counted(reply: str, extension: str | None = None) -> tuple[list, str, int]:
    """Run one review case against a fixed reply. Return the calls, the output, and the failure count."""
    calls = []

    def call_model(system_prompt: str, mode: str, case_text: str) -> str:
        calls.append(system_prompt)
        return reply

    with tempfile.TemporaryDirectory() as directory:
        persona = fixture.PersonaFixture(directory)
        if extension is not None:
            persona.add_extension(extension)
        persona.add_case("review", "block-pr", fixture._expected("BLOCK"))
        cases, _ = persona.collect()
        loaded = run_eval.load_extension(persona.persona_dir)
        with redirect_stdout(io.StringIO()) as output:
            failures = run_eval.run_live(persona.persona_dir, persona.manifest, cases, call_model, loaded)
    return calls, output.getvalue(), failures


class EvalPromptTest(unittest.TestCase):
    """The eval prompt carries the shared rules once."""

    def test_eval_prompt_holds_rules(self):
        calls, _output = _run(_reply([BLOCK]))
        self.assertEqual(calls, [envelope.with_review_rules("prompt\n")])
        for rule in (envelope.FENCE_RULE, envelope.FINDINGS_ONLY_RULE, envelope.DISTINCT_FINDINGS_RULE):
            with self.subTest(rule=rule[:30]):
                self.assertEqual(calls[0].count(rule), 1)

    def test_review_rules_appended_once(self):
        prompt = envelope.with_review_rules("Persona prompt.")
        self.assertTrue(prompt.startswith("Persona prompt."))
        self.assertEqual(envelope.with_review_rules(prompt), prompt)


class EvalRepeatTest(unittest.TestCase):
    """Grading reads the reply without its repeated finding blocks."""

    def test_graded_reply_without_repeats(self):
        extension = (
            "def grade_response(case, response):\n"
            "    copies = response.count('[HIGH] app.py:3')\n"
            "    return [('block count', copies == 1, f'copies={copies}')]\n"
        )
        reply = _reply([BLOCK, BLOCK, BLOCK])
        _calls, output, failures = _run_counted(reply, extension)
        self.assertIn("pass  review/block-pr (block count): copies=1", output)
        self.assertNotIn("FAIL  review/block-pr (block count)", output)
        detail = "the engine removed 2 repeated finding block(s) and 2 repeated VERDICT_JSON entries"
        self.assertIn(f"FAIL  review/block-pr (repeated findings): {detail}", output)
        self.assertEqual(failures, 1)
        _cleaned, grades = run_eval.apply_review_rules(reply, {})
        self.assertEqual(grades, [("repeated findings", False, detail)])


class EvalBackReferenceTest(unittest.TestCase):
    """A finding block that refers to another block fails a distinct findings grade."""

    def test_back_reference_fails_grade(self):
        reply = _reply([BLOCK, BACK_REFERENCE_BLOCK])
        line_number = 7
        self.assertEqual(reply.split("\n")[line_number - 1], "  What: Same as above.")
        detail = f"a finding block on cleaned reply line(s) {line_number} refers to another"
        _calls, output, failures = _run_counted(reply)
        self.assertIn(f"FAIL  review/block-pr (distinct findings): {detail}", output)
        _cleaned, grades = run_eval.apply_review_rules(reply, {})
        self.assertEqual(grades, [("distinct findings", False, detail)])
        self.assertEqual(failures, 1)
        passed, total = re.search(r"(\d+)/(\d+) response checks passed", output).groups()
        self.assertEqual(int(total) - int(passed), 1)

    def test_clean_reply_adds_no_grade(self):
        reply = _reply([BLOCK])
        self.assertEqual(run_eval.apply_review_rules(reply, {}), (reply, []))
        _calls, output = _run(reply)
        self.assertNotIn("distinct findings", output)
        self.assertIn("1/1 response checks passed", output)


if __name__ == "__main__":
    unittest.main()
