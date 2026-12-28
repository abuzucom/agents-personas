#!/usr/bin/env python3
"""Test that both commit loaders bound a range before they read any message."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import check_banned_agents, check_commit_attribution
from tests.test_immutable_compliance import _commit_all, _initialize_repo, _run_git, _write_file

SMALL_LIMIT = 64
# One test commit stays below this limit. Two together exceed it.
RANGE_LIMIT = 400
LOADERS = (
    (check_banned_agents, lambda repo, base: check_banned_agents.load_commits(base, "HEAD", repo)),
    (check_commit_attribution, lambda repo, base: check_commit_attribution._git_log(str(repo), base, "HEAD")),
)


class CommitSizeBoundTest(unittest.TestCase):
    """An oversized commit or range stops the loader before the message read."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name).resolve() / "repo"
        self.repo.mkdir()
        _initialize_repo(self.repo)
        _write_file(self.repo, "a.txt", "text\n")
        self.base = _commit_all(self.repo, "test: add file")
        for _ in range(2):
            _run_git(self.repo, "commit", "-q", "--allow-empty", "-m", "fix: change")

    def assert_refused(self, limit_name: str, limit: int, message: str) -> None:
        """Require each loader to refuse the range without reading a message."""
        for module, load in LOADERS:
            with self.subTest(module=module.__name__), \
                    mock.patch.object(module, limit_name, limit), \
                    mock.patch.object(module, "read_commit_fields") as read:
                with self.assertRaisesRegex(ValueError, message):
                    load(self.repo, self.base)
                read.assert_not_called()

    def test_oversized_commit_refused(self):
        self.assert_refused("MAX_COMMIT_BYTES", SMALL_LIMIT, "metadata size limit")

    def test_oversized_range_refused(self):
        self.assert_refused("MAX_TOTAL_COMMIT_BYTES", RANGE_LIMIT, "metadata byte limit")

    def test_bounded_range_loads(self):
        for module, load in LOADERS:
            with self.subTest(module=module.__name__):
                self.assertEqual(len(load(self.repo, self.base)), 2)


if __name__ == "__main__":
    unittest.main()
