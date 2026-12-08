"""Test option validation on every path of engine/build_bundle.py.

render validates options that a caller passes, as load_options does for the
file. A disclaimer of only whitespace is refused. The command line refuses a
manifest that breaks require_every_tier with exit code 1 and a recovery
action.
"""

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BUILDER_PATH = REPO_ROOT / "engine" / "build_bundle.py"
BOTH_TIERS = {"eu": {"standard": ["AUDIT.md"], "full": ["AUDIT.md"]}}
ONE_TIER = {"eu": {"standard": ["AUDIT.md"]}}
TIER_ERROR = (
    "error: bundles.json: scope 'eu' omits the 'full' tier. "
    "bundle_options.json requires every scope to declare standard, full.\n"
)
DISCLAIMER_ERROR = "bundle_options.json: 'disclaimer' must be a non-empty string on one line."


def _load_builder():
    spec = importlib.util.spec_from_file_location("engine_build_bundle_option_checks", BUILDER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


builder = _load_builder()


def _make_persona(parent: Path, manifest: dict, options: object = None) -> Path:
    root = parent / "persona"
    root.mkdir()
    (root / "AUDIT.md").write_text("# Hub\n", encoding="utf-8")
    (root / "bundles.json").write_text(json.dumps(manifest), encoding="utf-8")
    if options is not None:
        (root / "bundle_options.json").write_text(json.dumps(options), encoding="utf-8")
    return root


class ExplicitOptionsTest(unittest.TestCase):
    """render refuses invalid options that a caller passes."""

    def test_render_refuses_multiline_disclaimer(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp), BOTH_TIERS)
            with self.assertRaises(builder.BundleError) as caught:
                builder.render(root, "eu", "standard", BOTH_TIERS, options={"disclaimer": "a\nb"})
        self.assertEqual(str(caught.exception), DISCLAIMER_ERROR)

    def test_render_refuses_unknown_option(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp), BOTH_TIERS)
            with self.assertRaises(builder.BundleError) as caught:
                builder.render(root, "eu", "standard", BOTH_TIERS, options={"banner": True})
        self.assertEqual(
            str(caught.exception),
            "bundle_options.json: unknown option 'banner'. Use one of declare_scope, require_every_tier, disclaimer.",
        )

    def test_render_uses_explicit_disclaimer(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp), BOTH_TIERS, {"disclaimer": "From file."})
            text = builder.render(root, "eu", "standard", BOTH_TIERS, options={"disclaimer": "Passed in."})
        self.assertIn("\n\nPassed in.\n\n", text)
        self.assertNotIn("From file.", text)


class WhitespaceDisclaimerTest(unittest.TestCase):
    """A disclaimer of only whitespace is refused."""

    def test_whitespace_disclaimer_is_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp), BOTH_TIERS, {"disclaimer": "   "})
            with self.assertRaises(builder.BundleError) as caught:
                builder.load_manifest(root)
        self.assertEqual(str(caught.exception), DISCLAIMER_ERROR)


class CommandLineTierRuleTest(unittest.TestCase):
    """The command line refuses a scope that omits a required tier."""

    def test_main_refuses_missing_tier(self):
        stderr = io.StringIO()
        with tempfile.TemporaryDirectory() as temp:
            root = _make_persona(Path(temp), ONE_TIER, {"require_every_tier": True})
            with contextlib.redirect_stderr(stderr):
                exit_code = builder.main([str(root)])
            written = (root / "bundles").exists()
        self.assertEqual(exit_code, 1)
        self.assertEqual(stderr.getvalue(), TIER_ERROR)
        self.assertFalse(written)


if __name__ == "__main__":
    unittest.main()
