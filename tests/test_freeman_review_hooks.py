"""Test reviewers/freeman/review_hooks.py: the prescan context and the reply rules.

The end-to-end test runs engine/run_review.py with the committed Freeman
persona against a real git repository in the build stage.
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ENGINE_DIR = REPO_ROOT / "engine"
PERSONA_DIR = REPO_ROOT / "reviewers" / "freeman"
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
OPTIONS = {"critical_flows": "", "test_layout": "", "include_advisory": False}
EMPTY_TEST = "def test_fee():\n    compute()\n"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ENGINE_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


persona_hooks = _load("persona_hooks")
run_review = _load("run_review")
hooks = persona_hooks.load_review_hooks(PERSONA_DIR)


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True, env=GIT_ENV
    ).stdout.strip()


def _patch(path: str, text: str) -> str:
    lines = text.splitlines()
    body = "".join(f"+{line}\n" for line in lines)
    return f"--- /dev/null\n+++ b/{path}\n@@ -0,0 +1,{len(lines)} @@\n{body}"


def _finding(**changes) -> dict:
    finding = {
        "severity": "HIGH",
        "class": "T1.2",
        "check": "T1.2",
        "file": "tests/test_fee.py",
        "line": 1,
        "title": "Test body holds no assertion",
        "consequence": "A wrong fee passes the suite.",
    }
    finding.update(changes)
    return finding


def _envelope(include_advisory: bool = False) -> dict:
    return {"TRUSTED_CONTEXT": {"persona": "freeman", "options": {**OPTIONS, "include_advisory": include_advisory}}}


class CaseContextTest(unittest.TestCase):
    """case_context returns the engine hook contract."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.tree = Path(self.temp.name)
        (self.tree / "tests").mkdir()
        (self.tree / "tests" / "test_fee.py").write_text(EMPTY_TEST, encoding="utf-8")

    def result(self, options: dict | None = None) -> dict:
        changed = ["tests/test_fee.py"]
        patches = {"tests/test_fee.py": _patch("tests/test_fee.py", EMPTY_TEST)}
        return hooks.case_context(self.tree, changed, patches, options or dict(OPTIONS))

    def test_result_passes_engine_contract(self):
        result = self.result()
        self.assertIs(persona_hooks.check_context_result(result, ["tests/test_fee.py"]), result)
        self.assertEqual(set(result["context"]), {"prescan", "test_layers", "test_index"})

    def test_result_is_json_serializable(self):
        self.assertEqual(json.loads(json.dumps(self.result())), self.result())

    def test_bad_layout_fails_before_scan(self):
        with self.assertRaisesRegex(ValueError, "test_layout"):
            self.result({**OPTIONS, "test_layout": "smoke=tests/*"})

    def test_freeman_defines_no_forced_verdict(self):
        self.assertFalse(hasattr(hooks, "forced_verdict"))


class ValidateReplyTest(unittest.TestCase):
    """validate_reply applies the check, cap, advisory, and consequence rules."""

    def problems(self, findings: list, mode: str = "PR", include_advisory: bool = False) -> list[str]:
        payload = {"mode": mode, "verdict": "BLOCK", "findings": findings}
        return hooks.validate_reply(payload, "", _envelope(include_advisory))

    def test_valid_finding_passes(self):
        self.assertEqual(self.problems([_finding()]), [])

    def test_unknown_check_fails(self):
        problems = self.problems([_finding(check="T1.2z")])
        self.assertTrue(any("T1.2z" in item for item in problems), problems)

    def test_check_class_mismatch_fails(self):
        problems = self.problems([_finding(check="T1.1a")])
        self.assertTrue(any("class" in item for item in problems), problems)

    def test_capped_class_rejects_high(self):
        problems = self.problems([_finding(severity="HIGH", **{"class": "T7.6"}, check="T7.6b")])
        self.assertTrue(any("MEDIUM" in item for item in problems), problems)

    def test_capped_check_rejects_medium(self):
        problems = self.problems([_finding(severity="MEDIUM", **{"class": "T1.1"}, check="T1.1h")])
        self.assertTrue(any("LOW" in item for item in problems), problems)

    def test_advisory_check_rejects_medium(self):
        finding = _finding(severity="MEDIUM", **{"class": "T7.2"}, check="T7.2b")
        problems = self.problems([finding], include_advisory=True)
        self.assertTrue(any("LOW" in item for item in problems), problems)

    def test_advisory_needs_include_option(self):
        finding = _finding(severity="LOW", **{"class": "T7.2"}, check="T7.2b")
        problems = self.problems([finding])
        self.assertTrue(any("include_advisory" in item for item in problems), problems)
        self.assertEqual(self.problems([finding], include_advisory=True), [])

    def test_local_mode_allows_advisory(self):
        finding = _finding(severity="LOW", **{"class": "T7.2"}, check="T7.2b")
        self.assertEqual(self.problems([finding], mode="File"), [])

    def test_empty_consequence_fails(self):
        problems = self.problems([_finding(consequence=" ")])
        self.assertTrue(any("consequence" in item for item in problems), problems)

    def test_missing_findings_list_fails(self):
        problems = hooks.validate_reply({"mode": "PR", "verdict": "APPROVE"}, "", _envelope())
        self.assertTrue(any("findings" in item for item in problems), problems)


class EngineRunTest(unittest.TestCase):
    """engine/run_review.py builds a Freeman case with the hook context."""

    def setUp(self):
        # Hosts without bubblewrap fall back to the plain child. CI sets 1 and keeps the sandbox required.
        if "PERSONAS_REQUIRE_SANDBOX" not in os.environ:
            os.environ["PERSONAS_REQUIRE_SANDBOX"] = "0"
            self.addCleanup(os.environ.pop, "PERSONAS_REQUIRE_SANDBOX", None)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base_dir = Path(self.temp.name)
        self.repo = base_dir / "repo"
        self.repo.mkdir()
        _git(self.repo, "init", "-q", "-b", "main")
        _git(self.repo, "config", "maintenance.auto", "false")
        (self.repo / "keep.txt").write_text("base\n", encoding="utf-8")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-q", "-m", "base")
        self.base = _git(self.repo, "rev-parse", "HEAD")
        (self.repo / "tests").mkdir()
        (self.repo / "tests" / "test_fee.py").write_text(EMPTY_TEST, encoding="utf-8")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-q", "-m", "head")
        self.head = _git(self.repo, "rev-parse", "HEAD")
        self.out = base_dir / "out"

    def test_build_writes_hook_context(self):
        options = run_review.RunOptions(
            root=REPO_ROOT,
            persona="freeman",
            mode="tests",
            repo=self.repo,
            base=self.base,
            head=self.head,
            pr_number=3,
            out_dir=self.out,
            title="Title",
            body="Body",
            requested_caps={},
            stage="build",
        )
        run_review.run_mode(options)
        context = json.loads((self.out / "case" / "case_context.json").read_text(encoding="utf-8"))
        self.assertEqual(set(context), {"prescan", "test_layers", "test_index"})
        self.assertEqual([item["check"] for item in context["prescan"]], ["T1.2"])


if __name__ == "__main__":
    unittest.main()
