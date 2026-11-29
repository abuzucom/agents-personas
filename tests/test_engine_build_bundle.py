"""Test the shared bundle builder in engine/build_bundle.py.

The builder joins a persona hub and its detail files into one prompt. The
header names the persona from its directory. --check fails on any byte
difference without writing.
"""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BUILDER_PATH = REPO_ROOT / "engine" / "build_bundle.py"


def _load_builder():
    spec = importlib.util.spec_from_file_location("engine_build_bundle", BUILDER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


builder = _load_builder()


def _make_persona(parent: Path, name: str = "freeman", detail_names=("T1.md", "T2.md")) -> Path:
    root = parent / name
    (root / "docs" / "checks").mkdir(parents=True)
    (root / "AUDIT.md").write_text("# Hub\n", encoding="utf-8")
    for detail in detail_names:
        (root / "docs" / "checks" / detail).write_text(f"# {detail}\n", encoding="utf-8")
    manifest = {"tests": {"full": ["AUDIT.md", "docs/checks/*.md"]}}
    (root / "bundles.json").write_text(json.dumps(manifest), encoding="utf-8")
    return root


class HeaderTest(unittest.TestCase):
    """The header names the persona, the scope, the tier, and the builder."""

    def test_header_names_persona(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp))
            manifest = builder.load_manifest(root)
            text = builder.render(root, "tests", "full", manifest)
        first_line = text.splitlines()[0]
        self.assertEqual(first_line, "# Freeman audit bundle: tests (full tier)")
        self.assertIn("engine/build_bundle.py", text)
        self.assertIn("Do not edit", text)

    def test_sources_follow_header(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp))
            text = builder.render(root, "tests", "full", builder.load_manifest(root))
        self.assertLess(text.index("# Hub"), text.index("# T1.md"))
        self.assertTrue(text.endswith("# T2.md\n"))


class OrderTest(unittest.TestCase):
    """Glob matches sort numeric filename segments as numbers."""

    def test_numeric_segments_sort_numerically(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp), detail_names=("T10.md", "T2.md", "T1.md"))
            sources = builder.resolve_sources(root, ["docs/checks/*.md"])
        self.assertEqual([path.name for path in sources], ["T1.md", "T2.md", "T10.md"])


class CheckModeTest(unittest.TestCase):
    """--check compares bundles with their sources and writes nothing."""

    def test_check_passes_after_build(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp))
            self.assertEqual(builder.main([str(root)]), 0)
            self.assertEqual(builder.main([str(root), "--check"]), 0)

    def test_check_fails_on_stale_bundle(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp))
            self.assertEqual(builder.main([str(root)]), 0)
            (root / "AUDIT.md").write_text("# Hub changed\n", encoding="utf-8")
            self.assertEqual(builder.main([str(root), "--check"]), 1)

    def test_check_fails_on_missing_bundle(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp))
            self.assertEqual(builder.main([str(root), "--check"]), 1)
            self.assertFalse((root / "bundles").exists())


class RefusalTest(unittest.TestCase):
    """Unusable manifests and paths fail with a recovery action."""

    def test_empty_glob_is_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp))
            with self.assertRaisesRegex(builder.BundleError, "resolves no file"):
                builder.resolve_sources(root, ["docs/absent/*.md"])

    def test_unknown_tier_is_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp))
            (root / "bundles.json").write_text(json.dumps({"tests": {"huge": ["AUDIT.md"]}}), encoding="utf-8")
            with self.assertRaisesRegex(builder.BundleError, "unknown tier"):
                builder.load_manifest(root)

    def test_outside_source_is_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp))
            (Path(temp) / "outside.md").write_text("outside\n", encoding="utf-8")
            with self.assertRaisesRegex(builder.BundleError, "outside the"):
                builder.resolve_sources(root, ["../outside.md"])

    def test_symlinked_output_is_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp))
            target = Path(temp) / "elsewhere"
            target.mkdir()
            (root / "bundles").symlink_to(target, target_is_directory=True)
            with self.assertRaisesRegex(builder.BundleError, "symlink"):
                builder.output_path(root, "tests", "full")


if __name__ == "__main__":
    unittest.main()
