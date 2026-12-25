"""Create test repositories of one git object format.

The SHA-256 fixtures need Git 2.29 or later. A failed init reports the
error text of git first. A closing note names that version.
"""

import subprocess
from pathlib import Path

MIN_SHA256_GIT_VERSION = "2.29"


def init_repository(repo: Path, object_format: str, environment: dict) -> None:
    """Create an empty repository of the object format on branch main."""
    command = ["git", "-C", str(repo), "init", "-q", "-b", "main", f"--object-format={object_format}"]
    result = subprocess.run(command, capture_output=True, text=True, check=False, env=environment)
    if result.returncode != 0:
        raise AssertionError(
            f"git init --object-format={object_format} failed with: {result.stderr.strip()}. "
            f"Note: SHA-256 fixtures need Git {MIN_SHA256_GIT_VERSION} or later."
        )
