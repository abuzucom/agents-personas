"""Create test repositories of one git object format.

git init gained --object-format in Git 2.27 as a build option. SHA-256
repositories became complete in Git 2.29. A git without that support fails
the init. The helper then names the needed Git version in place of a bare
process error.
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
            f"git init --object-format={object_format} failed: {result.stderr.strip()}. "
            f"These tests need Git {MIN_SHA256_GIT_VERSION} or later."
        )
