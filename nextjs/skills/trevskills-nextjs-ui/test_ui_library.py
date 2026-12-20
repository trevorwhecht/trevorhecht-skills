"""Tests for references/ui-library/ui_library.py. Every run works in temp folders, HOME included."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent
LIBRARY = SKILL / "references" / "ui-library"
SCRIPT = LIBRARY / "ui_library.py"
PIECE = (LIBRARY / "phone-menu.tsx").read_bytes()
EDITED = PIECE + b"// edited here\n"


class UiLibraryCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.repo = self.root / "site"
        self.repo.mkdir()

    def run_script(self, *args):
        env = dict(os.environ, HOME=str(self.root), PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run(
            [sys.executable, str(SCRIPT)] + [str(a) for a in args],
            cwd=str(self.root), env=env, capture_output=True, text=True, timeout=60)

    def write(self, rel, data):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def files(self):
        return sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.is_file())


class AddTest(UiLibraryCase):
    def test_add_without_src(self):
        result = self.run_script("add", "phone-menu", self.repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.repo / "components" / "ui" / "phone-menu.tsx").read_bytes(), PIECE)
        self.assertEqual(self.files(), ["site/components/ui/phone-menu.tsx"])

    def test_add_with_src(self):
        (self.repo / "src").mkdir()
        result = self.run_script("add", "phone-menu", self.repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.repo / "src" / "components" / "ui" / "phone-menu.tsx").read_bytes(), PIECE)
        self.assertEqual(self.files(), ["site/src/components/ui/phone-menu.tsx"])

    def test_add_refuses_edited_copy(self):
        dest = self.write("site/components/ui/phone-menu.tsx", EDITED)
        result = self.run_script("add", "phone-menu", self.repo)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--force", result.stderr)
        self.assertEqual(dest.read_bytes(), EDITED)

    def test_add_force_overwrites(self):
        dest = self.write("site/components/ui/phone-menu.tsx", EDITED)
        result = self.run_script("add", "phone-menu", self.repo, "--force")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(dest.read_bytes(), PIECE)

    def test_add_identical_copy_is_ok(self):
        dest = self.write("site/components/ui/phone-menu.tsx", PIECE)
        result = self.run_script("add", "phone-menu", self.repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(dest.read_bytes(), PIECE)

    def assert_refused(self, result, before):
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(len(result.stderr.strip().splitlines()), 1, result.stderr)
        self.assertEqual(self.files(), before)

    def test_add_unknown_piece(self):
        self.write("site/secret.tsx", b"not a piece\n")
        inside = str(LIBRARY / "phone-menu")
        for name in ("no-such-piece", "../ui-library/phone-menu", inside, str(self.repo / "secret"), ""):
            with self.subTest(name=name):
                self.assert_refused(self.run_script("add", name, self.repo), ["site/secret.tsx"])

    def test_add_missing_repo(self):
        plain_file = self.write("plain.txt", b"x")
        for folder in (self.root / "nowhere", plain_file, ""):
            with self.subTest(folder=folder):
                self.assert_refused(self.run_script("add", "phone-menu", folder), ["plain.txt"])

    def test_add_blocked_destination(self):
        self.write("site/components", b"a file where the folder goes\n")
        self.assert_refused(self.run_script("add", "phone-menu", self.repo), ["site/components"])


if __name__ == "__main__":
    unittest.main()
