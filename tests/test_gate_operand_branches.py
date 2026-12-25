#!/usr/bin/env python3
"""Reach every branch of the gate-file operand check and the Gemini marker read.

The hook coverage check counts statements that no test reaches. These cases
call the checked-in hook code directly, one case per branch, so each return
of the operand check has a test that names its input. Scratch trees hold the
program and marker fixtures. One case stands a failing workflow classifier in
for the real one, because the real classifier raises only on an unreadable
gate file.
"""
import os
import stat
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.test_review_round_two import HOOKS_DIRECTORY, load_module
from tests.test_staged_gate_edits import CORE_PATH, REPOSITORY_ROOT

GATE_FILE = "hooks/_gate_core.py"
ORDINARY_FILE = "README.md"
READ_ONLY_SCRIPT = "scripts/check_ascii.py"
WRITING_SCRIPT = "scripts/sync.py"
UNLISTED_SCRIPT = "scripts/unlisted_tool.py"
REINJECT_PATH = REPOSITORY_ROOT / "hooks" / "reinject_agents_policy.py"
SESSION_ID = "5b1d7c3a-operand-branches"
EXECUTABLE_MODE = stat.S_IRWXU
WORKFLOW_GATE_MODULE = "_command_execution_gate"


class CoreCase(unittest.TestCase):
    """Load the gate core once and keep hooks/ importable for its late import."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.core = load_module("gate_core_operand_branches", CORE_PATH)
        cls.inventory = cls.core.gate_inventory()

    def setUp(self) -> None:
        importable = patch.object(sys, "path", [HOOKS_DIRECTORY, *sys.path])
        importable.start()
        self.addCleanup(importable.stop)

    def entry(self, program: str, args: list, lookup_changed: bool = False) -> str:
        """Return the gate inventory entry one command names, or an empty string."""
        return self.core._unknown_program_gate_entry(
            program, args, str(REPOSITORY_ROOT), self.inventory, lookup_changed)


class ReaderProgramTest(CoreCase):
    """A program counts as a reader only by name, form, and the directory that holds it."""

    def trusted(self, program: str, path: str = "") -> bool:
        with patch.dict(os.environ, {"PATH": path}):
            return self.core.trusted_reader_program(program, str(REPOSITORY_ROOT))

    def test_other_program_is_writer(self) -> None:
        self.assertIs(self.trusted("unlisted-program"), False)

    def test_path_form_is_writer(self) -> None:
        self.assertIs(self.trusted("/usr/bin/cat"), False)
        self.assertIs(self.trusted("bin\\cat"), False)

    def test_builtin_needs_no_lookup(self) -> None:
        self.assertIs(self.trusted("echo"), True)

    def test_missing_program_is_writer(self) -> None:
        self.assertIs(self.trusted("cat"), False)

    def test_repository_program_is_writer(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            tools = root / "bin"
            tools.mkdir()
            shadow = tools / ("cat.exe" if os.name == "nt" else "cat")
            shadow.write_text("#!/bin/sh\n", encoding="utf-8")
            shadow.chmod(EXECUTABLE_MODE)
            with patch.dict(os.environ, {"PATH": str(tools)}):
                self.assertIs(self.core.trusted_reader_program("cat", str(root)), False)
                # The same program outside the given root sits in no system directory.
                self.assertIs(self.core.trusted_reader_program("cat", str(REPOSITORY_ROOT)), False)


class DeclaredScriptKindTest(CoreCase):
    """An interpreter command reads, runs, or stays unclassified by the workflow list."""

    def kind(self, args: list) -> str:
        return self.core._declared_script_kind("python", args)

    def test_chain_token_stays_unclassified(self) -> None:
        self.assertEqual(self.kind([READ_ONLY_SCRIPT, "&&", WRITING_SCRIPT]), "")

    def test_read_only_script_reads(self) -> None:
        self.assertEqual(self.kind([READ_ONLY_SCRIPT, ORDINARY_FILE]), self.core.SCRIPT_READ)

    def test_writing_script_runs(self) -> None:
        self.assertEqual(self.kind([WRITING_SCRIPT]), self.core.SCRIPT_RUN)

    def test_unlisted_script_stays_unclassified(self) -> None:
        self.assertEqual(self.kind([UNLISTED_SCRIPT]), "")

    def test_missing_classifier_stays_unclassified(self) -> None:
        # A None entry makes the import statement raise ImportError.
        with patch.dict(sys.modules, {WORKFLOW_GATE_MODULE: None}):
            self.assertEqual(self.kind([READ_ONLY_SCRIPT, ORDINARY_FILE]), "")

    def test_failing_classifier_stays_unclassified(self) -> None:
        def unreadable(_command: str, _root: object) -> bool:
            raise OSError("the workflow list cannot be read")

        failing = types.ModuleType(WORKFLOW_GATE_MODULE)
        failing.read_only_workflow = unreadable
        with patch.dict(sys.modules, {WORKFLOW_GATE_MODULE: failing}):
            self.assertEqual(self.kind([READ_ONLY_SCRIPT, ORDINARY_FILE]), "")


class InlineCodeEntryTest(CoreCase):
    """Inline interpreter code that names a gate file yields its inventory entry."""

    def inline(self, args: list) -> str:
        return self.core._inline_code_gate_entry(args, self.inventory)

    def test_next_argument_code_names_gate(self) -> None:
        self.assertTrue(self.inline(["-c", f"open('{GATE_FILE}', 'w')"]))

    def test_joined_code_names_gate(self) -> None:
        self.assertTrue(self.inline([f"--eval=require('fs').rmSync('{GATE_FILE}')"]))

    def test_backslash_path_names_gate(self) -> None:
        self.assertTrue(self.inline(["-c", "open('hooks\\\\_gate_core.py', 'w')"]))

    def test_ordinary_code_names_nothing(self) -> None:
        self.assertEqual(self.inline(["-c", f"open('{ORDINARY_FILE}')"]), "")

    def test_bare_option_names_nothing(self) -> None:
        self.assertEqual(self.inline(["-c"]), "")

    def test_plain_operands_name_nothing(self) -> None:
        self.assertEqual(self.inline([UNLISTED_SCRIPT, GATE_FILE]), "")


class UnknownProgramEntryTest(CoreCase):
    """A program that is no trusted reader cannot name a gate file as an operand."""

    def test_empty_name_names_nothing(self) -> None:
        self.assertEqual(self.entry("", [GATE_FILE]), "")

    def test_builtin_reader_names_nothing(self) -> None:
        self.assertEqual(self.entry("echo", [GATE_FILE]), "")

    def test_changed_lookup_voids_reader(self) -> None:
        self.assertTrue(self.entry("echo", [GATE_FILE], lookup_changed=True))

    def test_git_operand_names_gate(self) -> None:
        self.assertTrue(self.entry("git", ["hash-object", "-w", GATE_FILE]))

    def test_plain_program_names_gate(self) -> None:
        self.assertTrue(self.entry("unlisted-program", [GATE_FILE]))
        self.assertEqual(self.entry("unlisted-program", [ORDINARY_FILE]), "")

    def test_inspect_script_names_nothing(self) -> None:
        self.assertEqual(self.entry("python", [READ_ONLY_SCRIPT, GATE_FILE]), "")

    def test_inline_code_names_gate(self) -> None:
        self.assertTrue(self.entry("python", ["-c", f"open('{GATE_FILE}', 'w')"]))

    def test_unlisted_script_operand_names_gate(self) -> None:
        self.assertTrue(self.entry("python", [UNLISTED_SCRIPT, GATE_FILE]))
        self.assertEqual(self.entry("python", [UNLISTED_SCRIPT, ORDINARY_FILE]), "")

    def test_declared_script_path_is_skipped(self) -> None:
        # The first operand of a declared workflow script is the script itself.
        self.assertEqual(self.entry("python", [WRITING_SCRIPT]), "")


@unittest.skipUnless(hasattr(os, "O_NOFOLLOW"), "the marker needs O_NOFOLLOW")
class GeminiMarkerStateTest(unittest.TestCase):
    """A marker with unknown text reads as pending, so the disclosure check still runs."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.policy = load_module("reinject_operand_branches", REINJECT_PATH)

    def marker_state(self, text: str) -> str:
        """Write one raw marker value in a scratch root and return the state read back."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            with patch.object(sys, "path", [HOOKS_DIRECTORY, *sys.path]):
                self.policy.write_gemini_marker(root, SESSION_ID, text)
                return self.policy.read_gemini_marker(root, SESSION_ID)

    def test_unknown_marker_reads_pending(self) -> None:
        for text in ("garbage", "pending\n", "DISCLOSED"):
            with self.subTest(text=text):
                self.assertEqual(self.marker_state(text), self.policy.GEMINI_PENDING)

    def test_known_marker_reads_back(self) -> None:
        for state in (self.policy.GEMINI_PENDING, self.policy.GEMINI_DISCLOSED):
            with self.subTest(state=state):
                self.assertEqual(self.marker_state(state), state)


if __name__ == "__main__":
    unittest.main()
