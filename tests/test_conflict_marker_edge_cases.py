#!/usr/bin/env python3
"""Cover encodings, replace refs, sparse checkouts, and hostile paths.

The tests drive scripts/check_conflict_markers.py. The marker strings are
built from repeated characters. A literal marker in this file would trip the
repository's conflict marker scan.
"""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = ROOT / "scripts" / "check_conflict_markers.py"
MARKER_WIDTH = 7
TIMEOUT_SECONDS = 60
BLOCK = (f"{'<' * MARKER_WIDTH} HEAD\nleft\n{'=' * MARKER_WIDTH}\n"
         f"right\n{'>' * MARKER_WIDTH} branch\n")
NARROW_OPENER = "<" + " HEAD\n"
BLOCK_MESSAGE = "unresolved conflict block"
OPENER_MESSAGE = "sparse.txt:1: unclosed conflict marker opener"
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


def load_checker():
    """Load the checker without registering it in sys.modules."""
    spec = importlib.util.spec_from_file_location("conflict_checker_edge_cases", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


checker = load_checker()


class EncodedFileTest(unittest.TestCase):
    """A conflict block in a UTF-16 file is reported."""

    def check_bytes(self, content: bytes, **options) -> list:
        """Write the bytes to a file and return the violations."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        target = Path(temporary.name) / "encoded.txt"
        target.write_bytes(content)
        return checker.check_file(str(target), **options)

    def test_utf16_byte_order_marks(self):
        for mark, codec in ((b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be")):
            with self.subTest(codec=codec):
                violations = self.check_bytes(mark + BLOCK.encode(codec))
                self.assertEqual(len(violations), 1)
                self.assertIn(BLOCK_MESSAGE, violations[0])

    def test_utf16_encoding_hint(self):
        violations = self.check_bytes(BLOCK.encode("utf-16-le"), encoding_hint="UTF-16LE")
        self.assertEqual(len(violations), 1)
        self.assertIn(BLOCK_MESSAGE, violations[0])


class RepositoryCase(unittest.TestCase):
    """Give each test an empty Git repository."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repository = Path(temporary.name).resolve()
        self.run_git("init", "-q", "-b", "main")

    def run_git(self, *arguments: str, text: str = "") -> str:
        """Run one Git command in the repository and return its output."""
        result = subprocess.run(
            ["git", *arguments], cwd=self.repository, input=text, capture_output=True,
            text=True, check=True, env=GIT_ENVIRONMENT, timeout=TIMEOUT_SECONDS)
        return result.stdout.strip()

    def write_file(self, name: str, content: str) -> Path:
        """Write one file with LF line endings and return its path."""
        target = self.repository / name
        target.write_bytes(content.encode("utf-8"))
        return target

    def commit_all(self) -> str:
        """Commit every file and return the commit ID."""
        self.run_git("add", ".")
        self.run_git("commit", "-q", "-m", "test: add files")
        return self.run_git("rev-parse", "HEAD")

    def run_checker(self, *arguments: str) -> subprocess.CompletedProcess:
        """Run the checker command in the repository."""
        return subprocess.run(
            [sys.executable, str(SCRIPT_PATH), *arguments], cwd=self.repository,
            capture_output=True, text=True, check=False, env=GIT_ENVIRONMENT,
            timeout=TIMEOUT_SECONDS)


class ReplaceRefTest(RepositoryCase):
    """Git honors refs/replace by default. The checker reads the real blob."""

    def hide_blob(self, revision: str) -> None:
        """Point the blob of one revision at a clean replacement."""
        marked = self.run_git("rev-parse", revision)
        clean = self.run_git("hash-object", "-w", "--stdin", text="left\n")
        self.run_git("replace", "--force", marked, clean)
        self.assertEqual(self.run_git("cat-file", "blob", marked), "left")

    def test_staged_replacement_reported(self):
        self.write_file("merged.txt", BLOCK)
        self.run_git("add", "merged.txt")
        self.hide_blob(":merged.txt")
        result = self.run_checker("--staged")
        self.assertEqual(result.returncode, 1)
        self.assertIn(BLOCK_MESSAGE, result.stderr)

    def test_tree_replacement_reported(self):
        self.write_file("merged.txt", BLOCK)
        commit = self.commit_all()
        self.hide_blob("HEAD:merged.txt")
        result = self.run_checker("--repo", str(self.repository), "--tree", commit)
        self.assertEqual(result.returncode, 1)
        self.assertIn(BLOCK_MESSAGE, result.stderr)


class SparseCheckoutScanTest(RepositoryCase):
    """The scan covers content that a sparse checkout leaves out."""

    def test_absent_clean_entry_passes(self):
        target = self.write_file("sparse.txt", "clean content\n")
        self.commit_all()
        self.run_git("update-index", "--skip-worktree", "sparse.txt")
        target.unlink()
        result = self.run_checker("--all")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_present_entry_reads_worktree(self):
        self.write_file("present.txt", "clean content\n")
        self.commit_all()
        self.run_git("update-index", "--skip-worktree", "present.txt")
        self.write_file("present.txt", BLOCK)
        result = self.run_checker("--all")
        self.assertEqual(result.returncode, 1)
        self.assertIn(BLOCK_MESSAGE, result.stderr)

    def test_absent_entry_uses_attributes(self):
        target = self.write_file("sparse.txt", NARROW_OPENER)
        self.write_file("present.txt", "clean content\n")
        self.write_file(".gitattributes", "sparse.txt conflict-marker-size=1\n")
        self.commit_all()
        self.run_git("sparse-checkout", "init", "--no-cone")
        self.run_git("sparse-checkout", "set", "--no-cone", "/present.txt", "/.gitattributes")
        self.assertFalse(target.exists())
        result = self.run_checker("--all")
        self.assertEqual(result.returncode, 1)
        self.assertIn(OPENER_MESSAGE, result.stderr)


class HostilePathTest(unittest.TestCase):
    """Path spelling neither drops an attribute nor forges a diagnostic."""

    def test_backslash_path_keeps_attribute(self):
        # Windows returns backslashes from os.path.relpath. Git answers with
        # forward slashes on every platform.
        with tempfile.TemporaryDirectory() as root:
            given = os.path.join(root, "file.txt")
            answer = MagicMock(
                returncode=0, stderr=b"",
                stdout=b"nested/file.txt\x00conflict-marker-size\x001\x00")
            with patch.object(checker.os, "sep", "\\"), \
                 patch.object(checker.os, "altsep", None), \
                 patch.object(checker.os.path, "relpath", return_value="nested\\file.txt"), \
                 patch("subprocess.run", return_value=answer):
                attributes = checker.get_git_attributes([given], root)
        # The checker stores each result under the given and the relative path.
        for key in (given, "nested/file.txt"):
            with self.subTest(key=key):
                self.assertEqual(attributes[key].get("conflict-marker-size"), "1")

    def test_control_characters_are_escaped(self):
        hostile = "tests/evil\n[ok] clean\u202e\x1b[31m.py"
        violations = checker.check_content(BLOCK, hostile)
        self.assertTrue(violations)
        for line in violations:
            for character in ("\n", "\x1b", "\u202e"):
                self.assertNotIn(character, line)


if __name__ == "__main__":
    unittest.main()
