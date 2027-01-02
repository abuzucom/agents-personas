#!/usr/bin/env python3
"""Validate a model review report against TIME.md, SYNC.md, and the envelope.

A report passes only with one final line of the right kind for its mode, a
matching VERDICT_JSON, known checks with their policy method tags, valid
severities, a verdict consistent with the severity rule, changed-file
locations, named escalations, and a resolution for every prescan item.

Ported from `abuzucom/generay` `ci/check_review_response.py` at 309d425. The
engine already owns a module named check_review_response, so this copy
carries another name. It imports time_report, generay's copy of
review_report under a name that differs from euler's module. REPO_ROOT
names the persona directory here. The engine
envelope keeps the prescan and the unreviewed paths in REVIEW_TARGET.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import check_doc_policy  # resolved through the path set above
import time_report as review_report  # resolved through the path set above

SCHEMA_VERSION = "1"
DEFAULT_POLICIES = (REPO_ROOT / "TIME.md", REPO_ROOT / "SYNC.md")
SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW")
BLOCKING_SEVERITIES = frozenset({"CRITICAL", "HIGH"})
CONFIDENCES = ("certain", "likely")
MAX_QUOTED_CHARS = 80
QUOTE_CUT_MARKER = " [cut]"
PRESCAN_STATUSES = ("confirmed", "dismissed")
VERDICT_RANK = {"APPROVE": 0, "NEEDS-HUMAN": 1, "BLOCK": 2}
RISK_TOKENS = frozenset({*SEVERITIES, "NONE-FOUND"})
CONTRACT_TOKENS = frozenset({"COMPLETE", "GAPS", "NEEDS-HUMAN"})
MODE_LINES = {
    "PR": ("VERDICT", frozenset(VERDICT_RANK)),
    "File": ("RISK", RISK_TOKENS),
    "Wholesale": ("RISK", RISK_TOKENS),
    "Piece": ("RISK (partial)", RISK_TOKENS),
    "Contract": ("CONTRACT", CONTRACT_TOKENS),
}
# A missing new-side count means one line, as in git's unified diff.
HUNK_HEADER = re.compile(r"^@@ -\d+(?:,\d+)? \+(?P<start>\d+)(?:,(?P<count>\d+))? @@")


@dataclass(frozen=True)
class ReviewContext:
    """Envelope facts the report must agree with."""

    mode: str
    changed_files: set[str]
    prescan_ids: set[str]
    unreviewed: list[str]
    # Line ranges a finding may cite, keyed by file. A file without an
    # entry carries no line check.
    line_ranges: dict[str, tuple[range, ...]] = field(default_factory=dict)


def load_checks(policy_paths: tuple[Path, ...] = DEFAULT_POLICIES) -> dict[str, check_doc_policy.PolicyCheck]:
    """Return the checks of every policy document keyed by check ID."""
    checks: dict[str, check_doc_policy.PolicyCheck] = {}
    for path in policy_paths:
        checks.update(check_doc_policy.parse_checks(path.read_text(encoding="ascii")))
    return checks


def quote_value(value: object) -> str:
    """Return a reply value for a problem text, cut to MAX_QUOTED_CHARS.

    The retry prompt repeats each problem. A long value would crowd out the
    problems after it.
    """
    text = str(value)
    return text if len(text) <= MAX_QUOTED_CHARS else text[:MAX_QUOTED_CHARS] + QUOTE_CUT_MARKER


def system_prompt(policy_paths: tuple[Path, ...] = DEFAULT_POLICIES) -> str:
    """Return the policy documents joined into one system prompt."""
    return "\n\n".join(path.read_text(encoding="ascii") for path in policy_paths)


def finding_problems(item: object, context: ReviewContext, checks: dict) -> list[str]:
    """Return problems for one VERDICT_JSON finding."""
    if not isinstance(item, dict):
        return ["finding must be a JSON object"]
    problems = []
    check_id = item.get("check")
    # Model output is untrusted JSON. A list or object ID is unhashable.
    check = checks.get(check_id) if isinstance(check_id, str) else None
    if check is None:
        problems.append(f"unknown check {quote_value(check_id)}")
    elif item.get("method") != check.method:
        problems.append(f"finding for {check.check_id} must carry method {check.method}")
    if item.get("severity") not in SEVERITIES:
        problems.append(f"finding severity must be one of {', '.join(SEVERITIES)}")
    if item.get("confidence") not in CONFIDENCES:
        problems.append("finding confidence must be certain or likely")
    return problems + location_problems(item.get("file"), item.get("line"), context)


def location_problems(file: object, line: object, context: ReviewContext) -> list[str]:
    """Return problems with the file and line one finding cites.

    TIME.md requires a file and line in the review target. A PR line falls
    inside a hunk of the file patch. A local line falls inside the file.
    """
    problems = []
    # A list or object file is unhashable. The string test keeps the set lookup safe.
    in_target = isinstance(file, str) and file in context.changed_files
    if context.mode == "PR" and not in_target:
        problems.append(f"finding cites {quote_value(file)} outside the changed files")
    elif context.mode != "PR" and not in_target:
        problems.append(f"finding cites {quote_value(repr(file))} outside the review target")
    if isinstance(line, bool) or not isinstance(line, int) or line < 1:
        return problems + ["finding line must be a positive integer"]
    ranges = context.line_ranges.get(file) if isinstance(file, str) else None
    if ranges is not None and not any(line in span for span in ranges):
        problems.append(f"finding line {line} is outside the review target for {file}")
    return problems


def hunk_ranges(patch: str) -> tuple[range, ...]:
    """Return the new-side line range of every hunk in one patch.

    Git ends a patch line at a newline only. splitlines() would let added
    text pose as a hunk header.
    """
    spans = []
    for text in patch.split("\n"):
        header = HUNK_HEADER.match(text)
        if header is None:
            continue
        start = int(header.group("start"))
        count = int(header.group("count") or 1)
        spans.append(range(start, start + count))
    return tuple(spans)


def escalation_problems(entries: object, checks: dict) -> list[str]:
    """Return problems in the escalations array."""
    if not isinstance(entries, list):
        return ["VERDICT_JSON escalations must be an array"]
    problems = []
    for entry in entries:
        check_id = entry.get("check") if isinstance(entry, dict) else None
        if not isinstance(check_id, str) or check_id not in checks or not entry.get("decision"):
            problems.append("escalations need a known check and the missing decision")
    return problems


def required_verdict(findings: list[dict], escalations: list) -> str:
    """Return the verdict the severity rule demands."""
    severities = [item.get("severity") for item in findings]
    if any(isinstance(severity, str) and severity in BLOCKING_SEVERITIES for severity in severities):
        return "BLOCK"
    return "NEEDS-HUMAN" if escalations else "APPROVE"


def verdict_problems(verdict: str, findings: list[dict], escalations: list, context: ReviewContext) -> list[str]:
    """Return problems where the PR verdict disagrees with the severity rule or coverage."""
    required = required_verdict([item for item in findings if isinstance(item, dict)], escalations)
    if context.unreviewed and verdict == "APPROVE":
        return ["unreviewed files forbid APPROVE"]
    if verdict == required or (verdict == "NEEDS-HUMAN" and required == "APPROVE" and context.unreviewed):
        return []
    return [f"verdict {verdict} conflicts with the severity rule, expected {required}"]


def contract_problems(result: str, findings: list, escalations: list) -> list[str]:
    """Return problems where a CONTRACT result disagrees with its findings and escalations."""
    if result == "COMPLETE" and (findings or escalations):
        return ["CONTRACT COMPLETE cannot carry findings or escalations"]
    if result in {"GAPS", "NEEDS-HUMAN"} and not (findings or escalations):
        return [f"CONTRACT {result} needs at least one finding or escalation"]
    return []


def prescan_problems(entries: object, context: ReviewContext) -> list[str]:
    """Return problems in the prescan resolution array."""
    if not isinstance(entries, list):
        return ["VERDICT_JSON prescan must be an array"]
    resolved = set()
    problems = []
    for entry in entries:
        if (
            not isinstance(entry, dict)
            or not isinstance(entry.get("id"), str)
            or entry.get("status") not in PRESCAN_STATUSES
            or not entry.get("reason")
        ):
            problems.append("prescan entries need an id, a confirmed or dismissed status, and a reason")
            continue
        resolved.add(entry.get("id"))
    problems.extend(f"prescan item {item} lacks a resolution" for item in sorted(context.prescan_ids - resolved))
    return problems


def final_line_problems(report: review_report.ParsedReport, mode: str) -> list[str]:
    """Return problems with the final line for the review mode."""
    label, tokens = MODE_LINES[mode]
    if report.label != label:
        return [f"expected exactly one final {label} line, found {report.label or 'none'}"]
    if report.final_line_count != 1:
        return [f"expected exactly one final {label} line, found {report.final_line_count}"]
    if report.token not in tokens:
        return [f"unknown {label} token {report.token}"]
    return []


def payload_problems(payload: dict, report: review_report.ParsedReport, context: ReviewContext) -> list[str]:
    """Return problems in the VERDICT_JSON header fields."""
    problems = []
    if payload.get("schema_version") != SCHEMA_VERSION:
        problems.append(f"VERDICT_JSON schema_version must be '{SCHEMA_VERSION}'")
    if payload.get("mode") != context.mode:
        mode = quote_value(payload.get("mode"))
        problems.append(f"VERDICT_JSON mode '{mode}' differs from envelope mode '{context.mode}'")
    if payload.get("verdict") != report.token:
        verdict, token = quote_value(payload.get("verdict")), quote_value(report.token)
        problems.append(f"VERDICT_JSON verdict '{verdict}' differs from final line '{token}'")
    return problems


def validate(text: str, context: ReviewContext, checks: dict) -> list[str]:
    """Return every problem in one report. An empty list means valid."""
    if context.mode not in MODE_LINES:
        return [f"unknown review mode {context.mode}"]
    report = review_report.parse_report(text)
    problems = final_line_problems(report, context.mode)
    if report.payload is None:
        return problems + [report.json_error or "missing VERDICT_JSON"]
    payload = report.payload
    problems.extend(payload_problems(payload, report, context))
    findings, escalations = payload.get("findings"), payload.get("escalations", [])
    if not isinstance(findings, list):
        return problems + ["VERDICT_JSON findings must be an array"]
    for item in findings:
        problems.extend(finding_problems(item, context, checks))
    problems.extend(escalation_problems(escalations, checks))
    if not isinstance(escalations, list):
        escalations = []
    if context.mode == "PR" and report.token in VERDICT_RANK:
        problems.extend(verdict_problems(report.token, findings, escalations, context))
    if context.mode == "Contract" and report.token in CONTRACT_TOKENS:
        problems.extend(contract_problems(report.token, findings, escalations))
    problems.extend(prescan_problems(payload.get("prescan", []), context))
    return problems


def is_engine_envelope(envelope: dict) -> bool:
    """Return True for an agents-personas engine envelope.

    The engine names the persona in TRUSTED_CONTEXT and keeps the prescan
    and the unreviewed paths in REVIEW_TARGET. The generay envelope keeps
    both in TRUSTED_CONTEXT.
    """
    return "persona" in envelope.get("TRUSTED_CONTEXT", {})


def unreviewed_from_envelope(envelope: dict) -> list[str]:
    """Return the unreviewed paths that one envelope records."""
    if is_engine_envelope(envelope):
        return envelope["REVIEW_TARGET"].get("unreviewed", [])
    return envelope["TRUSTED_CONTEXT"].get("metadata", {}).get("unreviewed", [])


def context_from_envelope(envelope: dict, unreviewed: list[str]) -> ReviewContext:
    """Return the validation context for one envelope."""
    target = envelope["REVIEW_TARGET"]
    files = target["files"]
    if is_engine_envelope(envelope):
        # The engine time mode answers as TIME.md mode PR.
        mode, prescan = "PR", target.get("prescan", [])
    else:
        mode, prescan = envelope["mode"], envelope["TRUSTED_CONTEXT"].get("prescan", [])
    # A PR target holds patch text. A local target holds whole files.
    if mode == "PR":
        line_ranges = {name: hunk_ranges(text) for name, text in files.items()}
    else:
        line_ranges = {name: (range(1, len(text.splitlines()) + 1),) for name, text in files.items()}
    return ReviewContext(mode, set(files), {item["id"] for item in prescan}, unreviewed, line_ranges)


def main() -> int:
    """Validate one report file against one envelope file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("envelope", type=Path)
    parser.add_argument("--policy", type=Path, action="append", help="policy document; repeatable")
    args = parser.parse_args()
    policies = tuple(args.policy) if args.policy else DEFAULT_POLICIES
    envelope = json.loads(args.envelope.read_text(encoding="utf-8"))
    context = context_from_envelope(envelope, unreviewed_from_envelope(envelope))
    problems = validate(args.report.read_text(encoding="utf-8"), context, load_checks(policies))
    for problem in problems:
        sys.stderr.write(f"error: {problem}\n")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
