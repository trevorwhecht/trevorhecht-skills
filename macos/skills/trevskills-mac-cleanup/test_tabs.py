"""tabs.py: close finished Ghostty chat tabs. Run: python3 -m unittest discover -s macos/skills/trevskills-mac-cleanup -p 'test_*.py'"""
import importlib.util, io, json, os, signal, subprocess, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).parent
_spec = importlib.util.spec_from_file_location("tabs", HERE / "tabs.py")
tabs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tabs)

IDLE = {"status": "idle", "tty": "ttys003"}


class Decide(unittest.TestCase):
    def test_idle_complete_closes(self):
        verdict, _ = tabs.decide(IDLE, None, "ttys001", 3600, "ttys001")
        self.assertEqual(verdict, "CLOSE")

    def test_idle_no_prompt_closes(self):
        # no transcript yet: tail_result is None, so it closes like a complete chat
        verdict, _ = tabs.decide(dict(IDLE), None, "ttys001", 700, None)
        self.assertEqual(verdict, "CLOSE")

    def test_busy_keeps(self):
        self.assertEqual(tabs.decide({"status": "busy", "tty": "ttys003"}, None, "ttys001", 3600, None), ("KEEP", "busy"))

    def test_waiting_keeps(self):
        self.assertEqual(tabs.decide({"status": "waiting", "tty": "ttys003"}, None, "ttys001", 3600, None), ("KEEP", "waiting"))

    def test_unknown_status_keeps(self):
        self.assertEqual(tabs.decide({"status": "starting", "tty": "ttys003"}, None, None, 3600, None)[0], "KEEP")

    def test_idle_action_needed_keeps(self):
        self.assertEqual(tabs.decide(IDLE, {"status": "action needed"}, "ttys001", 3600, None), ("KEEP", "open: action needed"))

    def test_unknown_own_tty_keeps(self):
        # the parent-chain walk found no tty: the cleanup chat can't be told apart, so nothing closes
        self.assertEqual(tabs.decide(IDLE, None, None, 3600, None), ("KEEP", "own tty unknown"))

    def test_own_tty_keeps(self):
        self.assertEqual(tabs.decide(IDLE, None, "ttys003", 3600, None), ("KEEP", "this cleanup chat"))

    def test_recent_input_keeps(self):
        self.assertEqual(tabs.decide(IDLE, None, "ttys001", 120, None), ("KEEP", "input 2 min ago"))

    def test_front_terminal_keeps(self):
        self.assertEqual(tabs.decide(IDLE, None, "ttys001", 3600, "ttys003"), ("KEEP", "front terminal"))

    def test_first_failing_check_named(self):
        # busy and own tty both fail: the status check comes first
        self.assertEqual(tabs.decide({"status": "busy", "tty": "ttys003"}, None, "ttys003", 5, "ttys003"), ("KEEP", "busy"))


SCRIPT = HERE / "trevskills-mac-cleanup.sh"
SKILL = HERE / "SKILL.md"
FAKE_UNFINISHED = """def tail(path):
    return {"status": "action needed"} if "Action Needed" in path.read_text() else None
"""


START = "Mon Dec  7 18:00:00 2026"


def session(cdir, pid, sid, name, status="idle", entrypoint="cli", proc_start=START):
    (cdir / "sessions").mkdir(parents=True, exist_ok=True)
    f = cdir / "sessions" / f"{pid}.json"
    f.write_text(json.dumps({"pid": pid, "sessionId": sid, "entrypoint": entrypoint, "status": status, "name": name,
                             "procStart": proc_start}))
    return f


def transcript(cdir, sid, text):
    (cdir / "projects" / "-Users-x").mkdir(parents=True, exist_ok=True)
    (cdir / "projects" / "-Users-x" / f"{sid}.jsonl").write_text(text)


def proc_line(pid, tty, command="claude", start=START):
    return f"  {pid} {tty}  {start}     {command}\n"


class Rig:
    """A temp HOME with two chats (alpha finished, beta on Action Needed) and recording runners."""

    def __init__(self, t, unfinished=FAKE_UNFINISHED):
        self.home = t
        main = t / ".claude"
        self.alpha = session(main, 101, "aaaa-1", "alpha")
        transcript(main, "aaaa-1", "**Complete** done")
        session(main, 102, "bbbb-2", "beta")
        transcript(main, "bbbb-2", "**Action Needed** run it")
        if unfinished is not None:
            d = main / "skills" / "trevskills-unfinished"
            d.mkdir(parents=True)
            (d / "open_chats.py").write_text(unfinished)
        self.pane = main / "state" / "free-panes" / "ttys002.json"
        self.pane.parent.mkdir(parents=True)
        self.pane.write_text("{}")
        self.ps = {tabs.PROC_FIELDS: proc_line(101, "ttys002") + proc_line(102, "ttys004", "/Users/x/.local/bin/claude"),
                   "pid=,ppid=,tty=": f"{os.getpid()} 1 ttys001\n"}
        self.scripts, self.kills, self.marks = [], [], []
        self.find_out, self.close_rc, self.exits = None, 0, True
        self.on_front, self.front_out, self.on_find = None, "", None

    def run_ps(self, fields):
        return self.ps[fields]

    def run_osascript(self, script):
        self.scripts.append(script)
        if "character id 30" in script:  # every terminal's id and title, read before marking
            return 0, "term-7\x1falpha title\x1e"
        if "focused terminal" in script:
            if self.on_front:
                self.on_front()
            return 0, self.front_out
        if "close t" in script:
            return self.close_rc, "closed" if self.close_rc == 0 else ""
        if "name of t" in script:
            if self.on_find:
                self.on_find()
            return 0, (self.find_out if self.find_out is not None else "term-7")
        raise AssertionError(f"unexpected script {script}")

    def kill(self, pid, sig):
        self.kills.append((pid, sig))

    def pid_alive(self, pid):
        return not (self.exits and (pid, signal.SIGTERM) in self.kills)

    def write_mark(self, tty, mark):
        self.marks.append((tty, mark))

    def main(self, *argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = tabs.main(list(argv), run_ps=self.run_ps, run_osascript=self.run_osascript, kill=self.kill,
                           pid_alive=self.pid_alive, home=self.home, tty_idle=lambda tty, now: 3600.0,
                           write_mark=self.write_mark, sleep=lambda s: None)
        return rc, buf.getvalue()

    def closes(self):
        return [s for s in self.scripts if "close t" in s]


class Discovery(unittest.TestCase):
    def test_find_chats_skips_sdk_dead_and_malformed(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            main, owa = t / ".claude", t / ".claude-owa"
            session(main, 101, "s-101", "live")
            transcript(main, "s-101", "x")
            session(main, 102, "s-102", "headless", entrypoint="sdk-cli")
            session(main, 103, "s-103", "dead")
            session(main, 104, "s-104", "no tty")
            (main / "sessions" / "bad.json").write_text("{not json")
            (main / "sessions" / "list.json").write_text("[1, 2]")
            session(owa, 105, "s-105", "owa chat")
            ps = "  101 ttys002\n  102 ttys003\n  104 ??\n  105 ttys005\n"
            chats = tabs.find_chats([("main", main), ("owa", owa)], ps)
            got = [(c["pid"], c["account"], c["tty"], c["name"], c["entrypoint"]) for c in chats]
            self.assertEqual(got, [(101, "main", "ttys002", "live", "cli"), (105, "owa", "ttys005", "owa chat", "cli")])
            self.assertEqual(chats[0]["transcript"], main / "projects" / "-Users-x" / "s-101.jsonl")
            self.assertEqual(chats[0]["sessionId"], "s-101")
            self.assertEqual(chats[0]["status"], "idle")
            self.assertIsNone(chats[1]["transcript"])

    def test_own_tty_from_parent_chain(self):
        ps = "  500   400 ??\n  400   300 ??\n  300     1 ttys009\n    1     0 ??\n"
        self.assertEqual(tabs.own_tty(ps, 500), "ttys009")
        self.assertIsNone(tabs.own_tty("  500   1 ??\n    1   0 ??\n", 500))


class Unfinished(unittest.TestCase):
    def check_closes_nothing(self, unfinished):
        for argv in ((), ("--apply",)):
            with tempfile.TemporaryDirectory() as tmp:
                rig = Rig(Path(tmp), unfinished=unfinished)
                _, out = rig.main(*argv)
                lines = [ln for ln in out.splitlines() if ln.startswith("tabs: closing nothing —")]
                self.assertEqual(len(lines), 1, out)
                self.assertIn("KEEP   alpha (main)", out)
                self.assertIn("KEEP   beta (main)", out)
                self.assertNotIn("CLOSE", out)
                self.assertEqual((rig.kills, rig.marks, rig.closes()), ([], [], []))
                self.assertTrue(rig.pane.exists())

    def test_missing_unfinished_skill_closes_nothing(self):
        self.check_closes_nothing(None)

    def test_unfinished_import_error_closes_nothing(self):
        self.check_closes_nothing("import board_module_that_is_missing\n")

    def test_tail_not_copied(self):
        src = (HERE / "tabs.py").read_text()
        self.assertNotIn("CTA_RE", src)
        self.assertIn("spec_from_file_location", src)
        self.assertIn('"trevskills-unfinished" / "open_chats.py"', src)


class DryRun(unittest.TestCase):
    def test_dry_run_changes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = Rig(Path(tmp))
            rc, out = rig.main()
            self.assertEqual(rc, 0)
            self.assertIn(">>> DRY RUN", out)
            self.assertIn("CLOSE  alpha (main)  complete, idle 60 min", out)
            self.assertIn("KEEP   beta (main)  open: action needed", out)
            self.assertEqual((rig.kills, rig.marks, rig.closes()), ([], [], []))
            self.assertEqual(len(rig.scripts), 1)  # only the read-only front-terminal query
            self.assertTrue(rig.pane.exists())

    def test_own_and_front_tty_feed_decide(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = Rig(Path(tmp))
            rig.ps["pid=,ppid=,tty="] = f"{os.getpid()} 77 ??\n77 1 ttys002\n"
            _, out = rig.main()
            self.assertIn("KEEP   alpha (main)  this cleanup chat", out)
        with tempfile.TemporaryDirectory() as tmp:
            rig = Rig(Path(tmp))
            rig.front_out = "term-9\tttys002"
            _, out = rig.main("--apply")
            self.assertIn("KEEP   alpha (main)  front terminal", out)
            self.assertEqual((rig.kills, rig.marks), ([], []))

    def test_apply_keeps_front_terminal_found_by_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = Rig(Path(tmp))
            rig.front_out = "term-7"  # Ghostty gave no tty for the front terminal, only its id
            _, out = rig.main("--apply")
            self.assertIn("KEEP   alpha (main)  front terminal", out)
            self.assertEqual((rig.kills, rig.closes()), ([], []))


    def test_dry_run_keeps_front_terminal_found_by_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = Rig(Path(tmp))
            rig.front_out = "term-7"  # Ghostty gave no tty for the front terminal, only its id
            _, out = rig.main()
            self.assertIn("KEEP   alpha (main)  front terminal", out)
            self.assertIn("0 of 2 chat tab(s) would close", out)
            self.assertEqual((rig.kills, rig.closes()), ([], []))
            self.assertEqual(rig.marks[-1], ("ttys002", "alpha title"))  # the title mark is undone

    def test_dry_run_still_closes_a_terminal_that_is_not_front(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = Rig(Path(tmp))
            rig.front_out = "term-1"
            _, out = rig.main()
            self.assertIn("CLOSE  alpha (main)  complete, idle 60 min", out)
            self.assertEqual(rig.marks[-1], ("ttys002", "alpha title"))


class Apply(unittest.TestCase):
    def test_apply_closes_and_removes_free_pane(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = Rig(Path(tmp))
            _, out = rig.main("--apply")
            self.assertEqual(rig.kills, [(101, signal.SIGTERM)])
            self.assertEqual([tty for tty, _ in rig.marks], ["ttys002"])
            self.assertEqual(len(rig.closes()), 1)
            self.assertIn('"term-7"', rig.closes()[0])
            self.assertFalse(rig.pane.exists())
            self.assertIn("CLOSED alpha (main)", out)
            self.assertIn("1 of 2 chat tab(s) closed", out)
            self.assertNotIn("CLOSED beta", out)
            self.assertFalse(any("quit" in s for s in rig.scripts))

    def test_apply_marks_with_osc2_and_finds_by_that_mark(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = Rig(Path(tmp))
            rig.main("--apply")
            mark = rig.marks[0][1]
            finds = [s for s in rig.scripts if "name of t" in s]
            self.assertTrue(finds and all(f'"{mark}"' in s for s in finds))
            self.assertIn("repeat with t in terminals", finds[0])

    def test_apply_keeps_when_terminal_not_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = Rig(Path(tmp))
            rig.find_out = ""
            _, out = rig.main("--apply")
            self.assertIn("KEEP   alpha (main)  terminal not found", out)
            self.assertEqual((rig.kills, rig.closes()), ([], []))
            self.assertTrue(rig.pane.exists())
            self.assertIn("0 of 2 chat tab(s) closed", out)

    def test_apply_keeps_when_claude_does_not_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = Rig(Path(tmp))
            rig.exits = False
            _, out = rig.main("--apply")
            self.assertIn("KEEP   alpha (main)  claude did not exit", out)
            self.assertEqual(rig.closes(), [])
            self.assertTrue(rig.pane.exists())

    def test_apply_keeps_when_close_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = Rig(Path(tmp))
            rig.close_rc = 1
            _, out = rig.main("--apply")
            self.assertEqual(rig.kills, [(101, signal.SIGTERM)])
            self.assertIn("KEEP   alpha (main)  terminal did not close", out)
            self.assertTrue(rig.pane.exists())
            self.assertNotIn("CLOSED", out)

    def test_apply_rechecks_status_before_kill(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = Rig(Path(tmp))
            # discovery read alpha idle; it turns busy before --apply acts on it
            rig.on_front = lambda: session(rig.home / ".claude", 101, "aaaa-1", "alpha", status="busy")
            _, out = rig.main("--apply")
            self.assertIn("KEEP   alpha (main)  became busy", out)
            self.assertEqual((rig.kills, rig.marks, rig.closes()), ([], [], []))
            self.assertTrue(rig.pane.exists())


class PidReuse(unittest.TestCase):
    """A dead chat's session file names a pid macOS later gave to vim or a shell on the same tty."""

    def assert_untouched(self, rig, out, reason):
        self.assertIn(f"KEEP   alpha (main)  {reason}", out)
        self.assertEqual((rig.kills, rig.marks, rig.closes()), ([], [], []))
        self.assertTrue(rig.pane.exists())

    def test_live_pid_running_vim_keeps(self):
        for command in ("vim notes.txt", "-zsh"):
            with tempfile.TemporaryDirectory() as tmp:
                rig = Rig(Path(tmp))
                rig.ps[tabs.PROC_FIELDS] = proc_line(101, "ttys002", command) + proc_line(102, "ttys004")
                _, out = rig.main()
                self.assertIn(f"KEEP   alpha (main)  not claude", out)
                _, out = rig.main("--apply")
                self.assertNotIn("CLOSED", out)
                self.assertEqual((rig.kills, rig.marks, rig.closes()), ([], [], []))
                self.assertTrue(rig.pane.exists())

    def test_pid_turns_into_vim_before_mark_keeps(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = Rig(Path(tmp))
            # discovery saw claude; by the time --apply acts, the pid runs vim
            rig.on_front = lambda: rig.ps.update({tabs.PROC_FIELDS: proc_line(101, "ttys002", "vim")})
            _, out = rig.main("--apply")
            self.assert_untouched(rig, out, "not claude")

    def test_pid_turns_into_zsh_before_kill_keeps(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = Rig(Path(tmp))
            # the pid changes while the terminal lookup runs, after the mark was written
            rig.on_find = lambda: rig.ps.update({tabs.PROC_FIELDS: proc_line(101, "ttys002", "-zsh")})
            _, out = rig.main("--apply")
            self.assertIn("KEEP   alpha (main)  not claude", out)
            self.assertEqual((rig.kills, rig.closes()), ([], []))
            self.assertTrue(rig.pane.exists())

    def test_claude_started_after_session_is_reused_pid(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = Rig(Path(tmp))
            rig.ps[tabs.PROC_FIELDS] = proc_line(101, "ttys002", start="Mon Dec  7 19:30:00 2026") + proc_line(102, "ttys004")
            _, out = rig.main("--apply")
            self.assert_untouched(rig, out, "pid reused")

    def test_started_at_decides_reuse(self):
        import calendar, time
        local = time.mktime(time.strptime(START, "%a %b %d %H:%M:%S %Y"))
        ps = proc_line(101, "ttys002")
        chat = {"pid": 101, "tty": "ttys002", "procStart": None}
        self.assertIsNone(tabs.proc_check({**chat, "startedAt": (local + 1) * 1000}, ps))
        self.assertEqual(tabs.proc_check({**chat, "startedAt": (local - 3600) * 1000}, ps), "pid reused")
        # procStart written in UTC (as Claude Code does on this Mac) still matches the local lstart
        utc = time.strftime("%a %b %d %H:%M:%S %Y", time.gmtime(local))
        self.assertIsNone(tabs.proc_check({**chat, "procStart": utc}, ps))
        self.assertEqual(tabs.proc_check({**chat, "procStart": "Sun Dec  6 01:00:00 2026"}, ps), "pid reused")

    def test_node_running_claude_counts(self):
        self.assertTrue(tabs.is_claude("node /opt/homebrew/lib/node_modules/@anthropic-ai/claude-code/cli.js"))
        self.assertTrue(tabs.is_claude("/Users/x/.local/bin/claude --resume"))
        self.assertFalse(tabs.is_claude("vim claude.md"))
        self.assertFalse(tabs.is_claude("node server.js"))


class OwnTty(unittest.TestCase):
    def test_unknown_own_tty_keeps_every_chat(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = Rig(Path(tmp))
            rig.ps["pid=,ppid=,tty="] = f"{os.getpid()} 1 ??\n"
            _, out = rig.main("--apply")
            self.assertIn("KEEP   alpha (main)  own tty unknown", out)
            self.assertEqual((rig.kills, rig.marks, rig.closes()), ([], [], []))


class Wiring(unittest.TestCase):
    def test_script_dispatches_tabs(self):
        src = SCRIPT.read_text()
        self.assertIn('  tabs)        /usr/bin/python3 "$(dirname "$0")/tabs.py" "$@" ;;', src)
        self.assertIn("| report | worktrees | transcripts | tabs\"", src)
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run(["bash", str(SCRIPT), "tabs"], env=dict(os.environ, HOME=tmp),
                               capture_output=True, text=True, timeout=60)
            self.assertIn("DRY RUN", r.stdout)
            self.assertNotIn("Unknown command", r.stdout)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_skill_md_documents_tabs(self):
        doc = SKILL.read_text()
        self.assertIn("2f. **Always close finished tabs, and apply:**", doc)
        step = doc.split("2f. **Always close finished tabs, and apply:**")[1].split("\n3. ")[0]
        self.assertIn("`./trevskills-mac-cleanup.sh tabs`", step)
        self.assertIn("`./trevskills-mac-cleanup.sh tabs --apply`", step)
        self.assertIn("no approval step", step)
        step4 = doc.split("\n4. ")[1].split("\n")[0]
        self.assertIn("tabs closed", step4)
        self.assertIn("step 2f closes finished chat tabs, never the apps", doc)
        self.assertIn("| `./trevskills-mac-cleanup.sh tabs [--apply]` |", doc)


class Python(unittest.TestCase):
    def test_newer_python_found_on_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            old, new = Path(tmp) / "old", Path(tmp) / "new"
            for d, ok in ((old, "False"), (new, "True")):
                d.mkdir()
                (d / "python3").write_text(f"#!/bin/sh\necho {ok}\n")
                (d / "python3").chmod(0o755)
            self.assertEqual(tabs.newer_python(f"{old}:{new}"), str(new / "python3"))
            self.assertIsNone(tabs.newer_python(str(old)))


if __name__ == "__main__":
    unittest.main()
