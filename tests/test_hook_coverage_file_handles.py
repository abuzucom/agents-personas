"""Test that the hook coverage baseline test closes every file it reads.

test_every_recorded_function_still_exists reads each recorded hook file.
An unclosed read raises ResourceWarning only when the file object is
collected. The plain suite reports that warning and still passes. This
test records every ResourceWarning across one run and a forced collection.
"""

import gc
import unittest
import warnings

from tests import test_check_hook_coverage

TARGET_TEST = "test_every_recorded_function_still_exists"


class HookFileHandleTest(unittest.TestCase):
    """The baseline test leaves no hook file open."""

    def test_baseline_reads_close_files(self):
        case = test_check_hook_coverage.BaselineFileTest(TARGET_TEST)
        result = unittest.TestResult()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", ResourceWarning)
            case.run(result)
            # An unclosed file warns from its finalizer, so collect inside the block.
            gc.collect()
        self.assertTrue(result.wasSuccessful(), result.errors + result.failures)
        if result.skipped:
            self.skipTest("no hook coverage baseline to read")
        leaked = [str(item.message) for item in caught if issubclass(item.category, ResourceWarning)]
        self.assertEqual(leaked, [])


if __name__ == "__main__":
    unittest.main()
