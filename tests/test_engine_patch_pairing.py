"""Test that engine/build_pr_case.py gives each changed path its own patch.

Git writes two patches for one path when the path changes its file type,
for example from a symlink to a regular file. The builder joins both. Any
other difference between the path count and the patch count stops the build.
"""

import subprocess
import tempfile
import unittest
from pathlib import Path

from tests import test_engine_build_pr_case as fixture

builder = fixture.builder
REGULAR = "100644"
SYMLINK = "120000"


def _git_input(repo: Path, stdin: bytes, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repo), *args], input=stdin, capture_output=True, check=True, env=fixture.GIT_ENV
    )
    return completed.stdout.decode("ascii").strip()


class RepositoryCase(unittest.TestCase):
    """Build commits from object data, so no test depends on symlink support."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name) / "repo"
        self.repo.mkdir()
        fixture._git(self.repo, "init", "-q", "-b", "main")

    def tree(self, files: dict[bytes, tuple[str, bytes]]) -> str:
        records = []
        for name, (mode, data) in sorted(files.items()):
            blob = _git_input(self.repo, data, "hash-object", "-w", "--stdin")
            records.append(f"{mode} blob {blob}\t".encode("ascii") + name + b"\0")
        return _git_input(self.repo, b"".join(records), "mktree", "-z")

    def options(self, before: dict, after: dict):
        base = fixture._git(self.repo, "commit-tree", self.tree(before), "-m", "base")
        head = fixture._git(self.repo, "commit-tree", self.tree(after), "-p", base, "-m", "head")
        return builder.BuildOptions(
            repo=self.repo,
            base=base,
            head=head,
            out_dir=Path(self.temp.name) / "out",
            persona="euler",
            mode="quality",
            title="T",
            body="B",
            pr_number=1,
            max_chunks=5,
            max_envelope_bytes=200_000,
        )


class TypeChangeTest(RepositoryCase):
    """A file type change keeps every later path beside its own patch."""

    def setUp(self):
        super().setUp()
        before = {b"a.py": (SYMLINK, b"target"), b"b.py": (REGULAR, b"b = 1\n"), b"z.py": (REGULAR, b"z = 1\n")}
        after = {b"a.py": (REGULAR, b"a = 2\n"), b"b.py": (REGULAR, b"b = 2\n"), b"z.py": (REGULAR, b"z = 2\n")}
        _changed, _binary, self.patches, _undecodable = builder.read_diff(self.options(before, after))

    def test_later_paths_keep_patches(self):
        self.assertIn("+b = 2", self.patches["b.py"])
        self.assertIn("+z = 2", self.patches["z.py"])

    def test_changed_type_joins_patches(self):
        self.assertIn("-target", self.patches["a.py"])
        self.assertIn("+a = 2", self.patches["a.py"])
        self.assertNotIn("b = 2", self.patches["a.py"])


class CountMismatchTest(unittest.TestCase):
    """A patch count that no record explains stops the build."""

    def test_missing_patch_fails(self):
        records = [(b"a.py", b"M"), (b"b.py", b"M")]
        with self.assertRaisesRegex(RuntimeError, "2 patches for 1"):
            builder.pair_patches(records[:1], [b"diff --git x\n", b"diff --git y\n"])
        with self.assertRaisesRegex(RuntimeError, "1 patches for 2"):
            builder.pair_patches(records, [b"diff --git x\n"])


class UnreviewedCountTest(RepositoryCase):
    """A binary file with an undecodable name counts once."""

    def test_undecodable_binary_counted_once(self):
        options = self.options({b"keep": (REGULAR, b"k\n")}, {b"keep": (REGULAR, b"k\n"), b"b\xff": (REGULAR, b"\0\1")})
        builder.build(options)
        manifest = fixture.json.loads((options.out_dir / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["unreviewed"], ["b\ufffd"])


if __name__ == "__main__":
    unittest.main()
