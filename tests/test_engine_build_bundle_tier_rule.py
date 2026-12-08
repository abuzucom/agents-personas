"""Test that engine/build_bundle.py enforces require_every_tier on every render path.

load_manifest checks the rule on the build path. render also checks it, so
a caller that builds a manifest without load_manifest cannot write a bundle
that breaks the rule. load_manifest takes already loaded options, so one
build parses bundle_options.json once.
"""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BUILDER_PATH = REPO_ROOT / "engine" / "build_bundle.py"
ONE_TIER = {"eu": {"standard": ["AUDIT.md"]}}
BOTH_TIERS = {"eu": {"standard": ["AUDIT.md"], "full": ["AUDIT.md"]}}
REQUIRE_TIERS = {"require_every_tier": True}


def _load_builder():
    spec = importlib.util.spec_from_file_location("engine_build_bundle_tier_rule", BUILDER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


builder = _load_builder()


def _make_persona(parent: Path, options: object = None) -> Path:
    root = parent / "havel"
    root.mkdir()
    (root / "AUDIT.md").write_text("# Hub\n", encoding="utf-8")
    (root / "bundles.json").write_text(json.dumps(BOTH_TIERS), encoding="utf-8")
    if options is not None:
        (root / "bundle_options.json").write_text(json.dumps(options), encoding="utf-8")
    return root


class RenderTierRuleTest(unittest.TestCase):
    """render refuses a manifest that breaks require_every_tier."""

    def test_render_refuses_file_option(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp), REQUIRE_TIERS)
            with self.assertRaisesRegex(builder.BundleError, "omits the 'full' tier"):
                builder.render(root, "eu", "standard", ONE_TIER)

    def test_render_refuses_explicit_option(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp))
            with self.assertRaisesRegex(builder.BundleError, "omits the 'full' tier"):
                builder.render(root, "eu", "standard", ONE_TIER, options=REQUIRE_TIERS)

    def test_render_accepts_one_tier(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp))
            text = builder.render(root, "eu", "standard", ONE_TIER)
        self.assertIn("# Hub", text)


class ManifestOptionsArgumentTest(unittest.TestCase):
    """load_manifest uses options passed by the caller."""

    def test_passed_options_skip_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp))
            (root / "bundle_options.json").write_text("{not json", encoding="utf-8")
            manifest = builder.load_manifest(root, options={})
        self.assertEqual(manifest, BOTH_TIERS)

    def test_passed_options_enforce_tiers(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp))
            (root / "bundles.json").write_text(json.dumps(ONE_TIER), encoding="utf-8")
            with self.assertRaisesRegex(builder.BundleError, "omits the 'full' tier"):
                builder.load_manifest(root, options=REQUIRE_TIERS)


if __name__ == "__main__":
    unittest.main()
