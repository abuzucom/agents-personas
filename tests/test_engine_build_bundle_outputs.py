"""Test that engine/build_bundle.py refuses manifests with colliding outputs.

Scope `tests` with tier `full` and scope `tests-full` with tier `standard`
both map to bundles/tests-full.md. A build would keep one bundle and a check
could never pass both. The builder refuses the manifest before any write.
"""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BUILDER_PATH = REPO_ROOT / "engine" / "build_bundle.py"


def _load_builder():
    spec = importlib.util.spec_from_file_location("engine_build_bundle_outputs", BUILDER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


builder = _load_builder()
COLLIDING_MANIFEST = {"tests": {"full": ["AUDIT.md"]}, "tests-full": {"standard": ["AUDIT.md"]}}


def _make_persona(parent: Path, manifest: dict) -> Path:
    root = parent / "freeman"
    root.mkdir()
    (root / "AUDIT.md").write_text("# Hub\n", encoding="utf-8")
    (root / "bundles.json").write_text(json.dumps(manifest), encoding="utf-8")
    return root


class CollisionTest(unittest.TestCase):
    """Two scope and tier pairs that share one output path fail."""

    def test_colliding_outputs_fail_build(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp), COLLIDING_MANIFEST)
            self.assertEqual(builder.main([str(root)]), 1)
            self.assertFalse((root / "bundles").exists())

    def test_colliding_outputs_fail_check(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp), COLLIDING_MANIFEST)
            self.assertEqual(builder.main([str(root), "--check"]), 1)

    def test_collision_names_both_pairs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp), COLLIDING_MANIFEST)
            with self.assertRaisesRegex(builder.BundleError, "tests-full.md"):
                builder.planned_outputs(root, builder.load_manifest(root))

    def test_distinct_outputs_pass_build(self):
        manifest = {"tests": {"full": ["AUDIT.md"], "standard": ["AUDIT.md"]}}
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp), manifest)
            self.assertEqual(builder.main([str(root)]), 0)
            self.assertTrue((root / "bundles" / "tests.md").is_file())
            self.assertTrue((root / "bundles" / "tests-full.md").is_file())


if __name__ == "__main__":
    unittest.main()
