"""Test that the generay line rules stay linear and keep the matches of their earlier forms.

The time budget reads CPU time. A regular expression search exposes no
operation count.
"""

import re
import time
import unittest
from pathlib import Path

from tests import engine_loader

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "reviewers" / "generay" / "scripts"

with engine_loader.isolated_imports():
    prescan = engine_loader.load_module("rule_cost_time_prescan", SCRIPTS_DIR / "time_prescan.py")

RULES = prescan.time_checks.text_rules.RULES
# A linear search needs milliseconds. A quadratic one needs seconds.
CPU_BUDGET_SECONDS = 0.5

# Each entry holds the rule message, the earlier pattern, and a costly line.
REWRITTEN = (
    (
        "equality polling for a target time",
        r"strftime\([^)]*\)\s*==\s*[\"']\d{2}:\d{2}|\.minute\s*==\s*0\s+and\s+\w+\.second\s*==\s*0",
        "strftime(" * 20_000,
    ),
    (
        "week-year or legacy year token in output",
        r"[\"'][^\"']*\bYYYY\b[^\"']*[\"']|%Y-W%V|\bgetYear\(\)",
        '"' + "YYYY " * 25_000,
    ),
    (
        "two-digit year parsed with a library pivot",
        r"[\"'][^\"']*%y[^\"']*[\"']|ofPattern\(\s*\"[^\"]*(?<!y)yy(?!y)",
        '"' + "%y" * 50_000,
    ),
    (
        "SimpleDateFormat SSS reads microseconds as milliseconds",
        r"SimpleDateFormat\([^)]*SSS",
        "SimpleDateFormat(" * 15_000,
    ),
    (
        "hardcoded NTP server IP",
        r"(?i)ntp\w*[\"']?\s*[:=,(]\s*[\"']?\d{1,3}(?:\.\d{1,3}){3}\b",
        "ntp" * 40_000,
    ),
    (
        "government server or stratum offered as authority",
        r"\b(?:time[\w-]*\.nist\.gov|t(?:ick|ock)\.usno\.navy\.mil)\b|(?i:\bstratum\s*[01]\b)",
        "time-" * 30_000,
    ),
    (
        "GNSS fix time compared with the system clock",
        r"Location\w*\.getTime\(\)|location\.time\b",
        "Location" * 25_000,
    ),
    ("unspecified date parsing", r"Date\.parse\(|parseInt\([^)]*(?i:date|time)", "parseInt(" * 20_000),
    ("overflowing month addition", r"\.setMonth\([^)]*\+", ".setMonth(" * 20_000),
)
SAMPLES = (
    'if now.strftime("%H:%M") == "09:30":',
    'x = f(); y = (now).strftime(FMT) == "09:30"',
    'strftime("%H") + strftime("%M") == "10:00"',
    'strftime(strftime("%H") == "10:00"',
    'strftime("%H") != "10:00"',
    "if t.minute == 0 and t.second == 0:",
    'ofPattern("YYYY-MM-dd")',
    "'AYYYY' + 'YYYY'",
    "'dd' YYYY 'mm'",
    '"YYYY',
    "d.getYear()",
    "strptime(s, '%d/%m/%y')",
    "'%y",
    "'a' %y 'b'",
    'ofPattern("dd/MM/yy")',
    'ofPattern("yyyy")',
    'new SimpleDateFormat("HH:mm:ss.SSS")',
    "new SimpleDateFormat(a) + SSS",
    "f(new SimpleDateFormat(SimpleDateFormat(SSS",
    'NTP_SERVER = "192.0.2.1"',
    "myntp_host: 192.0.2.1",
    "ntpntp(192.0.2.1",
    "ntp server 192.0.2.1",
    "ntp: 192.0.2",
    "server time.nist.gov",
    "server time-a-g.nist.gov iburst",
    "x-time-time.nist.gov",
    "xtime.nist.gov",
    "time.nist.govx",
    "TICK tick.usno.navy.mil",
    "stratum 1",
    "myLocation.getTime()",
    "LocationLocationX.getTime()",
    "Location.x.getTime()",
    "location.time",
    "parseInt(dateText)",
    "parseInt(a) + date",
    "parseInt(parseInt(TIME",
    "g(parseInt(x), parseInt(time))",
    "d.setMonth(d.getMonth() + 1)",
    "d.setMonth(m + 1)",
    "d.setMonth(a).setMonth(b+c",
    "d.setMonth(3) + 1",
)


def _rule(message: str):
    return next(item for item in RULES if item.message == message)


class RuleCostTest(unittest.TestCase):
    """Each rewritten rule reads a costly line once and matches the same samples."""

    def test_costly_lines_stay_linear(self):
        for message, _earlier, line in REWRITTEN:
            with self.subTest(rule=message):
                started = time.process_time()
                self.assertIsNone(_rule(message).pattern.search(line))
                self.assertLess(time.process_time() - started, CPU_BUDGET_SECONDS)

    def test_samples_match_earlier_pattern(self):
        for message, earlier, _line in REWRITTEN:
            reference = re.compile(earlier)
            matched = [line for line in SAMPLES if reference.search(line)]
            with self.subTest(rule=message):
                self.assertTrue(matched)
                self.assertEqual([line for line in SAMPLES if _rule(message).pattern.search(line)], matched)


if __name__ == "__main__":
    unittest.main()
