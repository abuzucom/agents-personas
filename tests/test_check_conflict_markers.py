"""Test scripts/check_conflict_markers.py through check_content and the CLI.

The marker strings are built from repeated characters. A literal marker in
this file would trip the repository's own conflict-marker scan.
"""

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPOSITORY_ROOT / "scripts" / "check_conflict_markers.py"


def _load():
    """Load the checker without registering it in sys.modules or sys.path."""
    spec = importlib.util.spec_from_file_location("check_conflict_markers_under_test", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check_conflict_markers = _load()
MARKER_WIDTH = 7
WIDE_MARKER_WIDTH = 9
OPENER = "<" * MARKER_WIDTH
BASE = "|" * MARKER_WIDTH
SEPARATOR = "=" * MARKER_WIDTH
CLOSER = ">" * MARKER_WIDTH
CLI_TIMEOUT_SECONDS = 60
GIT_ENVIRONMENT = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
}


def _block(width: int = MARKER_WIDTH) -> str:
    """Return one balanced two-way conflict block of the given marker width."""
    return f"{'<' * width} HEAD\nours\n{'=' * width}\ntheirs\n{'>' * width} branch\n"


class CheckContentTest(unittest.TestCase):
    """check_content reports conflict blocks, orphan markers, and clean text."""

    def test_clean_text_has_no_violations(self):
        self.assertEqual(check_conflict_markers.check_content("value = 1\n", "app.py"), [])

    def test_balanced_block_is_reported(self):
        violations = check_conflict_markers.check_content(f"start\n{_block()}", "app.py")
        self.assertTrue(violations)
        self.assertTrue(all(violation.startswith("app.py:") for violation in violations))

    def test_diff3_block_is_reported(self):
        text = f"{OPENER} HEAD\nours\n{BASE} base\nold\n{SEPARATOR}\ntheirs\n{CLOSER} branch\n"
        self.assertTrue(check_conflict_markers.check_content(text, "app.py"))

    def test_unclosed_opener_is_reported(self):
        violations = check_conflict_markers.check_content(f"{OPENER} HEAD\nours\n", "app.py")
        self.assertIn("app.py:1: unclosed conflict marker opener", violations)

    def test_orphan_separator_is_reported(self):
        self.assertTrue(check_conflict_markers.check_content(f"\n{SEPARATOR}\n", "app.py"))

    def test_markdown_setext_heading_allowed(self):
        self.assertEqual(check_conflict_markers.check_content(f"Title\n{SEPARATOR}\n", "notes.md"), [])

    def test_configured_wide_block_reported(self):
        text = _block(WIDE_MARKER_WIDTH)
        self.assertTrue(check_conflict_markers.check_content(text, "app.py", WIDE_MARKER_WIDTH))

    def test_violation_count_is_capped(self):
        text = "".join(f"\n{SEPARATOR}\n" for _ in range(check_conflict_markers.MAX_VIOLATIONS + 5))
        violations = check_conflict_markers.check_content(text, "app.py")
        self.assertEqual(len(violations), check_conflict_markers.MAX_VIOLATIONS + 1)
        self.assertIn("reached violation limit", violations[-1])


def _git(repository: Path, *arguments: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repository), *arguments],
        capture_output=True,
        text=True,
        check=True,
        env=GIT_ENVIRONMENT,
        timeout=CLI_TIMEOUT_SECONDS,
    )
    return completed.stdout.strip()


class CliExecutionTest(unittest.TestCase):
    """main scans tracked files, staged blobs, and explicit paths, and fails closed."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repository = Path(temporary.name) / "repository"
        self.repository.mkdir()
        _git(self.repository, "init", "-q", "-b", "main")
        (self.repository / "clean.py").write_text("value = 1\n", encoding="utf-8")
        _git(self.repository, "add", ".")
        _git(self.repository, "commit", "-q", "-m", "base")

    def run_checker(self, *arguments: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPT_PATH), *arguments],
            cwd=self.repository,
            capture_output=True,
            text=True,
            check=False,
            env=GIT_ENVIRONMENT,
            timeout=CLI_TIMEOUT_SECONDS,
        )

    def test_clean_repository_exits_zero(self):
        completed = self.run_checker("--all")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stderr, "")

    def test_default_mode_scans_tracked_files(self):
        (self.repository / "clean.py").write_text(_block(), encoding="utf-8")
        completed = self.run_checker()
        self.assertEqual(completed.returncode, 1)
        self.assertIn("clean.py", completed.stderr)

    def test_untracked_file_is_not_scanned(self):
        (self.repository / "untracked.py").write_text(_block(), encoding="utf-8")
        completed = self.run_checker("--all")
        self.assertEqual(completed.returncode, 0, completed.stderr)

    def test_explicit_file_is_scanned(self):
        (self.repository / "untracked.py").write_text(_block(), encoding="utf-8")
        completed = self.run_checker("untracked.py")
        self.assertEqual(completed.returncode, 1)
        self.assertIn("untracked.py", completed.stderr)

    def test_staged_blob_is_scanned(self):
        target = self.repository / "clean.py"
        target.write_text(_block(), encoding="utf-8")
        _git(self.repository, "add", "clean.py")
        target.write_text("value = 2\n", encoding="utf-8")
        completed = self.run_checker("--staged")
        self.assertEqual(completed.returncode, 1)
        self.assertIn("clean.py", completed.stderr)

    def test_clean_staged_index_exits_zero(self):
        (self.repository / "clean.py").write_text(_block(), encoding="utf-8")
        completed = self.run_checker("--staged")
        self.assertEqual(completed.returncode, 0, completed.stderr)


class GitOptionSupportTest(unittest.TestCase):
    """The --repo and --tree mode scans one commit and validates its arguments."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repository = Path(temporary.name) / "repository"
        self.repository.mkdir()
        _git(self.repository, "init", "-q", "-b", "main")
        (self.repository / "clean.py").write_text("value = 1\n", encoding="utf-8")
        _git(self.repository, "add", ".")
        _git(self.repository, "commit", "-q", "-m", "clean")
        self.clean_commit = _git(self.repository, "rev-parse", "HEAD")
        (self.repository / "conflicted.py").write_text(_block(), encoding="utf-8")
        _git(self.repository, "add", ".")
        _git(self.repository, "commit", "-q", "-m", "conflicted")
        self.conflicted_commit = _git(self.repository, "rev-parse", "HEAD")
        (self.repository / "conflicted.py").write_text("value = 2\n", encoding="utf-8")
        self.outside = Path(temporary.name)

    def run_checker(self, *arguments: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPT_PATH), *arguments],
            cwd=self.outside,
            capture_output=True,
            text=True,
            check=False,
            env=GIT_ENVIRONMENT,
            timeout=CLI_TIMEOUT_SECONDS,
        )

    def test_tree_mode_reports_commit_marker(self):
        completed = self.run_checker("--repo", str(self.repository), "--tree", self.conflicted_commit)
        self.assertEqual(completed.returncode, 1)
        self.assertIn("conflicted.py", completed.stderr)

    def test_tree_mode_clean_commit_passes(self):
        completed = self.run_checker("--repo", str(self.repository), "--tree", self.clean_commit)
        self.assertEqual(completed.returncode, 0, completed.stderr)

    def test_tree_without_repo_fails(self):
        completed = self.run_checker("--tree", self.clean_commit)
        self.assertEqual(completed.returncode, 1)
        self.assertIn("--tree and --repo must be supplied together", completed.stderr)

    def test_tree_with_staged_fails(self):
        completed = self.run_checker("--repo", str(self.repository), "--tree", self.clean_commit, "--staged")
        self.assertEqual(completed.returncode, 1)
        self.assertIn("does not accept other modes", completed.stderr)

    def test_repeated_tree_option_fails(self):
        completed = self.run_checker(
            "--repo", str(self.repository), "--tree", self.clean_commit, "--tree", self.clean_commit
        )
        self.assertEqual(completed.returncode, 1)
        self.assertIn("may be supplied only once", completed.stderr)

    def test_missing_option_value_fails(self):
        completed = self.run_checker("--repo")
        self.assertEqual(completed.returncode, 1)
        self.assertIn("--repo requires a value", completed.stderr)

    def test_invalid_object_id_fails(self):
        completed = self.run_checker("--repo", str(self.repository), "--tree", "not-an-object")
        self.assertEqual(completed.returncode, 1)
        self.assertIn("error:", completed.stderr)


if __name__ == "__main__":
    unittest.main()
