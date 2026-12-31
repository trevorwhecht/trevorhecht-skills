"""tabs.py: close finished Ghostty chat tabs. Run: python3 -m unittest discover -s macos/skills/trevskills-mac-cleanup -p 'test_*.py'"""
import importlib.util, io, json, os, pty, signal, subprocess, sys, tempfile, time, unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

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


def chrome_use(cdir, sid, tab_id, text="**Complete** done", sub=False):
    """Append a claude-in-chrome call naming tab_id to a chat's (or its subagent's) transcript."""
    d = cdir / "projects" / "-Users-x"
    f = d / sid / "subagents" / "agent-1.jsonl" if sub else d / f"{sid}.jsonl"
    f.parent.mkdir(parents=True, exist_ok=True)
    call = {"message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": f"t{tab_id}", "name": "mcp__claude-in-chrome__navigate", "input": {"tabId": tab_id}}]}}
    with f.open("a") as fh:
        fh.write("\n" + json.dumps(call) + "\n" + json.dumps({"message": {"content": text}}) + "\n")


def chrome_rig(tmp, **kw):
    rig = Rig(Path(tmp), **kw)
    rig.chrome.open(("w1", "1000001", [("1000001", "Front page"), ("1000002", "Plain page")]),
                    ("w2", "1000003", [("1000003", "IRS sign in"), ("1000004", "Busy page"),
                                       ("1000005", "Done page")]))
    return rig


class DecideTab(unittest.TestCase):
    def test_front_tab_keeps(self):
        self.assertEqual(tabs.decide_tab({"id": "7", "front": True}, {}, None), ("KEEP", "front tab"))

    def test_named_tab_keeps_plain_tab_closes(self):
        needed = {"7": "used by beta (main), open: action needed"}
        self.assertEqual(tabs.decide_tab({"id": "7", "front": False}, needed, None),
                         ("KEEP", "used by beta (main), open: action needed"))
        self.assertEqual(tabs.decide_tab({"id": "8", "front": False}, needed, None),
                         ("CLOSE", "no open chat uses it"))

    def test_scrum_dashboard_tab_keeps_other_localhost_closes(self):
        for url in ("http://localhost:8765/", "http://127.0.0.1:8765/jobs?x=1"):
            self.assertEqual(tabs.decide_tab({"id": "9", "front": False, "url": url}, {}, None),
                             ("KEEP", "scrum dashboard"))
        self.assertEqual(tabs.decide_tab({"id": "9", "front": False, "url": "http://localhost:3000/"}, {}, None),
                         ("CLOSE", "no open chat uses it"))

    def test_unknown_chats_keep_everything(self):
        self.assertEqual(tabs.decide_tab({"id": "8", "front": False}, {}, "completeness unknown"),
                         ("KEEP", "completeness unknown"))


def _msg(*content):
    return json.dumps({"message": {"content": list(content)}})


def _use(i, name, inp):
    return {"type": "tool_use", "id": i, "name": name, "input": inp}


def _res(i, text):
    return {"type": "tool_result", "tool_use_id": i, "content": [{"type": "text", "text": text}]}


class TabIds(unittest.TestCase):
    def test_ids_from_calls_and_results_only_of_chrome_tools(self):
        lines = [
            _msg(_use("a", "mcp__claude-in-chrome__browser_batch",
                      {"actions": [{"name": "computer", "input": {"tabId": 2000001}}]})),
            _msg(_use("b", "mcp__claude-in-chrome__tabs_create_mcp", {})),
            _msg(_res("b", "Created new tab. Tab ID: 2000002")),
            _msg(_use("c", "mcp__claude-in-chrome__tabs_context_mcp", {})),
            _msg(_res("c", '{"availableTabs":[{"tabId":2000003}],"tabGroupId":999}\n  tabId 2000004: "x"')),
            _msg(_use("d", "Bash", {"command": "echo tabId 2000005"})),
            _msg(_res("d", "tabId 2000006")),
            "{not json mcp__claude-in-chrome__",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "t.jsonl"
            f.write_text("\n".join(lines))
            self.assertEqual(tabs.tab_ids(f), {"2000001", "2000002", "2000003", "2000004"})


class Chrome(unittest.TestCase):
    def setup_chats(self, rig):
        """beta (idle, Action Needed) uses the IRS tab, gamma (busy) the busy tab, alpha (complete) the done tab."""
        main = rig.home / ".claude"
        chrome_use(main, "bbbb-2", 1000003, text="**Action Needed** sign in")
        owa = rig.home / ".claude-owa"
        session(owa, 103, "cccc-3", "gamma", status="busy")
        chrome_use(owa, "cccc-3", 1000004)
        chrome_use(main, "aaaa-1", 1000005)
        rig.ps[tabs.PROC_FIELDS] += proc_line(103, "ttys006")

    def test_dry_run_lists_each_tab_and_closes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = chrome_rig(tmp)
            self.setup_chats(rig)
            _, out = rig.main()
            self.assertIn("KEEP   Front page  front tab", out)
            self.assertIn("CLOSE  Plain page  no open chat uses it", out)
            self.assertIn("KEEP   IRS sign in  used by beta (main), open: action needed", out)
            self.assertIn("KEEP   Busy page  used by gamma (owa), busy", out)
            self.assertIn("CLOSE  Done page  no open chat uses it", out)
            self.assertIn("2 of 5 Chrome tab(s) would close", out)
            self.assertEqual(rig.chrome.closes(), [])

    def test_apply_closes_only_the_close_tabs(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = chrome_rig(tmp)
            self.setup_chats(rig)
            _, out = rig.main("--apply")
            self.assertEqual(rig.chrome.closes(), ["1000002", "1000005"])
            self.assertEqual(rig.chrome.ids(), ["1000001", "1000003", "1000004"])
            self.assertIn("CLOSED Plain page", out)
            self.assertIn("2 of 5 Chrome tab(s) closed", out)
            self.assertEqual(rig.chrome.dismisses(), [])

    def test_headless_run_this_chat_and_subagent_keep_their_tabs(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = chrome_rig(tmp)
            main = rig.home / ".claude"
            session(main, 104, "dddd-4", "job", entrypoint="sdk-cli")
            chrome_use(main, "dddd-4", 1000002)
            rig.ps[tabs.PROC_FIELDS] += proc_line(104, "??", "/opt/homebrew/bin/claude -p x")
            rig.own_session = "eeee-5"
            chrome_use(main, "eeee-5", 1000003)
            chrome_use(main, "bbbb-2", 1000004, sub=True)
            _, out = rig.main()
            self.assertIn("KEEP   Plain page  used by job (main), headless run", out)
            self.assertIn("KEEP   IRS sign in  used by this cleanup chat", out)
            self.assertIn("KEEP   Busy page  used by beta (main), open: action needed", out)
            self.assertIn("CLOSE  Done page", out)

    def test_dead_chat_does_not_hold_a_tab(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = chrome_rig(tmp)
            main = rig.home / ".claude"
            session(main, 109, "gone-9", "gone", status="busy")
            chrome_use(main, "gone-9", 1000002)
            _, out = rig.main()
            self.assertIn("CLOSE  Plain page", out)

    def test_apply_keeps_a_tab_a_chat_takes_after_the_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = chrome_rig(tmp)

            def take():  # the plan's list read; the chat names the tab before --apply reaches it
                if rig.chrome.lists == 2:
                    chrome_use(rig.home / ".claude", "bbbb-2", 1000005, text="**Action Needed** look")

            rig.chrome.on_list = take
            _, out = rig.main("--apply")
            self.assertEqual(rig.chrome.closes(), ["1000002", "1000003", "1000004"])
            self.assertIn("KEEP   Done page  used by beta (main), open: action needed", out)

    def test_apply_keeps_a_tab_that_became_the_front_tab(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = chrome_rig(tmp)

            def switch():
                if rig.chrome.lists == 2:
                    rig.chrome.windows[0][1] = "1000002"

            rig.chrome.on_list = switch
            _, out = rig.main("--apply")
            self.assertNotIn("1000002", rig.chrome.closes())
            self.assertIn("KEEP   Plain page  front tab", out)

    def test_tab_that_will_not_close_is_kept_and_its_dialog_dismissed(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = chrome_rig(tmp)
            chrome_use(rig.home / ".claude", "bbbb-2", 1000003, text="**Action Needed** sign in")  # stays active
            rig.chrome.stubborn = {"1000004"}
            _, out = rig.main("--apply")
            self.assertIn("KEEP   Busy page  will not close (switched tabs to cancel any dialog; check Chrome)", out)
            self.assertNotIn("CLOSED Busy page", out)
            self.assertEqual(len(rig.chrome.dismisses()), 1)
            script = rig.chrome.dismisses()[0]
            self.assertIn('is "1000004" then set stuckIdx', script)
            self.assertIn('is "1000003" then set prevIdx', script)  # puts that window's active tab back
            self.assertIn("2 of 5 Chrome tab(s) closed", out)

    def test_no_chrome_running(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = Rig(Path(tmp))
            for argv in ((), ("--apply",)):
                _, out = rig.main(*argv)
                self.assertIn("Chrome is not running", out)
            self.assertEqual(rig.chrome.closes(), [])

    def test_unreadable_chats_close_no_tab(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = chrome_rig(tmp, unfinished=None)
            _, out = rig.main("--apply")
            self.assertIn("KEEP   Plain page  completeness unknown", out)
            self.assertEqual(rig.chrome.closes(), [])
        with tempfile.TemporaryDirectory() as tmp:
            rig = chrome_rig(tmp)
            (rig.home / ".claude" / "sessions" / "101.json").write_text("{half")
            _, out = rig.main("--apply")
            self.assertIn("KEEP   Plain page  session file 101.json unreadable", out)
            self.assertEqual(rig.chrome.closes(), [])

    def test_two_chrome_copies_close_nothing_and_say_why(self):
        main_app = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        testing = "/x/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing --remote-debugging-port=0"
        helper = "/Applications/Google Chrome.app/Contents/Frameworks/Google Chrome Helper (Renderer).app/Contents/MacOS/Google Chrome Helper (Renderer) --type=renderer"
        with tempfile.TemporaryDirectory() as tmp:
            rig = chrome_rig(tmp)
            rig.ps[tabs.PROC_FIELDS] += proc_line(300, "??", main_app) + proc_line(301, "??", helper)
            _, out = rig.main("--apply")  # one copy plus its helper still closes
            self.assertIn("CLOSED Plain page", out)
        for argv in ((), ("--apply",)):
            with tempfile.TemporaryDirectory() as tmp:
                rig = chrome_rig(tmp)
                rig.ps[tabs.PROC_FIELDS] += proc_line(300, "??", main_app) + proc_line(302, "??", testing)
                _, out = rig.main(*argv)
                self.assertIn("closing nothing — 2 Google Chrome copies are running", out)
                self.assertNotIn("Plain page", out)
                self.assertEqual(rig.chrome.closes(), [])
                self.assertEqual(rig.chrome.lists, 0)

    def test_scripts_never_bring_chrome_forward_or_launch_it(self):
        for script in (tabs.CHROME_LIST_SCRIPT, tabs.CHROME_CLOSE_SCRIPT, tabs.CHROME_DISMISS_SCRIPT):
            self.assertTrue(script.startswith('if application "Google Chrome" is not running then return'))
            # "make new": live on Chrome 2026-12-07, `make new tab` brought Chrome to the front; set active tab
            # index and close did not.
            for word in ("activate", "set index of", "frontmost", "System Events", "quit", "make new"):
                self.assertNotIn(word, script)
        self.assertIn("(id of t as text) is", tabs.CHROME_CLOSE_SCRIPT)


def say(cdir, sid, *content, sub=False):
    """Append one message holding content blocks to a chat's (or its subagent's) transcript."""
    d = cdir / "projects" / "-Users-x"
    f = d / sid / "subagents" / "agent-1.jsonl" if sub else d / f"{sid}.jsonl"
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("a") as fh:
        fh.write("\n" + _msg(*content) + "\n")


def _text(text):
    return {"type": "text", "text": text}


class ChromeUrls(unittest.TestCase):
    """A reopened tab has a new id and an open-link tab never had one: the URL a kept chat names holds it."""

    KEPT = "KEEP   Tax page  used by beta (main), open: action needed"
    CLOSED = "CLOSE  Tax page  no open chat uses it"

    def dry_run(self, url, *content, sid="bbbb-2", sub=False):
        with tempfile.TemporaryDirectory() as tmp:
            rig = Rig(Path(tmp))
            rig.chrome.open(("w1", "1", [("1", "Front page"), ("1000222", "Tax page", url)]))
            say(rig.home / ".claude", sid, *content, sub=sub)
            return rig.main()[1]

    def test_new_tab_id_with_url_named_by_an_action_needed_chat_keeps(self):
        out = self.dry_run("https://account.example.com/",
                           _use("a", "mcp__claude-in-chrome__navigate",
                                {"tabId": 1000172, "url": "https://account.example.com/"}))
        self.assertIn(self.KEPT, out)

    def test_url_named_only_by_a_complete_chat_closes(self):
        out = self.dry_run("https://account.example.com/", _text("open https://account.example.com/"), sid="aaaa-1")
        self.assertIn(self.CLOSED, out)

    def test_url_differing_only_by_query_fragment_slash_or_host_case_keeps(self):
        out = self.dry_run("https://www.example.com/pay/?session=9#top",
                           _use("a", "Bash", {"command": "~/.local/bin/open-link 'https://WWW.Example.com/pay?x=1'"}))
        self.assertIn(self.KEPT, out)

    def test_url_named_without_www_or_with_percent_escapes_keeps(self):
        self.assertIn(self.KEPT, self.dry_run("https://www.example.com/pay", _text("open https://example.com/pay")))
        self.assertIn(self.KEPT, self.dry_run("https://example.com/pay", _text("open https://www.example.com/pay")))
        self.assertIn(self.KEPT, self.dry_run("https://example.com/a b", _text("open https://example.com/a%20b")))
        self.assertIn(self.KEPT, self.dry_run("https://example.com/%7Euser", _text("open https://example.com/~user")))

    def test_artifact_with_a_different_path_closes(self):
        out = self.dry_run("https://claude.ai/artifact/AbCd123",
                           _text("https://claude.ai/artifact/ZzZz999 and https://claude.ai/"))
        self.assertIn(self.CLOSED, out)

    def test_url_in_a_subagent_tool_result_keeps(self):
        out = self.dry_run("https://example.com/a", _res("zz", "Opened https://example.com/a\nok"), sub=True)
        self.assertIn(self.KEPT, out)

    def test_punctuation_after_a_url_in_reply_text_is_not_part_of_it(self):
        for text in ("Sign in at https://example.com/a.", "[https://example.com/a](https://example.com/a)",
                     "**https://example.com/a**", "`https://example.com/a`", "<https://example.com/a>,"):
            self.assertIn(self.KEPT, self.dry_run("https://example.com/a", _text(text)), text)

    def test_url_ending_in_punctuation_keeps(self):
        for url in ("https://example.com/Foo_(bar)", "https://example.com/_"):
            self.assertIn(self.KEPT, self.dry_run(url, _text(f"see {url}")), url)

    def test_unparsable_url_in_a_transcript_is_skipped(self):
        out = self.dry_run("https://example.com/a", _text("https://[ then https://example.com/a"))
        self.assertIn(self.KEPT, out)

    def test_list_script_returns_each_tab_url(self):
        self.assertIn("(URL of t) & fs & (title of t)", tabs.CHROME_LIST_SCRIPT)


SCRIPT = HERE / "trevskills-mac-cleanup.sh"
SKILL = HERE / "SKILL.md"
FAKE_UNFINISHED = """def tail(path):
    return {"status": "action needed"} if "Action Needed" in path.read_text() else None
"""


START = "Mon Dec  7 18:00:00 2026"


def session(cdir, pid, sid, name, status="idle", entrypoint="cli", proc_start=START, **extra):
    (cdir / "sessions").mkdir(parents=True, exist_ok=True)
    f = cdir / "sessions" / f"{pid}.json"
    f.write_text(json.dumps({"pid": pid, "sessionId": sid, "entrypoint": entrypoint, "status": status, "name": name,
                             "procStart": proc_start, **extra}))
    return f


def transcript(cdir, sid, text):
    (cdir / "projects" / "-Users-x").mkdir(parents=True, exist_ok=True)
    (cdir / "projects" / "-Users-x" / f"{sid}.jsonl").write_text(text)


def proc_line(pid, tty, command="claude", start=START):
    return f"  {pid} {tty}  {start}     {command}\n"


class FakeChrome:
    """windows front first: [window id, active tab id, [(tab id, title[, url])]]. A stubborn tab ignores close."""

    def __init__(self):
        self.windows, self.running, self.stubborn, self.scripts, self.on_list = None, False, set(), [], None
        self.lists = 0

    def open(self, *windows):
        self.running, self.windows = True, [[w, a, list(t)] for w, a, t in windows]

    def ids(self):
        return [t[0] for _, _, ts in self.windows for t in ts]

    def run(self, script):
        self.scripts.append(script)
        if "close t\n" in script:
            tid = script.split('(id of t as text) is "')[1].split('"')[0]
            if tid not in self.stubborn:
                for w in self.windows:
                    w[2] = [t for t in w[2] if t[0] != tid]
            return 0, "closed"
        if "set stuckIdx" in script:
            return 0, "dismissed"
        self.lists += 1
        if self.on_list:
            self.on_list()
        if not self.running:
            return 0, "not running"
        return 0, "".join(f"{w}\x1f{t[0]}\x1f{str(t[0] == a).lower()}\x1f{t[2] if len(t) > 2 else ''}\x1f{t[1]}\x1e"
                          for w, a, ts in self.windows for t in ts).strip()

    def closes(self):
        return [s.split('(id of t as text) is "')[1].split('"')[0] for s in self.scripts if "close t\n" in s]

    def dismisses(self):
        return [s for s in self.scripts if "set stuckIdx" in s]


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
        self.chrome, self.own_session = FakeChrome(), ""

    def run_ps(self, fields):
        return self.ps[fields]

    def run_osascript(self, script):
        if "Google Chrome" in script:
            return self.chrome.run(script)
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
                           tty_output_idle=lambda tty, now: None, write_mark=self.write_mark, sleep=lambda s: None,
                           own_session=self.own_session)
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


class FocusNoise(unittest.TestCase):
    """Ghostty writes a focus event to the selected terminal of every window (and to the next one when a tab
    closes); Claude reading it bumps the tty atime. That alone is not input."""
    NOW = 1_800_000_000.0

    def run_main(self, rig, argv, idle_of, clock=None, output_of=lambda tty, now: None):
        """tabs.main with a tty_idle that reads idle_of(tty, now), a tty_output_idle that reads output_of(tty, now)
        and a clock (default: fixed at NOW)."""
        clock = clock or (lambda: self.NOW)
        buf = io.StringIO()
        with redirect_stdout(buf):
            tabs.main(list(argv), run_ps=rig.run_ps, run_osascript=rig.run_osascript, kill=rig.kill,
                      pid_alive=rig.pid_alive, home=rig.home, tty_idle=idle_of, write_mark=rig.write_mark,
                      sleep=lambda s: None, now=clock, own_session=rig.own_session, tty_output_idle=output_of)
        return buf.getvalue()

    def rig(self, t, alpha_status_ms, beta_status_ms=None, beta_complete=False):
        rig = Rig(t)
        main = t / ".claude"
        session(main, 101, "aaaa-1", "alpha", statusUpdatedAt=alpha_status_ms)
        if beta_status_ms is not None:
            session(main, 102, "bbbb-2", "beta", statusUpdatedAt=beta_status_ms)
        if beta_complete:
            transcript(main, "bbbb-2", "**Complete** done too")
        return rig

    def test_same_second_bump_on_two_ttys_uses_session_idle(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = self.rig(Path(tmp), (self.NOW - 2400) * 1000)
            idles = {"ttys002": 0.3, "ttys004": 0.5}  # both windows' terminals bumped in the same second
            out = self.run_main(rig, (), lambda tty, now: idles.get(tty))
            self.assertIn("CLOSE  alpha (main)  complete, idle 40 min", out)
            self.assertNotIn("input 0 min ago", out)

    def test_apply_close_does_not_make_next_tab_look_busy(self):
        with tempfile.TemporaryDirectory() as tmp:
            hour_ago = (self.NOW - 3600) * 1000
            rig = self.rig(Path(tmp), hour_ago, hour_ago, beta_complete=True)
            clock = [self.NOW]
            atime = {"ttys002": self.NOW - 3600, "ttys004": self.NOW - 3600}

            def tick():
                clock[0] += 1.0  # each read of the clock moves it a second on
                return clock[0]

            run = rig.run_osascript

            def run_osascript(script):
                rc, out = run(script)
                if "close t" in script and "Google Chrome" not in script:
                    atime["ttys004"] = clock[0] + 0.5  # closing alpha's tab focuses beta's terminal
                return rc, out
            rig.run_osascript = run_osascript
            out = self.run_main(rig, ("--apply",), lambda tty, now: now - atime[tty], clock=tick)
            self.assertIn("CLOSED alpha (main)", out)
            self.assertIn("CLOSED beta (main)", out)
            self.assertEqual(rig.kills, [(101, signal.SIGTERM), (102, signal.SIGTERM)])
            self.assertIn("2 of 2 chat tab(s) closed", out)

    def test_lone_recent_bump_still_keeps(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = self.rig(Path(tmp), (self.NOW - 3600) * 1000)
            idles = {"ttys002": 120.0, "ttys004": 3600.0}  # only alpha's tty: Trevor typed there
            out = self.run_main(rig, (), lambda tty, now: idles.get(tty))
            self.assertIn("KEEP   alpha (main)  input 2 min ago", out)
        chat = {**IDLE, "statusUpdatedAt": (self.NOW - 3600) * 1000}
        self.assertEqual(tabs.input_idle(chat, 120.0, [3600.0, 3599.5], [], self.NOW), 120.0)

    def test_noise_with_recent_or_missing_status_time_keeps(self):
        recent = {**IDLE, "statusUpdatedAt": (self.NOW - 300) * 1000}
        idle = tabs.input_idle(recent, 0.3, [0.8], [], self.NOW)
        self.assertEqual(idle, 300.0)
        self.assertEqual(tabs.decide(recent, None, "ttys001", idle, None), ("KEEP", "input 5 min ago"))
        for bad in (None, "1800000000000", True, (self.NOW + 60) * 1000, float("nan")):
            chat = {**IDLE, "statusUpdatedAt": bad}
            idle = tabs.input_idle(chat, 0.3, [0.8], [], self.NOW)
            self.assertIsNone(idle, bad)
            self.assertEqual(tabs.decide(chat, None, "ttys001", idle, None), ("KEEP", "input time unknown"))
        self.assertIsNone(tabs.input_idle(dict(IDLE), 0.3, [0.8], [], self.NOW))
        # a close 10 s ago and a bump 7 s ago: inside the close window, so noise
        self.assertIsNone(tabs.input_idle(dict(IDLE), 7.0, [], [10.0], self.NOW))
        # a bump 30 s after the close (Trevor typed): not noise
        self.assertEqual(tabs.input_idle(dict(IDLE), 10.0, [], [40.0], self.NOW), 10.0)

    def test_old_shared_atime_is_used_unchanged(self):
        recent = {**IDLE, "statusUpdatedAt": (self.NOW - 60) * 1000}
        self.assertEqual(tabs.input_idle(recent, 3600.0, [3600.0, 3600.0], [3600.5], self.NOW), 3600.0)
        self.assertEqual(tabs.input_idle(recent, float(tabs.IDLE_S), [float(tabs.IDLE_S)], [], self.NOW), 600.0)
        self.assertIsNone(tabs.input_idle(recent, None, [0.1], [], self.NOW))

    def test_read_session_returns_status_updated_at(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = session(Path(tmp), 101, "aaaa-1", "alpha", statusUpdatedAt=1765700000123)
            self.assertEqual(tabs.read_session(f)["statusUpdatedAt"], 1765700000123)
            g = session(Path(tmp), 102, "bbbb-2", "beta")
            self.assertIsNone(tabs.read_session(g)["statusUpdatedAt"])

    def test_skill_md_says_focus_event_is_not_input(self):
        self.assertIn("it had no input for 10 minutes (a Ghostty focus event alone is not input)", SKILL.read_text())
        self.assertIn("untouched for 10+ minutes (a Ghostty focus event alone is not input)",
                      " ".join((HERE / "tabs.py").read_text().split()))


class DraftInput(unittest.TestCase):
    """A draft typed but not sent never reaches statusUpdatedAt; Claude echoing each key writes the tty, which moves
    its mtime, and a later focus event moves only the atime."""
    NOW = FocusNoise.NOW
    run_main, rig = FocusNoise.run_main, FocusNoise.rig
    NOISE = {"ttys002": 0.3, "ttys004": 0.5}  # a shared focus event on both windows' terminals

    def test_draft_typed_before_focus_event_keeps(self):
        with tempfile.TemporaryDirectory() as tmp:
            rig = self.rig(Path(tmp), (self.NOW - 3600) * 1000)
            out = self.run_main(rig, (), lambda tty, now: self.NOISE.get(tty),
                                output_of=lambda tty, now: {"ttys002": 180.0}.get(tty))
            self.assertIn("KEEP   alpha (main)  input 3 min ago", out)
            self.assertNotIn("CLOSE  alpha", out)
        chat = {**IDLE, "statusUpdatedAt": (self.NOW - 3600) * 1000}
        self.assertEqual(tabs.input_idle(chat, 0.3, [0.5], [], self.NOW, 180.0), 180.0)

    def test_output_after_focus_event_is_not_input(self):
        chat = {**IDLE, "statusUpdatedAt": (self.NOW - 2400) * 1000}
        for out_idle in (1.5, 2.0):  # written at or after the atime bump: Claude answering the focus event
            self.assertEqual(tabs.input_idle(chat, 2.0, [2.4], [], self.NOW, out_idle), 2400.0, out_idle)
        with tempfile.TemporaryDirectory() as tmp:
            rig = self.rig(Path(tmp), (self.NOW - 2400) * 1000)
            out = self.run_main(rig, (), lambda tty, now: {"ttys002": 2.0, "ttys004": 2.4}.get(tty),
                                output_of=lambda tty, now: 1.5)
            self.assertIn("CLOSE  alpha (main)  complete, idle 40 min", out)

    def test_old_missing_or_unused_output_time_changes_nothing(self):
        chat = {**IDLE, "statusUpdatedAt": (self.NOW - 2400) * 1000}
        self.assertEqual(tabs.input_idle(chat, 0.3, [0.5], [], self.NOW, 3000.0), 2400.0)
        self.assertEqual(tabs.input_idle(chat, 0.3, [0.5], [], self.NOW, None), 2400.0)
        self.assertIsNone(tabs.input_idle(dict(IDLE), 0.3, [0.5], [], self.NOW, 180.0))
        self.assertEqual(tabs.decide(dict(IDLE), None, "ttys001", None, None), ("KEEP", "input time unknown"))
        self.assertEqual(tabs.input_idle(chat, 120.0, [3600.0], [], self.NOW, 30.0), 120.0)
        with tempfile.TemporaryDirectory() as tmp:
            rig = self.rig(Path(tmp), None)
            out = self.run_main(rig, (), lambda tty, now: self.NOISE.get(tty), output_of=lambda tty, now: 180.0)
            self.assertIn("KEEP   alpha (main)  input time unknown", out)

    def test_apply_recheck_keeps_a_draft_typed_after_the_plan(self):
        hour_ago = (self.NOW - 3600) * 1000
        with tempfile.TemporaryDirectory() as tmp:
            rig = self.rig(Path(tmp), hour_ago)
            out = self.run_main(rig, ("--apply",), lambda tty, now: self.NOISE.get(tty),
                                output_of=lambda tty, now: 180.0)
            self.assertIn("KEEP   alpha (main)  input 3 min ago", out)
            self.assertEqual((rig.kills, rig.closes()), ([], []))
        with tempfile.TemporaryDirectory() as tmp:
            rig = self.rig(Path(tmp), hour_ago)
            reads = []

            def output_of(tty, now):
                if tty != "ttys002":
                    return None
                reads.append(now)
                return 3600.0 if len(reads) == 1 else 60.0  # Trevor typed between the plan and the close

            out = self.run_main(rig, ("--apply",), lambda tty, now: self.NOISE.get(tty), output_of=output_of)
            self.assertIn("KEEP   alpha (main)  input 1 min ago", out)
            self.assertEqual((rig.kills, rig.closes(), rig.marks), ([], [], []))
            self.assertEqual(len(reads), 2)

    @unittest.skipUnless(sys.platform == "darwin", "needs macOS /dev/ttysNNN names; Linux ptys are /dev/pts/N")
    def test_write_mark_restores_tty_mtime(self):
        master, slave = pty.openpty()
        try:
            name = os.path.basename(os.ttyname(slave))
            st = os.stat(slave)
            old = time.time() - 3600
            os.utime(f"/dev/{name}", (st.st_atime, old))
            tabs._write_mark(name, "mark")
            self.assertIn(b"\033]2;mark\007", os.read(master, 1024))
            self.assertAlmostEqual(os.stat(f"/dev/{name}").st_mtime, old, delta=1.0)
            with mock.patch.object(tabs.os, "utime", side_effect=OSError("denied")):
                tabs._write_mark(name, "mark2")
            self.assertIn(b"\033]2;mark2\007", os.read(master, 1024))
        finally:
            os.close(master)
            os.close(slave)

    @unittest.skipUnless(sys.platform == "darwin", "needs macOS /dev/ttysNNN names; Linux ptys are /dev/pts/N")
    def test_tty_output_idle_reads_mtime_or_none(self):
        master, slave = pty.openpty()
        try:
            name = os.path.basename(os.ttyname(slave))
            now = time.time()
            os.utime(f"/dev/{name}", (now - 5, now - 1234))
            self.assertAlmostEqual(tabs._tty_output_idle(name, now), 1234.0, delta=0.01)
        finally:
            os.close(master)
            os.close(slave)
        self.assertIsNone(tabs._tty_output_idle("ttys-no-such-tty-221", now))


class Wiring(unittest.TestCase):
    def test_script_dispatches_tabs(self):
        src = SCRIPT.read_text()
        self.assertIn('  tabs)        /usr/bin/python3 "$(dirname "$0")/tabs.py" "$@" ;;', src)
        self.assertIn("| report | worktrees | transcripts | tabs\"", src)
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "osascript"
            fake.write_text("#!/bin/sh\necho 'not running'\n")
            fake.chmod(0o755)
            env = dict(os.environ, HOME=tmp, PATH=f"{tmp}{os.pathsep}{os.environ['PATH']}")
            r = subprocess.run(["bash", str(SCRIPT), "tabs"], env=env,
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
        self.assertIn("Every Chrome tab closes except the active tab of the front Chrome window", step)
        self.assertIn("and closes nothing.\n   Every Chrome tab closes", step)  # its own line
        self.assertNotIn("\\n", step)
        self.assertIn("selects another tab in its window to cancel any Leave site dialog", step)
        self.assertIn("saved tab group chips", step)
        self.assertNotIn("Chrome tabs are not covered yet", doc)
        self.assertIn("Chrome tabs closed", step4)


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
