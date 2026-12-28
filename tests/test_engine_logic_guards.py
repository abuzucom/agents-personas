"""Test engine paths that once assumed a state the code never checked."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import engine_loader
from tests import test_engine_run_review as fixture
from tests import test_engine_verdict_raise as raise_fixture

run_review = fixture.run_review
validator = run_review.check_review_response
with engine_loader.isolated_imports():
    review_output = engine_loader.load_module("review_output", fixture.ENGINE_DIR / "review_output.py")
    sandbox = engine_loader.load_module("sandbox", fixture.ENGINE_DIR / "sandbox.py")

FINDING = raise_fixture.FINDING
MISCASED_NOTE = (
    "Mode: PR\n[HIGH] app.py:1 - Title\n  fix: none\nVERDICT: APPROVE\n"
    'VERDICT_JSON: {"mode": "PR", "verdict": "APPROVE", "findings": [{"file": "app.py", "line": 1}]}\n'
)
CRASHING_HOOK = """def validate_reply(payload, response, envelope):
    raise ValueError("hook defect")
"""
NARRATION_FLAG_HOOK = """def validate_reply(payload, response, envelope):
    return [] if envelope.get("allow_narration") is True else ["narration rule"]
"""


class PersonaRunCase(unittest.TestCase):
    """Run the scripted euler fixture with one replaced hook file."""

    script = fixture.RunReviewTest.script
    options = fixture.RunReviewTest.options

    def setUp(self):
        # Hosts without bubblewrap fall back to the plain child. CI sets 1 and keeps the sandbox required.
        if "PERSONAS_REQUIRE_SANDBOX" not in os.environ:
            os.environ["PERSONAS_REQUIRE_SANDBOX"] = "0"
            self.addCleanup(os.environ.pop, "PERSONAS_REQUIRE_SANDBOX", None)
        fixture.RunReviewTest.setUp(self)

    def write_hooks(self, source: str) -> None:
        (self.root / "reviewers" / "euler" / "review_hooks.py").write_text(source, encoding="utf-8")


class NoteRepairTest(PersonaRunCase):
    """A note block is removable whatever the case of its field labels."""

    def test_miscased_note_removed(self):
        removal = validator.remove_note_findings_counted(MISCASED_NOTE)
        self.assertEqual((removal.blocks_removed, removal.entries_removed), (1, 1))
        self.assertNotIn("Title", removal.response)

    def test_dotless_note_label_removed(self):
        removal = validator.remove_note_findings_counted(MISCASED_NOTE.replace("fix:", "f\u0131x:"))
        self.assertEqual(removal.blocks_removed, 1)

    def test_miscased_note_yields_verdict(self):
        self.script(MISCASED_NOTE, MISCASED_NOTE)
        result = run_review.run_mode(self.options())
        self.assertEqual((result["verdict"], result["findings"]), ("APPROVE", []))


class NarratedTierTest(PersonaRunCase):
    """A narrating retry below the tier minimum keeps its findings for a person."""

    def test_narrated_mild_verdict_keeps_findings(self):
        self.write_hooks(raise_fixture.HOOKS_SOURCE)
        narrated = "Reviewed every changed file.\n" + raise_fixture.MILD
        self.script(narrated, narrated)
        result = run_review.run_mode(self.options())
        self.assertEqual((result["verdict"], result["findings"]), ("NEEDS-HUMAN", [FINDING]))
        self.assertEqual(result["chunk_results"][0]["report"], narrated)

    def test_fallback_tells_hook_narration(self):
        self.write_hooks(NARRATION_FLAG_HOOK)
        narrated = "Reviewed every changed file.\n" + raise_fixture.MILD
        self.script(narrated, narrated)
        result = run_review.run_mode(self.options())
        self.assertEqual((result["verdict"], result["findings"]), ("NEEDS-HUMAN", [FINDING]))


class ConfirmationReasonTest(unittest.TestCase):
    """The reason names a missing class only when the confirmation run blocked."""

    def reason(self, verdict: str, second: dict) -> str:
        first = run_review.ChunkResult("BLOCK", [FINDING], "r1", {})
        return run_review.confirm_block(first, run_review.ChunkResult(verdict, [second], "r2", {})).reason

    def test_repeated_class_reason_true(self):
        self.assertNotIn("without a repeated", self.reason("NEEDS-HUMAN", FINDING))

    def test_other_class_reason_kept(self):
        self.assertIn("without a repeated finding class", self.reason("BLOCK", {**FINDING, "class": "M1"}))


class FailureRecordTest(PersonaRunCase):
    """A failure keeps the replies rejected before it and claims nothing false."""

    def test_hook_crash_keeps_attempts(self):
        self.write_hooks(CRASHING_HOOK)
        self.script("no verdict here", fixture._reply("APPROVE"))
        with self.assertRaises(run_review.ReviewError) as caught:
            run_review.run_mode(self.options())
        self.assertEqual([item["reply"] for item in caught.exception.attempts], ["no verdict here"])

    def test_comment_claims_no_rejection(self):
        failure = {"persona": "p", "mode": "m", "head_sha": "a", "error": "model command failed", "attempts": []}
        body = review_output.failure_comment_body(failure)
        self.assertNotIn("rejected every reply", body)
        self.assertNotIn("reached the engine", body)


class ModeArgumentTest(PersonaRunCase):
    """One run takes exactly one mode name."""

    def test_inexact_mode_refused(self):
        for mode in ("", " quality", "quality,quality"):
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, "unknown mode"):
                run_review.run_mode(self.options(mode=mode))

    def test_case_builder_refuses_inexact_mode(self):
        command = [sys.executable, str(fixture.ENGINE_DIR / "build_pr_case.py"), "--root", str(self.root)]
        command += ["--persona", "euler", "--mode", "", "--repo", str(self.repo), "--base", self.base]
        command += ["--head", self.head, "--pr-number", "1", "--out-dir", str(self.out)]
        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(completed.returncode, 1)
        self.assertIn("error: unknown mode", completed.stderr)


class SmallGuardTest(unittest.TestCase):
    """Small helpers report bad input and never fall back to an unsafe value."""

    def test_list_option_type_reported(self):
        findings = run_review.reviewers.option_findings({"a": {"type": ["string"], "default": ""}})
        self.assertIn("type must be one of", findings[0])

    def test_sandbox_never_searches_path(self):
        with mock.patch.object(sandbox, "bwrap_path", return_value=None):
            command = sandbox.sandbox_command(["true"], Path.cwd(), [], [])
        self.assertEqual(command[0], sandbox.BWRAP_PATH)

    def test_adapter_receives_system_root(self):
        # os.environ holds upper-case names on Windows.
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "a.py").write_text(
                "import json, os\nprint(json.dumps(dict(os.environ)))\n", encoding="utf-8"
            )
            environment = {**os.environ, "SYSTEMROOT": os.environ.get("SYSTEMROOT", "root")}
            environment["MODEL_CALL_COMMAND"] = "python a.py"
            command = [sys.executable, str(fixture.ENGINE_DIR / "run_model_command.py")]
            completed = subprocess.run(
                command, cwd=directory, env=environment, capture_output=True, text=True, check=True
            )
        self.assertEqual(json.loads(completed.stdout).get("SYSTEMROOT"), environment["SYSTEMROOT"])


if __name__ == "__main__":
    unittest.main()
