"""auto.py. Run: python3 -m unittest discover -s macos/skills/trevskills-mac-cleanup -p 'test_*.py'"""
import os, plistlib, re, subprocess, sys, tempfile, time, unittest
from pathlib import Path

HERE = Path(__file__).parent
AUTO = HERE / "auto.py"
STUB_BOARD = '''
import os
MIN_FREE_DISK_GB = 10
MAX_SWAP_PCT = 25
MIN_FREE_RAM_PCT = 20
def _f(k):
    v = os.environ.get(k)
    return float(v) if v else None
def free_disk_gb(path): return _f("SCRUM_FREE_DISK_GB")
def swap_used_pct(): return _f("SCRUM_SWAP_PCT")
def free_ram_pct(): return _f("SCRUM_FREE_RAM")
def cooling_down(worker=None): return os.path.exists(os.environ.get("SCRUM_COOLDOWN", "/nonexistent"))
'''
FAKE = '#!/bin/sh\n{ echo "ARGS:$*"; env; } > "$MAC_CLEANUP_AUTO_DIR/fake.out.tmp"\nmv "$MAC_CLEANUP_AUTO_DIR/fake.out.tmp" "$MAC_CLEANUP_AUTO_DIR/fake.out"\n'


class Auto(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.dir = t / "state"
        self.dir.mkdir()
        (t / "board.py").write_text(STUB_BOARD)
        self.fake = t / "claude"
        self.fake.write_text(FAKE)
        self.fake.chmod(0o755)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("SCRUM_")}
        self.env.update(HOME=str(t), MAC_CLEANUP_AUTO_DIR=str(self.dir), MAC_CLEANUP_AUTO_BOARD=str(t / "board.py"),
                        MAC_CLEANUP_AUTO_CLAUDE=str(self.fake), SCRUM_FREE_DISK_GB="50", SCRUM_SWAP_PCT="0",
                        SCRUM_FREE_RAM="80", CLAUDE_CONFIG_DIR="/should/go")

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, **over):
        env = dict(self.env, **over)
        return subprocess.run([sys.executable, str(AUTO), "check"], env=env, capture_output=True, text=True)

    def out(self, wait=True):
        p = self.dir / "fake.out"
        if wait:
            end = time.time() + 30
            while not p.exists() and time.time() < end:
                time.sleep(0.05)
        return p.read_text() if p.exists() else None

    def launched(self):
        return self.out(wait=False) is not None

    def test_14gb_runs_16gb_does_not(self):
        r = self.check(SCRUM_FREE_DISK_GB="16")
        self.assertEqual(r.returncode, 0)
        time.sleep(0.5)
        self.assertFalse(self.launched())
        self.check(SCRUM_FREE_DISK_GB="14")
        out = self.out()
        self.assertIn("auto disk", out)

    def test_swap_over_runs(self):
        self.check(SCRUM_SWAP_PCT="25.1")
        self.assertIn("auto swap", self.out())

    def test_low_ram_runs(self):
        self.check(SCRUM_FREE_RAM="19.9")
        self.assertIn("auto ram", self.out())

    def test_at_limit_does_not_run(self):
        for k, v in (("SCRUM_FREE_DISK_GB", "15"), ("SCRUM_SWAP_PCT", "25"), ("SCRUM_FREE_RAM", "20")):
            self.check(**{k: v})
        time.sleep(0.5)
        self.assertFalse(self.launched())

    def test_second_trigger_within_6h_not(self):
        self.check(SCRUM_FREE_DISK_GB="14")
        self.out()
        (self.dir / "fake.out").unlink()
        self.wait_unlocked()
        self.check(SCRUM_FREE_DISK_GB="14")
        time.sleep(0.5)
        self.assertFalse(self.launched())

    def test_after_6h_runs_again(self):
        (self.dir / "last-run").write_text(str(int(time.time()) - 6 * 3600 - 60))
        self.check(SCRUM_FREE_DISK_GB="14")
        self.assertIn("auto disk", self.out())

    def wait_unlocked(self):
        end = time.time() + 30
        while (self.dir / "lock").exists() and time.time() < end:
            lock = self.dir / "lock"
            try:
                os.kill(int(lock.read_text()), 0)
            except (ProcessLookupError, ValueError, FileNotFoundError):
                return
            time.sleep(0.05)

    def test_cooldown_not(self):
        flag = Path(self.tmp.name) / "cooldown"
        flag.write_text("")
        self.check(SCRUM_FREE_DISK_GB="14", SCRUM_COOLDOWN=str(flag))
        time.sleep(0.5)
        self.assertFalse(self.launched())
        self.assertFalse((self.dir / "last-run").exists())

    def test_locked_not(self):
        holder = subprocess.Popen(["sleep", "60"])
        self.addCleanup(holder.kill)
        (self.dir / "lock").write_text(str(holder.pid))
        r = self.check(SCRUM_FREE_DISK_GB="14")
        self.assertIn("lock", r.stdout)
        time.sleep(0.5)
        self.assertFalse(self.launched())
        self.assertFalse((self.dir / "last-run").exists())

    def test_stale_lock_taken(self):
        dead = subprocess.Popen(["true"])
        dead.wait()
        (self.dir / "lock").write_text(str(dead.pid))
        self.check(SCRUM_FREE_DISK_GB="14")
        self.assertIn("auto disk", self.out())

    def test_lock_created_whole(self):
        """take_lock links a finished file into place: the lock holds the pid the moment it exists, and no temp file is left."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("auto_under_test", AUTO)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        lock = self.dir / "lock"
        self.assertTrue(mod.take_lock(str(lock)))
        self.assertEqual(lock.read_text(), str(os.getpid()))
        self.assertFalse(mod.take_lock(str(lock)))
        self.assertEqual(sorted(p.name for p in self.dir.glob("lock*")), ["lock"])

    def test_missing_board_degrades(self):
        r = self.check(SCRUM_FREE_DISK_GB="14", MAC_CLEANUP_AUTO_BOARD=str(Path(self.tmp.name) / "none.py"))
        self.assertEqual(r.returncode, 0)
        self.assertEqual(len(r.stdout.strip().splitlines()), 1)
        time.sleep(0.5)
        self.assertFalse(self.launched())
        self.assertFalse((self.dir / "last-run").exists())

    def test_missing_claude_no_stamp(self):
        r = self.check(SCRUM_FREE_DISK_GB="14", MAC_CLEANUP_AUTO_CLAUDE=str(Path(self.tmp.name) / "nope"))
        self.assertEqual(r.returncode, 0)
        self.assertEqual(len(r.stdout.strip().splitlines()), 1)
        self.assertFalse((self.dir / "last-run").exists())
        self.assertFalse((self.dir / "lock").exists())

    def test_claude_in_home_local_bin_found_with_launchd_path(self):
        local = Path(self.tmp.name) / ".local/bin"
        local.mkdir(parents=True)
        (local / "claude").symlink_to(self.fake)
        env = {k: v for k, v in self.env.items() if k != "MAC_CLEANUP_AUTO_CLAUDE"}
        env.update(PATH="/usr/bin:/bin:/usr/sbin:/sbin", SCRUM_FREE_DISK_GB="14")
        r = subprocess.run([sys.executable, str(AUTO), "check"], env=env, capture_output=True, text=True)
        self.assertNotIn("not found", r.stdout)
        out = self.out()
        self.assertIn("auto disk", out)
        path = [l for l in out.splitlines() if l.startswith("PATH=")][0][5:].split(":")
        self.assertEqual(path[0], str(local))

    def test_run_args_and_env(self):
        self.check(SCRUM_FREE_DISK_GB="14")
        out = self.out()
        args = out.splitlines()[0]
        self.assertIn("-p --model sonnet --allowedTools", args)
        tools = args.split("--allowedTools ")[1].split(" -- ")[0]
        self.assertNotRegex(tools, r"\btabs\b|\baudit\b")
        self.assertNotIn("Bash(kill:*)Bash", tools)
        self.assertEqual([t for t in re.findall(r"\bBash\b(?!\()", tools)], [])
        self.assertIn("trevskills-mac-cleanup.sh processes:*", tools)
        self.assertNotIn("CLAUDE_CONFIG_DIR", out)

    def test_install_plist(self):
        env = dict(self.env, MAC_CLEANUP_AUTO_NO_LAUNCHCTL="1")
        for _ in range(2):
            subprocess.run([sys.executable, str(AUTO), "install"], env=env, check=True, capture_output=True)
        p = Path(self.tmp.name) / "Library/LaunchAgents/com.trevskills.mac-cleanup-auto.plist"
        self.assertEqual(len(list(p.parent.iterdir())), 1)
        data = plistlib.loads(p.read_bytes())
        self.assertEqual(data["Label"], "com.trevskills.mac-cleanup-auto")
        self.assertEqual(data["StartInterval"], 1800)
        self.assertFalse(data["RunAtLoad"])
        self.assertTrue(data["ProgramArguments"][1].endswith("/trevskills-mac-cleanup/auto.py"))
        self.assertEqual(data["ProgramArguments"][2], "check")
        for s in re.findall(r"/(?:Users|home)/[^<\s]*", p.read_text()):
            self.assertTrue(s.startswith(self.tmp.name), s)

    def test_skill_auto_mode_section(self):
        text = (HERE / "SKILL.md").read_text()
        sec = text.split("## Auto mode")[1].split("\n## ")[0]
        for need in ("`clean --apply`", "`assets trash --apply`", "`transcripts --apply`", "`worktrees --apply`",
                     "`processes reset --apply`", "`ORPHAN`", "`STOP FIRST`", "`USED BY`", "`clean system-caches`",
                     "app or app data removal", "iCloud offload", "tabs", "Messages", "emptying Trash", "`rm`",
                     "`report <baseline_kb>`", "For Trevor"):
            self.assertIn(need, sec)
        self.assertEqual(text.count("## Auto mode"), 1)
        self.assertEqual(text.count("clean system-caches --apply"), 1)


if __name__ == "__main__":
    unittest.main()
