#!/usr/bin/env python3
"""Review one pull request mode end to end and write result.json.

The runner builds the fenced envelopes, calls the model once per chunk, and
validates each reply. Each reply first loses every repeated finding block
and VERDICT_JSON entry, so no record shows one finding twice. The result,
the retry note, and the failure record state how many blocks the engine
removed. An invalid reply gets one retry with a validation note in the
system prompt. The retry request also carries the rejected reply and the
note after the envelope, so the model corrects the text it wrote. A second reply that still holds note blocks loses them and
keeps its own verdict when the rest passes. A note block asks for no
change or calls its finding no defect. Any other second invalid reply
records NEEDS-HUMAN for that chunk with no finding, and result.json keeps
the rejected replies. A model command failure or a hook defect still fails
the run without a verdict. The workflow then concludes the check neutral
with a warning. It never reports success without a verdict. An adapter
capacity exit records NEEDS-HUMAN for that chunk.

A chunk BLOCK gets one confirmation run with the same prompt and envelope.
The BLOCK stands only when that run blocks again with a finding class from
the first run. Otherwise the chunk records NEEDS-HUMAN. A model can block
one run and approve the next on the same input, so a lone BLOCK never fails
a check without a person.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field, replace
from itertools import repeat, starmap
from pathlib import Path
from typing import TypedDict

# The engine directory joins the import path, so these imports resolve
# both when a script runs directly and when a test loads it from a file.
_ENGINE_DIR = str(Path(__file__).resolve().parent)
if _ENGINE_DIR not in sys.path:
    sys.path.insert(0, _ENGINE_DIR)

import build_pr_case  # resolved through the path set above
import check_review_response  # resolved through the path set above
import envelope  # resolved through the path set above
import persona_hooks  # resolved through the path set above
import review_output  # resolved through the path set above
import reviewers  # resolved through the path set above
import sandbox  # resolved through the path set above

ENGINE_DIR = Path(__file__).resolve().parent
# call_model.py exits with this code when no configured model can hold the input.
CAPACITY_EXIT_CODE = 3
STAGES = ("all", "build", "review")
# A forced_verdict hook returns [verdict, reason].
FORCED_VERDICT_FIELDS = 2
# Every persona hook runs in a child process with only these variables, plus
# LC_* locale variables. A credential never reaches persona code.
HOOK_ENVIRONMENT_NAMES = frozenset({
    "PATH",
    "HOME",
    "USERPROFILE",
    "LANG",
    "TMPDIR",
    "TEMP",
    "TMP",
    "SYSTEMROOT",
    "PATHEXT",
    "COMSPEC",
})
HOOK_LOCALE_PREFIX = "LC_"
# These point at the hook child's own empty temporary directory.
HOOK_HOME_VARIABLES = ("HOME", "USERPROFILE", "TMPDIR", "TEMP", "TMP")
HOOK_TIMEOUT_SECONDS = 300
# Linux prctl option that controls /proc access and ptrace by same-user processes.
PR_SET_DUMPABLE = 4
# The provider adapter applies its own request timeout and retry. This bound
# stops a hung adapter process.
ADAPTER_TIMEOUT_SECONDS = 1800
MAX_PROBLEM_CHARS = 500
# The ignore_paths problem names at most this many cited files. The retry
# note stays short when a reply cites many ignored files.
MAX_CITED_IGNORED_FILES = 5
# failure.json bounds. Two rejected replies and the error fit one PR comment.
MAX_FAILURE_REPLY_CHARS = 25_000
MAX_FAILURE_ERROR_CHARS = 2_000
# The retry request carries the rejected reply up to this length.
MAX_RETRY_REPLY_CHARS = 25_000
RETRY_REPLY_CUT_MARKER = "\n[Reply cut by the review engine.]"
# The adapter reads the rejected reply and the rejection note from the files these variables name.
RETRY_FILE_VARIABLES = ("REJECTED_REPLY_FILE", "REJECTION_NOTE_FILE")
# A confirmed chunk keeps both reports. This line separates them.
CONFIRMATION_HEADING = "Confirmation run:"
FIRST_RUN_LABEL = "Run 1"
CONFIRMATION_RUN_LABEL = "Run 2 (confirmation)"
RETRY_NOTE = (
    "Engine note: the previous response failed validation ({problem}). Return a "
    "report that ends with the VERDICT line and the VERDICT_JSON line."
)
REPEAT_NOTE = (
    "Engine note: the previous response printed {count} finding block(s) more than once. "
    "The engine removed each copy. Report each defect once, in one block."
)
# The adapter marks a reply that the provider cut at the output token limit.
# The cut reply can still end in a verdict line, so the mark alone rejects it.
TRUNCATED_PROBLEM = (
    "the reply stopped at the output token limit before the report ended. Write a shorter report. "
    "Keep each finding block to its required fields. End with the VERDICT line and the VERDICT_JSON line"
)
REPEAT_RESULT_NOTE = "The engine removed {count} repeated finding block(s) from the model replies before validation."
NOTE_RESULT_NOTE = (
    "The engine removed {count} finding block(s) that stated no defect or no required change after the retry."
)
VERDICT_RAISE_RESULT_NOTE = (
    "The engine raised the verdict of {count} model reply(ies) to the minimum that the persona tiers require."
)
# Reasons reach the comment and the check summary outside a fence. This one
# holds no model or persona text. The rejection reason and the rejected reply
# sit in the chunk report, which the comment fences.
INVALID_REPLY_REASON = (
    "invalid response after one retry: the chunk report holds the rejection reason and the rejected reply"
)
NARRATION_REASON = "process narration after one retry"
# The narration problem of check_review_response.py. The line numbers alone reach the reason.
NARRATION_LINES_PATTERN = re.compile(r"process narration appears on report line\(s\): ([0-9]+(?:, [0-9]+)*)")


class ReviewError(RuntimeError):
    """A mode run that produced no valid verdict.

    attempts holds each rejected model reply with its rejection reason. main()
    writes them to failure.json, so the workflow can post them on the pull
    request beside the failed check.
    """

    def __init__(self, message: str, attempts: list[dict] | None = None) -> None:
        super().__init__(message)
        self.attempts = attempts or []


@dataclass(frozen=True)
class RunOptions:
    """Inputs for one mode run."""

    root: Path
    persona: str
    mode: str
    repo: Path
    base: str
    head: str
    pr_number: int
    out_dir: Path
    title: str
    body: str
    requested_caps: dict = field(default_factory=dict)
    model_call_command: str = ""
    # "build" writes the case and calls no model. The workflow runs it in a
    # step without the provider key. "review" reads that case. "all" does both.
    stage: str = "all"
    persona_options: str = ""


class RunRecord(TypedDict):
    """One model run behind a chunk verdict, as result.json stores it."""

    label: str
    verdict: str
    report: str


@dataclass
class ChunkResult:
    """The outcome of one chunk review."""

    verdict: str
    findings: list
    report: str
    usage: dict
    reason: str = ""
    # A BLOCK and its reported confirmation as two run records. The comment
    # renders one section per run. An empty list leaves the chunk entry in
    # result.json in its single-run shape.
    runs: list[RunRecord] = field(default_factory=list)
    # The number of repeated finding blocks the engine removed from the
    # replies behind this chunk before validation.
    repeats_removed: int = 0
    # The number of note blocks the engine removed from the retry reply
    # behind this chunk.
    notes_removed: int = 0
    # Each rejected reply with its rejection reason, for a chunk whose retry
    # stayed invalid. result.json stores them under the chunk entry.
    attempts: list[dict] = field(default_factory=list)
    # The number of model runs behind this chunk whose verdict the engine
    # raised to the persona tier minimum.
    verdicts_raised: int = 0


@dataclass(frozen=True)
class NarratedReply:
    """A reply that failed only on narration or coverage, kept for the fallback."""

    response: str
    usage_path: Path
    repeats_removed: int = 0


@dataclass(frozen=True)
class ReplyChecks:
    """The validation inputs that every reply of one chunk shares."""

    case_path: Path
    json_mode: str | None
    finding_rules: dict | None
    persona_dir: Path | None
    require_coverage: bool
    ignore_paths: tuple[str, ...]


def adapter_command(options: RunOptions) -> tuple[list[str], dict]:
    """Return the adapter argument array and its extra environment."""
    if options.model_call_command:
        command = [sys.executable, str(ENGINE_DIR / "run_model_command.py")]
        return command, {"MODEL_CALL_COMMAND": options.model_call_command}
    return [sys.executable, str(ENGINE_DIR / "call_model.py")], {}


def write_retry_files(work: Path, stem: str, attempt: int, reply: str, note: str) -> tuple[Path, Path]:
    """Write the rejected reply and the rejection note for the next attempt, and return both paths.

    The retry request shows the model the reply it must correct. The
    problem text cites report lines of that reply. A reply over
    MAX_RETRY_REPLY_CHARS is cut, so a looping reply cannot fill the retry
    input.
    """
    if len(reply) > MAX_RETRY_REPLY_CHARS:
        reply = reply[:MAX_RETRY_REPLY_CHARS] + RETRY_REPLY_CUT_MARKER
    reply_path = work / f"{stem}.rejected.{attempt}.txt"
    note_path = work / f"{stem}.rejection.{attempt}.txt"
    reply_path.write_text(reply, encoding="utf-8", newline="\n")
    note_path.write_text(note.strip(), encoding="utf-8", newline="\n")
    return reply_path, note_path


def call_adapter(
    options: RunOptions,
    prompt_path: Path,
    case_path: Path,
    usage_path: Path,
    retry_files: tuple[Path, Path] | None = None,
) -> subprocess.CompletedProcess:
    """Run the adapter once for one prompt and one envelope.

    retry_files names the rejected reply and the rejection note of the
    previous attempt. The adapter receives them as REJECTED_REPLY_FILE and
    REJECTION_NOTE_FILE. A first request sets neither variable.
    """
    command, extra = adapter_command(options)
    environment = {
        **os.environ,
        **extra,
        "AUDIT_PROMPT_FILE": str(prompt_path),
        "CASE_TEXT_FILE": str(case_path),
        "USAGE_FILE": str(usage_path),
    }
    for name in RETRY_FILE_VARIABLES:
        environment.pop(name, None)
    if retry_files is not None:
        environment.update(zip(RETRY_FILE_VARIABLES, map(str, retry_files), strict=True))
    try:
        return subprocess.run(
            command,
            cwd=options.repo,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=ADAPTER_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise ReviewError(f"model command timed out after {ADAPTER_TIMEOUT_SECONDS} s") from error


def read_usage(usage_path: Path) -> dict:
    """Return the token counts the adapter wrote, or empty counts."""
    try:
        usage = json.loads(usage_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return usage if isinstance(usage, dict) else {}


def hook_environment() -> dict[str, str]:
    """Return the allowlisted environment for a persona hook child process."""
    return {
        key: value
        for key, value in os.environ.items()
        if key.upper() in HOOK_ENVIRONMENT_NAMES or key.upper().startswith(HOOK_LOCALE_PREFIX)
    }


def call_hook(
    persona_dir: Path | None, name: str, arguments: list, writable: list[Path] | None = None
) -> tuple[bool, object]:
    """Run one persona hook in a child process with the allowlisted environment.

    Return whether the persona defines the hook and its JSON result. The
    parent process never imports the persona hook file.
    """
    if persona_dir is None or not (Path(persona_dir) / persona_hooks.REVIEW_HOOKS_NAME).exists():
        return False, None
    command = [
        sandbox.interpreter(),
        str((ENGINE_DIR / "run_hook.py").resolve()),
        "--persona-dir",
        str(Path(persona_dir).resolve()),
        "--hook",
        name,
    ]
    # The child starts in a fresh empty directory. That directory is also its
    # home and temp directory. On Linux bubblewrap removes the network and every
    # runner path except the engine, the persona, and the writable paths.
    with tempfile.TemporaryDirectory(prefix="persona-hook-") as workdir:
        environment = {**hook_environment(), **dict.fromkeys(HOOK_HOME_VARIABLES, workdir)}
        try:
            command = sandbox.wrap(command, Path(workdir), [ENGINE_DIR, Path(persona_dir)], list(writable or []))
        except sandbox.SandboxUnavailable as error:
            raise ReviewError(str(error)) from error
        try:
            completed = subprocess.run(
                command,
                input=json.dumps(arguments),
                env=environment,
                cwd=workdir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=HOOK_TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise ReviewError(f"persona hook {name} timed out after {HOOK_TIMEOUT_SECONDS} s") from error
    if completed.returncode:
        diagnostics = review_output.clean_text(completed.stderr.strip(), MAX_PROBLEM_CHARS)
        raise ReviewError(f"persona hook {name} failed: {diagnostics}")
    return read_hook_output(name, completed.stdout)


def read_hook_output(name: str, text: str) -> tuple[bool, object]:
    """Return whether the persona defines the hook and its result, from the child's standard output."""
    try:
        output = json.loads(text)
    except (ValueError, RecursionError) as error:
        raise ReviewError(
            f"persona hook {name} wrote no readable JSON ({type(error).__name__}). Keep standard output free."
        ) from error
    if isinstance(output, dict) and output.get("absent") is True:
        return False, None
    if not isinstance(output, dict) or "result" not in output:
        raise ReviewError(f"persona hook {name} wrote JSON without a result. Keep standard output free.")
    return True, output["result"]


def ignored_path_problem(findings: list, ignore_paths: tuple[str, ...]) -> str:
    """Return why findings cite a file the mode ignores, or an empty string.

    The build stage drops every ignore_paths match before the envelopes, so
    the model never received the cited file. A finding on it reports
    material outside the review.
    """
    cited = sorted({item["file"] for item in findings if build_pr_case.is_ignored(item["file"], ignore_paths)})
    if not cited:
        return ""
    return (
        f"findings cite files that the mode's ignore_paths exclude from review: {', '.join(cited[:MAX_CITED_IGNORED_FILES])}. "
        "Remove each such block and its VERDICT_JSON entry"
    )


def validate_reply(
    response: str,
    case_path: Path,
    json_mode: str | None,
    finding_rules: dict | None,
    persona_dir: Path | None = None,
    allow_narration: bool = False,
    require_coverage: bool = False,
    ignore_paths: tuple[str, ...] = (),
) -> tuple[str, dict]:
    """Return the verdict and payload of a reply that passes the engine and persona checks.

    With allow_narration, the envelope copy that the persona hook receives
    holds allow_narration true. A persona with its own narration rule then
    skips that rule, as the engine does.
    """
    verdict, payload = check_review_response.validate_response(
        response, json_mode, finding_rules, allow_narration, require_coverage
    )
    problem = ignored_path_problem(payload["findings"], ignore_paths)
    if problem:
        raise check_review_response.ResponseError(problem)
    sent = json.loads(case_path.read_text(encoding="utf-8"))
    if allow_narration:
        sent["allow_narration"] = True
    present, problems = call_hook(persona_dir, "validate_reply", [payload, response, sent])
    if not present:
        return verdict, payload
    if not isinstance(problems, list):
        raise ReviewError("persona hook validate_reply returned no list")
    if problems:
        raise check_review_response.ResponseError("; ".join(str(item) for item in problems))
    return verdict, payload


def retry_note(problem: str, removed: int) -> str:
    """Return the system prompt suffix of a retry after an invalid reply.

    A reply that lost repeated blocks also gets the repeat note, so the model
    learns that it looped even when another check rejected the reply.
    """
    notes = [RETRY_NOTE.format(problem=problem)]
    if removed:
        notes.append(REPEAT_NOTE.format(count=removed))
    return "\n\n" + "\n".join(notes) + "\n"


def review_chunk(
    options: RunOptions,
    system_prompt: str,
    case_path: Path,
    json_mode: str | None,
    finding_rules: dict | None = None,
    persona_dir: Path | None = None,
    run_name: str = "",
    require_coverage: bool = False,
    ignore_paths: tuple[str, ...] = (),
) -> ChunkResult:
    """Review one envelope with at most one retry after an invalid reply.

    Every reply ends in a verdict. A retry that stays invalid goes to
    settle_rejected_reply. A failure without a verdict carries the replies
    rejected before it, so failure.json shows them.
    """
    checks = ReplyChecks(case_path, json_mode, finding_rules, persona_dir, require_coverage, ignore_paths)
    attempts: list[dict] = []
    try:
        return review_attempts(options, system_prompt, checks, run_name, attempts)
    except ReviewError as error:
        error.attempts = error.attempts or attempts
        raise


def review_attempts(
    options: RunOptions, system_prompt: str, checks: ReplyChecks, run_name: str, attempts: list[dict]
) -> ChunkResult:
    """Call the model up to two times and append each rejected reply to attempts."""
    case_path = checks.case_path
    work = case_path.parent
    stem = f"{case_path.stem}.{run_name}" if run_name else case_path.stem
    note = ""
    problem = ""
    retry_files: tuple[Path, Path] | None = None
    # The chunk result counts the repeats the engine removed from every attempt.
    removed_total = 0
    for attempt in range(2):
        # Only the latest attempt decides the fallback. Each attempt starts clear.
        narrated: NarratedReply | None = None
        prompt_path = work / f"{stem}.prompt.{attempt}.txt"
        usage_path = work / f"{stem}.usage.{attempt}.json"
        prompt_path.write_text(system_prompt + note, encoding="utf-8", newline="\n")
        completed = call_adapter(options, prompt_path, case_path, usage_path, retry_files)
        if completed.returncode == CAPACITY_EXIT_CODE:
            return ChunkResult("NEEDS-HUMAN", [], "", {}, "input exceeds every model capacity")
        if completed.returncode:
            diagnostics = review_output.clean_text(completed.stderr.strip(), MAX_PROBLEM_CHARS)
            raise ReviewError(f"model command failed with exit code {completed.returncode}: {diagnostics}")
        response, removed, _entries = check_review_response.remove_repeated_findings_counted(
            completed.stdout, checks.finding_rules
        )
        removed_total += removed
        # A block that its own Class line marks dismissed states no finding and never reaches validation.
        response = check_review_response.remove_dismissed_findings(response, checks.finding_rules)
        try:
            if read_usage(usage_path).get("truncated") is True:
                raise check_review_response.ResponseError(TRUNCATED_PROBLEM)
            verdict, payload = validate_reply(
                response,
                case_path,
                checks.json_mode,
                checks.finding_rules,
                checks.persona_dir,
                require_coverage=checks.require_coverage,
                ignore_paths=checks.ignore_paths,
            )
        except check_review_response.ResponseError as error:
            problem = str(error)[:MAX_PROBLEM_CHARS]
            attempts.append({"reply": response, "problem": problem, "repeats_removed": removed})
            note = retry_note(problem, removed)
            retry_files = write_retry_files(work, stem, attempt, response, note)
            if isinstance(error, check_review_response.NarrationError):
                narrated = NarratedReply(response, usage_path, removed_total)
            continue
        return ChunkResult(
            verdict, payload["findings"], response, read_usage(usage_path), repeats_removed=removed_total
        )
    return settle_rejected_reply(
        NarratedReply(response, usage_path, removed_total), narrated, checks, problem, attempts
    )


def settle_rejected_reply(
    rejected: NarratedReply, narrated: NarratedReply | None, checks: ReplyChecks, problem: str, attempts: list[dict]
) -> ChunkResult:
    """Return the chunk result of a retry reply that failed validation.

    A reply that failed only on narration or coverage keeps its findings
    under NEEDS-HUMAN. A reply with note blocks loses them and keeps its own
    verdict when the rest passes. Any other reply records NEEDS-HUMAN with
    no finding, so a person reads the rejected reply. A hook defect still
    raises ReviewError.
    """
    repaired: ChunkResult | None = None
    if narrated is not None:
        # The repairs below keep the narration, so none of them can pass.
        settled, problem = settle_narrated_reply(narrated, checks, problem, attempts)
        if settled is not None:
            return settled
    elif problem != TRUNCATED_PROBLEM:
        # A reply that the provider cut is incomplete. No repair makes it a whole report.
        repaired = repair_rejected_reply(rejected, checks)
    if repaired is not None:
        return repaired
    report = f"Rejection reason: {problem}\n\nRejected reply:\n{rejected.response}"
    return ChunkResult(
        "NEEDS-HUMAN",
        [],
        review_output.clean_text(report, MAX_FAILURE_REPLY_CHARS),
        read_usage(rejected.usage_path),
        INVALID_REPLY_REASON,
        repeats_removed=rejected.repeats_removed,
        attempts=attempts,
    )


def settle_narrated_reply(
    narrated: NarratedReply, checks: ReplyChecks, problem: str, attempts: list[dict]
) -> tuple[ChunkResult | None, str]:
    """Return the NEEDS-HUMAN result of a narrating reply, or None, and the rejection reason.

    A verdict below the persona tier minimum rises to that minimum for a
    second check, so the findings of such a reply still reach a person. The
    result stays NEEDS-HUMAN and stores the reply as the model wrote it.
    """
    result, failure = try_narration_fallback(narrated, checks, problem, attempts)
    if result is not None:
        return result, problem
    problem = f"{problem}; {failure}"[:MAX_PROBLEM_CHARS]
    raised = raised_reply(narrated.response, checks)
    if raised is None:
        return None, problem
    result, _failure = try_narration_fallback(replace(narrated, response=raised), checks, problem, attempts)
    if result is None:
        return None, problem
    return replace(result, report=narrated.response), problem


def try_narration_fallback(
    narrated: NarratedReply, checks: ReplyChecks, problem: str, attempts: list[dict]
) -> tuple[ChunkResult | None, str]:
    """Return the narration fallback result, or None with the check that rejects the reply."""
    try:
        result = narration_fallback(
            narrated,
            checks.case_path,
            checks.json_mode,
            checks.finding_rules,
            checks.persona_dir,
            problem,
            attempts,
            checks.ignore_paths,
        )
    except ReviewError as error:
        if not isinstance(error.__cause__, check_review_response.ResponseError):
            raise
        return None, str(error.__cause__)
    return result, ""


def repair_rejected_reply(rejected: NarratedReply, checks: ReplyChecks) -> ChunkResult | None:
    """Return the result of a rejected retry reply after the engine repairs, or None.

    The retry already asked the model to correct the reply. Two repairs
    remain, and each changes only what the engine can decide alone. A note
    block asks for no change and states no finding, so the engine removes
    it. A verdict below the persona tier minimum rises to that minimum.
    The repaired reply must pass every engine and persona check. None
    means no repair applies or the reply stays invalid.
    """
    removal = check_review_response.remove_note_findings_counted(rejected.response, checks.finding_rules)
    notes_removed = removal.blocks_removed
    repaired = validated_repair(removal.response, rejected, checks, notes_removed) if notes_removed else None
    if repaired is not None:
        return repaired
    raised = raised_reply(removal.response, checks)
    if raised is None:
        return None
    return validated_repair(raised, rejected, checks, notes_removed, verdicts_raised=1)


def raised_reply(reply: str, checks: ReplyChecks) -> str | None:
    """Return the reply with its verdict raised to the persona tier minimum, or None.

    The persona required_verdict hook derives the minimum from the findings
    of the reply. A verdict at or above the minimum stays as written, so
    the engine never lowers a verdict. None also covers a reply without a
    readable verdict and a persona without the hook.
    """
    try:
        verdict, payload = check_review_response.read_verdict(reply)
    except check_review_response.ResponseError:
        return None
    sent = json.loads(checks.case_path.read_text(encoding="utf-8"))
    present, required = call_hook(checks.persona_dir, "required_verdict", [payload, sent])
    if not present or required is None:
        return None
    ranks = review_output.VERDICT_RANK
    if not isinstance(required, str) or required not in ranks:
        raise ReviewError(f"persona hook required_verdict returned the unknown verdict {required!r}")
    if ranks[required] <= ranks[verdict]:
        return None
    return check_review_response.with_verdict(reply, required)


def validated_repair(
    reply: str, rejected: NarratedReply, checks: ReplyChecks, notes_removed: int, verdicts_raised: int = 0
) -> ChunkResult | None:
    """Return the chunk result of a repaired reply that passes every check, or None."""
    try:
        verdict, payload = validate_reply(
            reply,
            checks.case_path,
            checks.json_mode,
            checks.finding_rules,
            checks.persona_dir,
            require_coverage=checks.require_coverage,
            ignore_paths=checks.ignore_paths,
        )
    except check_review_response.ResponseError:
        return None
    # A reply without finding blocks passes the entry count check with any
    # entry count. An entry the removal could not pair with its note block
    # would then post a finding that no block states.
    blocks = check_review_response.finding_block_count(reply.split("\n"), checks.finding_rules)
    if notes_removed and len(payload["findings"]) != blocks:
        return None
    return ChunkResult(
        verdict,
        payload["findings"],
        reply,
        read_usage(rejected.usage_path),
        repeats_removed=rejected.repeats_removed,
        notes_removed=notes_removed,
        verdicts_raised=verdicts_raised,
    )


def narration_fallback(
    narrated: NarratedReply | tuple[str, Path],
    case_path: Path,
    json_mode: str | None,
    finding_rules: dict | None,
    persona_dir: Path | None,
    problem: str,
    attempts: list[dict] | None = None,
    ignore_paths: tuple[str, ...] = (),
) -> ChunkResult:
    """Return NEEDS-HUMAN with the findings of a retry that failed only on narration or coverage.

    The reply passed every other engine and persona check. A person decides
    on its findings. The narrating report stays in the record. A caller may
    still pass the earlier (reply, usage path) tuple. It carries no removed
    repeat count.
    """
    if not isinstance(narrated, NarratedReply):
        narrated = NarratedReply(*narrated)
    try:
        _verdict, payload = validate_reply(
            narrated.response,
            case_path,
            json_mode,
            finding_rules,
            persona_dir,
            allow_narration=True,
            ignore_paths=ignore_paths,
        )
    except check_review_response.ResponseError as error:
        raise ReviewError(f"invalid response after one retry: {problem}; {error}", attempts) from error
    return ChunkResult(
        "NEEDS-HUMAN",
        payload["findings"],
        narrated.response,
        read_usage(narrated.usage_path),
        narration_reason(problem),
        repeats_removed=narrated.repeats_removed,
    )


def narration_reason(problem: str) -> str:
    """Return the chunk reason of a narration fallback, built from fixed text and line numbers.

    problem can quote the reply or a persona hook. The chunk reason reaches
    the comment outside a fence, so only the report line numbers pass.
    """
    match = NARRATION_LINES_PATTERN.match(problem)
    detail = f"report line(s) {match.group(1)}" if match else "the coverage lines are missing or malformed"
    return f"{NARRATION_REASON}: {detail}"


def _paired_classes(findings: list, canonical: list | None) -> zip:
    """Pair each finding with its canonical class, or with None when no hook supplied one.

    A canonical list of another length raises ValueError, so no finding drops
    out of the comparison.
    """
    if canonical is None:
        return zip(findings, repeat(None))
    return zip(findings, canonical, strict=True)


def finding_classes(findings: list, canonical: list | None = None) -> set:
    """Return the class of each finding, or its file when the persona declares no class.

    A canonical entry from the canonical_classes hook replaces the raw class.
    """
    return {str(known or item.get("class") or item.get("file")) for item, known in _paired_classes(findings, canonical)}


def merge_findings(
    first: list, second: list, first_canonical: list | None = None, second_canonical: list | None = None
) -> list:
    """Return the first findings plus each second finding with a new class, file, and line.

    A canonical entry from the canonical_classes hook replaces the raw class.
    A second finding that matches a first finding on canonical class, file,
    and line stays out of the result. The first run's spelling remains.
    """

    def identity(item, known) -> tuple:
        return (known or item.get("class"), item.get("file"), item.get("line"))

    seen = set(starmap(identity, _paired_classes(first, first_canonical)))
    return list(first) + [
        item for item, known in _paired_classes(second, second_canonical) if identity(item, known) not in seen
    ]


def canonical_classes(persona_dir: Path | None, first: list, second: list) -> tuple[list | None, list | None]:
    """Return the canonical class of each finding of both runs, or None twice without the hook.

    One child process maps the findings of both runs. The hook receives the
    first run's findings, then the confirmation run's findings, in one list.
    Entry i maps finding i. An entry of None keeps the raw class of that
    finding.
    """
    findings = list(first) + list(second)
    if not findings:
        return None, None
    present, classes = call_hook(persona_dir, "canonical_classes", [findings])
    if not present:
        return None, None
    checked = check_canonical_result(classes, len(findings))
    return checked[: len(first)], checked[len(first) :]


def check_canonical_result(classes: object, expected: int) -> list[str | None]:
    """Return a canonical_classes result after checking it holds one class or null per finding.

    Raise ReviewError with the defect and the recovery action otherwise.
    """
    if not isinstance(classes, list):
        raise ReviewError(
            f"persona hook canonical_classes returned {type(classes).__name__}, not a list. "
            "Return one class or null per finding."
        )
    if len(classes) != expected:
        raise ReviewError(
            f"persona hook canonical_classes returned {len(classes)} entries for {expected} findings. "
            "Return one class or null per finding."
        )
    for index, entry in enumerate(classes, 1):
        if entry is not None and not (isinstance(entry, str) and entry):
            raise ReviewError(
                f"persona hook canonical_classes entry {index} is {entry!r}. Return a nonempty class or null."
            )
    return classes


def confirm_block(first: ChunkResult, confirmation: ChunkResult, persona_dir: Path | None = None) -> ChunkResult:
    """Return BLOCK when the confirmation repeats a class, else NEEDS-HUMAN.

    Either way the result keeps the findings and reports of both runs. A
    finding that only the confirmation run raised stays visible to a person.
    For a BLOCK confirmation, a persona canonical_classes hook decides the
    class of each finding. Any other confirmation cannot confirm the BLOCK,
    so the hook does not run and the merge compares raw classes.
    """
    usage = sum_usage([first, confirmation])
    first_canonical, second_canonical = None, None
    if confirmation.verdict == "BLOCK":
        first_canonical, second_canonical = canonical_classes(persona_dir, first.findings, confirmation.findings)
    findings = merge_findings(first.findings, confirmation.findings, first_canonical, second_canonical)
    report = first.report
    runs = []
    if confirmation.report:
        report = f"{first.report}\n{CONFIRMATION_HEADING}\n{confirmation.report}"
        runs = [run_record(FIRST_RUN_LABEL, first), run_record(CONFIRMATION_RUN_LABEL, confirmation)]
    repeated = finding_classes(first.findings, first_canonical) & finding_classes(
        confirmation.findings, second_canonical
    )
    removed = first.repeats_removed + confirmation.repeats_removed
    notes = first.notes_removed + confirmation.notes_removed
    raised = first.verdicts_raised + confirmation.verdicts_raised
    if confirmation.verdict == "BLOCK" and repeated:
        return ChunkResult("BLOCK", findings, report, usage, first.reason, runs, removed, notes, verdicts_raised=raised)
    reason = f"BLOCK not confirmed: the confirmation run returned {confirmation.verdict}"
    if confirmation.verdict == "BLOCK":
        reason += " without a repeated finding class"
    return ChunkResult(
        "NEEDS-HUMAN", findings, report, usage, reason, runs, removed, notes, confirmation.attempts, raised
    )


def run_record(label: str, result: ChunkResult) -> RunRecord:
    """Return the stored record of one model run."""
    return {"label": label, "verdict": result.verdict, "report": result.report}


def review_confirmed_chunk(
    options: RunOptions, system_prompt: str, case_path: Path, entry: dict, persona_dir: Path | None
) -> ChunkResult:
    """Review one envelope and confirm a BLOCK with one more run."""
    arguments = (options, system_prompt, case_path, entry.get("json_mode"), entry.get("finding_rules"), persona_dir)
    coverage = bool(entry.get("require_coverage"))
    ignored = reviewers.ignore_patterns(entry)
    first = review_chunk(*arguments, require_coverage=coverage, ignore_paths=ignored)
    if first.verdict != "BLOCK":
        return first
    confirmation = review_chunk(*arguments, run_name="confirm", require_coverage=coverage, ignore_paths=ignored)
    return confirm_block(first, confirmation, persona_dir)


def repeat_notes(results: list[ChunkResult]) -> list[str]:
    """Return the result note that counts removed repeated blocks, or no note."""
    removed = sum(item.repeats_removed for item in results)
    return [REPEAT_RESULT_NOTE.format(count=removed)] if removed else []


def note_removal_notes(results: list[ChunkResult]) -> list[str]:
    """Return the result note that counts removed note blocks, or no note."""
    removed = sum(item.notes_removed for item in results)
    return [NOTE_RESULT_NOTE.format(count=removed)] if removed else []


def verdict_raise_notes(results: list[ChunkResult]) -> list[str]:
    """Return the result note that counts raised verdicts, or no note."""
    raised = sum(item.verdicts_raised for item in results)
    return [VERDICT_RAISE_RESULT_NOTE.format(count=raised)] if raised else []


def sum_usage(results: list[ChunkResult]) -> dict:
    """Return summed token counts, or None where no chunk reported one."""
    totals: dict[str, int | None] = {}
    for key in ("input_tokens", "output_tokens"):
        values = [item.usage[key] for item in results if isinstance(item.usage.get(key), int)]
        totals[key] = sum(values) if values else None
    return totals


class ChildHooks:
    """Expose case_context to the case builder through a child process."""

    def __init__(self, persona_dir: Path):
        self.persona_dir = Path(persona_dir)

    def case_context(self, head_dir: Path, changed: list[str], patches: dict, options: dict) -> object:
        """Return the persona context, or an empty result when the persona defines none.

        build_pr_case.collect_case_context checks the shape of the result.
        """
        present, result = call_hook(
            self.persona_dir, "case_context", [str(head_dir), changed, patches, options], writable=[Path(head_dir)]
        )
        return result if present else {"context": {}, "unreviewed": []}


def build_case(
    options: RunOptions,
    caps: dict,
    hooks=None,
    persona_options: dict | None = None,
    trusted_options: dict | None = None,
    ignore_paths: tuple[str, ...] = (),
) -> dict:
    """Build the envelopes and return the case manifest."""
    case_dir = options.out_dir / "case"
    build_pr_case.build(
        build_pr_case.BuildOptions(
            repo=options.repo,
            base=options.base,
            head=options.head,
            out_dir=case_dir,
            persona=options.persona,
            mode=options.mode,
            title=options.title,
            body=options.body,
            pr_number=options.pr_number,
            max_chunks=caps["max_chunks"],
            max_envelope_bytes=caps["max_envelope_bytes"],
            hooks=hooks,
            persona_options=persona_options or {},
            trusted_options=trusted_options or {},
            ignore_paths=ignore_paths,
        )
    )
    return json.loads((case_dir / "manifest.json").read_text(encoding="utf-8"))


def read_built_case(options: RunOptions, caps: dict, persona_options: dict) -> dict:
    """Return the manifest the build stage wrote for exactly these review inputs."""
    manifest_path = options.out_dir / "case" / "manifest.json"
    if not manifest_path.is_file():
        raise ReviewError(f"no built case at {manifest_path}. run the build stage first")
    case = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected = {
        "persona": options.persona,
        "mode": options.mode,
        "base_sha": options.base,
        "head_sha": options.head,
        "pr_number": options.pr_number,
        "max_chunks": caps["max_chunks"],
        "max_envelope_bytes": caps["max_envelope_bytes"],
        "persona_options_sha256": build_pr_case.options_digest(persona_options),
    }
    differing = sorted(key for key, value in expected.items() if case.get(key) != value)
    if differing:
        raise ReviewError(f"the built case differs in {', '.join(differing)}. Rerun the build stage")
    return case


def apply_forced_verdict(verdict: str, reasons: list[str], options: RunOptions, persona_dir: Path | None = None) -> str:
    """Return the run verdict after a persona forced_verdict hook."""
    context_path = options.out_dir / "case" / build_pr_case.CASE_CONTEXT_NAME
    present, forced = call_hook(persona_dir, "forced_verdict", [json.loads(context_path.read_text(encoding="utf-8"))])
    if not present or not forced:
        return verdict
    if not isinstance(forced, (list, tuple)) or len(forced) != FORCED_VERDICT_FIELDS:
        raise ReviewError("forced_verdict returned no [verdict, reason] pair")
    forced_verdict, reason = forced
    if forced_verdict not in review_output.VERDICT_RANK:
        raise ReviewError(f"forced_verdict returned the unknown verdict {forced_verdict!r}")
    if review_output.VERDICT_RANK[forced_verdict] > review_output.VERDICT_RANK[verdict]:
        reasons.append(str(reason))
        return forced_verdict
    return verdict


def run_mode(options: RunOptions) -> dict:
    """Review one mode, write result.json, and return the result."""
    started = time.monotonic()
    persona_dir, manifest = reviewers.load_persona(options.root, options.persona)
    entry = reviewers.review_mode_entry(manifest, options.mode)
    if options.stage not in STAGES:
        raise ReviewError(f"unknown stage {options.stage!r}. Use one of {', '.join(STAGES)}")
    caps = reviewers.resolve_caps(entry, options.requested_caps)
    persona_options = reviewers.resolve_options(manifest, options.persona_options)
    if options.stage == "review":
        case = read_built_case(options, caps, persona_options)
    else:
        # The parent never imports the hook file. case_context runs in a child.
        trusted = reviewers.trusted_option_values(manifest, persona_options)
        ignored = reviewers.ignore_patterns(entry)
        case = build_case(options, caps, ChildHooks(persona_dir), persona_options, trusted, ignored)
    if options.stage == "build":
        return {"stage": "build", "chunks": len(case["chunks"]), "unreviewed": case["unreviewed"]}
    prompt_text = reviewers.load_prompt(persona_dir, entry["prompt"])
    system_prompt = envelope.with_review_rules(prompt_text)
    case_dir = options.out_dir / "case" / "envelopes"
    results = [
        review_confirmed_chunk(options, system_prompt, case_dir / chunk["envelope"], entry, persona_dir)
        for chunk in case["chunks"]
    ]
    verdict, reasons = review_output.combine_verdicts([item.verdict for item in results], case["unreviewed"])
    verdict = apply_forced_verdict(verdict, reasons, options, persona_dir)
    result = {
        "persona": options.persona,
        "mode": options.mode,
        "base_sha": options.base,
        "head_sha": options.head,
        "verdict": verdict,
        "reasons": reasons + [item.reason for item in results if item.reason],
        "notes": reviewers.option_notes(manifest, reviewers.trusted_option_values(manifest, persona_options))
        + repeat_notes(results)
        + note_removal_notes(results)
        + verdict_raise_notes(results),
        "chunk_results": [
            {
                "name": Path(chunk["envelope"]).stem,
                "verdict": item.verdict,
                "report": item.report,
                "reason": item.reason,
            }
            | ({"runs": item.runs} if item.runs else {})
            | ({"attempts": clean_attempts(item.attempts)} if item.attempts else {})
            for chunk, item in zip(case["chunks"], results, strict=True)
        ],
        "findings": [finding for item in results for finding in item.findings],
        "changed_files": case["changed_files"],
        "unreviewed": case["unreviewed"],
        "chunks": len(case["chunks"]),
        "clamped": caps["clamped"],
        "usage": sum_usage(results),
        "duration_seconds": round(time.monotonic() - started, 1),
        "reports": [item.report for item in results if item.report],
    }
    (options.out_dir / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    return result


def clean_attempts(attempts: list[dict]) -> list[dict]:
    """Return rejected replies without control characters and cut to the record bounds."""
    return [
        {
            "reply": review_output.clean_text(item.get("reply", ""), MAX_FAILURE_REPLY_CHARS),
            "problem": review_output.clean_text(item.get("problem", ""), MAX_PROBLEM_CHARS),
            "repeats_removed": item.get("repeats_removed", 0),
        }
        for item in attempts
    ]


def write_failure_record(options: RunOptions, error: Exception) -> None:
    """Write failure.json for a mode that ended without a verdict.

    The workflow posts the record on the pull request and concludes the
    check neutral with a warning. Each rejected reply loses its control
    characters and gets cut to a bound, so two replies fit one comment. A
    write failure only warns: the run already exits 1 on the original
    error.
    """
    attempts = clean_attempts(getattr(error, "attempts", []))
    record = {
        "persona": options.persona,
        "mode": options.mode,
        "base_sha": options.base,
        "head_sha": options.head,
        "stage": options.stage,
        "error": review_output.clean_text(error, MAX_FAILURE_ERROR_CHARS),
        "attempts": attempts,
    }
    try:
        options.out_dir.mkdir(parents=True, exist_ok=True)
        path = options.out_dir / "failure.json"
        path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    except OSError as write_error:
        message = f"warning: cannot write failure.json ({write_error}). The pull request gets no failure comment."
        print(message, file=sys.stderr)


def protect_environment() -> None:
    """Mark this process non-dumpable on Linux.

    A same-user process can read /proc/<pid>/environ of a dumpable process.
    This process holds MODEL_API_KEY. A non-dumpable process keeps its
    environ and memory from persona hook children and from ptrace.
    """
    if not sys.platform.startswith("linux"):
        return
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(PR_SET_DUMPABLE, 0, 0, 0, 0) != 0:
        raise ReviewError(f"prctl(PR_SET_DUMPABLE) failed with errno {ctypes.get_errno()}")


def parse_arguments(argv: list[str]) -> argparse.Namespace:
    """Return parsed command line options."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=ENGINE_DIR.parent)
    parser.add_argument("--persona", required=True)
    parser.add_argument("--mode", required=True)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--pr-number", type=int, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--max-chunks", type=int)
    parser.add_argument("--max-envelope-bytes", type=int)
    parser.add_argument(
        "--stage", choices=STAGES, default="all", help="build writes the case only. review reads a built case"
    )
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    """Run one mode from the command line and the workflow environment."""
    protect_environment()
    args = parse_arguments(argv)
    requested = {
        name: value
        for name, value in (("max_chunks", args.max_chunks), ("max_envelope_bytes", args.max_envelope_bytes))
        if value is not None
    }
    options = RunOptions(
        root=args.root,
        persona=args.persona,
        mode=args.mode,
        repo=args.repo,
        base=args.base,
        head=args.head,
        pr_number=args.pr_number,
        out_dir=args.out_dir,
        title=os.environ.get("PR_TITLE", ""),
        body=os.environ.get("PR_BODY", ""),
        requested_caps=requested,
        model_call_command=os.environ.get("MODEL_CALL_COMMAND", ""),
        stage=args.stage,
        persona_options=os.environ.get("PERSONA_OPTIONS", ""),
    )
    try:
        result = run_mode(options)
    except (ReviewError, ValueError, RuntimeError, OSError) as error:
        print(f"error: {error}. The mode produced no verdict. Fix the cause and rerun.", file=sys.stderr)
        write_failure_record(options, error)
        return 1
    if options.stage == "build":
        print(f"built {result['chunks']} chunk(s), {len(result['unreviewed'])} unreviewed file(s)")
        return 0
    print(f"VERDICT: {result['verdict']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
