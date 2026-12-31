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

class CheckTest(UiLibraryCase):
    def test_check_all_match(self):
        self.write("site/components/ui/phone-menu.tsx", PIECE)
        self.write("site/app/page.tsx", b"export default function Page() {}\n")
        result = self.run_script("check", self.root)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_check_lists_edited_copy(self):
        self.write("same/components/ui/phone-menu.tsx", PIECE)
        renamed = [self.write("site/a/menu" + ext, EDITED) for ext in (".tsx", ".ts", ".jsx", ".js")]
        windows = self.write("site/b/crlf.tsx", PIECE.replace(b"\n", b"\r\n"))
        marked = self.write("site/c/bom.tsx", b"\xef\xbb\xbf" + PIECE)
        self.write("site/d/notes.md", EDITED)
        result = self.run_script("check", self.root)
        self.assertEqual(result.returncode, 1, result.stderr)
        lines = result.stdout.splitlines()
        expected = sorted(renamed + [windows, marked])
        self.assertEqual(len(lines), 6, result.stdout)
        for line, path in zip(lines, expected):
            self.assertIn(str(path), line)

    def test_check_lists_unknown_piece(self):
        path = self.write("site/x.tsx", b"// ui-library: side-drawer\nexport {};\n")
        result = self.run_script("check", self.root)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(len(result.stdout.splitlines()), 1, result.stdout)
        self.assertIn(str(path), result.stdout)
        self.assertIn("side-drawer", result.stdout)

    def test_check_skips_folders(self):
        for folder in ("node_modules", ".next", "worktrees", ".git", "ui-library"):
            self.write("site/" + folder + "/deep/phone-menu.tsx", EDITED)
        result = self.run_script("check", self.root)
        self.assertEqual((result.returncode, result.stdout), (0, ""), result.stderr)

    def test_check_default_folder(self):
        path = self.write("Developer/repos/site/phone-menu.tsx", EDITED)
        self.write("elsewhere/phone-menu.tsx", EDITED)
        result = self.run_script("check")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(len(result.stdout.splitlines()), 1, result.stdout)
        self.assertIn(str(path), result.stdout)

    def test_check_non_utf8_file(self):
        self.write("site/binary.js", b"\xff\xfe\x00\x81")
        path = self.write("site/latin.tsx", b"// ui-library: phone-menu\n// caf\xe9\n")
        odd = self.write("site/odd.tsx", b"// ui-library: caf\xe9\n")
        result = self.run_script("check", self.root)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(len(result.stdout.splitlines()), 2, result.stdout)
        self.assertIn(str(path), result.stdout)
        self.assertIn(str(odd), result.stdout)

    def test_check_missing_folder(self):
        plain_file = self.write("plain.txt", b"x")
        for args in ([self.root / "nowhere"], [plain_file], [""], []):
            with self.subTest(args=args):
                result = self.run_script("check", *args)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(len(result.stderr.strip().splitlines()), 1, result.stderr)
                self.assertIn("not a folder", result.stderr)

    @unittest.skipIf(os.geteuid() == 0, "root reads chmod 0 files")
    def test_check_unreadable_file_is_not_clean(self):
        path = self.write("site/locked.tsx", PIECE)
        path.chmod(0)
        self.addCleanup(path.chmod, 0o600)
        os.symlink(str(self.root / "gone"), str(self.root / "site" / "dangling.tsx"))
        result = self.run_script("check", self.root)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(str(path), result.stderr)
        self.assertNotIn("dangling", result.stderr)

    @unittest.skipIf(os.geteuid() == 0, "root lists chmod 0 folders")
    def test_check_unlistable_folder_is_not_clean(self):
        self.write("site/locked/components/ui/phone-menu.tsx", EDITED)
        folder = self.root / "site" / "locked"
        folder.chmod(0)
        self.addCleanup(folder.chmod, 0o700)
        result = self.run_script("check", self.root)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(str(folder), result.stderr)

class SkillTextTest(unittest.TestCase):
    def test_skill_md_points_at_ui_library(self):
        lines = (SKILL / "SKILL.md").read_text(encoding="utf-8").splitlines()
        nav = [line for line in lines if line.startswith("- Content / marketing sites")]
        self.assertEqual(len(nav), 1)
        self.assertIn("the mobile hamburger is always the library's phone menu (UB-55)", nav[0])
        rows = [line for line in lines if line.startswith("| `references/ui-library/catalog.md` |")]
        self.assertEqual(len(rows), 1)
        command = "python3 $HOME/.claude/skills/trevskills-nextjs-ui/references/ui-library/ui_library.py "
        self.assertIn(command + "add <piece> <repo folder>", rows[0])
        self.assertIn(command + "check [folder]", rows[0])


if __name__ == "__main__":
    unittest.main()
