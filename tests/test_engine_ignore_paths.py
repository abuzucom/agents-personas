"""Test the per-mode ignore_paths manifest key end to end.

A review mode can list glob patterns in ignore_paths. The build stage drops
every changed file that matches before the persona hook, the chunker, and the
envelopes see it. The model never receives the path or its patch. An ignored
file is not unreviewed, so it never forces NEEDS-HUMAN.
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ENGINE_DIR = REPO_ROOT / "engine"


def _load(name: str):
    """Load one engine module by path, the way the workflows run it."""
    spec = importlib.util.spec_from_file_location(name, ENGINE_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


from tests import engine_loader

with engine_loader.isolated_imports():
    reviewers = _load("reviewers")
    builder = _load("build_pr_case")
    review_output = _load("review_output")
    run_review = _load("run_review")

GIT_ENV = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
}
CHANGELOG_TEXT = "## [2.76.12] (2026-12-06)\n- Narrow the gate.\n"
APP_TEXT = "import subprocess\nsubprocess.run(['ls'])\n"


def _git(repo: Path, *args: str) -> str:
    """Run git in the fixture repository and return stripped stdout."""
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True, env=GIT_ENV)
    return result.stdout.strip()


class ChangelogRepository(unittest.TestCase):
    """Create a base commit and a head that changes code and changelogs."""

    head_files = {"app.py": APP_TEXT, "CHANGELOG.md": CHANGELOG_TEXT, "pkg/CHANGELOG.md": CHANGELOG_TEXT}

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name) / "repo"
        self.out = Path(self.temp.name) / "out"
        self.repo.mkdir()
        _git(self.repo, "init", "-q", "-b", "main")
        _git(self.repo, "config", "maintenance.auto", "false")
        (self.repo / "keep.txt").write_text("base\n", encoding="utf-8")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-q", "-m", "base")
        self.base = _git(self.repo, "rev-parse", "HEAD")
        for path, text in self.head_files.items():
            (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / path).write_text(text, encoding="utf-8")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-q", "-m", "head")
        self.head = _git(self.repo, "rev-parse", "HEAD")

    def tearDown(self):
        self.temp.cleanup()

    def build(self, **overrides) -> dict:
        """Build the case and return manifest.json."""
        values = {
            "repo": self.repo,
            "base": self.base,
            "head": self.head,
            "out_dir": self.out,
            "persona": "foucault",
            "mode": "security",
            "title": "Title",
            "body": "Body",
            "pr_number": 7,
            "max_chunks": 20,
            "max_envelope_bytes": 200_000,
        }
        values.update(overrides)
        builder.build(builder.BuildOptions(**values))
        return json.loads((self.out / "manifest.json").read_text(encoding="utf-8"))

    def envelope_texts(self, out_dir: Path) -> list[str]:
        """Return the raw text of every envelope under out_dir."""
        return [path.read_text(encoding="utf-8") for path in sorted((out_dir / "envelopes").glob("*.json"))]


class BuilderIgnorePathsTest(ChangelogRepository):
    """build() removes ignored files before the model input exists."""

    def test_ignored_files_leave_envelopes(self):
        manifest = self.build(ignore_paths=("**/CHANGELOG.md",))
        texts = self.envelope_texts(self.out)
        self.assertEqual(len(texts), 1)
        self.assertNotIn("CHANGELOG", texts[0])
        self.assertNotIn("2.76.12", texts[0])
        self.assertIn("app.py", texts[0])
        self.assertEqual(manifest["changed_files"], ["app.py"])
        self.assertEqual(manifest["unreviewed"], [])
        self.assertEqual(manifest["ignored"], ["CHANGELOG.md", "pkg/CHANGELOG.md"])

    def test_default_build_keeps_every_file(self):
        manifest = self.build()
        self.assertEqual(sorted(manifest["changed_files"]), ["CHANGELOG.md", "app.py", "pkg/CHANGELOG.md"])
        self.assertEqual(manifest["ignored"], [])

    def test_hook_sees_no_ignored_file(self):
        seen = {}

        class RecordingHooks:
            """Record the changed list and patches the hook receives."""

            @staticmethod
            def case_context(head_dir, changed, patches, options):
                seen["changed"] = list(changed)
                seen["patches"] = sorted(patches)
                return {"context": {}, "unreviewed": []}

        self.build(ignore_paths=("**/CHANGELOG.md",), hooks=RecordingHooks())
        self.assertEqual(seen, {"changed": ["app.py"], "patches": ["app.py"]})


class OnlyIgnoredFilesTest(ChangelogRepository):
    """A pull request that changes only ignored files yields no chunk."""

    head_files = {"CHANGELOG.md": CHANGELOG_TEXT}

    def test_only_ignored_files_approve(self):
        manifest = self.build(ignore_paths=("**/CHANGELOG.md",))
        self.assertEqual(manifest["chunks"], [])
        self.assertEqual(manifest["unreviewed"], [])
        verdict, _ = review_output.combine_verdicts([], manifest["unreviewed"])
        self.assertEqual(verdict, "APPROVE")


class FoucaultBuildStageTest(ChangelogRepository):
    """The foucault security build stage applies the manifest ignore_paths."""

    def run_build(self, mode: str) -> dict:
        """Run the engine build stage for one foucault mode."""
        options = run_review.RunOptions(
            root=REPO_ROOT,
            persona="foucault",
            mode=mode,
            repo=self.repo,
            base=self.base,
            head=self.head,
            pr_number=7,
            out_dir=self.out,
            title="Title",
            body="Body",
            stage="build",
        )
        run_review.run_mode(options)
        return json.loads((self.out / "case" / "manifest.json").read_text(encoding="utf-8"))

    def test_security_mode_drops_changelogs(self):
        manifest = self.run_build("security")
        self.assertEqual(manifest["changed_files"], ["app.py"])
        self.assertEqual(manifest["ignored"], ["CHANGELOG.md", "pkg/CHANGELOG.md"])
        for text in self.envelope_texts(self.out / "case"):
            self.assertNotIn("CHANGELOG", text)

    def test_cli_build_drops_changelogs(self):
        out_dir = self.out / "cli"
        command = [
            sys.executable,
            str(ENGINE_DIR / "build_pr_case.py"),
            "--root",
            str(REPO_ROOT),
            "--persona",
            "foucault",
            "--mode",
            "security",
            "--repo",
            str(self.repo),
            "--base",
            self.base,
            "--head",
            self.head,
            "--pr-number",
            "7",
            "--out-dir",
            str(out_dir),
        ]
        subprocess.run(command, capture_output=True, text=True, check=True, env=GIT_ENV)
        manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["changed_files"], ["app.py"])
        for text in self.envelope_texts(out_dir):
            self.assertNotIn("CHANGELOG", text)


class IgnorePathsSchemaTest(unittest.TestCase):
    """validate_persona accepts a pattern list and names each defect."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def findings(self, ignore_paths) -> list[str]:
        """Write a one-mode persona with ignore_paths and return its findings."""
        persona_dir = self.root / "reviewers" / "sample"
        persona_dir.mkdir(parents=True, exist_ok=True)
        (persona_dir / "PROMPT.md").write_text("# Prompt\n", encoding="ascii")
        manifest = {
            "persona": "sample",
            "function": "security",
            "modes": {
                "security": {"prompt": "PROMPT.md", "review": True, "default": True, "ignore_paths": ignore_paths}
            },
        }
        (persona_dir / "reviewer.json").write_text(json.dumps(manifest), encoding="utf-8")
        return reviewers.validate_persona(persona_dir)

    def assert_rejected(self, ignore_paths):
        """Assert one finding names ignore_paths."""
        self.assertTrue(any("ignore_paths" in item for item in self.findings(ignore_paths)), ignore_paths)

    def test_pattern_list_is_valid(self):
        self.assertEqual(self.findings(["CHANGELOG.md", "**/CHANGELOG.md"]), [])

    def test_non_list_is_rejected(self):
        self.assert_rejected("CHANGELOG.md")

    def test_empty_list_is_rejected(self):
        self.assert_rejected([])

    def test_non_string_entry_is_rejected(self):
        self.assert_rejected([7])

    def test_absolute_pattern_is_rejected(self):
        self.assert_rejected(["/CHANGELOG.md"])

    def test_parent_segment_is_rejected(self):
        self.assert_rejected(["../CHANGELOG.md"])

    def test_exclusion_prefix_is_rejected(self):
        self.assert_rejected(["!CHANGELOG.md"])

    def test_blank_pattern_is_rejected(self):
        self.assert_rejected([" "])

    def test_too_many_patterns_rejected(self):
        self.assert_rejected([f"file{index}.md" for index in range(reviewers.MAX_IGNORE_PATTERNS + 1)])

    def test_foucault_security_ignores_changelog(self):
        _, manifest = reviewers.load_persona(REPO_ROOT, "foucault")
        self.assertEqual(manifest["modes"]["security"]["ignore_paths"], ["**/CHANGELOG.md"])


if __name__ == "__main__":
    unittest.main()
