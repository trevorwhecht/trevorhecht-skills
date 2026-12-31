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
        self.script = t / "cleanup.sh"
        self.script.write_text('#!/bin/sh\necho "$*" >> "$MAC_CLEANUP_AUTO_DIR/script.log"\n'
                               '[ "$1" != report ] || echo REPORT-BODY\n[ -z "$FAKE_FAIL" ] || exit 3\n')
        self.script.chmod(0o755)
        self.osa = t / "osa"
        self.osa.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$MAC_CLEANUP_AUTO_DIR/osa.log"\n')  # sh echo eats backslashes
        self.osa.chmod(0o755)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("SCRUM_", "MAC_CLEANUP_AUTO_"))}
        self.env.update(HOME=str(t), MAC_CLEANUP_AUTO_DIR=str(self.dir), MAC_CLEANUP_AUTO_BOARD=str(t / "board.py"),
                        MAC_CLEANUP_AUTO_CLAUDE=str(self.fake), MAC_CLEANUP_AUTO_SCRIPT=str(self.script),
                        MAC_CLEANUP_AUTO_OSASCRIPT=str(self.osa), SCRUM_FREE_DISK_GB="50", SCRUM_SWAP_PCT="0",
                        SCRUM_FREE_RAM="80", CLAUDE_CONFIG_DIR="/should/go",
                        MAC_CLEANUP_AUTO_PYTHON=str(t / "no-python"))  # never hand over to this Mac's own Python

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
        self.assertFalse((self.dir / "script.log").exists())
        self.check(SCRUM_FREE_DISK_GB="14")
        self.assertIn("clean --apply", self.script_log())
        self.assertFalse(self.launched())  # no claude for a disk run

    def script_log(self):
        p = self.dir / "script.log"
        return p.read_text() if p.exists() else ""

    def test_disk_runs_script_steps_without_claude(self):
        r = self.check(SCRUM_FREE_DISK_GB="14", MAC_CLEANUP_AUTO_CLAUDE=str(Path(self.tmp.name) / "nope"),
                       PATH="/usr/bin:/bin")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.script_log().splitlines(),
                         ["clean --apply", "clean build-caches --apply", "assets trash --apply", "transcripts --apply",
                          "worktrees --apply", "empty-trash --apply", "report 13671875"])
        self.assertNotIn("claude binary not found", r.stdout)
        report = list(self.dir.glob("20*.md"))
        self.assertEqual(len(report), 1)
        self.assertIn("REPORT-BODY", report[0].read_text())
        self.assertEqual(len((self.dir / "osa.log").read_text().splitlines()), 1)
        self.assertNotIn("Under 10 GB", (self.dir / "osa.log").read_text())  # 14 GB is not under 10
        self.assertFalse((self.dir / "lock").exists())

    def test_disk_under_min_flags_notification(self):
        self.check(SCRUM_FREE_DISK_GB="5")
        self.assertIn("Under 10 GB free", (self.dir / "osa.log").read_text())

    def test_disk_trash_output_in_report_and_blocked_flag(self):
        self.script.write_text('#!/bin/sh\necho "$*" >> "$MAC_CLEANUP_AUTO_DIR/script.log"\n'
                               '[ "$1" != report ] || echo REPORT-BODY\n'
                               'if [ "$1" = empty-trash ]; then echo TRASH-OUTPUT; exit "$FAKE_TRASH_RC"; fi\n')
        for rc, blocked in (("3", True), ("0", False), ("1", False)):
            for name in ("last-run", "last-disk-run", "osa.log", "script.log"):
                (self.dir / name).unlink(missing_ok=True)
            self.check(SCRUM_FREE_DISK_GB="5", FAKE_TRASH_RC=rc)
            report = next(self.dir.glob("20*.md")).read_text()
            self.assertIn("TRASH-OUTPUT", report)
            self.assertIn("REPORT-BODY", report)
            note = (self.dir / "osa.log").read_text()
            self.assertEqual("Trash not emptied: turn on Full Disk Access" in note, blocked, note)
            self.assertEqual(self.script_log().splitlines()[-2:], ["messages-media --apply", "report 4882812"])

    @unittest.skipIf(os.geteuid() == 0, "root reads chmod 0 folders, so the Trash is never blocked")
    def test_tick_reports_trash_access(self):
        home = Path(self.tmp.name)
        trash, cloud = home / ".Trash", home / "Library/Mobile Documents/.Trash"

        def tick(want, **over):
            r = self.check(**over)
            self.assertEqual(len(r.stdout.splitlines()), 1, r.stdout + r.stderr)
            self.assertIn(f"trash={want}", r.stdout)

        tick("ok")  # no Trash folder at all
        for folder in (trash, cloud):
            folder.mkdir(parents=True)
        tick("ok")
        for folder in (trash, cloud):
            folder.chmod(0)
            self.addCleanup(lambda f=folder: f.is_dir() and f.chmod(0o755))
            tick("blocked")
            tick("blocked", SCRUM_FREE_RAM="19", MAC_CLEANUP_AUTO_CLAUDE=str(home / "nope"))
            tick("blocked", MAC_CLEANUP_AUTO_BOARD=str(home / "none.py"))
            self.assertIn("trash=blocked", self.run_auto(self.env, "check", "--dry").stdout)
            folder.chmod(0o755)
        (home / "locked").mkdir()
        (home / "locked").chmod(0)
        self.addCleanup(lambda: (home / "locked").is_dir() and (home / "locked").chmod(0o755))
        trash.rmdir()
        trash.symlink_to(home / "locked")  # empty-trash skips a symlinked folder, so it is not "blocked"
        tick("ok")

    def test_messages_media_only_while_still_under_min(self):
        self.check(SCRUM_FREE_DISK_GB="5")
        self.assertEqual(self.script_log().splitlines()[-4:],
                         ["worktrees --apply", "empty-trash --apply", "messages-media --apply", "report 4882812"])
        (self.dir / "script.log").unlink()
        self.check(SCRUM_FREE_DISK_GB="14")
        self.assertNotIn("messages-media", self.script_log())

    def test_held_disk_repeats_after_30_min(self):
        self.seed(10, "5")
        self.check(SCRUM_FREE_DISK_GB="5")
        self.assertEqual(self.script_log(), "")
        self.seed(31, "5")
        self.check(SCRUM_FREE_DISK_GB="5")
        self.assertIn("clean --apply", self.script_log())

    def test_not_held_disk_waits_6h(self):
        (self.dir / "last-disk-run").write_text(str(int(time.time()) - 2 * 3600))
        self.check(SCRUM_FREE_DISK_GB="12")  # MIN + 2
        self.assertEqual(self.script_log(), "")

    def seed(self, ran_min_ago, disk=None):
        (self.dir / "last-disk-run").write_text(str(int(time.time()) - ran_min_ago * 60))
        if disk is not None:
            (self.dir / "last-disk").write_text(disk)

    def test_ram_run_stamp_does_not_delay_a_held_disk_run(self):
        (self.dir / "last-run").write_text(str(int(time.time()) - 60))  # a ram or swap run a minute ago
        (self.dir / "last-disk").write_text("5")
        self.check(SCRUM_FREE_DISK_GB="5")
        self.assertIn("clean --apply", self.script_log())
        self.assertTrue((self.dir / "last-disk-run").exists())

    def test_new_dip_runs_right_after_a_recent_run(self):
        for prev in ("12", "10", "", None):  # above the floor, at it, file left empty by a crash, no reading yet
            (self.dir / "last-disk").unlink(missing_ok=True)
            (self.dir / "script.log").unlink(missing_ok=True)
            self.seed(1, prev)
            self.check(SCRUM_FREE_DISK_GB="5")
            self.assertIn("clean --apply", self.script_log(), prev)

    def test_recovery_then_dip_runs_again(self):
        self.check(SCRUM_FREE_DISK_GB="5")
        (self.dir / "script.log").unlink()
        self.check(SCRUM_FREE_DISK_GB="30")
        self.assertEqual(self.script_log(), "")
        self.check(SCRUM_FREE_DISK_GB="5")
        self.assertIn("clean --apply", self.script_log())

    def test_unknown_reading_is_not_a_recovery(self):
        self.seed(10, "5")
        self.check(SCRUM_FREE_DISK_GB="")
        self.assertEqual((self.dir / "last-disk").read_text(), "5")
        self.check(SCRUM_FREE_DISK_GB="5")
        self.assertEqual(self.script_log(), "")

    def test_dry_writes_no_state(self):
        r = self.run_auto(dict(self.env, SCRUM_FREE_DISK_GB="5"), "check", "--dry")
        self.assertIn("would run: disk", r.stdout)
        self.assertEqual(list(self.dir.iterdir()), [])
        self.seed(10, "5")
        r = self.run_auto(dict(self.env, SCRUM_FREE_DISK_GB="30"), "check", "--dry")
        self.assertEqual((self.dir / "last-disk").read_text(), "5")

    def test_dry_reads_the_previous_reading(self):
        self.seed(10, "5")
        r = self.run_auto(dict(self.env, SCRUM_FREE_DISK_GB="5"), "check", "--dry")
        self.assertIn("no run", r.stdout)

    def test_locked_check_does_not_use_up_a_dip(self):
        holder = subprocess.Popen(["sleep", "60"])
        self.addCleanup(holder.kill)
        (self.dir / "lock").write_text(str(holder.pid))
        self.seed(10, "12")
        self.check(SCRUM_FREE_DISK_GB="5")
        self.assertEqual((self.dir / "last-disk").read_text(), "12")
        r = self.check(SCRUM_FREE_DISK_GB="")  # unknown while locked
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("holds the lock", r.stdout)
        self.assertEqual((self.dir / "last-disk").read_text(), "12")
        self.check(SCRUM_FREE_DISK_GB="30")  # a recovery is still recorded while locked
        self.assertEqual((self.dir / "last-disk").read_text(), "30.0")

    def report_prints(self, *lines):
        (Path(self.tmp.name) / "report.txt").write_text("\n".join(lines) + "\n")
        self.script.write_text('#!/bin/sh\necho "$*" >> "$MAC_CLEANUP_AUTO_DIR/script.log"\n'
                               '[ "$1" != report ] || cat "$HOME/report.txt"\n')

    HOG = "  Biggest memory holder: Spotify Helper (Renderer) (pid 41) at 22G (top MEM; ps RSS hides compressed memory)."

    def run_low(self, after="5"):
        for name in ("last-run", "last-disk-run", "last-disk", "osa.log"):
            (self.dir / name).unlink(missing_ok=True)
        r = self.check(SCRUM_FREE_DISK_GB=after)
        return r.stdout, (self.dir / "osa.log").read_text()

    def test_still_under_floor_names_the_memory_holder(self):
        self.report_prints(self.HOG, "  >>> STOP IT FIRST: kill 41, then check swap again before restarting.")
        want = "Biggest memory holder: Spotify Helper (Renderer) at 22G; quitting it frees swap."
        for text in self.run_low():
            self.assertIn(want, text)
        self.assertEqual(self.script_log().count("report "), 1)
        for text in self.run_low("14"):  # not under the floor
            self.assertNotIn("Spotify", text)

    def test_holder_in_use_is_named_to_quit_only_when_done(self):
        self.report_prints(self.HOG, "  It is live work (under claude): let it finish; not a stop target.")
        for text in self.run_low():
            self.assertIn("Spotify Helper (Renderer) at 22G; quitting it frees swap once its work is done.", text)

    def test_holder_name_cannot_break_out_of_the_notification(self):
        self.report_prints('  Biggest memory holder: a"b\\c (pid 41) at 3G (top MEM; ps RSS hides compressed memory).')
        self.assertIn('holder: a\\"b\\\\c at 3G', self.run_low()[1])

    def test_no_holder_line_adds_nothing(self):
        self.report_prints("  Uptime: 1 day(s)")
        out, note = self.run_low()
        self.assertIn('scrum launches wait."', note)

    def test_failing_step_does_not_stop_later_steps(self):
        self.check(SCRUM_FREE_DISK_GB="14", FAKE_FAIL="1")
        self.assertEqual(len(self.script_log().splitlines()), 7)

    def test_cooling_down_blocks_ram_not_disk(self):
        flag = Path(self.tmp.name) / "cooldown"
        flag.write_text("")
        self.check(SCRUM_FREE_RAM="19", SCRUM_COOLDOWN=str(flag))
        time.sleep(0.5)
        self.assertFalse(self.launched())
        self.assertFalse((self.dir / "last-run").exists())
        self.check(SCRUM_FREE_DISK_GB="14", SCRUM_COOLDOWN=str(flag))
        self.assertIn("clean --apply", self.script_log())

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
        self.check(SCRUM_FREE_RAM="19")
        self.out()
        (self.dir / "fake.out").unlink()
        self.wait_unlocked()
        self.check(SCRUM_FREE_RAM="19")
        time.sleep(0.5)
        self.assertFalse(self.launched())

    def test_after_6h_runs_again(self):
        (self.dir / "last-run").write_text(str(int(time.time()) - 6 * 3600 - 60))
        self.check(SCRUM_FREE_RAM="19")
        self.assertIn("auto ram", self.out())

    def wait_unlocked(self):
        end = time.time() + 30
        while (self.dir / "lock").exists() and time.time() < end:
            lock = self.dir / "lock"
            try:
                os.kill(int(lock.read_text()), 0)
            except (ProcessLookupError, ValueError, FileNotFoundError):
                return
            time.sleep(0.05)

    def test_locked_not(self):
        holder = subprocess.Popen(["sleep", "60"])
        self.addCleanup(holder.kill)
        (self.dir / "lock").write_text(str(holder.pid))
        r = self.check(SCRUM_FREE_RAM="19")
        self.assertIn("lock", r.stdout)
        time.sleep(0.5)
        self.assertFalse(self.launched())
        self.assertFalse((self.dir / "last-run").exists())

    def test_stale_lock_taken(self):
        dead = subprocess.Popen(["true"])
        dead.wait()
        (self.dir / "lock").write_text(str(dead.pid))
        self.check(SCRUM_FREE_RAM="19")
        self.assertIn("auto ram", self.out())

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

    def test_lock_and_stamp_reads_close_their_files(self):
        import importlib.util, warnings
        spec = importlib.util.spec_from_file_location("auto_under_test", AUTO)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        lock, stamp = self.dir / "lock", self.dir / "stamp"
        self.assertTrue(mod.take_lock(str(lock)))
        stamp.write_text("12.5")
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            self.assertFalse(mod.take_lock(str(lock)))
            self.assertEqual(mod.read_stamp(str(stamp)), 12.5)
        self.assertEqual([str(w.message) for w in seen if issubclass(w.category, ResourceWarning)], [])

    def test_missing_board_degrades(self):
        r = self.check(SCRUM_FREE_RAM="19", MAC_CLEANUP_AUTO_BOARD=str(Path(self.tmp.name) / "none.py"))
        self.assertEqual(r.returncode, 0)
        self.assertEqual(len(r.stdout.strip().splitlines()), 1)
        time.sleep(0.5)
        self.assertFalse(self.launched())
        self.assertFalse((self.dir / "last-run").exists())

    def old_python_env(self):
        """A board that fails to load as under /usr/bin/python3, and a fake newer interpreter that records its call."""
        t = Path(self.tmp.name)
        (t / "old_board.py").write_text('raise TypeError("unsupported operand type(s) for |")\n')
        py = t / "newpython"
        py.write_text('#!/bin/sh\necho "$* MARK=$MAC_CLEANUP_AUTO_REEXEC" >> "$HOME/handed"\n')
        py.chmod(0o755)
        return dict(self.env, MAC_CLEANUP_AUTO_BOARD=str(t / "old_board.py"), MAC_CLEANUP_AUTO_PYTHON=str(py),
                    SCRUM_FREE_RAM="19")

    def run_auto(self, env, *args):
        return subprocess.run([sys.executable, str(AUTO), *args], env=env, capture_output=True, text=True, timeout=60)

    def test_old_python_hands_over_to_newer(self):
        env = self.old_python_env()
        handed = Path(self.tmp.name) / "handed"
        for args in (("check",), ("check", "--dry")):
            r = self.run_auto(env, *args)
            self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)
            self.assertEqual(handed.read_text(), f"{AUTO} {' '.join(args)} MARK=1\n")
            self.assertEqual(list(self.dir.iterdir()), [])  # no lock, no last-run
            handed.unlink()

    def test_reexec_only_once(self):
        env = self.old_python_env()
        line = "mac-cleanup auto: board.py not usable (TypeError: unsupported operand type(s) for |); nothing run (trash=ok)\n"
        same = Path(self.tmp.name) / "samepython"  # loads the board no better than this interpreter
        same.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
        same.chmod(0o755)
        for over in ({"MAC_CLEANUP_AUTO_REEXEC": "1"},  # already handed over
                     {"MAC_CLEANUP_AUTO_PYTHON": str(Path(self.tmp.name) / "nope")},  # no newer interpreter
                     {"MAC_CLEANUP_AUTO_PYTHON": str(same)}):  # a real hand-over that still cannot load stops there
            r = self.run_auto(dict(env, **over), "check")
            self.assertEqual((r.returncode, r.stdout), (0, line), r.stderr)
            self.assertFalse((Path(self.tmp.name) / "handed").exists())
            self.assertEqual(list(self.dir.iterdir()), [])

    def test_no_handover_to_current_interpreter(self):
        env = self.old_python_env()
        t = Path(self.tmp.name)
        (t / "old_board.py").write_text('open(__file__ + ".loads", "a").write("x")\nraise TypeError("old")\n')
        r = self.run_auto(dict(env, MAC_CLEANUP_AUTO_PYTHON=sys.executable), "check")
        self.assertEqual((r.returncode, r.stdout),
                         (0, "mac-cleanup auto: board.py not usable (TypeError: old); nothing run (trash=ok)\n"), r.stderr)
        self.assertEqual((t / "old_board.py.loads").read_text(), "x")  # a second load means it re-ran itself
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_failed_reading_does_not_hand_over(self):
        env = self.old_python_env()
        t = Path(self.tmp.name)
        (t / "old_board.py").write_text(STUB_BOARD + 'def free_disk_gb(path): raise OSError("no disk")\n')
        r = self.run_auto(env, "check")
        self.assertEqual((r.returncode, r.stdout),
                         (0, "mac-cleanup auto: board.py not usable (OSError: no disk); nothing run (trash=ok)\n"), r.stderr)
        self.assertFalse((t / "handed").exists())
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_handover_mark_not_passed_to_claude(self):
        self.check(SCRUM_FREE_RAM="19", MAC_CLEANUP_AUTO_REEXEC="1")
        self.assertNotIn("MAC_CLEANUP_AUTO_REEXEC", self.out())

    def test_status_exit_codes(self):
        t = Path(self.tmp.name)
        bin_dir = t / "bin"
        bin_dir.mkdir()
        (bin_dir / "launchctl").write_text('#!/bin/sh\necho "$*" > "$HOME/asked"\n[ -z "$FAKE_EXIT" ] || printf "\\tlast exit code = %s\\n" "$FAKE_EXIT"\n[ -z "$FAKE_SIG" ] || printf "\\tlast terminating signal = %s\\n" "$FAKE_SIG"\nexit ${FAKE_RC:-0}\n')
        (bin_dir / "launchctl").chmod(0o755)
        (t / "bad.py").write_text('open(__file__ + ".loaded", "w")\n')
        env = dict(self.env, PATH=f"{bin_dir}:{self.env['PATH']}", MAC_CLEANUP_AUTO_BOARD=str(t / "bad.py"))
        log = t / ".mac-cleanup/auto/launchd.log"

        def status(want, word, **over):
            r = self.run_auto(dict(env, **over), "status")
            self.assertEqual(r.returncode, want, r.stdout + r.stderr)
            self.assertEqual(len(r.stdout.splitlines()), 1)
            self.assertIn(word, r.stdout)

        status(1, "not loaded", FAKE_RC="113")
        self.assertEqual((t / "asked").read_text(), f"print gui/{os.getuid()}/com.trevskills.mac-cleanup-auto\n")
        status(75, "no tick yet")
        self.assertFalse((t / ".mac-cleanup").exists())  # changes nothing
        log.parent.mkdir(parents=True)
        log.write_text("Traceback: something\n")
        status(75, "no tick yet")
        for bad in ("board.py not usable (TypeError: x); nothing run", "claude binary not found; nothing run",
                    "could not start claude (boom); nothing run"):
            log.write_text(f"mac-cleanup auto: no run (x)\nmac-cleanup auto: {bad}\ntrailing noise\n")
            status(1, bad)
        log.write_text("mac-cleanup auto: board.py not usable (x); nothing run\nmac-cleanup auto: no run (disk=50.0 GB)\n")
        status(0, "no run (disk=50.0 GB)")
        log.write_text("mac-cleanup auto: no run (trash=ok)\nmac-cleanup auto: no run (disk=50.0 GB trash=blocked)\n")
        status(1, "Full Disk Access")
        log.write_text("mac-cleanup auto: no run (trash=blocked)\nmac-cleanup auto: no run (disk=50.0 GB trash=ok)\n")
        status(0, "ok (mac-cleanup auto: no run (disk=50.0 GB trash=ok))")
        log.write_text("mac-cleanup auto: board.py not usable (x); nothing run\nmac-cleanup auto: no run (disk=50.0 GB)\n")
        status(1, "last tick failed (last exit code 1)", FAKE_EXIT="1")  # a crash logs no "mac-cleanup auto:" line
        status(1, "last tick failed (last exit code -9)", FAKE_EXIT="-9")
        for fine in ("0", "(never exited)"):
            status(0, "no run (disk=50.0 GB)", FAKE_EXIT=fine)
        status(1, "last tick failed (last terminating signal Killed: 9)", FAKE_SIG="Killed: 9")  # older ok line must not pass
        self.assertFalse((t / "bad.py.loaded").exists())  # board.py never loaded
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_missing_claude_no_stamp(self):
        r = self.check(SCRUM_FREE_RAM="19", MAC_CLEANUP_AUTO_CLAUDE=str(Path(self.tmp.name) / "nope"))
        self.assertEqual(r.returncode, 0)
        self.assertEqual(len(r.stdout.strip().splitlines()), 1)
        self.assertFalse((self.dir / "last-run").exists())
        self.assertFalse((self.dir / "lock").exists())

    def test_claude_in_home_local_bin_found_with_launchd_path(self):
        local = Path(self.tmp.name) / ".local/bin"
        local.mkdir(parents=True)
        (local / "claude").symlink_to(self.fake)
        env = {k: v for k, v in self.env.items() if k != "MAC_CLEANUP_AUTO_CLAUDE"}
        env.update(PATH="/usr/bin:/bin:/usr/sbin:/sbin", SCRUM_FREE_RAM="19")
        r = subprocess.run([sys.executable, str(AUTO), "check"], env=env, capture_output=True, text=True)
        self.assertNotIn("not found", r.stdout)
        out = self.out()
        self.assertIn("auto ram", out)
        path = [l for l in out.splitlines() if l.startswith("PATH=")][0][5:].split(":")
        self.assertEqual(path[0], str(local))

    def test_run_args_and_env(self):
        self.check(SCRUM_FREE_RAM="19")
        out = self.out()
        args = out.splitlines()[0]
        self.assertIn("-p --model sonnet --allowedTools", args)
        tools = args.split("--allowedTools ")[1].split(" -- ")[0]
        self.assertNotRegex(tools, r"\btabs\b|\baudit\b")
        self.assertNotIn("empty-trash", tools)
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
        self.assertEqual(data["StartInterval"], 300)
        self.assertFalse(data["RunAtLoad"])
        self.assertTrue(data["ProgramArguments"][1].endswith("/trevskills-mac-cleanup/auto.py"))
        self.assertEqual(data["ProgramArguments"][2], "check")
        for s in re.findall(r"/(?:Users|home)/[^<\s]*", p.read_text()):
            self.assertTrue(s.startswith(self.tmp.name), s)

    def test_skill_auto_mode_section(self):
        text = (HERE / "SKILL.md").read_text()
        sec = text.split("## Auto mode")[1].split("\n## ")[0]
        for need in ("`clean --apply`", "`clean build-caches --apply`", "no Claude", "`assets trash --apply`", "`transcripts --apply`", "`worktrees --apply`",
                     "`processes reset --apply`", "`ORPHAN`", "`STOP FIRST`", "`USED BY`", "`clean system-caches`",
                     "app or app data removal", "iCloud offload", "tabs", "Messages", "`empty-trash --apply`", "`rm`",
                     "`report <baseline_kb>`", "For Trevor"):
            self.assertIn(need, sec)
        disk = sec.split("- **disk** trigger")[1].split("\n- ")[0]
        self.assertIn("`worktrees --apply` and `empty-trash --apply`", disk)
        never = sec.split("- **Never**:")[1]
        self.assertNotIn("emptying Trash", sec)
        self.assertIn("any `rm` outside the safe cache set", never)
        self.assertIn("`empty-trash --apply`, the one exception", never)
        self.assertEqual(text.count("## Auto mode"), 1)
        self.assertEqual(text.count("clean system-caches --apply"), 1)


if __name__ == "__main__":
    unittest.main()
