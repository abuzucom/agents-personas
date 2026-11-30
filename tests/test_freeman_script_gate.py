#!/usr/bin/env python3
"""The command gate recognizes the bundle builder and the Freeman checker forms.

The --check builder form and the Freeman checker only read files. The plain
builder form rewrites bundles/ and routes to consent. Paths outside the
repository stay unmatched.
"""

import unittest

from tests.test_command_execution_gate import _load_gate_module
from tests.test_enforce_branch_name import REPO_ROOT

PROJECT_DIR = str(REPO_ROOT)
ALLOWED_COMMANDS = (
    "python engine/build_bundle.py reviewers/freeman --check",
    "python reviewers/freeman/scripts/check_audit_policy.py reviewers/freeman",
)
CONSENT_COMMANDS = ("python engine/build_bundle.py reviewers/freeman",)
UNLISTED_COMMANDS = (
    "python engine/build_bundle.py /etc --check",
    "python engine/build_bundle.py ../x",
    "python engine/build_bundle.py reviewers/freeman --write",
)


class FreemanScriptVerdictTest(unittest.TestCase):
    """Read forms pass. The write form asks. Other forms stay unlisted."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.gate = _load_gate_module()

    def decide(self, command: str) -> tuple:
        return self.gate.workflow_decision(command, PROJECT_DIR)

    def test_read_forms_are_allowed(self) -> None:
        for command in ALLOWED_COMMANDS:
            with self.subTest(command=command):
                self.assertEqual(self.decide(command), ("allow", ""))

    def test_bundle_write_routes_to_consent(self) -> None:
        for command in CONSENT_COMMANDS:
            with self.subTest(command=command):
                decision, reason = self.decide(command)
                self.assertEqual(decision, "ask")
                self.assertIn("execution consent", reason)

    def test_other_forms_stay_unmatched(self) -> None:
        for command in UNLISTED_COMMANDS:
            with self.subTest(command=command):
                self.assertEqual(self.decide(command), ("", ""))


if __name__ == "__main__":
    unittest.main()
