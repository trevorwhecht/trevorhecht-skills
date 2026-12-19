#!/usr/bin/env python3
"""Close the Ghostty tabs of finished Claude chats (both accounts) and spare Chrome tabs. Dry run by default.

usage: trevskills-mac-cleanup.sh tabs [--apply]

A chat closes only when it is idle, complete (tail() in trevskills-unfinished/open_chats.py says so, or no prompt
yet), not this cleanup chat, untouched for 10+ minutes (a Ghostty focus event alone is not input) and not Ghostty's
front terminal. --apply re-checks each one, finds its terminal by a one-off OSC 2 title mark, SIGTERMs Claude, waits for
it to exit, then closes the terminal. It never quits or force quits Ghostty.

Claude turns on focus reporting, so Ghostty writes a focus event to the selected terminal of every window when the app
gains or loses focus, and to the next one when a tab closes; Claude reading it bumps the tty atime. A recent atime that
another tty shares to the second, or that falls just after a close in this run, is such an event: the chat's input time
then comes from its session file's statusUpdatedAt (no prompt was submitted since an idle chat last changed status).
A draft typed but not sent is kept too: Claude echoes each key, which moves only the tty mtime, so output written before
the focus event counts as input (output after it is Claude answering the event), and the title mark restores the mtime.

Chrome: every tab closes except the active tab of the front window and any tab this cleanup chat or a live chat that is
not finished uses: a claude-in-chrome call or result names its tab id, or an https URL anywhere in the transcript has its
host and path (a reopened tab gets a new id; a tab opened with open-link never had one). It never activates, launches or
quits Chrome. When more than one Google Chrome copy is running (an automation or test browser), it closes nothing and
says why: the tabs it can read may belong to the wrong copy.
"""
import calendar, importlib.util, json, math, os, re, shutil, signal, subprocess, sys, time, uuid
from pathlib import Path
from urllib.parse import unquote, urlsplit

SCRUM_PORT = 8765     # serve.py --port default: the scrum dashboard tab Trevor keeps open
IDLE_S = 600        # tty untouched this long before a chat may close
FOCUS_SAME_S = 1.0    # another tty bumped this close in time: a Ghostty focus event, not input
CLOSE_FOCUS_S = 5.0   # a bump up to this long after a close in this run: the next tab getting focus
EXIT_WAIT_S = 10      # how long Claude gets to exit after SIGTERM
POLL_S = 0.2
TTY_RE = re.compile(r"^ttys\d+$")
PROC_FIELDS = "pid=,tty=,lstart=,command="  # lstart is always 5 words ("Mon Dec  7 18:42:49 2026") under LC_ALL=C
LSTART = "%a %b %d %H:%M:%S %Y"
CHROME_TOOL = "mcp__claude-in-chrome__"
# "tabId": 5, tabId 5, Tab ID: 5, tab 5. Matching too much only keeps a tab; tabGroupId does not match.
TAB_ID_RE = re.compile(r"""tab(?:[ _]?id)?["']?\s*[:=#]?\s*["']?(\d+)""", re.I)
# Stops at whitespace, quotes, a JSON escape's backslash and markdown's brackets and backticks.
URL_RE = re.compile(r"""https://[^\s"'<>`|\\\[\]]+""", re.I)
# A browser's main process: its executable is Google Chrome (or Chrome for Testing) and it has no --type= (helpers do).
CHROME_MAIN_RE = re.compile(r"/Contents/MacOS/Google Chrome(?: for Testing)?(?= |$)")
CLOSE_TRIES = 15      # POLL_S apart: how long a tab gets to disappear after close

# Every AppleScript string lives here, so the live check on a Mac with Ghostty can fix names in one place.
# The `is running` test sits outside the tell block, so the query never launches Ghostty.
FRONT_SCRIPT = '''if application "Ghostty" is not running then return ""
tell application "Ghostty"
  set t to focused terminal of selected tab of front window
  set out to (id of t as text)
  try
    set out to out & tab & (tty of t as text)
  end try
  return out
end tell'''
FIND_SCRIPT = '''if application "Ghostty" is not running then return ""
tell application "Ghostty"
  repeat with t in terminals
    if (name of t as text) is "{mark}" then return (id of t as text)
  end repeat
end tell
return ""'''
NAMES_SCRIPT = '''if application "Ghostty" is not running then return ""
set fs to character id 31
set rs to character id 30
set out to ""
tell application "Ghostty"
  repeat with t in terminals
    set out to out & (id of t as text) & fs & (name of t as text) & rs
  end repeat
end tell
return out'''
CLOSE_SCRIPT = '''tell application "Ghostty"
  repeat with t in terminals
    if (id of t as text) is "{tid}" then
      close t
      return "closed"
    end if
  end repeat
end tell
error "terminal {tid} not found"'''

# `tab` means Chrome's tab class inside its tell block, so the separators are made outside it.
CHROME_LIST_SCRIPT = '''if application "Google Chrome" is not running then return "not running"
set fs to character id 31
set rs to character id 30
set out to ""
tell application "Google Chrome"
  repeat with w in windows
    set activeId to (id of active tab of w as text)
    repeat with t in tabs of w
      set isActive to ((id of t as text) is activeId)
      set out to out & (id of w as text) & fs & (id of t as text) & fs & (isActive as text) & fs & (URL of t) & fs & (title of t) & rs
    end repeat
  end repeat
end tell
return out'''
CHROME_CLOSE_SCRIPT = '''if application "Google Chrome" is not running then return ""
tell application "Google Chrome"
  repeat with w in windows
    repeat with t in tabs of w
      if (id of t as text) is "{tid}" then
        close t
        return "closed"
      end if
    end repeat
  end repeat
end tell
return ""'''
# Chrome cancels a tab's Leave site dialog ("stay") when another tab of that window is selected. A window's only
# tab is left alone: a spare tab would take `make new tab`, which brings Chrome to the front (live, 2026-12-07).
CHROME_DISMISS_SCRIPT = '''if application "Google Chrome" is not running then return ""
tell application "Google Chrome"
  repeat with w in windows
    set stuckIdx to 0
    set prevIdx to 0
    set n to count of tabs of w
    repeat with i from 1 to n
      if (id of tab i of w as text) is "{tid}" then set stuckIdx to i
      if (id of tab i of w as text) is "{active}" then set prevIdx to i
    end repeat
    if stuckIdx > 0 then
      if n is 1 then return "alone"
      set active tab index of w to stuckIdx
      if prevIdx is 0 or prevIdx is stuckIdx then
        set active tab index of w to (stuckIdx mod n) + 1
        if prevIdx is stuckIdx then set active tab index of w to stuckIdx
      else
        set active tab index of w to prevIdx
      end if
      return "dismissed"
    end if
  end repeat
end tell
return ""'''


def open_reason(chat, tail_result):
    """Why the chat is not finished (busy, waiting, or its last reply left something open), or None."""
    status = chat.get("status")
    if status != "idle":
        return status if status in ("busy", "waiting") else f"status {status or 'unknown'}"
    if tail_result is not None:
        return f"open: {tail_result.get('status') or 'not complete'}"
    return None


def decide_tab(tab, needed, unknown):
    """("CLOSE"|"KEEP", reason) for a Chrome tab. needed is {tab id or url_key: reason}; unknown is why chats can't be read."""
    if tab["front"]:
        return "KEEP", "front tab"
    if unknown:
        return "KEEP", unknown
    u = urlsplit(tab.get("url", ""))
    if u.hostname in ("localhost", "127.0.0.1") and u.port == SCRUM_PORT:
        return "KEEP", "scrum dashboard"
    for key in (tab["id"], url_key(tab.get("url", ""))):
        if key in needed:
            return "KEEP", needed[key]
    return "CLOSE", "no open chat uses it"


def decide(chat, tail_result, own_tty, tty_idle_s, front_tty):
    """("CLOSE"|"KEEP", reason). KEEP names the first check that failed."""
    unfinished = open_reason(chat, tail_result)
    if unfinished:
        return "KEEP", unfinished
    tty = chat.get("tty")
    if not own_tty:
        return "KEEP", "own tty unknown"
    if tty == own_tty:
        return "KEEP", "this cleanup chat"
    if tty_idle_s is None:
        return "KEEP", "input time unknown"
    if tty_idle_s < IDLE_S:
        return "KEEP", f"input {int(tty_idle_s // 60)} min ago"
    if front_tty and tty == front_tty:
        return "KEEP", "front terminal"
    return "CLOSE", f"complete, idle {int(tty_idle_s // 60)} min"


def input_idle(chat, tty_idle_s, other_idles, close_ages, now, output_idle_s=None):
    """Seconds since the chat's last input. tty_idle_s as it is, unless it is recent and looks like a Ghostty focus
    event: another tty's idle time (other_idles) within FOCUS_SAME_S of it, or within CLOSE_FOCUS_S after a close
    made in this run (close_ages: seconds since each). Then now - statusUpdatedAt, or None when that is unusable;
    tty output older than the event (output_idle_s, from the mtime) is a draft's keystroke echo and counts if newer."""
    if tty_idle_s is None or tty_idle_s >= IDLE_S:
        return tty_idle_s
    noise = any(abs(o - tty_idle_s) <= FOCUS_SAME_S for o in other_idles) or \
        any(c - CLOSE_FOCUS_S <= tty_idle_s <= c + 1 for c in close_ages)
    if not noise:
        return tty_idle_s
    at = chat.get("statusUpdatedAt")  # epoch ms
    if not isinstance(at, (int, float)) or isinstance(at, bool) or not math.isfinite(at):
        return None
    idle = now - at / 1000
    if idle < 0:
        return None
    if output_idle_s is not None and output_idle_s > tty_idle_s:
        return min(idle, output_idle_s)
    return idle


def chat_idle(chat, tty, ps_out, tty_idle, closed_at, now, tty_output_idle):
    """input_idle for chat on tty, reading every other ttys* tty in ps_out (`ps -axo pid=,tty=,...`) at one moment."""
    t = now()
    others = {p[1] for p in _ps_rows(ps_out) if len(p) >= 2 and TTY_RE.match(p[1]) and p[1] != tty}
    other_idles = [i for i in (tty_idle(o, t) for o in sorted(others)) if i is not None]
    return input_idle(chat, tty_idle(tty, t), other_idles, [t - c for c in closed_at], t, tty_output_idle(tty, t))


def _ps_rows(ps_out):
    for line in ps_out.splitlines():
        parts = line.split()
        if parts and parts[0].isdigit():
            yield parts


def find_chats(config_dirs, ps_out, headless=False):
    """Live interactive (cli) chats: session files whose pid runs on a ttys* tty. ps_out is `ps -axo pid=,tty=`.
    headless=True returns every live chat, whatever its entrypoint or tty."""
    ttys = {int(p[0]): p[1] for p in _ps_rows(ps_out) if len(p) >= 2 and (headless or TTY_RE.match(p[1]))}
    chats = []
    for account, cdir in config_dirs:
        for f in sorted(Path(cdir).glob("sessions/*.json")):
            chat = read_session(f)
            if not chat or chat["pid"] not in ttys or not (headless or chat["entrypoint"] == "cli"):
                continue
            hits = sorted(Path(cdir).glob(f"projects/*/{chat['sessionId']}.jsonl")) if chat["sessionId"] else []
            chat.update(tty=ttys[chat["pid"]], account=account, transcript=hits[0] if hits else None, file=f)
            chats.append(chat)
    return chats


def read_session(f):
    """The fields tabs.py uses from one sessions/*.json, or None when it does not parse."""
    try:
        d = json.loads(Path(f).read_text())
        pid = int(d["pid"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not isinstance(d, dict):
        return None
    return {"pid": pid, "sessionId": str(d.get("sessionId") or ""), "entrypoint": d.get("entrypoint"),
            "status": d.get("status"), "name": d.get("name") or "", "procStart": d.get("procStart"),
            "startedAt": d.get("startedAt"), "statusUpdatedAt": d.get("statusUpdatedAt")}


def _struct(lstart):
    try:
        return time.strptime(" ".join(str(lstart).split()), LSTART)
    except ValueError:
        return None


def _epoch(lstart):
    """ps lstart is local time."""
    st = _struct(lstart)
    return time.mktime(st) if st else None


def procs(ps_out):
    """{pid: (tty, start epoch or None, command)} from `ps -axo pid=,tty=,lstart=,command=`."""
    return {int(p[0]): (p[1], _epoch(" ".join(p[2:7])), " ".join(p[7:])) for p in _ps_rows(ps_out) if len(p) >= 8}


def is_claude(command):
    """True when the command line is Claude Code: the claude binary, or node/bun running its cli."""
    words = command.split()
    if not words:
        return False
    exe = os.path.basename(words[0]).lstrip("-")
    if exe == "claude":
        return True
    return exe in ("node", "bun") and any("claude" in w for w in words[1:3])


def proc_check(chat, ps_out):
    """None when chat's pid is still that Claude chat on its tty, else why not (a dead chat's pid can be reused)."""
    p = procs(ps_out).get(chat["pid"])
    if not p or p[0] != chat["tty"]:
        return "process gone"
    _, start, command = p
    if not is_claude(command):
        return "not claude"
    if start is None:
        return None
    started = chat.get("startedAt")  # epoch ms, written just after Claude starts
    if isinstance(started, (int, float)) and not isinstance(started, bool):
        return "pid reused" if start > started / 1000 + 5 else None  # a process can't start after its own session
    if chat.get("procStart"):  # seen in UTC on this Mac; accept either reading, since the zone isn't recorded
        st = _struct(chat["procStart"])
        if st and min(abs(start - calendar.timegm(st)), abs(start - time.mktime(st))) > 1:
            return "pid reused"
    return None


def own_tty(ps_out, pid):
    """The first ttys* tty up the parent chain of pid. ps_out is `ps -axo pid=,ppid=,tty=`."""
    rows = {int(p[0]): (int(p[1]), p[2] if len(p) > 2 else "??") for p in _ps_rows(ps_out) if len(p) >= 2 and p[1].isdigit()}
    seen = set()
    while pid in rows and pid not in seen:
        seen.add(pid)
        ppid, tty = rows[pid]
        if TTY_RE.match(tty):
            return tty
        pid = ppid
    return None


def load_tail(home):
    """(tail, "") from trevskills-unfinished/open_chats.py, loaded by path; (None, reason) when it can't load."""
    path = Path(home) / ".claude" / "skills" / "trevskills-unfinished" / "open_chats.py"
    if not path.is_file():
        return None, f"{path} not found"
    try:
        spec = importlib.util.spec_from_file_location("open_chats", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.tail, ""
    except (Exception, SystemExit) as e:  # noqa: BLE001 - any import failure means close nothing
        return None, f"importing {path.name} failed: {type(e).__name__}: {e}"


def _run_ps(fields):
    env = dict(os.environ, LC_ALL="C")  # English day and month names in lstart
    return subprocess.run(["ps", "-axo", fields], capture_output=True, text=True, env=env).stdout


def _run_osascript(script):
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    return r.returncode, r.stdout.strip()


def _pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _tty_idle(tty, now):
    try:
        return now - os.stat(f"/dev/{tty}").st_atime
    except OSError:
        return None


def _tty_output_idle(tty, now):
    try:
        return now - os.stat(f"/dev/{tty}").st_mtime
    except OSError:
        return None


def _write_mark(tty, mark):
    """Write the OSC 2 title mark, then put the tty mtime back so the write does not look like a keystroke echo."""
    path = f"/dev/{tty}"
    try:
        before = os.stat(path)
    except OSError:
        before = None
    with open(path, "w") as f:
        f.write(f"\033]2;{mark}\007")
    if before is not None:
        try:
            os.utime(path, (os.stat(path).st_atime, before.st_mtime))
        except OSError:
            pass


def _tail_of(tail, chat):
    """tail()'s verdict for the chat's transcript: None = complete or no prompt yet; raises on an unreadable file."""
    t = chat.get("transcript")
    return tail(Path(t)) if t and Path(t).is_file() else None


def _front(run_osascript):
    """(terminal id, tty) of Ghostty's front window's focused terminal; (None, None) when not running or it fails."""
    try:
        rc, out = run_osascript(FRONT_SCRIPT)
    except Exception:  # noqa: BLE001
        return None, None
    if rc != 0 or not out:
        return None, None
    tid, _, tty = out.partition("\t")
    return tid.strip() or None, (tty.strip() if TTY_RE.match(tty.strip()) else None)


def mark_terminal(tty, run_osascript, write_mark, sleep):
    """(terminal id, "") of the Ghostty terminal on tty, found by a one-off title mark; (None, why) when it fails."""
    mark = f"mac-cleanup-close-{uuid.uuid4().hex[:12]}"
    try:
        write_mark(tty, mark)
    except OSError as e:
        return None, f"title mark failed: {e.strerror or e}"
    for _ in range(3):  # Ghostty applies the title asynchronously
        try:
            rc, out = run_osascript(FIND_SCRIPT.format(mark=mark))
        except Exception:  # noqa: BLE001
            rc, out = 1, ""
        if rc == 0 and out:
            return out.strip(), ""
        sleep(POLL_S)
    return None, "terminal not found"


def front_by_id(tty, front_id, run_osascript, write_mark, sleep):
    """Why a chat Ghostty gave no front tty for must still be kept, or None. Puts the terminal's title back."""
    try:
        rc, out = run_osascript(NAMES_SCRIPT)
    except Exception:  # noqa: BLE001
        rc, out = 1, ""
    names = dict(r.split("\x1f", 1) for r in out.split("\x1e") if "\x1f" in r) if rc == 0 else {}
    tid, why = mark_terminal(tty, run_osascript, write_mark, sleep)
    try:  # an empty title gives the terminal its default one back; control characters never reach the tty
        write_mark(tty, re.sub(r"[\x00-\x1f\x7f-\x9f]", "", names.get(tid, "")))
    except OSError:
        pass
    if not tid:
        return why
    return "front terminal" if tid == front_id else None


def url_key(url):
    """Lowercase host without a leading www. + percent-decoded path, without query, fragment or trailing slash; None when there is no host."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    host = parts.netloc.lower()
    host = host[4:] if host.startswith("www.") else host
    return host + unquote(parts.path).rstrip("/") if parts.netloc else None


def tab_ids(path):
    """What one transcript names: tab ids (as text) from claude-in-chrome calls and their results, and the url_key
    of every https URL anywhere in it."""
    ids, calls = set(), set()
    with open(path, errors="replace") as f:
        for line in f:
            for url in URL_RE.findall(line):  # as written, and without sentence or markdown punctuation after it
                ids.update(filter(None, (url_key(url), url_key(url.rstrip(".,;:!?)}*_~")))))
            if CHROME_TOOL not in line and '"tool_result"' not in line:
                continue
            try:
                content = json.loads(line)["message"]["content"]
            except (ValueError, KeyError, TypeError):
                continue
            for x in content if isinstance(content, list) else []:
                if not isinstance(x, dict):
                    continue
                if x.get("type") == "tool_use" and str(x.get("name")).startswith(CHROME_TOOL):
                    calls.add(x.get("id"))
                    ids.update(TAB_ID_RE.findall(json.dumps(x.get("input"))))
                elif x.get("type") == "tool_result" and x.get("tool_use_id") in calls:
                    body = x.get("content")
                    for part in body if isinstance(body, list) else [body]:
                        text = part.get("text") if isinstance(part, dict) else part
                        ids.update(TAB_ID_RE.findall(str(text or "")))
    return ids


def needed_tabs(config_dirs, ps_out, tail, me, own_session):
    """({tab id: why it stays}, None), or ({}, reason) when the open chats can't be read, so no tab may close."""
    if tail is None:
        return {}, "completeness unknown"
    live = procs(ps_out)
    if not live:
        return {}, "process list unavailable"
    for _, cdir in config_dirs:
        for f in Path(cdir).glob("sessions/*.json"):
            if f.stem.isdigit() and int(f.stem) in live and read_session(f) is None:
                return {}, f"session file {f.name} unreadable"

    holders = [(cdir, own_session, "used by this cleanup chat") for _, cdir in config_dirs if own_session]
    for chat in find_chats(config_dirs, ps_out, headless=True):
        if proc_check(chat, ps_out) == "pid reused":
            continue
        try:
            why = open_reason(chat, _tail_of(tail, chat))
        except Exception as e:  # noqa: BLE001 - an unreadable transcript keeps its tabs
            why = f"transcript unreadable: {type(e).__name__}"
        if me and chat["tty"] == me:
            why = "this cleanup chat"
        elif chat["entrypoint"] != "cli":  # tail() can't judge a headless run: it is working until it exits
            why = "headless run"
        if why:
            label = "this cleanup chat" if why == "this cleanup chat" else f"{_label(chat)}, {why}"
            holders.append((chat["file"].parent.parent, chat["sessionId"], f"used by {label}"))

    needed = {}
    for cdir, sid, reason in holders:
        if not sid:
            continue
        projects = Path(cdir) / "projects"
        for f in [*projects.glob(f"*/{sid}.jsonl"), *projects.glob(f"*/{sid}/subagents/**/*.jsonl")]:
            try:
                for tid in tab_ids(f):
                    needed.setdefault(tid, reason)
            except OSError as e:
                return {}, f"transcript unreadable: {type(e).__name__}"
    return needed, None


def chrome_tabs(run_osascript):
    """(tabs front window first, "") or (None, why there is nothing to list)."""
    try:
        rc, out = run_osascript(CHROME_LIST_SCRIPT)
    except Exception:  # noqa: BLE001
        rc, out = 1, ""
    if rc != 0:
        return None, "closing nothing — Chrome's tabs could not be read"
    if out == "not running":
        return None, "Chrome is not running"
    found = []
    for record in out.split("\x1e"):
        parts = record.split("\x1f", 4)
        if len(parts) < 3:
            continue
        front = parts[2] == "true" and parts[0] == out.split("\x1f", 1)[0]
        found.append({"window": parts[0], "id": parts[1], "active": parts[2] == "true", "front": front,
                      "url": parts[3] if len(parts) > 3 else "",
                      "title": " ".join(parts[4].split()) if len(parts) > 4 else ""})
    return found, ""


def close_tab(tab, need, run_osascript, sleep):
    """(True, "") when the tab closed, else (False, why it was kept). need() re-reads the open chats."""
    needed, unknown = need()
    now_open, why = chrome_tabs(run_osascript)  # read last: the front tab may have changed
    if now_open is None:
        return False, why
    fresh = next((t for t in now_open if t["id"] == tab["id"]), None)
    if not fresh:
        return False, "already gone"
    v, reason = decide_tab(fresh, needed, unknown)
    if v != "CLOSE":
        return False, reason
    active = next((t["id"] for t in now_open if t["window"] == fresh["window"] and t["active"]), "")
    try:
        run_osascript(CHROME_CLOSE_SCRIPT.format(tid=tab["id"]))
        for _ in range(CLOSE_TRIES):
            left, _ = chrome_tabs(run_osascript)
            if left is not None and all(t["id"] != tab["id"] for t in left):
                return True, ""
            sleep(POLL_S)
        rc, out = run_osascript(CHROME_DISMISS_SCRIPT.format(tid=tab["id"], active=active))
    except Exception:  # noqa: BLE001
        rc, out = 1, ""
    if rc == 0 and out == "dismissed":
        return False, "will not close (switched tabs to cancel any dialog; check Chrome)"
    return False, "will not close (check Chrome for a dialog)"


def chrome_copies(ps_out):
    """How many Google Chrome browser copies run: main processes only, never their helpers."""
    n = 0
    for parts in _ps_rows(ps_out):
        cmd = " ".join(parts[7:])  # pid tty then lstart's 5 words
        n += bool(CHROME_MAIN_RE.search(cmd)) and " --type=" not in cmd
    return n


def chrome_step(apply, need, run_osascript, sleep, run_ps):
    print("\n   Chrome tabs")
    copies = chrome_copies(run_ps(PROC_FIELDS))
    if copies > 1:
        print(f"   closing nothing — {copies} Google Chrome copies are running (automation or test browser), "
              "so these tabs may be from the wrong copy")
        return
    found, why = chrome_tabs(run_osascript)
    if found is None:
        print(f"   {why}")
        return
    needed, unknown = need()
    plan = [(tab, *decide_tab(tab, needed, unknown)) for tab in found]
    for tab, v, reason in plan:
        print(f"   {v:<5}  {tab['title'] or tab['id']}  {reason}")
    if not apply:
        print(f"\n   {sum(v == 'CLOSE' for _, v, _ in plan)} of {len(plan)} Chrome tab(s) would close")
        return
    closed = 0
    for tab, v, _ in plan:
        if v != "CLOSE":
            continue
        ok, reason = close_tab(tab, need, run_osascript, sleep)
        closed += ok
        title = tab["title"] or tab["id"]
        print(f"   CLOSED {title}" if ok else f"   KEEP   {title}  {reason}")
    print(f"\n   {closed} of {len(plan)} Chrome tab(s) closed")


def _label(chat):
    return f"{chat['name'] or chat['sessionId'][:8] or chat['pid']} ({chat['account']})"


def main(argv=None, run_ps=_run_ps, run_osascript=_run_osascript, kill=os.kill, pid_alive=_pid_alive,
         home=None, tty_idle=_tty_idle, write_mark=_write_mark, sleep=time.sleep, now=time.time, own_session=None,
         tty_output_idle=_tty_output_idle):
    argv = sys.argv[1:] if argv is None else argv
    apply = "--apply" in argv
    home = Path(home or Path.home())
    config_dirs = [("main", home / ".claude"), ("owa", home / ".claude-owa")]
    own_session = os.environ.get("CLAUDE_CODE_SESSION_ID", "") if own_session is None else own_session

    ps_out = run_ps(PROC_FIELDS)
    chats = find_chats(config_dirs, ps_out)
    me = own_tty(run_ps("pid=,ppid=,tty="), os.getpid())
    front_id, front_tty = _front(run_osascript)
    tail, why = load_tail(home)

    print(">>> APPLY — closing finished chat tabs and spare Chrome tabs" if apply else ">>> DRY RUN — nothing will be closed (add --apply)")
    if tail is None:
        print(f"tabs: closing nothing — {why}")

    closed_at = []  # when each close in this run happened: the next tab in that window gets a focus event

    def verdict(chat):
        if tail is None:
            return "KEEP", "completeness unknown"
        bad = proc_check(chat, ps_out)
        if bad:
            return "KEEP", bad
        try:
            t = _tail_of(tail, chat)
        except Exception as e:  # noqa: BLE001 - an unreadable transcript keeps the tab
            return "KEEP", f"transcript unreadable: {type(e).__name__}"
        idle = chat_idle(chat, chat["tty"], ps_out, tty_idle, closed_at, now, tty_output_idle)
        v, reason = decide(chat, t, me, idle, front_tty)
        if v == "CLOSE" and front_id and not front_tty:
            kept = front_by_id(chat["tty"], front_id, run_osascript, write_mark, sleep)
            if kept:
                return "KEEP", kept
        return v, reason

    plan = [(chat, *verdict(chat)) for chat in chats]
    for chat, v, reason in plan:
        print(f"   {v:<5}  {_label(chat)}  {reason}")
    if not plan:
        print("   no live Claude chats in a terminal")
    def need():
        return needed_tabs(config_dirs, run_ps(PROC_FIELDS), tail, me, own_session)

    if not apply:
        print(f"\n   {sum(v == 'CLOSE' for _, v, _ in plan)} of {len(plan)} chat tab(s) would close")
        chrome_step(apply, need, run_osascript, sleep, run_ps)
        return 0

    closed = 0
    for chat, v, _ in plan:
        if v != "CLOSE":
            continue
        ok, reason = close_chat(chat, home, tail, me, front_id, front_tty, run_ps, run_osascript, kill, pid_alive,
                                tty_idle, write_mark, sleep, now, closed_at, tty_output_idle)
        if ok:
            closed += 1
            print(f"   CLOSED {_label(chat)}")
        else:
            print(f"   KEEP   {_label(chat)}  {reason}")
    print(f"\n   {closed} of {len(plan)} chat tab(s) closed")
    chrome_step(apply, need, run_osascript, sleep, run_ps)
    return 0


def close_chat(chat, home, tail, me, front_id, front_tty, run_ps, run_osascript, kill, pid_alive, tty_idle,
               write_mark, sleep, now, closed_at, tty_output_idle):
    """(True, "") when the chat's Claude exited and its terminal closed, else (False, why it was kept).
    closed_at holds the time of every close in this run; a successful close appends its own."""
    pid, tty = chat["pid"], chat["tty"]
    # Re-read what we act on right before acting: the session file, the pid's tty and the verdict.
    fresh = read_session(chat["file"])
    if not fresh or fresh["pid"] != pid:
        return False, "session gone"
    if fresh["status"] != "idle":
        return False, "became busy"
    ps_out = run_ps(PROC_FIELDS)
    bad = proc_check({**chat, **fresh, "tty": tty}, ps_out)
    if bad:
        return False, bad
    try:
        t = _tail_of(tail, chat)
    except Exception as e:  # noqa: BLE001
        return False, f"transcript unreadable: {type(e).__name__}"
    cur = {**chat, **fresh, "tty": tty}
    v, reason = decide(cur, t, me, chat_idle(cur, tty, ps_out, tty_idle, closed_at, now, tty_output_idle), front_tty)
    if v != "CLOSE":
        return False, reason

    tid, why = mark_terminal(tty, run_osascript, write_mark, sleep)
    if not tid:
        return False, why
    if front_id and tid == front_id:
        return False, "front terminal"
    bad = proc_check({**chat, **fresh, "tty": tty}, run_ps(PROC_FIELDS))  # the lookup took time: check again
    if bad:
        return False, bad

    try:
        kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    except PermissionError:
        return False, "no permission to end claude"
    for _ in range(int(EXIT_WAIT_S / POLL_S)):
        if not pid_alive(pid):
            break
        sleep(POLL_S)
    else:
        return False, "claude did not exit"

    try:
        rc, _ = run_osascript(CLOSE_SCRIPT.format(tid=tid))
    except Exception:  # noqa: BLE001
        rc = 1
    if rc != 0:
        return False, "terminal did not close"
    closed_at.append(now())
    pane = home / ".claude" / "state" / "free-panes" / f"{tty}.json"
    try:
        pane.unlink()
    except FileNotFoundError:
        pass
    return True, ""


def newer_python(path=None):
    """A python3 >= 3.10 on PATH, or None. open_chats.py imports board.py, which needs 3.10, and the script runs
    tabs.py under /usr/bin/python3, which is 3.9 on macOS."""
    for d in (path if path is not None else os.environ.get("PATH", "")).split(os.pathsep):
        cand = shutil.which("python3", path=d) if d else None
        if not cand:
            continue
        try:
            r = subprocess.run([cand, "-c", "import sys; print(sys.version_info >= (3, 10))"],
                               capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            continue
        if r.stdout.strip() == "True":
            return cand
    return None


if __name__ == "__main__":
    if sys.version_info < (3, 10) and not os.environ.get("MAC_CLEANUP_TABS_REEXEC"):
        newer = newer_python()
        if newer:
            os.environ["MAC_CLEANUP_TABS_REEXEC"] = "1"
            os.execv(newer, [newer, __file__, *sys.argv[1:]])
    sys.exit(main())
