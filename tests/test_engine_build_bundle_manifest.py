"""Test that engine/build_bundle.py refuses malformed tier source lists.

Each tier maps to a non-empty list of source path strings. A null, a
scalar, an empty list, or a list with a non-string item fails with a
BundleError that names the scope and the tier.
"""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BUILDER_PATH = REPO_ROOT / "engine" / "build_bundle.py"


def _load_builder():
    spec = importlib.util.spec_from_file_location("engine_build_bundle_manifest", BUILDER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


builder = _load_builder()
MALFORMED_SOURCES = {
    "null": None,
    "scalar": "AUDIT.md",
    "empty list": [],
    "non-string item": ["AUDIT.md", 7],
    "empty string item": [""],
}


def _write_manifest(parent: Path, sources: object) -> Path:
    root = parent / "freeman"
    root.mkdir()
    (root / "AUDIT.md").write_text("# Hub\n", encoding="utf-8")
    (root / "bundles.json").write_text(json.dumps({"tests": {"full": sources}}), encoding="utf-8")
    return root


class TierSourceTest(unittest.TestCase):
    """Malformed tier source lists fail inside the BundleError boundary."""

    def test_malformed_sources_are_refused(self):
        for label, sources in MALFORMED_SOURCES.items():
            with self.subTest(case=label), tempfile.TemporaryDirectory() as temp:
                root = _write_manifest(Path(temp), sources)
                with self.assertRaisesRegex(builder.BundleError, r"scope 'tests' tier 'full'"):
                    builder.load_manifest(root)

    def test_malformed_sources_fail_cleanly(self):
        for label, sources in MALFORMED_SOURCES.items():
            with self.subTest(case=label), tempfile.TemporaryDirectory() as temp:
                root = _write_manifest(Path(temp), sources)
                self.assertEqual(builder.main([str(root)]), 1)
                self.assertFalse((root / "bundles").exists())

    def test_string_list_sources_load(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _write_manifest(Path(temp), ["AUDIT.md"])
            self.assertEqual(builder.load_manifest(root), {"tests": {"full": ["AUDIT.md"]}})


if __name__ == "__main__":
    unittest.main()
