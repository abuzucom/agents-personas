#!/usr/bin/env python3
"""The adoption report parses the whole token expiry header.

An unreadable header must produce a warning. A silent drop hides
an approaching token expiry.
"""
import datetime
import sys
import unittest
from pathlib import Path

# scripts/ is never on the path, however the suite is launched.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import report_adoption_status as report

REPORT_DATE = datetime.date(2026, 1, 4)
FAR_EXPIRY = "2026-12-31 00:00:00 UTC"
# 21:00 at UTC-5 on January 9 is 02:00 UTC on January 10.
OFFSET_EXPIRY = "2026-01-09 21:00:00 -0500"
OFFSET_EXPIRY_UTC_DATE = "2026-01-10"
OFFSET_EXPIRY_DAYS = "6 days"
UNPARSED_EXPIRY = "next Tuesday"
MULTILINE_EXPIRY = "next\r\nTuesday"


class DescribeExpiryTest(unittest.TestCase):
    """describe_expiry reports near, distant, absent, and unparsed expiries."""

    def test_distant_expiry_stays_silent(self):
        self.assertIsNone(report.describe_expiry(FAR_EXPIRY, REPORT_DATE))

    def test_absent_expiry_stays_silent(self):
        self.assertIsNone(report.describe_expiry(None, REPORT_DATE))

    def test_offset_expiry_uses_utc(self):
        warning = report.describe_expiry(OFFSET_EXPIRY, REPORT_DATE)
        self.assertIn(OFFSET_EXPIRY_UTC_DATE, warning)
        self.assertIn(OFFSET_EXPIRY_DAYS, warning)

    def test_unparsed_expiry_warns(self):
        warning = report.describe_expiry(UNPARSED_EXPIRY, REPORT_DATE)
        self.assertIn(UNPARSED_EXPIRY, warning)
        self.assertIn("cannot read", warning)
        self.assertIn("by hand", warning)

    def test_unparsed_expiry_stays_single_line(self):
        warning = report.describe_expiry(MULTILINE_EXPIRY, REPORT_DATE)
        self.assertNotIn("\n", warning)
        self.assertNotIn("\r", warning)


if __name__ == "__main__":
    unittest.main()
