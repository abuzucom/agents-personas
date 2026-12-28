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
    """The scan finds empty catch blocks and bounds the text it reads per block."""

    def test_unclosed_catch_stops_early(self):
        self.assertEqual(_catch_lines("catch(\ncatch(\ncatch(e) {}\n"), [1])
        limit = text_scan.MAX_BINDING_CHARS
        self.assertEqual(_catch_lines("catch(" + "x" * limit + ") {}"), [1])
        self.assertEqual(_catch_lines("catch(" + "x" * (limit + 1) + ") {}"), [])
        # Only a start within the limit of the closing parenthesis matches, so
        # repeated unclosed text never costs quadratic time.
        opening = "catch(\n"
        reachable = (limit - 1) // len(opening)
        count = 2 * limit
        self.assertEqual(_catch_lines(opening * count + ") {}"), [count - reachable])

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

    def test_nested_parenthesis_reported(self):
        for text in (
            "try { a(); } catch ({ code = f( }) {}",
            "try { a(); } catch (e(x)) {}",
            "try { a(); } catch ({ code = f(), text = g(1) }) {}",
            'try { a(); } catch ({ text = "(" }) {}',
        ):
            with self.subTest(text=text):
                self.assertEqual(_catch_lines(text), [1])

    def test_handled_catch_skipped(self):
        self.assertEqual(_catch_lines("try { a(); } catch (e) { log(e); }\npromise.catch(() => {});\n"), [])


if __name__ == "__main__":
    unittest.main()
