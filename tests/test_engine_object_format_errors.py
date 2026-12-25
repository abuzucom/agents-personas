"""Test how engine/build_pr_case.py reads the object format that git reports.

git rev-parse gained --show-object-format in Git 2.25. An older git prints
the option back in place of a format name. The builder names the minimum
Git version for that reply and rejects every other unknown format.
"""

import unittest
from pathlib import Path
from unittest import mock

from tests import engine_loader

ENGINE_DIR = Path(__file__).resolve().parent.parent / "engine"
REPOSITORY = Path()

with engine_loader.isolated_imports():
    builder = engine_loader.load_module("build_pr_case", ENGINE_DIR / "build_pr_case.py")


def _read_format(git_output: bytes) -> str:
    """Return the format the builder reads from one git reply.

    Every case also requires the one git call that asks for the object format.
    """
    with mock.patch.object(builder, "run_git", return_value=git_output) as run_git:
        try:
            return builder.read_object_format(REPOSITORY)
        finally:
            run_git.assert_called_once_with(REPOSITORY, "rev-parse", "--show-object-format")


class ObjectFormatReplyTest(unittest.TestCase):
    """read_object_format() accepts sha1 and sha256 and explains every other reply."""

    def test_known_formats_are_returned(self):
        for name in ("sha1", "sha256"):
            with self.subTest(name=name):
                self.assertEqual(_read_format(f"{name}\n".encode("ascii")), name)

    def test_echoed_option_names_minimum_git(self):
        with self.assertRaisesRegex(ValueError, "Install Git 2.25 or later"):
            _read_format(b"--show-object-format\n")

    def test_unknown_format_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "'sha3' is unknown"):
            _read_format(b"sha3\n")


if __name__ == "__main__":
    unittest.main()
