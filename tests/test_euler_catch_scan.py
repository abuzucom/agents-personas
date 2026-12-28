"""Test that the euler empty catch scan stays linear and keeps its matches."""

import unittest
from pathlib import Path

from tests import engine_loader

EULER_SCRIPTS = Path(__file__).resolve().parent.parent / "reviewers" / "euler" / "scripts"

with engine_loader.isolated_imports():
    prescan = engine_loader.load_module("catch_scan_euler_prescan", EULER_SCRIPTS / "prescan.py")

text_scan = prescan.quality_checks.text_scan


def _catch_lines(text: str) -> list[int]:
    return [item.line for item in text_scan.check_js_empty_catch(Path("a.js"), "a.js", text)]


class EmptyCatchScanTest(unittest.TestCase):
    """The scan finds empty catch blocks and never rescans unclosed ones."""

    def test_unclosed_catch_stops_early(self):
        # A scan that runs past the next parenthesis reports line 1. Repeated
        # unclosed text then costs quadratic time.
        self.assertEqual(_catch_lines("catch(\ncatch(\ncatch(e) {}\n"), [3])

    def test_empty_catch_forms_found(self):
        for text in (
            "try { a(); } catch {}",
            "try { a(); } catch(e){}",
            "try { a(); } catch (error) { }",
            "try { a(); } catch ({ code }) {\n}",
            "try { a(); } catch\n  (\n  error\n  )\n  {\n  }",
        ):
            with self.subTest(text=text):
                self.assertEqual(_catch_lines(text), [1])

    def test_nested_parenthesis_not_reported(self):
        # The bounded scan gives up a binding that holds another parenthesis.
        self.assertEqual(_catch_lines("try { a(); } catch ({ code = f( }) {}"), [])
        self.assertEqual(_catch_lines("try { a(); } catch (e(x)) {}"), [])

    def test_handled_catch_skipped(self):
        self.assertEqual(_catch_lines("try { a(); } catch (e) { log(e); }\npromise.catch(() => {});\n"), [])


if __name__ == "__main__":
    unittest.main()
