"""Test the repository helper that the SHA-256 test fixtures share."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests import git_object_formats

GIT_ENV = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}
UNKNOWN_FORMAT = "sha0"


class InitRepositoryTest(unittest.TestCase):
    """init_repository() creates the asked format or names the needed Git version."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name)

    def test_repository_uses_asked_format(self):
        for object_format in ("sha1", "sha256"):
            with self.subTest(object_format=object_format):
                repo = self.repo / object_format
                repo.mkdir()
                git_object_formats.init_repository(repo, object_format, GIT_ENV)
                shown = subprocess.run(
                    ["git", "-C", str(repo), "rev-parse", "--show-object-format"],
                    capture_output=True,
                    text=True,
                    check=True,
                    env=GIT_ENV,
                )
                self.assertEqual(shown.stdout.strip(), object_format)

    def test_failed_init_names_git_version(self):
        expected = f"need Git {git_object_formats.MIN_SHA256_GIT_VERSION} or later"
        with self.assertRaisesRegex(AssertionError, expected):
            git_object_formats.init_repository(self.repo, UNKNOWN_FORMAT, GIT_ENV)


if __name__ == "__main__":
    unittest.main()
