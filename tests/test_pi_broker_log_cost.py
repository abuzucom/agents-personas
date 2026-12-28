#!/usr/bin/env python3
"""The pi broker bounds its audit log parsing and keeps every tamper verdict.

The tests count JSON parses instead of seconds, so a slow runner changes no
result.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
BROKER = ROOT / "broker" / "pi_broker.py"
SMALL_LOG = 10
LARGE_LOG = 600
NEW_RECORDS = 3
# The checkpoint document costs one parse beside the new records.
CHECKPOINT_PARSES = 1


def load_broker():
    """Return a fresh broker module loaded from the broker directory."""
    spec = importlib.util.spec_from_file_location("pi_broker_log_cost", BROKER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LogCase(unittest.TestCase):
    """Build a chained log in a private state directory."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.state = Path(temporary.name).resolve()
        self.broker = load_broker()
        self.log = self.broker.log_path(self.state)

    def add_records(self, count: int) -> None:
        """Append valid records without a disk sync per record."""
        lines = self.lines()
        previous = json.loads(lines[-1])["digest"] if lines else ""
        start = len(lines)
        for index in range(count):
            record = {"decision": "allow", "index": start + index, "previous": previous}
            record["digest"] = previous = self.broker.line_digest(record, previous)
            lines.append(json.dumps(record, sort_keys=True, separators=(",", ":")))
        self.write_lines(lines)

    def lines(self) -> list:
        """Return the current log lines."""
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.is_file() else []

    def write_lines(self, lines: list) -> None:
        """Replace the log content."""
        self.log.write_bytes("".join(f"{line}\n" for line in lines).encode("utf-8"))

    def parses(self, function) -> int:
        """Return how many JSON documents one call parses."""
        with mock.patch.object(self.broker.json, "loads", wraps=json.loads) as loads:
            function()
        return loads.call_count

    def checkpointed(self, count: int = LARGE_LOG) -> None:
        """Build a log and let one clean check write its checkpoint."""
        self.add_records(count)
        self.assertEqual(self.broker.verify_audit_chain(self.state), "")
        self.assertTrue(self.broker.checkpoint_path(self.state).is_file())


class AppendCostTest(LogCase):
    """An append reads the last record only."""

    def test_append_parses_one_record(self):
        for count in (SMALL_LOG, LARGE_LOG):
            with self.subTest(count=count):
                self.add_records(count)
                parsed = self.parses(
                    lambda: self.broker.append_record(self.log, {"decision": "allow"}))
                self.assertEqual(parsed, 1)
        self.assertEqual(self.broker.verify_audit_chain(self.state, full=True), "")

    def test_append_starts_empty_log(self):
        self.broker.append_record(self.log, {"decision": "allow"})
        self.assertEqual(json.loads(self.lines()[0])["previous"], "")

    def test_append_accepts_long_line(self):
        self.broker.append_record(self.log, {"reason": "x" * (self.broker.MAX_AUDIT_LINE_BYTES - 300)})
        self.broker.append_record(self.log, {"decision": "allow"})
        self.assertEqual(self.broker.verify_audit_chain(self.state, full=True), "")

    def test_append_skips_trailing_blanks(self):
        self.add_records(2)
        self.log.write_bytes(self.log.read_bytes() + b"\n\n")
        self.broker.append_record(self.log, {"decision": "allow"})
        self.assertEqual(self.broker.verify_audit_chain(self.state, full=True), "")

    def test_append_refuses_unreadable_tail(self):
        for tail in (b"not json\n", b"[1]\n", b"x" * (3 * self.broker.MAX_AUDIT_LINE_BYTES)):
            with self.subTest(tail=tail[:10]):
                self.write_lines([])
                self.add_records(2)
                before = self.log.read_bytes() + tail
                self.log.write_bytes(before)
                with self.assertRaises((OSError, ValueError)):
                    self.broker.append_record(self.log, {"decision": "allow"})
                self.assertEqual(self.log.read_bytes(), before)


class CheckpointTest(LogCase):
    """A checkpoint replaces parsing. A failed match runs the full scan."""

    def test_check_parses_new_records(self):
        self.checkpointed()
        self.add_records(NEW_RECORDS)
        parsed = self.parses(lambda: self.broker.verify_audit_chain(self.state))
        self.assertEqual(parsed, NEW_RECORDS + CHECKPOINT_PARSES)

    def test_small_log_writes_no_checkpoint(self):
        self.add_records(SMALL_LOG)
        self.assertEqual(self.broker.verify_audit_chain(self.state), "")
        self.assertFalse(self.broker.checkpoint_path(self.state).exists())

    def test_tampering_matches_full_scan(self):
        self.checkpointed()
        self.add_records(NEW_RECORDS)
        clean = self.lines()
        changed = clean[5].replace("allow", "deny")
        cases = {
            "changed old": [*clean[:5], changed, *clean[6:]],
            "swapped": [*clean[:5], clean[6], clean[5], *clean[7:]],
            "removed interior": [*clean[:5], *clean[6:]],
            "removed first": clean[1:],
            "changed new": [*clean[:-1], clean[-1].replace("allow", "deny")],
            "inserted": [*clean[:5], clean[5], *clean[5:]],
            "not json": [*clean[:5], "{", *clean[6:]],
            "not object": [*clean, "[1]"],
        }
        for name, lines in cases.items():
            with self.subTest(case=name):
                self.write_lines(lines)
                failure = self.broker.verify_audit_chain(self.state)
                self.assertNotEqual(failure, "")
                self.assertEqual(failure, self.broker.verify_audit_chain(self.state, full=True))

    def test_bad_checkpoint_runs_full_scan(self):
        self.checkpointed()
        path = self.broker.checkpoint_path(self.state)
        good = json.loads(path.read_text(encoding="utf-8"))
        cases = [b"", b"{", b"[]", b"\xff", b" " * 100_000]
        cases += [json.dumps({**good, **change}).encode("utf-8") for change in (
            {"version": 99}, {"offset": -1}, {"offset": True}, {"offset": "1"},
            {"offset": good["offset"] * 2}, {"sha256": "0" * 64}, {"digest": ""}, {"digest": None})]
        for content in cases:
            with self.subTest(content=content[:80]):
                path.write_bytes(content)
                parsed = self.parses(
                    lambda: self.assertEqual(self.broker.verify_audit_chain(self.state), ""))
                self.assertGreaterEqual(parsed, LARGE_LOG)
                self.assertEqual(json.loads(path.read_text(encoding="utf-8")), good)

    def test_cut_log_still_verifies(self):
        self.checkpointed()
        self.write_lines(self.lines()[:SMALL_LOG])
        self.assertEqual(self.broker.verify_audit_chain(self.state), "")
        self.assertEqual(self.broker.verify_audit_chain(self.state, full=True), "")

    def test_open_line_gets_no_checkpoint(self):
        self.add_records(LARGE_LOG)
        self.log.write_bytes(self.log.read_bytes().rstrip(b"\n"))
        self.assertEqual(self.broker.verify_audit_chain(self.state), "")
        self.assertFalse(self.broker.checkpoint_path(self.state).exists())

    def test_failed_write_keeps_verdict(self):
        self.add_records(LARGE_LOG)
        output, errors = io.StringIO(), io.StringIO()
        with mock.patch.object(self.broker.os, "replace", side_effect=OSError("disk full")), \
                contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            self.assertEqual(self.broker.verify_audit_chain(self.state), "")
        self.assertEqual(output.getvalue(), "")
        self.assertIn("checkpoint", errors.getvalue())
        self.assertEqual([item.name for item in self.state.iterdir()], [self.log.name])

    def test_full_scan_writes_nothing(self):
        self.add_records(LARGE_LOG)
        self.assertEqual(self.broker.verify_audit_chain(self.state, full=True), "")
        self.assertFalse(self.broker.checkpoint_path(self.state).exists())

    def test_status_catches_forged_checkpoint(self):
        # The agent's own user can write the state directory. The full scan
        # of the status command still reports an edit behind a forged hash.
        self.checkpointed()
        lines = self.lines()
        lines[5] = lines[5].replace("allow", "deny")
        self.write_lines(lines)
        path = self.broker.checkpoint_path(self.state)
        forged = json.loads(path.read_text(encoding="utf-8"))
        content = self.log.read_bytes()
        forged.update(offset=len(content), sha256=hashlib.sha256(content).hexdigest())
        path.write_text(json.dumps(forged), encoding="utf-8")
        self.assertEqual(self.broker.verify_audit_chain(self.state), "")
        output = io.StringIO()
        with mock.patch.object(self.broker, "state_directory", return_value=self.state), \
                contextlib.redirect_stdout(output):
            self.broker.status_command()
        self.assertIn("digest", json.loads(output.getvalue())["chain_failure"])


if __name__ == "__main__":
    unittest.main()
