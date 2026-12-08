"""assets scan matching. Run: python3 -m unittest discover -s macos/skills/trevskills-mac-cleanup -p 'test_*.py'"""
import os, re, subprocess, sys, tempfile, unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("trevskills-mac-cleanup.sh")
# One scan row: right-aligned size, two spaces, the path, an optional cloud tag.
ROW = re.compile(r"^\s+\d+\.\d[BKMG]  (.+?)(  \[cloud-only\])?$")


def scan(home, folder):
    env = dict(os.environ, HOME=str(home))
    out = subprocess.run(["bash", str(SCRIPT), "assets", "scan", str(folder)],
                         env=env, capture_output=True, text=True).stdout
    return out, [m.group(1) for m in map(ROW.match, out.splitlines()) if m]


class AssetsScan(unittest.TestCase):
    # The script is macOS only (BSD find -E, stat -f), so Linux cannot run it.
    @unittest.skipUnless(sys.platform == "darwin", "mac-cleanup script needs macOS find/stat")
    def test_lists_only_asset_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, folder = Path(tmp) / "home", Path(tmp) / "exports"
            home.mkdir()
            folder.mkdir()
            for name in ("Asset 3.svg", "Asset 15@300x.png",
                         "brand assets_FINAL.ai", "Assets.zip"):
                (folder / name).write_text("x\n")
            out, paths = scan(home, folder)
            self.assertEqual(sorted(Path(p).name for p in paths),
                             ["Asset 15@300x.png", "Asset 3.svg"], out)
            for p in paths:
                self.assertEqual(Path(p).parent, folder, out)
            self.assertIn("   2 files, ", out)
            self.assertNotIn("brand assets_FINAL.ai", out)
            self.assertNotIn("Assets.zip", out)


if __name__ == "__main__":
    unittest.main()
