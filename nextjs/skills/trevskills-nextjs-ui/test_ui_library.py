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


if __name__ == "__main__":
    unittest.main()
