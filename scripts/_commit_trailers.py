#!/usr/bin/env python3
"""Parse commit message trailers for the attribution and banned-agent checkers.

Both checkers read the same terminal trailer paragraph. One parser keeps
their view of a commit identical.
"""
import re

TRAILER_PATTERN = re.compile(
    r"^(?P<key>[A-Za-z0-9]+(?:[- ][A-Za-z0-9]+)*):[ \t]*(?P<value>.*)$"
)
# Callers match a stripped value. The anchors reject anything after the email.
COAUTHOR_PATTERN = re.compile(r"\A(?P<name>[^<>]+?)\s*(?:<(?P<email>[^<>]+)>)?\Z")


def check_commit_sizes(run, repository, shas: list[str], max_commit: int,
                       max_total: int, **options) -> None:
    """Raise ValueError when a commit object or the whole range is too large.

    `run` is trusted_git.run_git. Git reports only sizes here. Callers run
    this check first, so an oversized message never reaches memory.
    """
    lines = run(
        repository, ["cat-file", "--batch-check=%(objecttype) %(objectsize)"], check=True,
        input_text="".join(f"{sha}\n" for sha in shas), **options).stdout.splitlines()
    if len(lines) != len(shas):
        raise ValueError("git returned malformed commit sizes")
    total = 0
    for sha, line in zip(shas, lines):
        kind, _, raw_size = line.partition(" ")
        if kind != "commit" or not raw_size.isdigit() or int(raw_size) > max_commit:
            raise ValueError(f"commit {sha} exceeds the metadata size limit")
        total += int(raw_size)
    if total > max_total:
        raise ValueError("commit range exceeds the metadata byte limit")


def read_commit_fields(run, repository, shas: list[str], placeholders: tuple,
                       **options) -> list[list[str]]:
    """Return the `git log` placeholder values of each commit from one Git call.

    `run` is trusted_git.run_git. A NUL ends every field. No commit text can
    hold a NUL, so a message cannot forge a field or a record. The first
    value of each record must match the requested object ID.
    """
    if not shas:
        # `git log` without a revision would read HEAD.
        return []
    names = ("%H", *placeholders)
    output = run(
        repository,
        ["log", "--no-walk=unsorted", "--no-show-signature", "--no-ext-diff", "--no-patch", "-z",
         "--format=tformat:" + "%x00".join(names), "--stdin"],
        input_text="".join(f"{sha}\n" for sha in shas), check=True, **options).stdout
    values = output.split("\x00")
    width = len(names)
    # The NUL after the last record leaves one empty trailing value.
    if values.pop() or len(values) != width * len(shas):
        raise ValueError("git returned malformed commit metadata")
    records = [values[start:start + width] for start in range(0, len(values), width)]
    if [record[0] for record in records] != [sha.lower() for sha in shas]:
        raise ValueError("git returned commits out of order")
    return records


def terminal_paragraph(body: str) -> list[str]:
    """Return the lines of the last non-blank paragraph of a message."""
    lines = body.splitlines()
    while lines and not lines[-1].strip():
        lines.pop()
    paragraph = []
    for line in reversed(lines):
        if not line.strip():
            break
        paragraph.append(line)
    paragraph.reverse()
    return paragraph


def terminal_trailers(body: str) -> list[tuple[str, str]]:
    """Return key/value pairs from the terminal trailer paragraph.

    An indented line continues the previous trailer value.
    """
    trailers = []
    for line in terminal_paragraph(body):
        if line.startswith((" ", "\t")):
            if trailers:
                key, value = trailers[-1]
                trailers[-1] = (key, f"{value}\n{line.lstrip()}")
            continue
        match = TRAILER_PATTERN.fullmatch(line)
        if match:
            trailers.append((match.group("key"), match.group("value")))
    return trailers


def parse_coauthor(value: str):
    """Return the name and email match for one trailer value, or None."""
    return COAUTHOR_PATTERN.fullmatch(value.strip())
