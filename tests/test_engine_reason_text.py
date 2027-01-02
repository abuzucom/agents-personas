"""Test that a chunk reason holds no model or persona text.

The comment and the check summary print each reason outside a fence. Model
text there would render as a mention, a link, or an image.
"""

import json
import os
import unittest

from tests import test_engine_run_review as fixture

MODEL_TEXT = "![x](https://example.com/p.png)"
OPENING = f"**Mode:** {MODEL_TEXT}\nScope: app.py.\nUnseen: callers.\n"
HOOKS = (
    "def validate_reply(payload, response, envelope):\n"
    f"    return ['rule {MODEL_TEXT}'] if payload['verdict'] == 'APPROVE' else []\n\n"
    "def required_verdict(payload, envelope):\n"
    "    return 'NEEDS-HUMAN'\n"
)


class ReasonTextTest(unittest.TestCase):
    """The narration fallback writes engine text only into the reason."""

    tearDown = fixture.RunReviewTest.tearDown
    script = fixture.RunReviewTest.script
    options = fixture.RunReviewTest.options
    prompts = fixture.RunReviewTest.prompts

    def setUp(self):
        # Hosts without bubblewrap fall back to the plain child. CI sets 1 and keeps the sandbox required.
        if "PERSONAS_REQUIRE_SANDBOX" not in os.environ:
            os.environ["PERSONAS_REQUIRE_SANDBOX"] = "0"
            self.addCleanup(os.environ.pop, "PERSONAS_REQUIRE_SANDBOX", None)
        fixture.RunReviewTest.setUp(self)

    def persona_file(self, name: str):
        """Return the path of one file of the fixture persona."""
        return self.root / "reviewers" / "euler" / name

    def test_mode_token_stays_out(self):
        manifest = json.loads(self.persona_file("reviewer.json").read_text(encoding="utf-8"))
        manifest["modes"]["quality"]["require_coverage"] = True
        self.persona_file("reviewer.json").write_text(json.dumps(manifest), encoding="utf-8")
        reply = OPENING + fixture._reply("APPROVE").replace("Mode: PR\n", "")
        self.script(reply, reply)
        result = fixture.run_review.run_mode(self.options())
        self.assertEqual(result["verdict"], "NEEDS-HUMAN")
        self.assertIn("coverage", result["reasons"][0])
        self.assertNotIn("example.com", " ".join(result["reasons"]))
        # The comment fences the chunk report, so the reply stays readable there.
        self.assertIn(MODEL_TEXT, result["chunk_results"][0]["report"])

    def test_persona_problem_stays_out(self):
        self.persona_file("review_hooks.py").write_text(HOOKS, encoding="utf-8")
        reply = "Reviewed every changed file.\n" + fixture._reply("APPROVE")
        self.script(reply, reply)
        result = fixture.run_review.run_mode(self.options())
        self.assertEqual(result["verdict"], "NEEDS-HUMAN")
        self.assertIn("process narration after one retry", result["reasons"][0])
        self.assertNotIn("example.com", " ".join(result["reasons"]))

    def test_line_numbers_reach_reason(self):
        reason = fixture.run_review.narration_reason("process narration appears on report line(s): 3, 7")
        self.assertTrue(reason.endswith("report line(s) 3, 7"), reason)

    def test_unknown_problem_gets_template(self):
        reason = fixture.run_review.narration_reason(f"process narration appears on {MODEL_TEXT}")
        self.assertNotIn("example.com", reason)
        self.assertTrue(reason.startswith("process narration after one retry"))


if __name__ == "__main__":
    unittest.main()
