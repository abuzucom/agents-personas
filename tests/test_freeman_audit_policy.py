"""Test reviewers/freeman/scripts/check_audit_policy.py on synthetic trees.

The checker validates the Freeman hub and its family detail files. It
checks encoding, line endings, width, prose dashes, the hub size cap, the
required sections and tokens, the class headings and tiers, the detail
pointers, and duplicate headings.
"""

import importlib.util
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CHECKER_PATH = REPO_ROOT / "reviewers" / "freeman" / "scripts" / "check_audit_policy.py"


def _load_checker():
    spec = importlib.util.spec_from_file_location("freeman_policy_unit", CHECKER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


checker = _load_checker()


def _hub_text(tiers: dict) -> str:
    lines = ["# Freeman", ""]
    for section in checker.REQUIRED_SECTIONS:
        lines += [section, "", "Text.", ""]
    lines += [token for token in checker.REQUIRED_TOKENS] + [""]
    for class_id, tier in tiers.items():
        family = class_id.split(".")[0]
        lines += [f"### {class_id} Example class ({tier})", "", f"Detail in `docs/checks/{family}.md`.", ""]
    return "\n".join(lines)


def _family_texts(tiers: dict) -> dict:
    texts: dict[str, list[str]] = {}
    for class_id in tiers:
        family = class_id.split(".")[0]
        body = texts.setdefault(family, [f"# {family} {checker.FAMILY_TITLES[family]}", ""])
        body += [f"## {class_id} Example class", "", f"### {class_id}a First check", "", "Text.", ""]
    return {family: "\n".join(lines) for family, lines in texts.items()}


def _write_tree(root: Path, hub: str | None = None, families: dict | None = None) -> Path:
    tiers = dict(checker.CLASS_TIERS)
    (root / "docs" / "checks").mkdir(parents=True)
    (root / "AUDIT.md").write_text(hub if hub is not None else _hub_text(tiers), encoding="utf-8", newline="")
    for family, text in (families if families is not None else _family_texts(tiers)).items():
        (root / "docs" / "checks" / f"{family}.md").write_text(text, encoding="utf-8", newline="")
    return root


class ValidTreeTest(unittest.TestCase):
    """A tree built from the checker constants passes."""

    def test_valid_tree_passes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _write_tree(Path(temp))
            self.assertEqual(checker.check_persona(root), [])
            self.assertEqual(checker.main([str(root)]), 0)

    def test_parse_checks_lists_letters(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _write_tree(Path(temp))
            checks = checker.parse_checks(root)
        self.assertIn("T1.1a", checks)
        self.assertEqual(len(checks), len(checker.CLASS_TIERS))


class HubRuleTest(unittest.TestCase):
    """Hub defects each yield a finding."""

    def _findings(self, hub: str) -> list[str]:
        with tempfile.TemporaryDirectory() as temp:
            return checker.check_persona(_write_tree(Path(temp), hub=hub))

    def test_missing_class_fails(self):
        tiers = dict(checker.CLASS_TIERS)
        tiers.pop("T9.1")
        findings = self._findings(_hub_text(tiers))
        self.assertTrue(any("T9.1" in item for item in findings), findings)

    def test_unknown_tier_fails(self):
        hub = _hub_text(dict(checker.CLASS_TIERS)).replace(
            "### T1.1 Example class (Graded)", "### T1.1 Example class (Severe)"
        )
        self.assertTrue(any("tier" in item for item in self._findings(hub)))

    def test_wrong_tier_fails(self):
        hub = _hub_text(dict(checker.CLASS_TIERS)).replace(
            "### T1.2 Example class (Blocking)", "### T1.2 Example class (Graded)"
        )
        self.assertTrue(any("T1.2" in item for item in self._findings(hub)))

    def test_missing_section_fails(self):
        hub = _hub_text(dict(checker.CLASS_TIERS)).replace(checker.REQUIRED_SECTIONS[0], "## Renamed")
        self.assertTrue(any(checker.REQUIRED_SECTIONS[0] in item for item in self._findings(hub)))

    def test_missing_token_fails(self):
        hub = _hub_text(dict(checker.CLASS_TIERS)).replace(checker.REQUIRED_TOKENS[0], "")
        self.assertTrue(any("missing required text" in item for item in self._findings(hub)))

    def test_duplicate_heading_fails(self):
        hub = _hub_text(dict(checker.CLASS_TIERS)) + "\n" + checker.REQUIRED_SECTIONS[0] + "\n"
        self.assertTrue(any("duplicate heading" in item for item in self._findings(hub)))

    def test_oversized_hub_fails(self):
        filler = "\n".join("Filler line." for _ in range(checker.MAX_HUB_BYTES // 10))
        hub = _hub_text(dict(checker.CLASS_TIERS)) + "\n" + filler + "\n"
        self.assertTrue(any("bytes" in item for item in self._findings(hub)))

    def test_missing_detail_pointer_fails(self):
        hub = _hub_text(dict(checker.CLASS_TIERS)).replace("Detail in `docs/checks/T9.md`.", "No pointer.")
        self.assertTrue(any("Detail" in item for item in self._findings(hub)))


class FileRuleTest(unittest.TestCase):
    """Encoding and prose defects in any prompt file each yield a finding."""

    def _findings_with_family(self, family_text: str) -> list[str]:
        families = _family_texts(dict(checker.CLASS_TIERS))
        families["T1"] = families["T1"] + family_text
        with tempfile.TemporaryDirectory() as temp:
            return checker.check_persona(_write_tree(Path(temp), families=families))

    def test_carriage_return_fails(self):
        self.assertTrue(any("CR" in item for item in self._findings_with_family("Line.\r\n")))

    def test_non_ascii_prose_fails(self):
        self.assertTrue(any("ASCII" in item for item in self._findings_with_family("Café.\n")))

    def test_long_prose_line_fails(self):
        line = "Word " * 30 + "\n"
        self.assertTrue(any("characters" in item for item in self._findings_with_family(line)))

    def test_prose_dash_fails(self):
        self.assertTrue(any("dash" in item for item in self._findings_with_family("One -- two.\n")))

    def test_fenced_long_line_passes(self):
        block = "```\n" + "x" * 200 + "\n```\n"
        self.assertEqual(self._findings_with_family(block), [])

    def test_missing_family_file_fails(self):
        families = _family_texts(dict(checker.CLASS_TIERS))
        families.pop("T9")
        with tempfile.TemporaryDirectory() as temp:
            findings = checker.check_persona(_write_tree(Path(temp), families=families))
        self.assertTrue(any("T9.md" in item for item in findings), findings)

    def test_class_missing_from_family_fails(self):
        families = _family_texts(dict(checker.CLASS_TIERS))
        families["T9"] = f"# T9 {checker.FAMILY_TITLES['T9']}\n"
        with tempfile.TemporaryDirectory() as temp:
            findings = checker.check_persona(_write_tree(Path(temp), families=families))
        self.assertTrue(any("T9.1" in item for item in findings), findings)


if __name__ == "__main__":
    unittest.main()
