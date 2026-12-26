"""Test the review engine on SHA-256 git repositories.

A SHA-256 repository names each object with 64 hexadecimal characters. A
SHA-1 repository uses 40. The builder accepts only a full object ID in the
format of the repository it reads. A name of the other length can resolve
only as a branch or tag there.
"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests import engine_loader, git_object_formats

ENGINE_DIR = Path(__file__).resolve().parent.parent / "engine"
SHA1_HEX_LENGTH = 40
SHA256_HEX_LENGTH = 64
BASE_PREFIX = "Base:"
HEAD_FILE = "app.py"
HEAD_TEXT = "value = 1\n"

with engine_loader.isolated_imports():
    builder = engine_loader.load_module("build_pr_case", ENGINE_DIR / "build_pr_case.py")
    output = engine_loader.load_module("review_output", ENGINE_DIR / "review_output.py")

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


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True, env=GIT_ENV)
    return result.stdout.strip()


class RepositoryFixture(unittest.TestCase):
    """Create a base commit and a head commit in a repository of one object format."""

    object_format = "sha256"

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name) / "repo"
        self.out = Path(self.temp.name) / "out"
        self.repo.mkdir()
        git_object_formats.init_repository(self.repo, self.object_format, GIT_ENV)
        _git(self.repo, "config", "maintenance.auto", "false")
        self.base = self.commit("keep.txt", "base\n")
        self.head = self.commit(HEAD_FILE, HEAD_TEXT)

    def commit(self, name: str, text: str) -> str:
        """Commit one file and return the new commit ID."""
        (self.repo / name).write_text(text, encoding="utf-8")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-q", "-m", name)
        return _git(self.repo, "rev-parse", "HEAD")

    def build(self, **overrides) -> dict:
        values = {
            "repo": self.repo,
            "base": self.base,
            "head": self.head,
            "out_dir": self.out,
            "persona": "euler",
            "mode": "quality",
            "title": "Title",
            "body": "Body",
            "pr_number": 9,
            "max_chunks": 20,
            "max_envelope_bytes": 200_000,
        }
        values.update(overrides)
        builder.build(builder.BuildOptions(**values))
        return json.loads((self.out / "manifest.json").read_text(encoding="utf-8"))


class Sha256RepositoryTest(RepositoryFixture):
    """build() reads a SHA-256 repository through its 64-character object IDs."""

    def test_manifest_records_sha256_revisions(self):
        manifest = self.build()
        self.assertEqual(len(self.head), SHA256_HEX_LENGTH)
        self.assertEqual((manifest["base_sha"], manifest["head_sha"]), (self.base, self.head))

    def test_envelope_holds_changed_file(self):
        manifest = self.build()
        self.assertEqual([chunk["files"] for chunk in manifest["chunks"]], [[HEAD_FILE]])

    def test_head_tree_extracts_files(self):
        target = Path(self.temp.name) / "tree"
        target.mkdir()
        self.assertEqual(builder.extract_head(self.repo, self.head, target), [])
        self.assertEqual((target / HEAD_FILE).read_text(encoding="utf-8"), HEAD_TEXT)

    def test_sha1_length_revision_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "sha256 repository"):
            self.build(base="a" * SHA1_HEX_LENGTH)


class Sha1RepositoryTest(RepositoryFixture):
    """build() keeps a 64-character name out of a SHA-1 repository."""

    object_format = "sha1"

    def test_sha256_length_revision_is_rejected(self):
        self.assertEqual(len(self.head), SHA1_HEX_LENGTH)
        with self.assertRaisesRegex(ValueError, "sha1 repository"):
            self.build(head="a" * SHA256_HEX_LENGTH)


def _result(base_sha: str) -> dict:
    return {
        "persona": "euler",
        "mode": "quality",
        "head_sha": "a" * SHA256_HEX_LENGTH,
        "base_sha": base_sha,
        "verdict": "BLOCK",
        "chunks": 1,
    }


def _base_lines(base_sha: str) -> list[str]:
    return [line for line in output.summary(_result(base_sha)).splitlines() if line.startswith(BASE_PREFIX)]


class SummaryBaseTest(unittest.TestCase):
    """The check summary carries a full SHA-256 base and no other 64-character text."""

    def test_summary_includes_sha256_base(self):
        base = "b" * SHA256_HEX_LENGTH
        self.assertEqual(_base_lines(base), [f"{BASE_PREFIX} {base}"])

    def test_summary_omits_short_sha256_base(self):
        self.assertEqual(_base_lines("b" * (SHA256_HEX_LENGTH - 1)), [])

    def test_summary_omits_uppercase_sha256_base(self):
        self.assertEqual(_base_lines("B" * SHA256_HEX_LENGTH), [])


if __name__ == "__main__":
    unittest.main()
