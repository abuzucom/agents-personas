#!/usr/bin/env python3
"""The token expiry parser returns aware instants and a safe warning.

describe_expiry converts the parsed instant with astimezone. A naive value
would convert from the host zone. The unreadable-value warning reaches a
Markdown report. Control characters from the header must not pass.
"""
import datetime
import sys
import unittest
from pathlib import Path
from unittest import mock

# scripts/ is never on the path, however the suite is launched.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import report_adoption_status as report

REPORT_DATE = datetime.date(2026, 1, 4)
UTC_LABEL_EXPIRY = "2026-12-31 00:00:00 UTC"
OFFSET_EXPIRY = "2026-01-09 21:00:00 -0500"
HEADER_OFFSET = datetime.timedelta(hours=-5)
ZONELESS_FORMATS = (("%Y-%m-%d", None),)
ZONELESS_EXPIRY = "2026-01-09"
ESCAPE_EXPIRY = "bad\x1b[31mvalue"
ESCAPE_BYTE = "\x1b"
CONTROL_ONLY_EXPIRY = "\x1b\x07"


class ParseExpiryTest(unittest.TestCase):
    """parse_expiry returns an aware instant or None."""

    def test_utc_label_parses_aware(self):
        parsed = report.parse_expiry(UTC_LABEL_EXPIRY)
        self.assertEqual(parsed.utcoffset(), datetime.timedelta(0))

    def test_offset_format_keeps_offset(self):
        parsed = report.parse_expiry(OFFSET_EXPIRY)
        self.assertEqual(parsed.utcoffset(), HEADER_OFFSET)

    def test_zoneless_format_returns_none(self):
        with mock.patch.object(report, "EXPIRY_FORMATS", ZONELESS_FORMATS):
            self.assertIsNone(report.parse_expiry(ZONELESS_EXPIRY))


class UnreadableWarningTest(unittest.TestCase):
    """The unreadable-value warning stays printable and actionable."""

    def test_control_characters_removed(self):
        warning = report.describe_expiry(ESCAPE_EXPIRY, REPORT_DATE)
        self.assertNotIn(ESCAPE_BYTE, warning)
        self.assertIn("[31mvalue", warning)

    def test_control_only_value_dropped(self):
        warning = report.describe_expiry(CONTROL_ONLY_EXPIRY, REPORT_DATE)
        self.assertIn("cannot read", warning)
        self.assertNotIn("'", warning)
        self.assertTrue(warning.isprintable())

    def test_warning_names_token_variable(self):
        warning = report.describe_expiry(ESCAPE_EXPIRY, REPORT_DATE)
        self.assertIn(report.TOKEN_VARIABLE, warning)


if __name__ == "__main__":
    unittest.main()
