#!/usr/bin/env python3
"""The regime header check compares review dates against the UTC date.

A host-zone date makes the future-date failure depend on the machine. These
tests pin the UTC conversion and the injected date that main accepts.
"""

import contextlib
import datetime
import io
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from retrying_temp_directory import RetryingTemporaryDirectory
from test_havel_check_regime_refs import REGIME, build_tree, checker

FAILURE_EXIT = 1
UTC_MINUS_FIVE = datetime.timezone(datetime.timedelta(hours=-5))
# 22:00 at UTC-5 on March 1 is 03:00 UTC on March 2.
LATE_LOCAL_EVENING = datetime.datetime(2026, 3, 1, 22, 0, tzinfo=UTC_MINUS_FIVE)
UTC_DATE_OF_EVENING = datetime.date(2026, 3, 2)
REVIEW_DATE = datetime.date(2026, 3, 2)
DAY_BEFORE_REVIEW = datetime.date(2026, 3, 1)


class UtcDateTest(unittest.TestCase):
    """utc_date returns the UTC calendar date of an aware moment."""

    def test_utc_date_crosses_midnight(self):
        self.assertEqual(checker.utc_date(LATE_LOCAL_EVENING), UTC_DATE_OF_EVENING)

    def test_utc_date_rejects_naive(self):
        with self.assertRaises(ValueError):
            checker.utc_date(datetime.datetime(2026, 3, 1, 22, 0))


class InjectedDateTest(unittest.TestCase):
    """main judges the review date against the date it receives."""

    def _run(self, today: datetime.date) -> int:
        temp = RetryingTemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = build_tree(temp.name, regime=REGIME.format(date=REVIEW_DATE.isoformat()))
        return checker.main([str(root)], today=today)

    def test_review_date_today_passes(self):
        self.assertEqual(self._run(REVIEW_DATE), 0)

    def test_review_date_tomorrow_fails(self):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            status = self._run(DAY_BEFORE_REVIEW)
        self.assertEqual(status, FAILURE_EXIT)
        self.assertIn(f"gdpr.md: Last reviewed value {REVIEW_DATE}", errors.getvalue())
        self.assertIn(f"falls after the UTC date {DAY_BEFORE_REVIEW}", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
