"""Test the Freeman persona manifest, prompt, bundle, and data statement.

Freeman reviews test suites. Its manifest declares six modes and three
options. Every mode loads the generated bundle. The hub declares 25 classes
with fixed tiers.
"""

import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PERSONA_DIR = REPO_ROOT / "reviewers" / "freeman"
ENGINE_DIR = REPO_ROOT / "engine"
BUNDLE = "bundles/tests-full.md"
sys.path.insert(0, str(ENGINE_DIR))

import reviewers  # resolved through the path set above

EXPECTED_TIERS = {
    "T1.1": "Graded",
    "T1.2": "Blocking",
    "T1.3": "Escalate",
    "T1.4": "Graded",
    "T2.1": "Escalate",
    "T2.2": "Graded",
    "T3.1": "Graded",
    "T4.1": "Graded",
    "T4.2": "Graded",
    "T4.3": "Graded",
    "T4.4": "Advisory",
    "T5.1": "Graded",
    "T6.1": "Graded",
    "T6.2": "Graded",
    "T6.3": "Graded",
    "T7.1": "Graded",
    "T7.2": "Advisory",
    "T7.3": "Advisory",
    "T7.4": "Advisory",
    "T7.5": "Graded",
    "T7.6": "Graded",
    "T8.1": "Graded",
    "T8.2": "Graded",
    "T8.3": "Graded",
    "T9.1": "Advisory",
}
LOCAL_MODES = {
    "file": ("File", "RISK", ["HIGH", "MEDIUM", "LOW", "NONE-FOUND"]),
    "piece": ("Piece", "RISK (partial)", ["HIGH", "MEDIUM", "LOW", "NONE-FOUND", "NEEDS-HUMAN"]),
    "wholesale": ("Wholesale", "RISK", ["HIGH", "MEDIUM", "LOW", "NONE-FOUND"]),
    "contract": ("Contract", "CONTRACT", ["COMPLETE", "GAPS", "NEEDS-HUMAN"]),
    "triage": ("Triage", "FAILURE", ["FLAKY", "CONSISTENT", "REGRESSION", "PERFORMANCE", "NEEDS-HUMAN"]),
}
FINDING_KEYS = ["severity", "class", "check", "file", "line", "title", "consequence"]


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _prompt_files() -> list[Path]:
    return [PERSONA_DIR / "AUDIT.md", *sorted((PERSONA_DIR / "docs" / "checks").glob("*.md"))]


class ManifestTest(unittest.TestCase):
    """The manifest passes the engine schema and pins the Freeman contract."""

    def setUp(self):
        self.manifest = reviewers.read_manifest(PERSONA_DIR)

    def test_manifest_validates_cleanly(self):
        self.assertEqual(reviewers.validate_persona(PERSONA_DIR), [])

    def test_review_mode_contract(self):
        mode = self.manifest["modes"]["tests"]
        self.assertTrue(mode["review"])
        self.assertTrue(mode["default"])
        self.assertTrue(mode["require_coverage"])
        self.assertEqual(mode["json_mode"], "PR")
        rules = mode["finding_rules"]
        self.assertEqual(rules["keys"], FINDING_KEYS)
        self.assertEqual(rules["severities"], ["HIGH", "MEDIUM", "LOW"])
        self.assertNotIn("class_prefix", rules)

    def test_local_mode_verdicts(self):
        modes = self.manifest["modes"]
        self.assertEqual(set(modes), {"tests", *LOCAL_MODES})
        for name, (json_mode, line, verdicts) in LOCAL_MODES.items():
            with self.subTest(mode=name):
                self.assertTrue(modes[name]["local"])
                self.assertEqual(modes[name]["json_mode"], json_mode)
                self.assertEqual(modes[name]["verdict_line"], line)
                self.assertEqual(modes[name]["verdicts"], verdicts)

    def test_every_mode_loads_bundle(self):
        for name, mode in self.manifest["modes"].items():
            with self.subTest(mode=name):
                self.assertEqual(mode["prompt"], BUNDLE)

    def test_options_declare_trust(self):
        options = self.manifest["options"]
        self.assertEqual(options["critical_flows"], {"type": "string", "default": "", "trusted": True})
        self.assertEqual(options["test_layout"], {"type": "string", "default": "", "trusted": True})
        self.assertEqual(options["include_advisory"], {"type": "boolean", "default": False, "trusted": True})


class PromptTest(unittest.TestCase):
    """The hub, the detail files, and the bundle agree."""

    @classmethod
    def setUpClass(cls):
        cls.checker = _load(PERSONA_DIR / "scripts" / "check_audit_policy.py", "freeman_policy")
        cls.builder = _load(ENGINE_DIR / "build_bundle.py", "freeman_engine_bundle")

    def test_hub_declares_all_classes(self):
        hub = (PERSONA_DIR / "AUDIT.md").read_text(encoding="ascii")
        self.assertEqual(self.checker.parse_classes(hub), EXPECTED_TIERS)

    def test_policy_checker_passes_persona(self):
        self.assertEqual(self.checker.check_persona(PERSONA_DIR), [])

    def test_bundle_matches_sources(self):
        self.assertEqual(self.builder.main([str(PERSONA_DIR), "--check"]), 0)

    def test_prompt_prose_passes_checker(self):
        paths = [str(path) for path in _prompt_files()]
        completed = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "check_hedging.py"), *paths],
            capture_output=True,
            text=True,
            check=False,
            cwd=REPO_ROOT,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout + completed.stderr, "")

    def test_prompt_files_check_out_lf(self):
        paths = [str(path.relative_to(REPO_ROOT)) for path in [*_prompt_files(), PERSONA_DIR / BUNDLE]]
        completed = subprocess.run(
            ["git", "check-attr", "eol", "--", *paths],
            capture_output=True,
            text=True,
            check=True,
            cwd=REPO_ROOT,
        )
        for line in completed.stdout.splitlines():
            with self.subTest(line=line):
                self.assertTrue(line.endswith(": eol: lf"))


class DataStatementTest(unittest.TestCase):
    """DATA.md names every item Freeman sends to the provider."""

    def test_data_statement_lists_items(self):
        text = (PERSONA_DIR / "DATA.md").read_text(encoding="ascii")
        for item in (BUNDLE, "REVIEW_TARGET", "TRUSTED_CONTEXT", "triage"):
            with self.subTest(item=item):
                self.assertIn(item, text)


if __name__ == "__main__":
    unittest.main()
