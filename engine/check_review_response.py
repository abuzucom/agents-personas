#!/usr/bin/env python3
"""Validate the review response contract shared by every persona and mode.

Ported from `abuzucom/foucault` `scripts/check_pr_review_response.py`. The
engine checks the parts every persona shares: the final verdict lines, the
JSON payload, and the location of each finding. Persona-specific finding
fields such as severity and class stay with the persona.
"""

from __future__ import annotations

import argparse
import functools
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

VERDICTS = ("APPROVE", "BLOCK", "NEEDS-HUMAN")
VERDICT_PATTERN = re.compile(r"^VERDICT:\s*(APPROVE|BLOCK|NEEDS-HUMAN)(?:\s+-\s+.*)?$")
VERDICT_PREFIX = "VERDICT:"
VERDICT_JSON_PREFIX = "VERDICT_JSON:"
REQUIRED_JSON_KEYS = frozenset({"verdict", "findings"})
# The justification of a VERDICT line that the engine raised to the persona tier minimum.
VERDICT_RAISE_JUSTIFICATION = "raised from {previous} by the review engine"
RESPONSE_LIMIT = 1_000_000
# json.loads() raises JSONDecodeError, a ValueError, on broken syntax. An
# integer above 4300 digits raises the plain type. Deep nesting raises
# RecursionError.
UNREADABLE_JSON_ERRORS = (ValueError, RecursionError)
# A payload of every persona nests about five levels. Python 3.14 reads far
# deeper nesting than json.dumps() can write, so the reader sets the limit.
MAX_JSON_NESTING = 50
# A bare "i" or "we" opener is narration unless a period follows, as in
# "i.e.". Section labels such as "Trace:" or "Inspect results:" are
# impersonal. Narration with those verbs starts with "I", "we", or "let me".
PROCESS_NARRATION_PATTERNS = (
    re.compile(r"^\s*(?:(?:[-*+])\s+|\d+[.)]\s+)?(?:i|we)\b(?!\.)", re.IGNORECASE),
    re.compile(
        r"^\s*(?:(?:[-*+])\s+|\d+[.)]\s+)?(?:let me\b|let's\b|"
        r"should i\b|could i\b|would i\b|"
        r"do i\b|did i\b|am i\b|have i\b|wait(?:,|\s|$)|"
        r"actually(?:,|\s|$)|on second thought\b|reconsider(?:ing)?\b|"
        r"check whether\b|check if\b|"
        r"now i\b|first i\b|what if\b|maybe (?:i|we)\b|"
        r"perhaps (?:i|we)\b|should (?:this|that|it|the)\b|"
        r"could (?:this|that|it)\b|would (?:this|that|it)\b|"
        r"is this\b|does this\b)",
        re.IGNORECASE,
    ),
    # A coverage sentence such as "Reviewed all 18 changed files" narrates the
    # review. The report states coverage in the noun-only Scope: and Unseen:
    # lines instead.
    re.compile(
        r"^\s*(?:(?:[-*+])\s+|\d+[.)]\s+)?(?:reviewed|examined|inspected|traced|checked|analyzed|"
        r"verified|looked|went|started|review covered|the review)\b",
        re.IGNORECASE,
    ),
)

# A finding states a change the author must make. A Fix line whose first
# sentence is a no-action phrase marks a block that is not a finding. The
# phrase must end at a sentence break or the line end. "Not required for the
# API path, but the CLI path needs a check" names a change and stays a fix.
# Each alternative names one fixed phrase so the pattern cannot backtrack
# across words.
#
# A review model that may not narrate can store a note as a finding block.
# Its Fix line then opens with "No change required" plus a qualifier such as
# "unless" or "beyond", or asks only for a check or an option. A qualifier
# makes the change conditional or moves it to another finding, so the block
# itself asks for nothing. "No change required in the parser; add the check"
# names a place, not a qualifier, and stays a fix. A Fix line that opens with
# "confirm", "consider", or "optionally" asks for no change. "Verify" stays
# allowed because verifying a signature or an identity is a control.
# Every alternative sits inside the group after "Fix:", and the pattern runs
# through match(), so each one binds to the start of the Fix text.
_NO_CHANGE_PHRASE = r"no\s+(?:fix|fixes|change|changes|action|actions)\s+(?:is\s+|are\s+)?(?:required|needed)"
NO_ACTION_FIX_PATTERN = re.compile(
    r"^\s*(?:[-*+]\s+)?Fix:\s*(?:(?:"
    r"none(?:\s+(?:required|needed))?"
    r"|acceptable(?:\s+as\s+written|\s+as\s+is|\s+as-is)?"
    rf"|{_NO_CHANGE_PHRASE}"
    r"|nothing\s+to\s+(?:fix|change)"
    r"|not\s+required"
    r"|advisory\s+only"
    r"|n/a"
    r")\s*(?:[.;:!]|$)"
    rf"|{_NO_CHANGE_PHRASE}\s+(?:unless|if|when|while|beyond|except|other\s+than)\b"
    r"|(?:confirm|consider|optionally)\b"
    r")",
    re.IGNORECASE,
)

# A finding states a defect. An impact line that calls its own finding no
# defect, no vulnerability, or no violation marks a block that is not a
# finding. Only the "Why it matters:" field is read: a "What:" line can
# describe code that wrongly treats input as "not a violation". The phrase
# counts as a dismissal only when the finding itself is the subject: the
# impact opens with it, or "this", "it", "that", or "which" plus "is" or
# "was" precede it in the same sentence. "The handler treats a missing token
# as not a violation" describes the code and stays allowed. A phrase
# followed by "of" and a named rule, such as "not a violation of the
# policy", describes what the code does to that rule and stays allowed.
# "of any" still dismisses the finding.
IMPACT_LABEL_PATTERN = re.compile(r"^\s*(?:[-*+]\s+)?Why it matters:")
_DISMISSED_FINDING = r"(?:security\s+)?(?:defect|vulnerability|violation|finding)\b(?!\s+of\s+(?!any\b))"
SELF_DISMISSAL_PATTERN = re.compile(
    rf"^\s*(?:[-*+]\s+)?Why it matters:\s*not\s+an?\s+{_DISMISSED_FINDING}"
    # A sentence of the impact line that opens with "No defect" dismisses the
    # finding, at the label or after a period or semicolon. A "but" later in
    # that sentence names a harm, so the lookahead keeps such a line.
    r"|(?:\bWhy it matters:|[.;])\s*no\s+(?:security\s+)?(?:defect|vulnerability|violation)\b(?![^.;]*\bbut\b)"
    r"|\bno\s+security\s+impact\b",
    re.IGNORECASE,
)
# The subject form needs both parts in one sentence, in this order. One
# joined pattern would read the rest of the sentence again for each subject.
SENTENCE_BREAK_PATTERN = re.compile(r"[.;]")
FINDING_SUBJECT_PATTERN = re.compile(r"\b(?:this|it|that|which)(?:'s|\s+is|\s+was)\b", re.IGNORECASE)
SUBJECT_DISMISSAL_PATTERN = re.compile(rf"\b(?:not|than)\s+an?\s+{_DISMISSED_FINDING}", re.IGNORECASE)

# A persona with tiers writes "Class: M11 (Advisory, dismissed)" under a
# candidate it checked and cleared. The word marks the block as no finding
# for every tier. Only the Class line counts: a What line can describe code
# that handles a dismissed state. The class ID is the first token after the
# label. HEADER_LOCATION_PATTERN reads the severity, file, and line of a
# block header.
DISMISSED_CLASS_PATTERN = re.compile(r"^\s*(?:[-*+]\s+)?Class:.*\bdismissed\b", re.IGNORECASE)
DISMISSED_CLASS_ID_PATTERN = re.compile(r"^\s*(?:[-*+]\s+)?Class:\s*`?([^\s`(),;]+)", re.IGNORECASE)
HEADER_LOCATION_PATTERN = re.compile(r"\[([A-Z]+)\]\s+`?([^\s`:]+):(\d+)")
# A persona names the class of a VERDICT_JSON entry under one of these keys.
ENTRY_CLASS_KEYS = ("class", "check")

# A finding block opens with "[SEVERITY] path:line". The location check
# keeps prose such as "[LOW] items were dismissed" from opening a block.
# Every block in every persona reply carries the three fields. The list is
# fixed here so no persona manifest can relax it.
REQUIRED_BLOCK_FIELDS = ("What:", "Why it matters:", "Fix:")
# Every label that opens a field line of a finding block.
BLOCK_FIELD_LABELS = (*REQUIRED_BLOCK_FIELDS, "Class:")
DEFAULT_BLOCK_SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW")
BULLET_PREFIX_PATTERN = re.compile(r"^(?:[-*+]\s+)")
# _finding_header_pattern matches a header through the first digit of its
# line number. LOCATION_REST_PATTERN then consumes the remaining digits, a
# closing backtick, and an optional " - ", ":", or "|" separator. Every part
# is optional, so the pattern always matches. A header without a separator
# still has a title.
LOCATION_REST_PATTERN = re.compile(r"[\d`]*\s*(?:[-:|]\s*)?")
# A back reference problem names at most this many report lines. The retry
# note stays short when a looping reply refers back on every block.
MAX_REPORTED_LINES = 5
# A markdown heading ends a finding block. An issue reference such as "#123"
# or a code line such as "#include" stays inside the block.
MARKDOWN_HEADING_PATTERN = re.compile(r"^#{1,6}(?:\s|$)")


# A mode with require_coverage opens its report with these three lines. The
# mode line holds only the mode value. Scope: and Unseen: each hold a noun
# list. The check reads structure only and never judges the nouns.
MODE_LINE_PATTERN = re.compile(r"^(?:\*\*Mode:\*\*|Mode:)[ \t]*(\S+)[ \t]*$")
COVERAGE_LABELS = ("Scope:", "Unseen:")


# A finding block states its own defect. A block title or field that opens
# with a pointer at another block, such as "What: Same as above.", repeats a
# finding under a new title and states nothing alone. back_reference_lines
# applies one rule to every opener. BACK_REFERENCE_OPENER_PATTERN matches the
# pointer at the start of the title or field. The statement counts as a back
# reference when nothing follows the pointer, or when the rest opens with a
# scope word and adds no further clause:
# - "Same as above." and "See above, but for the export path." point back and
#   add only a scope. Both count.
# - "Ditto for gate.py" adds only a scope and counts. A period inside a file
#   name is no clause break.
# - "As above, the parser drops the empty part" and "Same as the previous
#   check, the guard is missing here" state a new clause. Neither counts.
# - "See above in the export path, the parser drops the empty part" adds a
#   clause after the scope and does not count.
# - "Same as above for the export path, which also skips the check" adds a
#   relative clause to the scope only and counts.
# - "See above the guard" and "Ditto marks hide the part" name code. Neither
#   counts.
# Each alternative names fixed words, and each rest pattern repeats one
# character class, so no pattern can backtrack across the line.
_FINDING_NOUN = r"(?:issue|defect|problem|finding|gap|case|check|fix)"
_BLOCK_NOUN = rf"(?:{_FINDING_NOUN}|block|one|item|entry)"
_EARLIER_BLOCK = (
    r"(?:above|before|(?:the|that)\s+(?:above|previous|prior|preceding|last|first|earlier|other)\b"
    rf"(?:\s+{_BLOCK_NOUN}\b)?)"
)
_REFERENCE_OPENER = (
    rf"(?:same|identical)(?:\s+{_FINDING_NOUN})?\s+(?:as|to)\s+{_EARLIER_BLOCK}"
    r"|(?:same|identical)\s+(?:as|to)\s+(?:the|that)\s+(?:finding|block|one|issue)\s+above"
    r"|see\s+above|as\s+above|ditto"
)
BACK_REFERENCE_OPENER_PATTERN = re.compile(rf"(?:{_REFERENCE_OPENER})\b", re.IGNORECASE)
POINTER_TRAILING_MARKS = " \t.,;:!?()-"
SCOPE_WORD_PATTERN = re.compile(r"(?:but|except|only|also|again|for|in|on|at|with|plus|too)\b", re.IGNORECASE)
# A comma, semicolon, colon, or sentence mark followed by a space and more
# text starts a new clause. A relative clause such as ", which also skips the
# check" only extends the scope and starts no new statement.
CLAUSE_BREAK_PATTERN = re.compile(r"[,;:.!?]\s+(?!(?:which|that|where|who)\b)\S", re.IGNORECASE)


class ResponseError(ValueError):
    """Report a response-contract failure."""


class NarrationError(ResponseError):
    """Report process narration in an otherwise checked response."""


class CoverageError(NarrationError):
    """Report missing or malformed coverage lines in an otherwise checked response."""


def _verdict_indexes(lines: list[str]) -> list[int]:
    """Return the indexes of every line that starts with VERDICT: at column zero."""
    return [index for index, line in enumerate(lines) if line.startswith(VERDICT_PREFIX)]


def _last_verdict(lines: list[str]) -> str:
    """Return the verdict from the line the workflow gate reads.

    The gate reads the last newline-delimited line that starts with
    VERDICT: at column zero. Splitting on newline alone matches that gate.
    splitlines() also breaks on carriage returns and form feeds.
    """
    if not any(line.strip() for line in lines):
        raise ResponseError("response is empty")
    indexes = _verdict_indexes(lines)
    if not indexes:
        raise ResponseError("no VERDICT line at column zero")
    match = VERDICT_PATTERN.fullmatch(lines[indexes[-1]].rstrip())
    if not match:
        raise ResponseError("final VERDICT line is malformed")
    return match.group(1)


def _nests_too_deeply(value: Any) -> bool:
    """Return whether a JSON value holds more than MAX_JSON_NESTING levels of lists and objects."""
    level: list[Any] = [value]
    for _ in range(MAX_JSON_NESTING + 1):
        level = [item for item in level if isinstance(item, (dict, list))]
        if not level:
            return False
        level = [child for item in level for child in (item.values() if isinstance(item, dict) else item)]
    return True


def _read_json_line(line: str) -> Any:
    """Return the JSON value of a VERDICT_JSON line, or raise one of UNREADABLE_JSON_ERRORS."""
    payload = json.loads(line[len(VERDICT_JSON_PREFIX) :].lstrip())
    if _nests_too_deeply(payload):
        raise ValueError(f"VERDICT_JSON nests more than {MAX_JSON_NESTING} levels")
    return payload


def _parse_json_line(lines: list[str]) -> dict[str, Any]:
    """Return the VERDICT_JSON object and check its position."""
    json_indexes = [index for index, line in enumerate(lines) if line.startswith(VERDICT_JSON_PREFIX)]
    if not json_indexes:
        raise ResponseError("no VERDICT_JSON line")
    json_index = json_indexes[-1]
    try:
        payload = _read_json_line(lines[json_index])
    except UNREADABLE_JSON_ERRORS as error:
        raise ResponseError("VERDICT_JSON is not valid JSON") from error
    if not isinstance(payload, dict):
        raise ResponseError("VERDICT_JSON is not an object")
    nonempty = [index for index, line in enumerate(lines) if line.strip()]
    if nonempty[-1] != json_index:
        raise ResponseError("VERDICT_JSON must be the final report line")
    if json_index != _verdict_indexes(lines)[-1] + 1:
        raise ResponseError("VERDICT_JSON must immediately follow the final VERDICT line")
    return payload


def read_verdict(response: str) -> tuple[str, dict[str, Any]]:
    """Return the final verdict and the VERDICT_JSON object of a reply, without any other check.

    A reply without a well-formed VERDICT line directly above a final
    VERDICT_JSON object raises ResponseError.
    """
    lines = response.split("\n")
    return _last_verdict(lines), _parse_json_line(lines)


def with_verdict(response: str, verdict: str) -> str:
    """Return the reply with its final VERDICT line and its VERDICT_JSON verdict set to verdict.

    The engine raises a verdict that sits below the minimum the persona
    tiers require. The new VERDICT line names the earlier verdict, so the
    report shows the raise. Every line above the VERDICT line stays
    unchanged.
    """
    previous, payload = read_verdict(response)
    lines = response.split("\n")
    index = _verdict_indexes(lines)[-1]
    lines[index] = f"{VERDICT_PREFIX} {verdict} - {VERDICT_RAISE_JUSTIFICATION.format(previous=previous)}"
    lines[index + 1] = f"{VERDICT_JSON_PREFIX} {json.dumps({**payload, 'verdict': verdict})}"
    return "\n".join(lines)


def process_narration_lines(response: str) -> list[int]:
    """Return line numbers with clear first-person process narration."""
    lines = response.split("\n")
    indexes = _verdict_indexes(lines)
    if not indexes:
        return []
    narration = []
    fenced = False
    for index, line in enumerate(lines[: indexes[-1]]):
        stripped = line.lstrip()
        if stripped.startswith("```"):
            fenced = not fenced
            continue
        if fenced or stripped.startswith(">"):
            continue
        if any(pattern.match(line) for pattern in PROCESS_NARRATION_PATTERNS):
            narration.append(index + 1)
    return narration


def _report_lines(lines: list[str]) -> list[str]:
    """Return every line above the final VERDICT line, fenced blocks included.

    Personas often fence the whole report, so fences do not end the scan.
    """
    indexes = _verdict_indexes(lines)
    return lines[: indexes[-1]] if indexes else lines


def no_action_fix_lines(lines: list[str]) -> list[int]:
    """Return report line numbers with a Fix line that requires no change."""
    return [index + 1 for index, line in enumerate(_report_lines(lines)) if NO_ACTION_FIX_PATTERN.match(line)]


def _dismisses_subject(sentence: str) -> bool:
    """Return whether a sentence calls its subject, such as "this", no defect.

    The first subject decides, because a dismissal after a later subject
    also follows the first one.
    """
    subject = FINDING_SUBJECT_PATTERN.search(sentence)
    return subject is not None and SUBJECT_DISMISSAL_PATTERN.search(sentence, subject.end()) is not None


def _is_self_dismissal(line: str) -> bool:
    """Return whether an impact line says that its own finding is no defect."""
    if not IMPACT_LABEL_PATTERN.match(line):
        return False
    return bool(SELF_DISMISSAL_PATTERN.search(line)) or any(map(_dismisses_subject, SENTENCE_BREAK_PATTERN.split(line)))


def self_dismissal_lines(lines: list[str]) -> list[int]:
    """Return report line numbers with an impact line that says the finding is not a defect."""
    return [index + 1 for index, line in enumerate(_report_lines(lines)) if _is_self_dismissal(line)]


@functools.lru_cache(maxsize=16)
def _finding_header_pattern(severities: tuple[str, ...]) -> re.Pattern[str]:
    """Return the pattern of a finding block header for these severities."""
    tokens = "|".join(re.escape(severity) for severity in severities)
    return re.compile(rf"^\s*(?:[-*+]\s+)?\[(?:{tokens})\]\s+`?[^\s`]+:\d")


def _block_end(report: list[str], start: int, header: re.Pattern[str]) -> int:
    """Return the index after the last line of the block that starts at start.

    A blank line stays inside the block: a finding can separate the header
    and its fields with one. The next finding header, a code fence, or a
    markdown heading ends the block.
    """
    for index in range(start, len(report)):
        stripped = report[index].strip()
        if stripped.startswith("```") or MARKDOWN_HEADING_PATTERN.match(stripped) or header.match(report[index]):
            return index
    return len(report)


def _field_label(line: str) -> str:
    """Return a block line without its indent and list bullet."""
    return BULLET_PREFIX_PATTERN.sub("", line.strip(), count=1)


def block_field_problems(lines: list[str], rules: dict[str, Any] | None) -> list[str]:
    """Return one problem per finding block that lacks a REQUIRED_BLOCK_FIELDS label."""
    header = _finding_header_pattern(tuple((rules or {}).get("severities") or DEFAULT_BLOCK_SEVERITIES))
    report = _report_lines(lines)
    problems = []
    index = 0
    while index < len(report):
        if not header.match(report[index]):
            index += 1
            continue
        end = _block_end(report, index + 1, header)
        labels = [_field_label(line) for line in report[index + 1 : end]]
        missing = [field for field in REQUIRED_BLOCK_FIELDS if not any(label.startswith(field) for label in labels)]
        if missing:
            problems.append(f"report line {index + 1} lacks {', '.join(missing)}")
        index = end
    return problems


def _header_title(line: str, header: re.Pattern[str]) -> str:
    """Return the title of a finding header line, with or without a separator."""
    location = header.match(line)
    if location is None:
        return ""
    rest = LOCATION_REST_PATTERN.match(line, location.end())
    title_start = rest.end() if rest is not None else location.end()
    return line[title_start:].strip()


def _field_text(line: str) -> tuple[str, str]:
    """Return the required field label of a block line and the text after it.

    A wrapped continuation line, a Class line, or any other line returns two
    empty strings. The opener of a field always sits on its labeled line.
    """
    label = _field_label(line)
    for field in REQUIRED_BLOCK_FIELDS:
        if label.startswith(field):
            return field, label[len(field) :].strip()
    return "", ""


def _statements(block: list[str], header: re.Pattern[str]) -> list[tuple[int, str]]:
    """Return the offset and the opening text of the title and of each required field of a block.

    A header states its title. A What, Why it matters, or Fix line states the
    text after its label. A label with no text on its own line opens on the
    next nonblank line of the block, so that line counts instead. Other lines
    state no finding.
    """
    statements = [(0, _header_title(block[0], header))]
    for offset, line in enumerate(block[1:], 1):
        field, text = _field_text(line)
        if not field:
            continue
        if text:
            statements.append((offset, text))
            continue
        following = _next_nonblank(block, offset + 1)
        if following is not None and not _field_text(block[following])[0]:
            statements.append((following, block[following].strip()))
    return statements


def _next_nonblank(block: list[str], start: int) -> int | None:
    """Return the offset of the first nonblank block line at or after start, or None."""
    for offset in range(start, len(block)):
        if block[offset].strip():
            return offset
    return None


def is_back_reference(text: str) -> bool:
    """Return whether a title or field text points at another block instead of stating its own finding."""
    opener = BACK_REFERENCE_OPENER_PATTERN.match(text)
    if opener is None:
        return False
    rest = text[opener.end() :].lstrip(POINTER_TRAILING_MARKS)
    if not rest:
        return True
    if SCOPE_WORD_PATTERN.match(rest) is None:
        return False
    return CLAUSE_BREAK_PATTERN.search(rest) is None


def _finding_blocks(lines: list[str], rules: dict[str, Any] | None) -> list[tuple[int, list[str]]]:
    """Return the report index and the lines of each finding block in report order."""
    header = _finding_header_pattern(_severities(rules))
    report = _report_lines(lines)
    blocks = []
    index = 0
    while index < len(report):
        if not header.match(report[index]):
            index += 1
            continue
        end = _block_end(report, index + 1, header)
        blocks.append((index, report[index:end]))
        index = end
    return blocks


def _severities(rules: dict[str, Any] | None) -> tuple[str, ...]:
    """Return the block header severities of a persona, or the default set."""
    return tuple((rules or {}).get("severities") or DEFAULT_BLOCK_SEVERITIES)


def finding_block_count(lines: list[str], rules: dict[str, Any] | None) -> int:
    """Return the number of finding blocks in the report."""
    return len(_finding_blocks(lines, rules))


def back_reference_lines(lines: list[str], rules: dict[str, Any] | None) -> list[int]:
    """Return report line numbers of a block title or field that opens with a back reference.

    Only the start of a title or field counts. A false match fails the whole
    review, and a phrase such as "see above the loop" in the middle of a
    field describes the reviewed code.
    """
    header = _finding_header_pattern(_severities(rules))
    return [
        index + offset + 1
        for index, block in _finding_blocks(lines, rules)
        for offset, text in _statements(block, header)
        if is_back_reference(text)
    ]


def _restatement_key(block: list[str]) -> tuple[str, ...]:
    """Return the What, Why it matters, and Fix text of a block, or an empty tuple.

    Case and inner whitespace differ between rewordings of one block title.
    They never change what the fields state. A block that lacks a required
    field returns an empty tuple, and block_field_problems reports it.
    """
    statements: dict[str, list[str]] = {}
    for line in block[1:]:
        field, text = _field_text(line)
        if field:
            statements.setdefault(field, []).append(text)
    if any(field not in statements for field in REQUIRED_BLOCK_FIELDS):
        return ()
    return tuple(" ".join(" ".join(statements[field]).casefold().split()) for field in REQUIRED_BLOCK_FIELDS)


def restated_block_lines(lines: list[str], rules: dict[str, Any] | None) -> list[int]:
    """Return report line numbers of each block header that restates an earlier block under another title.

    remove_repeated_findings drops an exact copy. A copy with a new title
    keeps the What, Why it matters, and Fix of the earlier block. It reports
    the same defect twice and fails the reply.
    """
    seen: set[tuple[str, ...]] = set()
    numbers = []
    for index, block in _finding_blocks(lines, rules):
        key = _restatement_key(block)
        if not key:
            continue
        if key in seen:
            numbers.append(index + 1)
        seen.add(key)
    return numbers


def _block_key(block: list[str]) -> tuple[str, ...]:
    """Return the comparison key of one finding block.

    Indent, inner and trailing spaces, and blank lines differ between copies
    that a looping model prints. They never change what a finding states.
    _restatement_key normalizes spacing the same way.
    """
    return tuple(" ".join(line.split()) for line in block if line.strip())


def _unique_report(report: list[str], rules: dict[str, Any] | None) -> tuple[list[str], int, int]:
    """Return the report lines with the first copy of each finding block only.

    The result also holds the dropped block count and the kept block count.
    """
    kept: list[str] = []
    seen: set[tuple[str, ...]] = set()
    dropped = 0
    position = 0
    for index, block in _finding_blocks(report, rules):
        kept.extend(report[position:index])
        position = index + len(block)
        key = _block_key(block)
        if key in seen:
            dropped += 1
            continue
        seen.add(key)
        kept.extend(block)
    kept.extend(report[position:])
    return kept, dropped, len(seen)


def _unique_entries(findings: list[Any], budget: int | None) -> list[Any]:
    """Return findings without later copies of an equal entry, dropping at most budget entries.

    Two distinct finding blocks on one file and line can carry equal entries.
    A budget stops the removal once the entries match the kept blocks, so
    such a pair keeps both entries. None removes every later copy.
    """
    unique: list[Any] = []
    seen: set[str] = set()
    remaining = len(findings) if budget is None else budget
    for finding in findings:
        key = json.dumps(finding, sort_keys=True)
        if key in seen and remaining > 0:
            remaining -= 1
            continue
        seen.add(key)
        unique.append(finding)
    return unique


def _unique_json_line(line: str, kept_blocks: int) -> tuple[str, int]:
    """Return a VERDICT_JSON line without repeated finding entries, and the dropped entry count.

    A reply with finding blocks loses repeated entries only until one entry
    per kept block remains. A reply without blocks loses every repeated
    entry. A line that is not a JSON object with a findings list stays
    unchanged, and the validator reports that problem. A line without a
    repeated entry also stays unchanged. A rewritten line holds the original
    keys in their original order with standard JSON spacing.
    """
    payload = _findings_payload(line)
    if payload is None:
        return line, 0
    findings = payload["findings"]
    budget = max(len(findings) - kept_blocks, 0) if kept_blocks else None
    unique = _unique_entries(findings, budget)
    dropped = len(findings) - len(unique)
    if not dropped:
        return line, 0
    return VERDICT_JSON_PREFIX + " " + json.dumps({**payload, "findings": unique}), dropped


def _findings_payload(line: str) -> dict[str, Any] | None:
    """Return the object of a VERDICT_JSON line that holds a findings list, or None."""
    try:
        payload = _read_json_line(line)
    except UNREADABLE_JSON_ERRORS:
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("findings"), list):
        return None
    return payload


class RepeatRemoval(NamedTuple):
    """A reply without its repeats, and how many blocks and VERDICT_JSON entries the removal dropped."""

    response: str
    blocks_removed: int
    entries_removed: int


def remove_repeated_findings_counted(response: str, rules: dict[str, Any] | None = None) -> RepeatRemoval:
    """Return the response without repeated finding blocks or VERDICT_JSON entries, with the dropped counts.

    A review model can loop and print one finding many times. Every persona
    reply passes through this step before validation, so no comment, check
    annotation, or failure record shows a repeated finding. The first copy
    keeps its place. Text outside finding blocks stays unchanged. A reply
    without a VERDICT line, such as one cut off mid-loop, loses its repeats
    too. A dropped block is an exact copy of a kept block, so the kept report
    still states every finding the model wrote.
    """
    if len(response.encode("utf-8")) > RESPONSE_LIMIT:
        # validate_response measures the reply the model sent. Removal never
        # shrinks an oversized reply below the limit.
        return RepeatRemoval(response, 0, 0)
    lines = response.split("\n")
    report = _report_lines(lines)
    tail = lines[len(report) :]
    kept, blocks_removed, kept_blocks = _unique_report(report, rules)
    entries_removed = 0
    json_indexes = [index for index, line in enumerate(tail) if line.startswith(VERDICT_JSON_PREFIX)]
    if json_indexes:
        tail[json_indexes[-1]], entries_removed = _unique_json_line(tail[json_indexes[-1]], kept_blocks)
    return RepeatRemoval("\n".join(kept + tail), blocks_removed, entries_removed)


def remove_repeated_findings(response: str, rules: dict[str, Any] | None = None) -> str:
    """Return the response without a finding block or VERDICT_JSON entry that repeats an earlier one."""
    return remove_repeated_findings_counted(response, rules).response


class DismissedBlock(NamedTuple):
    """The severity, location, and class a dismissed finding block cites."""

    severity: str
    file: str
    line: int
    class_id: str


class DismissalRemoval(NamedTuple):
    """A reply without its dismissed blocks, and how many blocks and VERDICT_JSON entries the removal dropped."""

    response: str
    blocks_removed: int
    entries_removed: int


def _dismissed_length(block: list[str]) -> int:
    """Return how many leading lines of a block its dismissed Class line closes, or zero.

    The count runs through the Class line and the blank lines after it. The
    last block of a report reaches the VERDICT line, so later text such as
    an "Out of scope:" note stays out of the count.
    """
    marked = [offset for offset, line in enumerate(block) if DISMISSED_CLASS_PATTERN.match(line)]
    if not marked:
        return 0
    end = marked[-1] + 1
    while end < len(block) and not block[end].strip():
        end += 1
    return end


def _dismissed_block(block: list[str]) -> DismissedBlock:
    """Return the severity, file, line, and class ID that a dismissed block cites.

    A header with a location the pattern cannot read yields an empty file.
    No entry cites an empty file, so such a block removes no entry.
    """
    header = HEADER_LOCATION_PATTERN.search(block[0])
    severity, file, line = (header.group(1), header.group(2), int(header.group(3))) if header else ("", "", 0)
    class_ids = [match.group(1) for match in map(DISMISSED_CLASS_ID_PATTERN.match, block) if match]
    return DismissedBlock(severity, file, line, class_ids[-1] if class_ids else "")


def _is_note_line(line: str) -> bool:
    """Return whether a line asks for no change or calls its own finding no defect."""
    return bool(NO_ACTION_FIX_PATTERN.match(line)) or _is_self_dismissal(line)


def _note_length(block: list[str]) -> int:
    """Return how many leading lines of a block its note Fix or impact line closes, or zero.

    A note block holds a Fix line that requires no change or an impact line
    that calls its finding no defect. The count runs through the last
    labeled field line, the wrapped lines of that field, and the blank lines
    after them. Text after that blank line, such as an "Out of scope:" note
    under the last block, stays out of the count.
    """
    notes = [offset for offset, line in enumerate(block) if _is_note_line(line)]
    if not notes:
        return 0
    # The note patterns ignore case, so the label test ignores it too.
    labels = tuple(label.casefold() for label in BLOCK_FIELD_LABELS)
    labeled = [offset for offset, line in enumerate(block) if _field_label(line).casefold().startswith(labels)]
    end = max(notes + labeled) + 1
    while end < len(block) and block[end].strip():
        end += 1
    while end < len(block) and not block[end].strip():
        end += 1
    return end


def _confirmed_report(
    report: list[str], rules: dict[str, Any] | None, removed_length: Callable[[list[str]], int] = _dismissed_length
) -> tuple[list[str], list[DismissedBlock], int]:
    """Return the report lines without dismissed blocks, the dismissed blocks, and the kept block count.

    removed_length returns how many leading lines of a block the removal
    drops, or zero for a block that stays.
    """
    kept: list[str] = []
    dismissed: list[DismissedBlock] = []
    position = 0
    blocks = _finding_blocks(report, rules)
    for index, block in blocks:
        length = removed_length(block)
        if not length:
            continue
        kept.extend(report[position:index])
        position = index + length
        dismissed.append(_dismissed_block(block))
    kept.extend(report[position:])
    return kept, dismissed, len(blocks) - len(dismissed)


def _dismissed_entry_index(findings: list[Any], block: DismissedBlock) -> int | None:
    """Return the index of the first entry a dismissed block wrote, or None."""
    for index, entry in enumerate(findings):
        if _is_dismissed_entry(entry, block):
            return index
    return None


def _is_dismissed_entry(entry: Any, block: DismissedBlock) -> bool:
    """Return whether a VERDICT_JSON entry belongs to a dismissed block.

    The entry cites the file and line of the block. Two blocks can cite one
    location, so a severity or class the entry carries must also equal the
    one of the block. An entry of a kept block at the same location with
    another severity or class stays. An entry that matches no dismissed
    block stays too, and the entry count check then fails the reply.
    """
    if not isinstance(entry, dict) or entry.get("file") != block.file or entry.get("line") != block.line:
        return False
    if entry.get("severity", block.severity) != block.severity:
        return False
    classes = [entry[key] for key in ENTRY_CLASS_KEYS if key in entry]
    return not classes or block.class_id in classes


def _confirmed_json_line(line: str, dismissed: list[DismissedBlock], kept_blocks: int) -> tuple[str, int]:
    """Return a VERDICT_JSON line without the entries of dismissed blocks, and the dropped entry count.

    A persona often records a dismissal in prescan only and writes no
    finding entry for it. The removal stops once one entry per kept block
    remains, so it never takes the entry of a kept block. A line that is not
    a JSON object with a findings list stays unchanged, and the validator
    reports that problem.
    """
    payload = _findings_payload(line)
    if payload is None:
        return line, 0
    findings = list(payload["findings"])
    budget = len(findings) - kept_blocks if kept_blocks else len(findings)
    dropped = 0
    for block in dismissed:
        index = _dismissed_entry_index(findings, block) if dropped < budget else None
        if index is None:
            continue
        del findings[index]
        dropped += 1
    if not dropped:
        return line, 0
    return VERDICT_JSON_PREFIX + " " + json.dumps({**payload, "findings": findings}), dropped


def remove_dismissed_findings_counted(response: str, rules: dict[str, Any] | None = None) -> DismissalRemoval:
    """Return the response without dismissed finding blocks or their VERDICT_JSON entries, with the dropped counts.

    A persona with tiers can print a candidate it checked and cleared as a
    finding block with a Class line such as "M11 (Advisory, dismissed)". A
    dismissed candidate is not a finding. Every persona reply passes through
    this step before validation, so no comment, check annotation, verdict
    rule, or retry reads such a block. Text outside the dropped blocks stays
    unchanged.
    """
    return _remove_blocks(response, rules, _dismissed_length)


def remove_note_findings_counted(response: str, rules: dict[str, Any] | None = None) -> DismissalRemoval:
    """Return the response without note finding blocks or their VERDICT_JSON entries, with the dropped counts.

    A note block holds a Fix line that requires no change or an impact line
    that calls its finding no defect. validate_response rejects such a
    block, and the retry lets the model restate a real defect. The engine
    calls this step only on a retry that still holds note blocks. Text
    outside the dropped blocks stays unchanged.
    """
    return _remove_blocks(response, rules, _note_length)


def _remove_blocks(
    response: str, rules: dict[str, Any] | None, removed_length: Callable[[list[str]], int]
) -> DismissalRemoval:
    """Return the response without the blocks removed_length selects or their VERDICT_JSON entries."""
    if len(response.encode("utf-8")) > RESPONSE_LIMIT:
        # validate_response measures the reply the model sent. Removal never
        # shrinks an oversized reply below the limit.
        return DismissalRemoval(response, 0, 0)
    lines = response.split("\n")
    report = _report_lines(lines)
    tail = lines[len(report) :]
    kept, dismissed, kept_blocks = _confirmed_report(report, rules, removed_length)
    if not dismissed:
        return DismissalRemoval(response, 0, 0)
    entries_removed = 0
    json_indexes = [index for index, line in enumerate(tail) if line.startswith(VERDICT_JSON_PREFIX)]
    if json_indexes:
        tail[json_indexes[-1]], entries_removed = _confirmed_json_line(tail[json_indexes[-1]], dismissed, kept_blocks)
    return DismissalRemoval("\n".join(kept + tail), len(dismissed), entries_removed)


def remove_dismissed_findings(response: str, rules: dict[str, Any] | None = None) -> str:
    """Return the response without a finding block that its Class line marks dismissed, or its VERDICT_JSON entry."""
    return remove_dismissed_findings_counted(response, rules).response


def verdict_json_findings(lines: list[str]) -> list[Any] | None:
    """Return the findings list of the last VERDICT_JSON line, or None when it is absent or malformed."""
    json_lines = [line for line in lines if line.startswith(VERDICT_JSON_PREFIX)]
    if not json_lines:
        return None
    try:
        payload = _read_json_line(json_lines[-1])
    except UNREADABLE_JSON_ERRORS:
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("findings"), list):
        return None
    return payload["findings"]


def entry_count_problem(lines: list[str], findings: list[Any], rules: dict[str, Any] | None) -> str:
    """Return why the VERDICT_JSON entries do not match the finding blocks one to one, or an empty string.

    Each finding block has one VERDICT_JSON entry. An extra entry posts an
    annotation for a finding that no block states. A missing entry leaves a
    stated finding without its annotation. A reply without finding blocks
    reports its findings only in VERDICT_JSON and passes.
    """
    blocks = finding_block_count(lines, rules)
    if not blocks or len(findings) == blocks:
        return ""
    return f"VERDICT_JSON holds {len(findings)} entries for {blocks} finding block(s). Keep one VERDICT_JSON entry per block"


def coverage_problem(lines: list[str], expected_mode: str | None = None) -> str:
    """Return why the report opening breaks the coverage contract, or an empty string."""
    opening = [line.strip() for line in lines if line.strip()][: len(COVERAGE_LABELS) + 1]
    match = MODE_LINE_PATTERN.match(opening[0]) if opening else None
    if match is None:
        return "the first coverage line must be the mode line with nothing after the mode value"
    if expected_mode is not None and match.group(1) != expected_mode:
        # The reason in the comment repeats this text outside a fence, so it holds no model text.
        return f"the first coverage line must name mode {expected_mode}"
    for index, label in enumerate(COVERAGE_LABELS, start=1):
        line = opening[index] if index < len(opening) else ""
        if not line.startswith(label) or not line[len(label) :].strip():
            return f"coverage line {index + 1} must start with {label} and list nouns"
    return ""


def _validate_finding(finding: Any) -> None:
    """Require the file and line every annotation needs."""
    if not isinstance(finding, dict):
        raise ResponseError("finding must be a JSON object")
    if not isinstance(finding.get("file"), str) or not finding["file"]:
        raise ResponseError("finding has an invalid file")
    line = finding.get("line")
    if not isinstance(line, int) or isinstance(line, bool) or line < 1:
        raise ResponseError("finding has an invalid line")


def _validate_finding_rules(finding: dict[str, Any], rules: dict[str, Any]) -> None:
    """Enforce one persona's declared finding fields."""
    keys = rules.get("keys")
    if keys is not None and set(finding) != set(keys):
        raise ResponseError(f"finding keys {sorted(finding)} differ from the declared keys {sorted(keys)}")
    severities = rules.get("severities")
    if severities is not None and finding.get("severity") not in severities:
        raise ResponseError("finding has an invalid severity")
    prefix = rules.get("class_prefix")
    if prefix is None:
        return
    value = finding.get("class")
    suffix = value[len(prefix) :] if isinstance(value, str) and value.startswith(prefix) else ""
    if not (suffix.isascii() and suffix.isdigit()):
        raise ResponseError(f"finding class must be '{prefix}' followed by digits")


def _validate_payload(
    payload: dict[str, Any], verdict: str, expected_mode: str | None, finding_rules: dict[str, Any] | None = None
) -> None:
    """Check the payload keys, verdict, mode, and findings."""
    missing = sorted(REQUIRED_JSON_KEYS - set(payload))
    if missing:
        raise ResponseError(f"VERDICT_JSON lacks {', '.join(missing)}")
    if payload["verdict"] != verdict:
        raise ResponseError("VERDICT_JSON verdict does not match the VERDICT line")
    if expected_mode is not None and payload.get("mode") != expected_mode:
        raise ResponseError(f"VERDICT_JSON mode '{payload.get('mode')}' does not match expected mode '{expected_mode}'")
    findings = payload["findings"]
    if not isinstance(findings, list):
        raise ResponseError("VERDICT_JSON findings is not a list")
    for finding in findings:
        _validate_finding(finding)
        if finding_rules:
            _validate_finding_rules(finding, finding_rules)


def validate_response(
    response: str,
    expected_mode: str | None = None,
    finding_rules: dict[str, Any] | None = None,
    allow_narration: bool = False,
    require_coverage: bool = False,
) -> tuple[str, dict[str, Any]]:
    """Validate one bounded review response and return its verdict and JSON.

    require_coverage checks the Mode, Scope, and Unseen opening lines.
    allow_narration skips the narration and coverage checks. The engine uses
    it to keep the findings of a reply that still fails them after its retry.

    A Fix line that requires no change, or a "Why it matters:" line that
    calls its finding no defect, fails the reply in every mode and for
    every caller. allow_narration never relaxes that rule, so the
    narration fallback cannot post a finding with no required fix.
    Every finding block must carry each REQUIRED_BLOCK_FIELDS label under
    the same rule. No finding block may refer to another block in place of
    its own statement under the same rule. No finding block may repeat the
    fields of an earlier block under another title under the same rule. A
    reply with finding blocks holds one VERDICT_JSON entry per block under
    the same rule.
    """
    if len(response.encode("utf-8")) > RESPONSE_LIMIT:
        raise ResponseError("response exceeds the configured limit")
    lines = response.split("\n")
    verdict = _last_verdict(lines)
    payload = _parse_json_line(lines)
    _validate_payload(payload, verdict, expected_mode, finding_rules)
    no_action = no_action_fix_lines(lines)
    if no_action:
        numbers = ", ".join(str(number) for number in no_action[:5])
        raise ResponseError(
            f"a finding on report line(s) {numbers} requires no change. A finding needs a required fix. "
            "A finding block is never a place for a note, an observation, or a request to confirm or consider. "
            "For a block that needs no change, remove each such block and its VERDICT_JSON entry. "
            "For a block that needs a change, remove each such block or rewrite its Fix line to state "
            "only the required change"
        )
    dismissed = self_dismissal_lines(lines)
    if dismissed:
        numbers = ", ".join(str(number) for number in dismissed[:5])
        raise ResponseError(
            f"the impact line on report line(s) {numbers} states that the finding is not a defect. "
            "Remove each such block and its VERDICT_JSON entry, or rewrite the impact line to state the concrete harm"
        )
    incomplete = block_field_problems(lines, finding_rules)
    if incomplete:
        raise ResponseError(
            f"finding blocks lack required fields: {'; '.join(incomplete[:5])}. "
            f"Every finding states {', '.join(REQUIRED_BLOCK_FIELDS)} with a defect and a required fix. "
            "Remove a block that reports no defect and its VERDICT_JSON entry, or add the missing fields"
        )
    referring = back_reference_lines(lines, finding_rules)
    if referring:
        numbers = ", ".join(str(number) for number in referring[:MAX_REPORTED_LINES])
        raise ResponseError(
            f"a finding block on report line(s) {numbers} refers to another finding instead of stating its own. "
            "Report each defect once. Merge blocks that restate one defect into one block that lists the "
            "variants, and keep one VERDICT_JSON entry per block"
        )
    restated = restated_block_lines(lines, finding_rules)
    if restated:
        numbers = ", ".join(str(number) for number in restated[:MAX_REPORTED_LINES])
        raise ResponseError(
            f"the finding block on report line(s) {numbers} repeats the What, Why it matters, and Fix of an "
            "earlier block under another title. Report each defect once. Remove each such block and its "
            "VERDICT_JSON entry, or merge the titles into the earlier block"
        )
    mismatch = entry_count_problem(lines, payload["findings"], finding_rules)
    if mismatch:
        raise ResponseError(mismatch)
    narration = [] if allow_narration else process_narration_lines(response)
    if narration:
        numbers = ", ".join(str(number) for number in narration[:5])
        raise NarrationError(f"process narration appears on report line(s): {numbers}")
    problem = coverage_problem(lines, expected_mode) if require_coverage and not allow_narration else ""
    if problem:
        raise CoverageError(problem)
    return verdict, payload


def main(argv: list[str]) -> int:
    """Validate one response file and print the normalized verdict."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("response", type=Path)
    parser.add_argument("--mode", help="mode value VERDICT_JSON must carry")
    options = parser.parse_args(argv)
    try:
        # read_text() turns a bare carriage return into a newline. The gate
        # keeps it inside one line, so decode the raw bytes instead.
        response = options.response.read_bytes().decode("utf-8")
        verdict, _payload = validate_response(response, options.mode)
    except (OSError, UnicodeError, ResponseError) as error:
        print(f"invalid review response: {error}. Fix the model output contract and rerun.", file=sys.stderr)
        return 1
    print(f"VERDICT: {verdict}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
