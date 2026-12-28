#!/usr/bin/env python3
"""Test that the CI checkers batch their Git and GitHub reads.

The tests count started processes and API calls. The count must not grow with
the number of files or commits.
"""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts import (
    check_banned_agents, check_commit_attribution, check_compliance_tree, check_conflict_markers)
from tests.test_immutable_compliance import _commit_all, _initialize_repo, _run_git, _write_file

SMALL_COUNT = 2
LARGE_COUNT = 9
SMALL_BLOB_LIMIT = 64
CONFLICT = "<<<<<<< ours\nleft\n=======\nright\n>>>>>>> theirs\n"
# A message can hold every character except NUL, separators included.
HOSTILE_MESSAGE = "fix: odd\n\nbody \x1e\x1f %H%x00\n\nCo-authored-by: Tool\nAssisted-by: Model 1"
IDENTITY = {"id": 7, "login": "octocat"}
EMAIL = {"email": "7+octocat@users.noreply.github.com"}


class ProcessCounter:
    """Count the processes one call starts."""

    def __init__(self) -> None:
        self.count = 0

    def measure(self, function):
        """Return the function result and record how many processes it started."""
        start_process = subprocess.Popen.__init__
        counter = self

        def counted(process, *arguments, **options):
            counter.count += 1
            return start_process(process, *arguments, **options)

        self.count = 0
        with mock.patch.object(subprocess.Popen, "__init__", counted):
            return function()


class RepositoryCase(unittest.TestCase):
    """Build a scratch repository per test."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name).resolve() / "repo"
        self.repo.mkdir()
        _initialize_repo(self.repo)
        self.counter = ProcessCounter()

    def add_files(self, count: int) -> str:
        """Commit files with distinct content and return the commit ID."""
        for index in range(count):
            _write_file(self.repo, f"docs/file{index}.txt", f"text {index}\n")
        return _commit_all(self.repo, "test: add files")

    def add_commits(self, count: int, message: str = "fix: change") -> None:
        """Add empty commits with one message."""
        for _ in range(count):
            _run_git(self.repo, "commit", "-q", "--allow-empty", "-F", "-", input_text=message)

    def processes(self, function) -> int:
        """Return how many processes one call starts."""
        self.counter.measure(function)
        return self.counter.count


class BlobBatchTest(RepositoryCase):
    """The tree scans read every blob through one process."""

    checkers = check_compliance_tree._load_checkers()

    def scan(self, tree: str) -> list[str]:
        return check_compliance_tree._scan_tree(self.repo, tree, self.checkers)

    def test_scan_process_count_constant(self):
        small = self.add_files(SMALL_COUNT)
        self.scan(small)
        baseline = self.processes(lambda: self.scan(small))
        large = self.add_files(LARGE_COUNT)
        self.assertEqual(self.processes(lambda: self.scan(large)), baseline)

    def test_staged_process_count_constant(self):
        root = str(self.repo)
        self.add_files(SMALL_COUNT)
        check_conflict_markers._check_staged(root)
        baseline = self.processes(lambda: check_conflict_markers._check_staged(root))
        self.add_files(LARGE_COUNT)
        self.assertEqual(self.processes(lambda: check_conflict_markers._check_staged(root)), baseline)

    def test_violations_name_their_files(self):
        _write_file(self.repo, "a.txt", CONFLICT)
        _write_file(self.repo, "b.txt", "")
        _write_file(self.repo, "c.txt", "no newline at end")
        _write_file(self.repo, "d.txt", CONFLICT)
        violations = self.scan(_commit_all(self.repo, "test: add conflicts"))
        self.assertEqual({item.split(":")[0] for item in violations}, {"a.txt", "d.txt"})

    def test_oversized_blob_keeps_scan(self):
        _write_file(self.repo, "a.txt", "x" * (SMALL_BLOB_LIMIT + 1))
        _write_file(self.repo, "b.txt", CONFLICT)
        tree = _commit_all(self.repo, "test: add oversized file")
        with mock.patch.object(check_conflict_markers, "MAX_FILE_SIZE", SMALL_BLOB_LIMIT):
            violations = check_conflict_markers._check_tree(str(self.repo), tree)
        self.assertIn(f"a.txt: blob size ({SMALL_BLOB_LIMIT + 1} bytes) exceeds limit", violations[0])
        self.assertTrue(any(item.startswith("b.txt:") for item in violations), violations)

    def test_oversized_blob_stops_compliance(self):
        _write_file(self.repo, "a.txt", "x" * (SMALL_BLOB_LIMIT + 1))
        tree = _commit_all(self.repo, "test: add oversized file")
        with mock.patch.object(check_compliance_tree, "MAX_BLOB_SIZE", SMALL_BLOB_LIMIT):
            with self.assertRaisesRegex(RuntimeError, r"a\.txt: blob size"):
                self.scan(tree)

    def test_missing_blob_reported(self):
        self.add_files(1)
        reader = check_conflict_markers.BlobReader(
            lambda: ["git", "cat-file", "--batch"], str(self.repo), SMALL_BLOB_LIMIT)
        with reader:
            with self.assertRaisesRegex(RuntimeError, "no blob"):
                reader.read("0" * 40)
            blob = _run_git(self.repo, "rev-parse", "HEAD:docs/file0.txt")
            # Windows writes the fixture with CRLF, and Git stores those bytes.
            self.assertEqual(reader.read(blob), (self.repo / "docs/file0.txt").read_bytes())


class CommitBatchTest(RepositoryCase):
    """The commit loaders read a whole range in a fixed number of processes."""

    loaders = (
        lambda repo, base: check_banned_agents.load_commits(base, "HEAD", repo),
        lambda repo, base: check_commit_attribution._git_log(str(repo), base, "HEAD"),
    )

    def setUp(self) -> None:
        super().setUp()
        self.base = self.add_files(1)

    def test_commit_process_count_constant(self):
        self.add_commits(SMALL_COUNT)
        baselines = [self.processes(lambda: load(self.repo, self.base)) for load in self.loaders]
        self.add_commits(LARGE_COUNT)
        counts = [self.processes(lambda: load(self.repo, self.base)) for load in self.loaders]
        self.assertEqual(counts, baselines)

    def test_hostile_message_stays_whole(self):
        self.add_commits(1, HOSTILE_MESSAGE)
        self.add_commits(1, "fix: last")
        shas = _run_git(self.repo, "rev-list", "--reverse", f"{self.base}..HEAD").split()
        for load in self.loaders:
            with self.subTest(load=load):
                commits = load(self.repo, self.base)
                self.assertEqual([item["sha"] for item in commits], shas)
                self.assertEqual([item["body"].strip() for item in commits], [HOSTILE_MESSAGE, "fix: last"])

    def test_identity_fields_loaded(self):
        self.add_commits(1)
        found = check_banned_agents.load_commits(self.base, "HEAD", self.repo)[0]
        self.assertEqual(found["author_name"], "compliance test")
        self.assertEqual(found["committer_email"], "1234567+compliance-test@users.noreply.github.com")

    def test_empty_range_loads_nothing(self):
        for load in self.loaders:
            with self.subTest(load=load):
                self.assertEqual(load(self.repo, "HEAD"), [])

    def test_oversized_message_rejected(self):
        self.add_commits(1, "fix: " + "x" * SMALL_BLOB_LIMIT)
        with mock.patch.object(check_banned_agents, "MAX_COMMIT_BYTES", SMALL_BLOB_LIMIT):
            with self.assertRaisesRegex(ValueError, "metadata size limit"):
                check_banned_agents.load_commits(self.base, "HEAD", self.repo)


class FakeGitHub:
    """Answer commit lookups and record each endpoint."""

    def __init__(self, listed: list[str], compare_code: int = 0) -> None:
        self.listed = listed
        self.compare_code = compare_code
        self.endpoints: list[str] = []

    def run(self, _repo_root, arguments, **_options):
        """Return the compare page or one commit document."""
        endpoint = arguments[1]
        self.endpoints.append(endpoint)
        if "/compare/" in endpoint:
            page = int(endpoint.rsplit("page=", 1)[1])
            size = check_commit_attribution.COMPARE_PAGE_SIZE
            found = self.listed[(page - 1) * size:page * size]
            text = json.dumps([self.document(sha) for sha in found])
            return SimpleNamespace(returncode=self.compare_code, stdout=text)
        return SimpleNamespace(returncode=0, stdout=json.dumps(self.document(endpoint.rsplit("/", 1)[1])))

    @staticmethod
    def document(sha: str) -> dict:
        """Return one commit document with a matching identity."""
        return {"sha": sha, "commit": {"author": EMAIL, "committer": EMAIL},
                "author": IDENTITY, "committer": IDENTITY}


class IdentityBatchTest(unittest.TestCase):
    """The identity check reads a range by page and never skips a commit."""

    # Violations name the first 12 characters, so the index sits there.
    shas = [f"{index:012x}".ljust(40, "0") for index in range(1, 151)]
    base = "a" * 40

    def violations(self, github: FakeGitHub, base: str) -> list[str]:
        commits = [{"sha": sha, "body": ""} for sha in self.shas]
        with mock.patch.object(check_commit_attribution, "run_gh", github.run):
            return check_commit_attribution.github_identity_violations(
                commits, "owner/name", ".", (base, self.shas[-1]))

    def test_range_uses_two_pages(self):
        github = FakeGitHub(self.shas)
        self.assertEqual(self.violations(github, self.base), [])
        self.assertEqual(len(github.endpoints), 2)

    def test_unlisted_commit_looked_up(self):
        github = FakeGitHub(self.shas[1:])
        self.assertEqual(self.violations(github, self.base), [])
        self.assertEqual(github.endpoints[-1], f"repos/owner/name/commits/{self.shas[0]}")

    def test_failed_batch_checks_each(self):
        github = FakeGitHub(self.shas, compare_code=1)
        self.assertEqual(self.violations(github, self.base), [])
        self.assertEqual(len(github.endpoints), len(self.shas) + 1)

    def test_branch_name_skips_batch(self):
        github = FakeGitHub(self.shas)
        self.assertEqual(self.violations(github, "origin/main"), [])
        self.assertEqual(len(github.endpoints), len(self.shas))

    def test_batched_identity_still_judged(self):
        github = FakeGitHub(self.shas)
        with mock.patch.dict(IDENTITY, {"login": "someone-else"}):
            found = self.violations(github, self.base)
        self.assertEqual(found, [
            f"{sha[:check_commit_attribution.SHORT_SHA_LENGTH]}: {role} noreply login "
            "does not match GitHub identity"
            for sha in self.shas for role in ("author", "committer")])


if __name__ == "__main__":
    unittest.main()
