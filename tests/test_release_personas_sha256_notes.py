"""Test that tools/release_personas.py writes the usage block for a SHA-256 commit.

A SHA-256 copy of this repository names the tagged commit with 64
hexadecimal characters. The usage block accepts a full ID of 40 or 64
characters and no other value. The review workflow accepts the
personas_ref value that the block prints.
"""

import importlib.util
import re
import unittest
from pathlib import Path

from tests import test_review_workflow as fixture

TOOL_PATH = Path(__file__).resolve().parent.parent / "tools" / "release_personas.py"
VERSION = "1.2.3"
SHA1_HEX_LENGTH = 40
SHA256_HEX_LENGTH = 64
FULL_LENGTHS = (SHA1_HEX_LENGTH, SHA256_HEX_LENGTH)
OTHER_LENGTHS = (SHA1_HEX_LENGTH - 1, SHA1_HEX_LENGTH + 1, SHA256_HEX_LENGTH - 1, SHA256_HEX_LENGTH + 1)
# The usage block pins these six wrapper workflows.
CALLER_WORKFLOWS = (
    "foucault-security-review.yml",
    "euler-quality-review.yml",
    "adorno-ui-review.yml",
    "generay-time-review.yml",
    "havel-privacy-review.yml",
    "freeman-tests-review.yml",
)
REJECTION = "full lowercase commit SHA"
PRINTED_REF = re.compile(r'personas_ref: "([^"]*)"')
REF_CHECK = re.compile(r"if \(!(\w+)\.test\(env\.INPUT_PERSONAS_REF")


def load_tool():
    """Return the tool module loaded from its file path."""
    spec = importlib.util.spec_from_file_location("release_personas", TOOL_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


TOOL = load_tool()


def _personas_ref_rule() -> re.Pattern:
    """Return the pattern the resolve script of review.yml applies to personas_ref."""
    steps = {step["name"]: step for job, step in fixture._steps(fixture._workflow()) if job == "resolve"}
    script = steps["Resolve pull request"]["with"]["script"]
    check = REF_CHECK.search(script)
    if check is None:
        raise AssertionError("the resolve script holds no personas_ref check")
    declaration = re.search(rf"const {check.group(1)} = /(.+)/;", script)
    if declaration is None:
        raise AssertionError(f"the resolve script declares no {check.group(1)} pattern")
    return re.compile(declaration.group(1))


class UsageBlockCommitTest(unittest.TestCase):
    """build_usage_block() pins the workflows to a full SHA-1 or SHA-256 commit."""

    def test_full_commit_pins_workflows(self):
        for length in FULL_LENGTHS:
            with self.subTest(length=length):
                sha = "a" * length
                block = TOOL.build_usage_block(sha, VERSION)
                for workflow in CALLER_WORKFLOWS:
                    self.assertIn(f"{workflow}@{sha}  # v{VERSION}", block)
                self.assertIn(f'personas_ref: "{sha}"  # v{VERSION}', block)

    def test_workflow_accepts_printed_ref(self):
        rule = _personas_ref_rule()
        for length in FULL_LENGTHS:
            with self.subTest(length=length):
                printed = PRINTED_REF.search(TOOL.build_usage_block("a" * length, VERSION))
                self.assertIsNotNone(printed)
                self.assertIsNotNone(rule.search(printed.group(1)))

    def test_other_length_is_rejected(self):
        for length in OTHER_LENGTHS:
            with self.subTest(length=length), self.assertRaisesRegex(ValueError, REJECTION):
                TOOL.build_usage_block("a" * length, VERSION)

    def test_uppercase_commit_is_rejected(self):
        with self.assertRaisesRegex(ValueError, REJECTION):
            TOOL.build_usage_block("A" * SHA256_HEX_LENGTH, VERSION)

    def test_empty_commit_is_rejected(self):
        with self.assertRaisesRegex(ValueError, REJECTION):
            TOOL.build_usage_block("", VERSION)

    def test_other_characters_are_rejected(self):
        for length in FULL_LENGTHS:
            with self.subTest(length=length), self.assertRaisesRegex(ValueError, REJECTION):
                TOOL.build_usage_block("g" * length, VERSION)


if __name__ == "__main__":
    unittest.main()
