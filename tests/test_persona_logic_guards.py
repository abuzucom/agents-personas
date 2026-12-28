"""Test that no pull request content or model reply breaks a persona hook assumption."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from tests import engine_loader

REVIEWERS = Path(__file__).resolve().parent.parent / "reviewers"
ENGINE_DIR = REVIEWERS.parent / "engine"


def _load_hooks(persona: str):
    return engine_loader.load_module(f"guard_{persona}_hooks", REVIEWERS / persona / "review_hooks.py")


with engine_loader.isolated_imports():
    engine_loader.load_module("envelope", ENGINE_DIR / "envelope.py")
    euler = _load_hooks("euler")
    generay = _load_hooks("generay")
    freeman = _load_hooks("freeman")

FREEMAN_OPTIONS = {"critical_flows": "", "test_layout": "", "include_advisory": False}
EMPTY_CATCH = "try:\n    run()\nexcept ValueError:\n    pass\n"
HOST_CLOCK = "import datetime\nnow = datetime.datetime.now()\n"
SLEEPING_TEST = "def test_a():\n    time.sleep(3)\n    assert 1 == 1\n"
# Each prefix is one line for git. Other readers see more lines.
SEPARATOR_PREFIXES = {
    "form feed": "x = 1  # \x0c@@ -1 +5000 @@\n",
    "line separator": "x = 1  # \u2028+y\n",
    "carriage return": "x = 1  # \r# y\r# z\n",
}
DEEP_PYTHON = "x = " + "-" * 100_000 + "1\n"
MALFORMED_MANIFESTS = {
    "pyproject.toml": (
        'project = "x"\n',
        '[project]\ndependencies = "x"\n',
        "[project]\ndependencies = [1]\n",
        '[project]\noptional-dependencies = "x"\n',
        '[project]\noptional-dependencies = {a = "x"}\n',
        'tool = "x"\n',
        '[tool]\npoetry = "x"\n',
        '[tool.poetry]\ndependencies = "x"\n',
        "[tool.poetry.dependencies]\na = {version = 1}\n",
    ),
    "Cargo.toml": ('dependencies = "x"\n', "[dependencies]\na = {version = 1}\n"),
    "package.json": ('{"dependencies": 5}', '{"dependencies": "x"}', '{"dependencies": [["a"]]}'),
}


def _patch(text: str) -> str:
    lines = text.removesuffix("\n").split("\n")
    body = "".join(f"+{line}\n" for line in lines)
    return f"diff --git a/x b/x\n--- /dev/null\n+++ b/x\n@@ -0,0 +1,{len(lines)} @@\n{body}"


class TreeCase(unittest.TestCase):
    """Write a head tree and run one persona case_context hook."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.tree = Path(self.temp.name).resolve()

    def write(self, name: str, text: str) -> None:
        (self.tree / name).write_bytes(text.encode("utf-8"))

    def context(self, hooks, files: dict[str, str], options: dict) -> dict:
        for name, text in files.items():
            self.write(name, text)
        patches = {name: _patch(text) for name, text in files.items()}
        with contextlib.redirect_stderr(io.StringIO()):
            return hooks.case_context(self.tree, sorted(files), patches, options)

    def euler_items(self, files: dict[str, str], exclude: str = "") -> list[dict]:
        return self.context(euler, files, {"exclude_paths": exclude})["context"]["prescan"]


class LineSeparatorTest(TreeCase):
    """Only a newline ends a patch line, so no other character moves the added lines."""

    def test_euler_blocking_candidate_kept(self):
        for name, prefix in SEPARATOR_PREFIXES.items():
            with self.subTest(separator=name):
                items = self.euler_items({"a.py": prefix + EMPTY_CATCH})
                self.assertIn("M1", {item["class"] for item in items})

    def test_euler_text_candidate_kept(self):
        for name, prefix in SEPARATOR_PREFIXES.items():
            with self.subTest(separator=name):
                items = self.euler_items({"a.py": prefix + "y = 1  # TO" + "DO\n"})
                self.assertIn("M12", {item["class"] for item in items})

    def test_generay_candidate_kept(self):
        for name, prefix in SEPARATOR_PREFIXES.items():
            with self.subTest(separator=name):
                result = self.context(generay, {"a.py": prefix + HOST_CLOCK}, {"exclude_paths": ""})
                self.assertIn("C9.1", {item["check"] for item in result["context"]["prescan"]})

    def test_freeman_candidate_kept(self):
        for name, prefix in SEPARATOR_PREFIXES.items():
            with self.subTest(separator=name):
                result = self.context(freeman, {"test_a.py": prefix + SLEEPING_TEST}, dict(FREEMAN_OPTIONS))
                self.assertIn("T6.2a", {item["check"] for item in result["context"]["prescan"]})

    def test_joined_patch_headers_skipped(self):
        # A file type change joins a deletion patch and a creation patch.
        deletion = "diff --git a/x b/x\n--- a/x\n+++ /dev/null\n@@ -1 +0,0 @@\n-target\n"
        for module in (euler.prescan, generay.time_prescan, freeman.freeman_prescan):
            with self.subTest(module=module.__name__):
                self.assertEqual(sorted(module.parse_added_lines(deletion + _patch("a\nb\n"))), [1, 2])

    def test_separator_adds_no_range(self):
        patch = "@@ -1 +1 @@\n+x\x0c@@ -1 +5000,9 @@\n"
        for module in (euler.quality_reply, generay.time_reply):
            with self.subTest(module=module.__name__):
                self.assertEqual(module.hunk_ranges(patch), (range(1, 2),))


class ManifestShapeTest(TreeCase):
    """A manifest with an unexpected shape gets a warning, and other checks still run."""

    def test_malformed_manifest_keeps_checks(self):
        for name, texts in MALFORMED_MANIFESTS.items():
            for text in texts:
                with self.subTest(manifest=name, text=text):
                    items = self.euler_items({name: text, "a.py": EMPTY_CATCH})
                    self.assertIn("M1", {item["class"] for item in items})
                    (self.tree / name).unlink()


class ProjectFindingTest(TreeCase):
    """A project finding cites a file that the prescan filter keeps."""

    def test_lone_lockfile_change_reported(self):
        self.write("package.json", '{"dependencies": {}}')
        items = self.euler_items({"package-lock.json": "{}\n"})
        found = [(item["class"], item["file"]) for item in items]
        self.assertIn(("D2", "package-lock.json"), found)

    def test_excluded_source_keeps_finding(self):
        items = self.euler_items({"a_gen.py": "a = 0\n", "b.py": "b = 0\n"}, exclude="a_gen.py")
        self.assertEqual([item["file"] for item in items if item["class"] == "C3"], ["b.py"])


class FreemanParserLimitTest(TreeCase):
    """A file that exhausts the parser becomes unreviewed and stops nothing."""

    def test_deep_changed_file_unreviewed(self):
        files = {"deep.py": DEEP_PYTHON, "test_a.py": SLEEPING_TEST}
        result = self.context(freeman, files, dict(FREEMAN_OPTIONS))
        self.assertEqual(result["unreviewed"], ["deep.py"])
        self.assertIn("T6.2a", {item["check"] for item in result["context"]["prescan"]})

    def test_deep_indexed_test_skipped(self):
        self.write("test_deep.py", DEEP_PYTHON)
        result = self.context(freeman, {"app.py": "def run():\n    return 1\n"}, dict(FREEMAN_OPTIONS))
        self.assertEqual(result["unreviewed"], [])
        self.assertEqual(result["context"]["test_index"][0]["skipped_tests"], 1)


class ReplyShapeTest(unittest.TestCase):
    """A malformed reply yields problems for the retry, never an exception."""

    def problems(self, **changes) -> list[str]:
        payload = {"schema_version": "1", "mode": "PR", "verdict": "APPROVE", "findings": [], "prescan": []}
        payload.update(changes)
        reply = "VERDICT: APPROVE\nVERDICT_JSON: " + json.dumps(payload)
        envelope = {"TRUSTED_CONTEXT": {"persona": "generay"}, "REVIEW_TARGET": {"files": {"a.py": _patch("a\n")}}}
        return generay.validate_reply(payload, reply, envelope)

    def test_unhashable_check_reported(self):
        for value in (["C9.1"], {"id": "C9.1"}):
            with self.subTest(value=value):
                problems = self.problems(findings=[{"check": value, "severity": value, "file": "a.py", "line": 1}])
                self.assertTrue(any("unknown check" in item for item in problems), problems)

    def test_unhashable_escalation_reported(self):
        problems = self.problems(escalations=[{"check": ["C9.1"], "decision": "d"}])
        self.assertIn("escalations need a known check and the missing decision", problems)

    def test_unhashable_prescan_id_reported(self):
        problems = self.problems(prescan=[{"id": ["P1"], "status": "dismissed", "reason": "r"}])
        self.assertTrue(any("prescan entries need an id" in item for item in problems), problems)


class EulerReplyTest(unittest.TestCase):
    """The euler hook checks finding lines and honors the narration fallback."""

    def problems(self, line: int, narration: str = "", **flags) -> list[str]:
        finding = {
            "severity": "HIGH",
            "class": "M1",
            "file": "a.py",
            "line": line,
            "title": "t",
            "confidence": "certain",
        }
        payload = {"schema_version": "1", "mode": "PR", "verdict": "BLOCK", "findings": [finding], "prescan": []}
        reply = f"{narration}VERDICT: BLOCK\nVERDICT_JSON: {json.dumps(payload)}"
        target = {"files": {"a.py": _patch("a\nb\n")}, "prescan": [], "unreviewed": []}
        envelope = {"TRUSTED_CONTEXT": {"persona": "euler"}, "REVIEW_TARGET": target, **flags}
        return euler.validate_reply(payload, reply, envelope)

    def test_line_outside_diff_rejected(self):
        self.assertEqual(self.problems(2), [])
        self.assertIn("finding line 999 is outside the review target for a.py", self.problems(999))

    def test_fallback_allows_narration(self):
        self.assertIn("report contains process narration", self.problems(2, "Let me check this.\n"))
        self.assertEqual(self.problems(2, "Let me check this.\n", allow_narration=True), [])


if __name__ == "__main__":
    unittest.main()
