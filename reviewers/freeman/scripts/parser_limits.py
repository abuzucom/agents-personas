#!/usr/bin/env python3
"""Find Python files that exhaust parser recursion depth or memory.

find_parser_limit_files() starts this file as a short-lived child process
with python -I. The child reads a JSON list of paths on stdin and writes the
JSON list of paths that hit a parser limit on stdout. A MemoryError from
deeply nested input then never reaches the process that runs the prescan.
"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

PARSER_LIMIT_ERRORS = (RecursionError, MemoryError)
# Parsing a few hundred files takes seconds. The bound stops a hung child.
PARSER_CHILD_TIMEOUT_SECONDS = 120


def hits_parser_limit(path: Path) -> bool:
    """Return True when parsing the file raises RecursionError or MemoryError."""
    try:
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except PARSER_LIMIT_ERRORS:
        return True
    except (OSError, UnicodeDecodeError, SyntaxError):
        # The prescan reports an unreadable or malformed file itself.
        return False
    return False


def find_parser_limit_files(paths: list[Path]) -> set[Path]:
    """Return the paths whose parse hits a parser limit, tested in a child process.

    A failed child run returns every path. A crash or a timeout then lists
    the files as unchecked, never as clean.
    """
    if not paths:
        return set()
    command = [sys.executable, "-I", str(Path(__file__).resolve())]
    request = json.dumps([str(path) for path in paths])
    try:
        result = subprocess.run(
            command, input=request, capture_output=True, text=True, timeout=PARSER_CHILD_TIMEOUT_SECONDS, check=True
        )
        failing = set(json.loads(result.stdout))
    except (subprocess.SubprocessError, json.JSONDecodeError, OSError) as error:
        sys.stderr.write(f"warning: parser limit check failed: {error}. Listing every screened file as unchecked.\n")
        return set(paths)
    return {path for path in paths if str(path) in failing}


def main() -> int:
    """Read paths from stdin and write the failing paths to stdout."""
    paths = json.load(sys.stdin)
    if not isinstance(paths, list) or not all(isinstance(path, str) for path in paths):
        sys.stderr.write("error: stdin must hold a JSON list of path strings. Pass paths as a JSON array.\n")
        return 1
    json.dump([path for path in paths if hits_parser_limit(Path(path))], sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
