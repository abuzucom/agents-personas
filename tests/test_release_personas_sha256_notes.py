"""Test that tools/release_personas.py writes the usage block for a SHA-256 commit.

A SHA-256 copy of this repository names the tagged commit with 64
hexadecimal characters. The usage block accepts a full ID of 40 or 64
characters and no other value.
"""

import importlib.util
import unittest
from pathlib import Path

TOOL_PATH = Path(__file__).resolve().parent.parent / "tools" / "release_personas.py"
VERSION = "1.2.3"
SHA1_HEX_LENGTH = 40
SHA256_HEX_LENGTH = 64
FULL_LENGTHS = (SHA1_HEX_LENGTH, SHA256_HEX_LENGTH)
OTHER_LENGTHS = (SHA1_HEX_LENGTH - 1, SHA1_HEX_LENGTH + 1, SHA256_HEX_LENGTH - 1, SHA256_HEX_LENGTH + 1)


def load_tool():
    """Return the tool module loaded from its file path."""
    spec = importlib.util.spec_from_file_location("release_personas", TOOL_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


TOOL = load_tool()


class UsageBlockCommitTest(unittest.TestCase):
    """build_usage_block() pins the workflows to a full SHA-1 or SHA-256 commit."""

    def test_full_commit_pins_workflows(self):
        for length in FULL_LENGTHS:
            with self.subTest(length=length):
                sha = "a" * length
                block = TOOL.build_usage_block(sha, VERSION)
                for workflow in TOOL.CALLER_WORKFLOWS:
                    self.assertIn(f"{workflow}@{sha}  # v{VERSION}", block)
                self.assertIn(f'personas_ref: "{sha}"  # v{VERSION}', block)

    def test_other_length_is_rejected(self):
        for length in OTHER_LENGTHS:
            with self.subTest(length=length), self.assertRaisesRegex(ValueError, "full lowercase commit SHA"):
                TOOL.build_usage_block("a" * length, VERSION)

    def test_uppercase_commit_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "full lowercase commit SHA"):
            TOOL.build_usage_block("A" * SHA256_HEX_LENGTH, VERSION)


if __name__ == "__main__":
    unittest.main()
