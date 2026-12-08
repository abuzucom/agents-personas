"""Test repeated finding removal. Every persona reply reaches the comment without a repeated finding.

A review model can loop and print one finding block many times. The shared
engine keeps the first copy of each finding block and each VERDICT_JSON
finding entry and drops every later copy. No persona opts in or out.
"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import engine_loader

ENGINE_DIR = engine_loader.REPO_ROOT / "engine"

with engine_loader.isolated_imports():
    validator = engine_loader.load_module("check_review_response", ENGINE_DIR / "check_review_response.py")
    run_review = engine_loader.load_module("run_review", ENGINE_DIR / "run_review.py")

FIRST_BLOCK = (
    "[MEDIUM] app.py:1 - The list split has no case for a substitution\n"
    "  What: no test supplies a list part that holds a substitution.\n"
    "  Why it matters: a regression runs a second command unseen.\n"
    "  Fix: add one case with a substitution in the second part."
)
SECOND_BLOCK = (
    "[MEDIUM] app.py:1 - The list split has no case for an empty part\n"
    "  What: no test supplies a list with an empty middle part.\n"
    "  Why it matters: a regression drops empty parts before judging.\n"
    "  Fix: add one case with an empty middle part."
)
FIRST_FINDING = {
    "severity": "MEDIUM",
    "file": "app.py",
    "line": 1,
    "title": "The list split has no case for a substitution",
}
SECOND_FINDING = {
    "severity": "MEDIUM",
    "file": "app.py",
    "line": 1,
    "title": "The list split has no case for an empty part",
}
SEVERITY_RULES = {"severities": ["CRITICAL", "HIGH", "MEDIUM", "LOW"]}
FIRST_ENTRY_JSON = (
    '{"severity": "MEDIUM", "file": "app.py", "line": 1, "title": "The list split has no case for a substitution"}'
)
SECOND_ENTRY_JSON = (
    '{"severity": "MEDIUM", "file": "app.py", "line": 1, "title": "The list split has no case for an empty part"}'
)
KEPT_FIRST_BLOCK_TEXT = (
    "[MEDIUM] app.py:1 - The list split has no case for a substitution\n"
    "  What: no test supplies a list part that holds a substitution.\n"
    "  Why it matters: a regression runs a second command unseen.\n"
    "  Fix: add one case with a substitution in the second part.\n"
)
KEPT_SECOND_BLOCK_TEXT = (
    "[MEDIUM] app.py:1 - The list split has no case for an empty part\n"
    "  What: no test supplies a list with an empty middle part.\n"
    "  Why it matters: a regression drops empty parts before judging.\n"
    "  Fix: add one case with an empty middle part.\n"
)
VERDICT_TEXT = "VERDICT: NEEDS-HUMAN - findings\n"
MANIFEST = {
    "persona": "sample",
    "function": "tests",
    "modes": {"tests": {"prompt": "AUDIT.md", "review": True, "default": True}},
}
ADAPTER_SOURCE = "import sys\nsys.stdout.write(open(sys.argv[0].replace('fake.py', 'reply.txt')).read())\n"
GIT_ENV = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
}


def _reply(blocks: list[str], findings: list[dict]) -> str:
    """Return a NEEDS-HUMAN reply that holds blocks and the matching VERDICT_JSON findings."""
    payload = {"mode": "PR", "verdict": "NEEDS-HUMAN", "findings": findings}
    report = "\n\n".join(["Findings:", *blocks])
    return "\n".join([report, "", "VERDICT: NEEDS-HUMAN - findings", "VERDICT_JSON: " + json.dumps(payload)]) + "\n"


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True, env=GIT_ENV)
    return result.stdout.strip()


class RemoveRepeatedFindingsTest(unittest.TestCase):
    """The shared helper keeps the first copy of each finding block and entry."""

    def test_repeated_block_kept_once(self):
        repeated = _reply([FIRST_BLOCK, SECOND_BLOCK, SECOND_BLOCK, SECOND_BLOCK], [FIRST_FINDING, SECOND_FINDING])
        cleaned = validator.remove_repeated_findings(repeated, SEVERITY_RULES)
        self.assertEqual(cleaned.count(SECOND_BLOCK), 1)
        expected = (
            "Findings:\n\n"
            + KEPT_FIRST_BLOCK_TEXT
            + "\n"
            + KEPT_SECOND_BLOCK_TEXT
            + "\n"
            + VERDICT_TEXT
            + 'VERDICT_JSON: {"mode": "PR", "verdict": "NEEDS-HUMAN", "findings": ['
            + FIRST_ENTRY_JSON
            + ", "
            + SECOND_ENTRY_JSON
            + "]}\n"
        )
        self.assertEqual(cleaned, expected)

    def test_repeated_entry_kept_once(self):
        repeated = _reply([FIRST_BLOCK, SECOND_BLOCK], [FIRST_FINDING, SECOND_FINDING, SECOND_FINDING, FIRST_FINDING])
        cleaned = validator.remove_repeated_findings(repeated, SEVERITY_RULES)
        json_lines = [line for line in cleaned.split("\n") if line.startswith("VERDICT_JSON: ")]
        self.assertEqual(len(json_lines), 1)
        self.assertEqual(json_lines[0].count(FIRST_ENTRY_JSON), 1)
        self.assertEqual(json_lines[0].count(SECOND_ENTRY_JSON), 1)
        self.assertLess(json_lines[0].index(FIRST_ENTRY_JSON), json_lines[0].index(SECOND_ENTRY_JSON))
        cleaned_payload = json.loads(json_lines[0][len("VERDICT_JSON: ") :])
        self.assertEqual(cleaned_payload["findings"], [FIRST_FINDING, SECOND_FINDING])
        _verdict, payload = validator.validate_response(cleaned, "PR", SEVERITY_RULES)
        self.assertEqual(payload["findings"], [FIRST_FINDING, SECOND_FINDING])

    def test_distinct_blocks_stay_unchanged(self):
        reply = _reply([FIRST_BLOCK, SECOND_BLOCK], [FIRST_FINDING, SECOND_FINDING])
        self.assertEqual(validator.remove_repeated_findings(reply, SEVERITY_RULES), reply)

    def test_whitespace_variant_counts_as_repeat(self):
        variant = "\n".join(line + "  " for line in SECOND_BLOCK.split("\n"))
        repeated = _reply([SECOND_BLOCK, variant], [SECOND_FINDING])
        expected = (
            "Findings:\n\n"
            + KEPT_SECOND_BLOCK_TEXT
            + "\n"
            + VERDICT_TEXT
            + 'VERDICT_JSON: {"mode": "PR", "verdict": "NEEDS-HUMAN", "findings": ['
            + SECOND_ENTRY_JSON
            + "]}\n"
        )
        self.assertEqual(validator.remove_repeated_findings(repeated, SEVERITY_RULES), expected)

    def test_reply_without_verdict_deduplicated(self):
        truncated = "\n\n".join([SECOND_BLOCK, SECOND_BLOCK, SECOND_BLOCK, "[MEDIUM] app.py:1 - The list split has"])
        cleaned = validator.remove_repeated_findings(truncated, SEVERITY_RULES)
        expected = KEPT_SECOND_BLOCK_TEXT + "\n[MEDIUM] app.py:1 - The list split has"
        self.assertEqual(cleaned, expected)
        self.assertEqual(cleaned.count("[MEDIUM] app.py:1 - The list split has no case for an empty part"), 1)


class EngineRunTest(unittest.TestCase):
    """A full run records one copy of each repeated finding in result.json."""

    def setUp(self):
        if "PERSONAS_REQUIRE_SANDBOX" not in os.environ:
            environment = mock.patch.dict(os.environ, {"PERSONAS_REQUIRE_SANDBOX": "0"})
            environment.start()
            self.addCleanup(environment.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base_dir = Path(temp.name)
        self.root = base_dir / "root"
        persona_dir = self.root / "reviewers" / "sample"
        persona_dir.mkdir(parents=True)
        (persona_dir / "AUDIT.md").write_text("prompt\n", encoding="ascii")
        (persona_dir / "reviewer.json").write_text(json.dumps(MANIFEST), encoding="utf-8")
        self.repo = base_dir / "repo"
        self.repo.mkdir()
        _git(self.repo, "init", "-q", "-b", "main")
        _git(self.repo, "config", "maintenance.auto", "false")
        (self.repo / "keep.txt").write_text("base\n", encoding="utf-8")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-q", "-m", "base")
        self.base = _git(self.repo, "rev-parse", "HEAD")
        (self.repo / "app.py").write_text("value = 1\n", encoding="utf-8")
        adapter = self.repo / "adapter"
        adapter.mkdir()
        (adapter / "fake.py").write_text(ADAPTER_SOURCE, encoding="utf-8")
        reply = _reply([FIRST_BLOCK, SECOND_BLOCK, SECOND_BLOCK], [FIRST_FINDING, SECOND_FINDING, SECOND_FINDING])
        (adapter / "reply.txt").write_text(reply, encoding="utf-8")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-q", "-m", "head")
        self.head = _git(self.repo, "rev-parse", "HEAD")
        self.out = base_dir / "out"

    def run_mode(self) -> dict:
        options = run_review.RunOptions(
            root=self.root,
            persona="sample",
            mode="tests",
            repo=self.repo,
            base=self.base,
            head=self.head,
            pr_number=3,
            out_dir=self.out,
            title="Title",
            body="Body",
            requested_caps={},
            model_call_command="python adapter/fake.py",
        )
        return run_review.run_mode(options)

    def test_run_result_without_repeats(self):
        result = self.run_mode()
        self.assertEqual(result["findings"], [FIRST_FINDING, SECOND_FINDING])
        self.assertEqual([report.count(SECOND_BLOCK) for report in result["reports"]], [1])
        self.assertEqual([report.count(FIRST_BLOCK) for report in result["reports"]], [1])
        expected_report = (
            "Findings:\n\n"
            + KEPT_FIRST_BLOCK_TEXT
            + "\n"
            + KEPT_SECOND_BLOCK_TEXT
            + "\n"
            + VERDICT_TEXT
            + 'VERDICT_JSON: {"mode": "PR", "verdict": "NEEDS-HUMAN", "findings": ['
            + FIRST_ENTRY_JSON
            + ", "
            + SECOND_ENTRY_JSON
            + "]}\n"
        )
        self.assertEqual(result["reports"], [expected_report])
        self.assertEqual(result["chunk_results"][0]["report"], expected_report)
        self.assertIn(
            "The engine removed 1 repeated finding block(s) from the model replies before validation.",
            result["notes"],
        )


if __name__ == "__main__":
    unittest.main()
