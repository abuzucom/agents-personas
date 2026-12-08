"""Test that eval runs apply the shared review rules of engine/run_review.py.

A live eval run sends every case with the same rule-bearing prompt as a pull
request review: the untrusted input rule, the findings-only rule, and the
distinct findings rule. Each reply loses its repeated finding blocks before
grading. A reply whose finding block refers to another block gets a failing
distinct findings grade.
"""

import io
import json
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


def _reply(blocks: list[str]) -> str:
    """Return a BLOCK reply that holds blocks."""
    finding = {"severity": "HIGH", "file": "app.py", "line": 3}
    payload = {"mode": "PR", "verdict": "BLOCK", "findings": [finding]}
    report = "\n\n".join(blocks)
    return "\n".join([report, "", "VERDICT: BLOCK", "VERDICT_JSON: " + json.dumps(payload)]) + "\n"


def _run(reply: str, extension: str | None = None) -> tuple[list, str]:
    """Run one review case against a fixed reply. Return the model calls and the printed output."""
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
            run_eval.run_live(persona.persona_dir, persona.manifest, cases, call_model, loaded)
    return calls, output.getvalue()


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
            "    return [('block count', response.count('[HIGH] app.py:3') == 1, 'one copy')]\n"
        )
        _calls, output = _run(_reply([BLOCK, BLOCK, BLOCK]), extension)
        self.assertIn("pass  review/block-pr (block count)", output)
        self.assertNotIn("FAIL  review/block-pr (block count)", output)


class EvalBackReferenceTest(unittest.TestCase):
    """A finding block that refers to another block fails a distinct findings grade."""

    def test_back_reference_fails_grade(self):
        _calls, output = _run(_reply([BLOCK, BACK_REFERENCE_BLOCK]))
        self.assertIn("FAIL  review/block-pr (distinct findings)", output)
        self.assertIn("report line(s) 7", output)

    def test_clean_reply_adds_no_grade(self):
        _calls, output = _run(_reply([BLOCK]))
        self.assertNotIn("distinct findings", output)
        self.assertIn("1/1 response checks passed", output)


if __name__ == "__main__":
    unittest.main()
