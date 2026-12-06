"""Test the required finding block fields. Every finding block carries What, Why it matters, and Fix.

The shared validator requires each `[SEVERITY] path:line` block in every
review reply to carry the three labels. No persona opts in or out. A bare
note under a severity header, such as a verified-safe observation, fails
validation and the engine retry asks for a fix or a removal.
"""

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parent.parent / "engine"
REVIEWERS_DIR = Path(__file__).resolve().parent.parent / "reviewers"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ENGINE_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


from tests import engine_loader

with engine_loader.isolated_imports():
    reviewers = _load("reviewers")
    validator = _load("check_review_response")

SHARED_FIELDS = ("What:", "Why it matters:", "Fix:")
SEVERITY_RULES = {"severities": ["CRITICAL", "HIGH", "MEDIUM", "LOW"]}

COMPLETE_BLOCK = (
    "[LOW] app.py:3 - Short title\n"
    "  What: one sentence.\n"
    "  Why it matters: an attacker reads every invoice.\n"
    "  Fix: add the tenant filter.\n"
    "  Class: 2.4"
)
SAFE_NOTE = (
    "[LOW] `.github/workflows/quality-review-pr.yml:118-167` - The regex is unchanged and remains anchored. "
    "No new injection, authorization, or secret-handling surface is introduced by this diff."
)


def _response(report: str) -> str:
    """Return a report that ends in the two verdict lines with one finding."""
    finding = {"severity": "LOW", "class": "2.4", "file": "app.py", "line": 3, "title": "Short title"}
    payload = {"mode": "PR", "verdict": "APPROVE", "findings": [finding]}
    return "\n".join([report, "VERDICT: APPROVE", "VERDICT_JSON: " + json.dumps(payload)]) + "\n"


def _validate(report: str, rules: dict | None = None, **options):
    return validator.validate_response(_response(report), "PR", SEVERITY_RULES if rules is None else rules, **options)


def _schema_findings(rules: object) -> list:
    with tempfile.TemporaryDirectory() as directory:
        persona_dir = Path(directory) / "reviewers" / "foucault"
        persona_dir.mkdir(parents=True)
        (persona_dir / "AUDIT.md").write_text("prompt\n", encoding="ascii")
        mode = {"prompt": "AUDIT.md", "review": True, "default": True, "finding_rules": rules}
        manifest = {"persona": "foucault", "function": "security", "modes": {"security": mode}}
        (persona_dir / "reviewer.json").write_text(json.dumps(manifest), encoding="utf-8")
        return reviewers.validate_persona(persona_dir)


def _persona_dirs() -> list[Path]:
    """Return every persona directory, the template included."""
    return sorted(path for path in REVIEWERS_DIR.iterdir() if (path / "reviewer.json").is_file())


class RequiredFieldsContractTest(unittest.TestCase):
    """The field list is fixed in the engine and never configurable."""

    def test_engine_fields_fixed(self):
        self.assertEqual(validator.REQUIRED_BLOCK_FIELDS, SHARED_FIELDS)

    def test_block_fields_key_unknown(self):
        findings = _schema_findings({"block_fields": list(SHARED_FIELDS)})
        self.assertEqual(findings, ["foucault mode 'security': finding_rules: unknown key 'block_fields'"])


class BlockFieldsEnforcementTest(unittest.TestCase):
    """The validator requires every field in every finding block."""

    def test_complete_block_accepted(self):
        self.assertEqual(_validate(COMPLETE_BLOCK)[0], "APPROVE")

    def test_safe_note_rejected(self):
        with self.assertRaisesRegex(validator.ResponseError, "lacks What:, Why it matters:, Fix:"):
            _validate(SAFE_NOTE)

    def test_missing_fix_rejected(self):
        report = COMPLETE_BLOCK.replace("  Fix: add the tenant filter.\n", "")
        with self.assertRaisesRegex(validator.ResponseError, r"report line 1 lacks Fix:"):
            _validate(report)

    def test_missing_impact_rejected(self):
        report = COMPLETE_BLOCK.replace("  Why it matters: an attacker reads every invoice.\n", "")
        with self.assertRaisesRegex(validator.ResponseError, r"report line 1 lacks Why it matters:"):
            _validate(report)

    def test_second_block_checked(self):
        report = COMPLETE_BLOCK + "\n\n" + SAFE_NOTE
        with self.assertRaisesRegex(validator.ResponseError, r"report line 7 lacks"):
            _validate(report)

    def test_adjacent_header_ends_block(self):
        report = SAFE_NOTE + "\n" + COMPLETE_BLOCK
        with self.assertRaisesRegex(validator.ResponseError, r"report line 1 lacks"):
            _validate(report)

    def test_fenced_report_checked(self):
        with self.assertRaises(validator.ResponseError):
            _validate("```\n" + SAFE_NOTE + "\n```")

    def test_bulleted_fields_accepted(self):
        report = COMPLETE_BLOCK.replace("  What:", "- What:").replace("  Fix:", "- Fix:")
        self.assertEqual(_validate(report)[0], "APPROVE")

    def test_prose_severity_word_ignored(self):
        report = "[LOW] items were dismissed during prescan.\n" + COMPLETE_BLOCK
        self.assertEqual(validator.block_field_problems(report.split("\n"), SEVERITY_RULES), [])
        self.assertEqual(_validate(report)[0], "APPROVE")

    def test_undeclared_severity_ignored(self):
        note = SAFE_NOTE.replace("[LOW]", "[INFO]")
        self.assertEqual(validator.block_field_problems(note.split("\n"), SEVERITY_RULES), [])
        self.assertEqual(_validate(note)[0], "APPROVE")

    def test_declared_severity_checked(self):
        note = SAFE_NOTE.replace("[LOW]", "[INFO]")
        self.assertEqual(
            validator.block_field_problems(note.split("\n"), {"severities": ["INFO"]}),
            ["report line 1 lacks What:, Why it matters:, Fix:"],
        )

    def test_default_severities_apply(self):
        with self.assertRaisesRegex(validator.ResponseError, "report line 1 lacks What:, Why it matters:, Fix:"):
            _validate(SAFE_NOTE, {})

    def test_rule_absent_rejects_note(self):
        with self.assertRaisesRegex(validator.ResponseError, "report line 1 lacks What:, Why it matters:, Fix:"):
            validator.validate_response(_response(SAFE_NOTE), "PR")

    def test_rejection_survives_narration_allowance(self):
        with self.assertRaises(validator.ResponseError):
            _validate(SAFE_NOTE, allow_narration=True)

    def test_rejection_is_not_narration(self):
        with self.assertRaisesRegex(validator.ResponseError, "report line 1 lacks What:") as caught:
            _validate(SAFE_NOTE)
        self.assertIs(type(caught.exception), validator.ResponseError)


class PersonaPromptTest(unittest.TestCase):
    """Every review prompt, Freeman and the template included, teaches the three fields."""

    def test_review_prompts_name_fields(self):
        for persona_dir in _persona_dirs():
            manifest = reviewers.read_manifest(persona_dir)
            review_modes = [mode for mode in manifest["modes"].values() if mode.get("review")]
            self.assertTrue(review_modes, persona_dir.name)
            for mode in review_modes:
                prompt = reviewers.load_prompt(persona_dir, mode["prompt"])
                for field in SHARED_FIELDS:
                    with self.subTest(persona=persona_dir.name, field=field):
                        self.assertIn(field, prompt)

    def test_manifests_declare_no_fields(self):
        for persona_dir in _persona_dirs():
            manifest = reviewers.read_manifest(persona_dir)
            for name, mode in manifest["modes"].items():
                with self.subTest(persona=persona_dir.name, mode=name):
                    self.assertNotIn("block_fields", mode.get("finding_rules", {}))


if __name__ == "__main__":
    unittest.main()
