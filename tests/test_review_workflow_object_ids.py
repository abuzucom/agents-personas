"""Test that .github/workflows/review.yml accepts SHA-1 and SHA-256 pull request revisions.

A caller repository names commits with 40 hexadecimal characters under
SHA-1 and 64 under SHA-256. The resolve script validates both revisions of
the pull request. The fetch step validates the head and fetches it by ID.
"""

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests import test_review_workflow as fixture

SHA1_HEX_LENGTH = 40
SHA256_HEX_LENGTH = 64
FULL_LENGTHS = (SHA1_HEX_LENGTH, SHA256_HEX_LENGTH)
OTHER_LENGTHS = (SHA1_HEX_LENGTH - 1, SHA1_HEX_LENGTH + 1, SHA256_HEX_LENGTH - 1, SHA256_HEX_LENGTH + 1)
OBJECT_FORMATS = ("sha1", "sha256")
REVISION_PATTERN = re.compile(r"const revision = /(.+)/;")
HEREDOC_START = "python3 - <<'PY'\n"
HEREDOC_END = "\nPY"
REPOSITORY = "example-owner/example"
GIT_ENV = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
}


def _step(job: str, name: str) -> dict:
    steps = {step["name"]: step for job_name, step in fixture._steps(fixture._workflow()) if job_name == job}
    return steps[name]


def _resolve_script() -> str:
    return _step("resolve", "Resolve pull request")["with"]["script"]


def _revision_pattern() -> re.Pattern:
    """Return the pull request revision pattern of the resolve script."""
    match = REVISION_PATTERN.search(_resolve_script())
    if match is None:
        raise AssertionError("the resolve script declares no revision pattern")
    return re.compile(match.group(1))


def _fetch_script(job: str) -> str:
    """Return the Python heredoc of the head fetch step."""
    body = _step(job, "Fetch pull request head object")["run"]
    start = body.index(HEREDOC_START) + len(HEREDOC_START)
    return body[start : body.index(HEREDOC_END, start)]


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True, env=GIT_ENV)
    return result.stdout.strip()


def _run_fetch(job: str, checkout: Path, head_sha: str) -> subprocess.CompletedProcess:
    """Run the fetch step script in a checkout whose origin holds the head."""
    environment = {
        **GIT_ENV,
        "HEAD_REPO_URL": f"https://github.com/{REPOSITORY}",
        "HEAD_REPO_FULL_NAME": REPOSITORY,
        "BASE_REPOSITORY": REPOSITORY,
        "HEAD_SHA": head_sha,
    }
    environment.pop("FETCH_TOKEN", None)
    return subprocess.run(
        [sys.executable, "-c", _fetch_script(job)],
        cwd=checkout,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


class ResolveRevisionTest(unittest.TestCase):
    """The resolve script accepts a full SHA-1 or SHA-256 pull request revision."""

    def test_resolve_accepts_both_lengths(self):
        pattern = _revision_pattern()
        for length in FULL_LENGTHS:
            with self.subTest(length=length):
                self.assertIsNotNone(pattern.search("a" * length))

    def test_resolve_rejects_other_lengths(self):
        pattern = _revision_pattern()
        for length in OTHER_LENGTHS:
            with self.subTest(length=length):
                self.assertIsNone(pattern.search("a" * length))

    def test_resolve_rejects_uppercase_revision(self):
        self.assertIsNone(_revision_pattern().search("A" * SHA256_HEX_LENGTH))

    def test_resolve_validates_pull_revisions(self):
        script = _resolve_script()
        self.assertIn("!revision.test(baseSha) || !revision.test(headSha)", script)


class FetchStepTest(unittest.TestCase):
    """The fetch step script fetches the head of a SHA-1 or SHA-256 repository."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def checkout_with_origin(self, object_format: str, label: str = "") -> tuple[Path, str]:
        """Return an empty checkout and the head ID that only its origin holds."""
        origin = Path(self.temp.name) / f"origin-{object_format}-{label}"
        checkout = Path(self.temp.name) / f"checkout-{object_format}-{label}"
        for repo in (origin, checkout):
            repo.mkdir()
            _git(repo, "init", "-q", "-b", "main", f"--object-format={object_format}")
        (origin / "app.py").write_text("value = 1\n", encoding="utf-8")
        _git(origin, "add", ".")
        _git(origin, "commit", "-q", "-m", "head")
        _git(checkout, "remote", "add", "origin", str(origin))
        return checkout, _git(origin, "rev-parse", "HEAD")

    def test_fetch_step_fetches_head(self):
        for job in fixture.REVIEW_JOBS:
            for object_format in OBJECT_FORMATS:
                with self.subTest(job=job, object_format=object_format):
                    checkout, head = self.checkout_with_origin(object_format, job)
                    completed = _run_fetch(job, checkout, head)
                    self.assertEqual(completed.returncode, 0, completed.stderr)
                    self.assertEqual(_git(checkout, "cat-file", "-t", head), "commit")

    def test_fetch_step_rejects_other_lengths(self):
        checkout, _head = self.checkout_with_origin("sha256")
        for length in OTHER_LENGTHS:
            with self.subTest(length=length):
                completed = _run_fetch("review", checkout, "a" * length)
                self.assertNotEqual(completed.returncode, 0)
                self.assertIn("head SHA is invalid", completed.stderr)


if __name__ == "__main__":
    unittest.main()
