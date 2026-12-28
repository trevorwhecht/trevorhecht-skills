#!/usr/bin/env python3
"""Run the Mac cleanup skill by itself when disk, swap or RAM is short. `check [--dry]`, `status`, `install`.
Test seams: MAC_CLEANUP_AUTO_CLAUDE (claude binary), MAC_CLEANUP_AUTO_DIR (state dir), MAC_CLEANUP_AUTO_BOARD (board.py path),
MAC_CLEANUP_AUTO_NO_LAUNCHCTL (install writes the plist only), MAC_CLEANUP_AUTO_PYTHON (newer interpreter for check)."""
import importlib.util, os, plistlib, re, shutil, subprocess, sys, time

LABEL = "com.trevskills.mac-cleanup-auto"
VOLUME = "/System/Volumes/Data"
MIN_GAP_S = 6 * 3600
DISK_HELD_GAP_S = 1800  # disk run repeat gap while scrum launches are held
DISK_MARGIN_GB = 5
SKILL = "~/.claude/skills/trevskills-mac-cleanup"
DISK_STEPS = (["clean", "--apply"], ["clean", "build-caches", "--apply"], ["assets", "trash", "--apply"],
              ["transcripts", "--apply"], ["worktrees", "--apply"])
TRASH_STEP = ["empty-trash", "--apply"]  # after DISK_STEPS, so what they moved to the Trash is freed too
TRASH_UNREADABLE = 3  # empty-trash exit code: macOS let it list no Trash folder
MEDIA_STEP = ["messages-media", "--apply"]  # last resort: only while free disk is still under board.MIN_FREE_DISK_GB
SUBCOMMANDS = ("scan", "clean", "assets", "transcripts", "worktrees", "processes", "report")  # never tabs or audit


def home():
    return os.path.expanduser("~")


def state_dir():
    return os.environ.get("MAC_CLEANUP_AUTO_DIR") or os.path.join(home(), ".mac-cleanup", "auto")


def load_board():
    path = os.environ.get("MAC_CLEANUP_AUTO_BOARD") or os.path.join(home(), ".claude/skills/trevskills-scrum/board.py")
    spec = importlib.util.spec_from_file_location("board_for_auto", path)
    board = importlib.util.module_from_spec(spec)
    sys.modules["board_for_auto"] = board
    spec.loader.exec_module(board)
    return board


def hand_over(dry):
    """Re-run this check once under a newer Python (launchd starts /usr/bin/python3, too old for board.py).
    Returns only when there is nothing to hand over to."""
    if os.environ.get("MAC_CLEANUP_AUTO_REEXEC"):
        return
    override = os.environ.get("MAC_CLEANUP_AUTO_PYTHON")
    for py in [override] if override else ["/opt/homebrew/bin/python3", "/usr/local/bin/python3"]:
        if os.access(py, os.X_OK) and os.path.realpath(py) != os.path.realpath(sys.executable):
            argv = [py, os.path.abspath(__file__), "check"] + (["--dry"] if dry else [])
            try:
                os.execve(py, argv, dict(os.environ, MAC_CLEANUP_AUTO_REEXEC="1"))
            except OSError:
                continue


def readings(board):
    return {"disk": board.free_disk_gb(VOLUME), "swap": board.swap_used_pct(), "ram": board.free_ram_pct()}


def trash_state():
    """Return "blocked" when a Trash folder empty-trash would empty exists but this process cannot list it, else "ok"."""
    for sub in (".Trash", "Library/Mobile Documents/.Trash"):
        path = os.path.join(home(), sub)
        if os.path.islink(path):
            continue
        try:
            os.listdir(path)
        except FileNotFoundError:
            pass
        except OSError:
            return "blocked"
    return "ok"


def decide(r, board, last_run, now, cooling=False, prev_disk=None, last_disk_run=None):
    """None, or the first trigger that holds in the order disk, ram, swap. An unknown (None) reading never triggers.
    A new dip under MIN_FREE_DISK_GB (prev_disk, the last check's reading, at or above it or None) runs disk at once.
    Else disk may repeat after DISK_HELD_GAP_S while launches are held (under that floor), else after 6 h; a disk run starts no
    Claude session, so cool down does not block it. ram and swap wait 6 h and cool down. The disk gap counts from the last
    disk run only (last_disk_run), so a ram or swap run never delays a disk run."""
    since = None if last_run is None else now - last_run
    disk_since = None if last_disk_run is None else now - last_disk_run
    if r["disk"] is not None and r["disk"] < board.MIN_FREE_DISK_GB + DISK_MARGIN_GB:
        low = r["disk"] < board.MIN_FREE_DISK_GB
        new_dip = low and (prev_disk is None or prev_disk >= board.MIN_FREE_DISK_GB)
        gap = DISK_HELD_GAP_S if low else MIN_GAP_S
        if new_dip or disk_since is None or disk_since >= gap:
            return "disk"
    if cooling or (since is not None and since < MIN_GAP_S):
        return None
    if r["ram"] is not None and r["ram"] < board.MIN_FREE_RAM_PCT:
        return "ram"
    if r["swap"] is not None and r["swap"] > board.MAX_SWAP_PCT:
        return "swap"
    return None


def fmt(v):
    return "unknown" if v is None else f"{v:.1f}"


def allowed_tools(d):
    script = f"$HOME/{SKILL[2:]}/trevskills-mac-cleanup.sh"
    script = script.replace("$HOME", home())
    tools = [f"Bash({script} {sub}:*)" for sub in SUBCOMMANDS]
    return tools + ["Bash(kill:*)", "Bash(osascript:*)", "Read", f"Write(/{d}/**)"]


def prompt(trigger, r):
    base = ""
    if r["disk"] is not None:
        base = f" baseline_kb={int(r['disk'] * 1e9 / 1024)}"
    return (f"/trevskills-mac-cleanup auto {trigger} disk_free_gb={fmt(r['disk'])} swap_pct={fmt(r['swap'])} "
            f"free_ram_pct={fmt(r['ram'])}{base}")


def pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def write_pid_file(path, pid):
    """Write pid to a temp file beside path; return the temp path. The lock never shows empty because it is linked or renamed in whole."""
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w") as f:
        f.write(str(pid))
    return tmp


def take_lock(path):
    """True when this process now holds the lock file; False when a live pid holds it. A dead pid's lock is taken over."""
    tmp = write_pid_file(path, os.getpid())
    try:
        for _ in range(2):
            try:
                os.link(tmp, path)  # atomic create with the pid already inside: an overlapping check never reads an empty lock
                return True
            except FileExistsError:
                try:
                    with open(path) as f:
                        pid = int(f.read().strip())
                except (OSError, ValueError):
                    pid = 0
                if pid > 0 and pid_alive(pid):
                    return False
                try:
                    os.unlink(path)
                except FileNotFoundError:
                    pass
        return False
    finally:
        os.unlink(tmp)


def read_stamp(path):
    try:
        with open(path) as f:
            return float(f.read().strip())
    except (OSError, ValueError):
        return None


def write_disk(path, gb):
    with open(path, "w") as f:
        f.write(str(gb))


def search_path():
    """launchd's PATH is minimal; the native installer puts claude in ~/.local/bin, Homebrew in /opt/homebrew/bin."""
    return ":".join([os.path.join(home(), ".local/bin"), "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin",
                     os.environ.get("PATH", "")])


def run_claude(trigger, r, claude, d):
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CONFIG_DIR", "MAC_CLEANUP_AUTO_REEXEC")}
    env["PATH"] = search_path()
    cmd = [claude, "-p", "--model", "sonnet", "--allowedTools", *allowed_tools(d), "--", prompt(trigger, r)]
    log = open(os.path.join(d, "run.log"), "a")
    return subprocess.Popen(cmd, env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                            start_new_session=True)


def memory_holder(report):
    """The notification's sentence for the report step's "Biggest memory holder" line, or "" when it printed none
    (swap under 2 GB). It only names it: nothing here quits or kills."""
    try:
        with open(report, errors="replace") as f:
            text = f.read()
    except OSError:
        return ""
    m = re.search(r"^  Biggest memory holder: (.+) \(pid \d+\) at (\S+) \(top MEM", text, re.M)
    if not m:
        return ""
    when = " once its work is done" if "not a stop target" in text else ""
    return f" Biggest memory holder: {m[1]} at {m[2]}; quitting it frees swap{when}."


def run_disk(r, board, d):
    """Run the skill script's disk steps one by one (a failing step never stops the next), save the report, notify.
    No Claude: it works when the Claude account is at its limit."""
    script = os.environ.get("MAC_CLEANUP_AUTO_SCRIPT") or os.path.join(home(), SKILL[2:], "trevskills-mac-cleanup.sh")
    env = {k: v for k, v in os.environ.items() if k != "MAC_CLEANUP_AUTO_REEXEC"}
    env["PATH"] = search_path()
    baseline = int(r["disk"] * 1e9 / 1024)
    log = open(os.path.join(d, "run.log"), "a")
    path = os.path.join(d, time.strftime("%Y-%m-%d") + ".md")

    def step(args, out):
        log.write(f"\n== {' '.join(args)} ==\n")
        log.flush()
        try:
            return subprocess.run([script, *args], env=env, stdout=out, stderr=subprocess.STDOUT,
                                  stdin=subprocess.DEVNULL).returncode
        except OSError as e:
            log.write(f"could not run: {e}\n")

    for args in DISK_STEPS:
        step(args, log)
    with open(path, "w") as out:  # the day's report starts with what left the Trash
        trash_code = step(TRASH_STEP, out)
    try:
        still = board.free_disk_gb(VOLUME)
    except Exception:
        still = None
    if still is not None and still < board.MIN_FREE_DISK_GB:
        step(MEDIA_STEP, log)
    with open(path, "a") as out:
        step(["report", str(baseline)], out)
    after = None
    try:
        after = board.free_disk_gb(VOLUME)
    except Exception:
        pass
    after = r["disk"] if after is None else after
    freed = max(0.0, after - r["disk"])
    flag = ""
    if after < board.MIN_FREE_DISK_GB:
        flag = " Under 10 GB free: scrum launches wait." + memory_holder(path)
    if trash_code == TRASH_UNREADABLE:
        flag += " Trash not emptied: turn on Full Disk Access."
    msg = f"Freed {freed:.1f} GB, {after:.1f} GB free.{flag}"
    note = os.environ.get("MAC_CLEANUP_AUTO_OSASCRIPT") or "osascript"
    try:
        quoted = msg.replace("\\", "\\\\").replace('"', '\\"')  # a process name must not end the AppleScript string
        subprocess.run([note, "-e", f'display notification "{quoted}" with title "Mac cleanup"'], env=env,
                       stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    except OSError as e:
        log.write(f"could not notify: {e}\n")
    log.close()
    return msg


def check(dry):
    trash = f"trash={trash_state()}"
    board = None
    try:
        board = load_board()
        r = readings(board)
        cooling = board.cooling_down()
        board.MIN_FREE_DISK_GB, board.MIN_FREE_RAM_PCT, board.MAX_SWAP_PCT
    except Exception as e:
        if board is None:
            hand_over(dry)
        print(f"mac-cleanup auto: board.py not usable ({type(e).__name__}: {e}); nothing run ({trash})")
        return 0
    line = f"disk={fmt(r['disk'])} GB swap={fmt(r['swap'])}% ram={fmt(r['ram'])}% {trash}"
    d = state_dir()
    stamp = os.path.join(d, "last-run")
    disk_run_stamp = os.path.join(d, "last-disk-run")  # only a disk run writes it: ram and swap runs use last-run
    disk_stamp = os.path.join(d, "last-disk")  # the last known free disk GB, so a new dip is told from a held one
    if dry:
        trig = decide(r, board, read_stamp(stamp), time.time(), cooling, read_stamp(disk_stamp), read_stamp(disk_run_stamp))
        print(f"mac-cleanup auto: {'would run: ' + trig if trig else 'no run'} ({line})")
        return 0
    claude = os.environ.get("MAC_CLEANUP_AUTO_CLAUDE") or shutil.which("claude", path=search_path())
    os.makedirs(d, exist_ok=True)
    lock = os.path.join(d, "lock")
    if not take_lock(lock):
        if r["disk"] is not None and r["disk"] >= board.MIN_FREE_DISK_GB:
            write_disk(disk_stamp, r["disk"])  # a low reading is left out, so the dip still runs once the lock is free
        print(f"mac-cleanup auto: another run holds the lock; nothing run ({line})")
        return 0
    child = None
    try:
        prev = read_stamp(stamp)
        now = time.time()
        trig = decide(r, board, prev, now, cooling, read_stamp(disk_stamp), read_stamp(disk_run_stamp))
        if r["disk"] is not None:  # unknown is neither a dip nor a recovery
            write_disk(disk_stamp, r["disk"])
        if not trig:
            print(f"mac-cleanup auto: {'cooling down; nothing run' if cooling else 'no run'} ({line})")
            return 0
        if trig != "disk" and (not claude or not os.access(claude, os.X_OK)):
            print(f"mac-cleanup auto: claude binary not found; nothing run ({line})")
            return 0
        with open(disk_run_stamp if trig == "disk" else stamp, "w") as f:
            f.write(str(int(now)))
        if trig == "disk":
            msg = run_disk(r, board, d)
            print(f"mac-cleanup auto: ran the disk cleanup ({msg}) ({line})")
            return 0
        try:
            child = run_claude(trig, r, claude, d)
        except OSError as e:
            if prev is None:
                os.unlink(stamp)
            else:
                with open(stamp, "w") as f:
                    f.write(str(int(prev)))
            print(f"mac-cleanup auto: could not start claude ({e}); nothing run ({line})")
            return 0
        os.replace(write_pid_file(lock, child.pid), lock)  # the lock now follows the run, so the next tick sees it live
        print(f"mac-cleanup auto: started a {trig} run, pid {child.pid} ({line})")
        return 0
    finally:
        if child is None and os.path.exists(lock):
            os.unlink(lock)


def status():
    """Read only: 0 the agent is loaded and its latest tick could act, 75 no tick yet, 1 not loaded, the tick failed
    or the tick could not read the Trash."""
    try:
        job = subprocess.run(["launchctl", "print", f"gui/{os.getuid()}/{LABEL}"], capture_output=True, text=True)
    except OSError:
        job = None
    if job is None or job.returncode != 0:
        print(f"mac-cleanup auto status: {LABEL} is not loaded")
        return 1
    crash = re.search(r"last exit code = (-?\d+)", job.stdout)
    if crash and int(crash.group(1)):  # an uncaught error writes no "mac-cleanup auto:" line
        print(f"mac-cleanup auto status: last tick failed (last exit code {crash.group(1)})")
        return 1
    killed = re.search(r"last terminating signal = (.+)", job.stdout)
    if killed:  # a tick killed by a signal exits with no new log line, so an older ok line must not pass
        print(f"mac-cleanup auto status: last tick failed (last terminating signal {killed.group(1).strip()})")
        return 1
    try:
        with open(os.path.join(home(), ".mac-cleanup", "auto", "launchd.log"), errors="replace") as f:
            ticks = [line.rstrip("\n") for line in f if line.startswith("mac-cleanup auto:")]
    except OSError:
        ticks = []
    if not ticks:
        print("mac-cleanup auto status: loaded, no tick yet")
        return 75
    if "trash=blocked" in ticks[-1]:
        print(f"mac-cleanup auto status: cannot read the Trash; turn on Full Disk Access for the Python that launchd "
              f"started ({ticks[-1]})")
        return 1
    bad = any(word in ticks[-1] for word in ("not usable", "not found", "could not start"))
    print(f"mac-cleanup auto status: {'last tick failed' if bad else 'ok'} ({ticks[-1]})")
    return 1 if bad else 0


def install():
    h = home()
    plist = {
        "Label": LABEL,
        "ProgramArguments": ["/usr/bin/python3", f"{h}/.claude/skills/trevskills-mac-cleanup/auto.py", "check"],
        "StartInterval": 300,
        "RunAtLoad": False,
        "StandardOutPath": f"{h}/.mac-cleanup/auto/launchd.log",
        "StandardErrorPath": f"{h}/.mac-cleanup/auto/launchd.log",
    }
    agents = os.path.join(h, "Library", "LaunchAgents")
    os.makedirs(agents, exist_ok=True)
    os.makedirs(os.path.join(h, ".mac-cleanup", "auto"), exist_ok=True)
    path = os.path.join(agents, LABEL + ".plist")
    with open(path, "wb") as f:
        plistlib.dump(plist, f)
    if not os.environ.get("MAC_CLEANUP_AUTO_NO_LAUNCHCTL"):
        dom = f"gui/{os.getuid()}"
        subprocess.run(["launchctl", "bootout", f"{dom}/{LABEL}"], capture_output=True)
        subprocess.run(["launchctl", "bootstrap", dom, path], check=False)
    print(f"mac-cleanup auto: wrote {path}")
    return 0


def main(argv):
    if argv[:1] == ["check"] and set(argv[1:]) <= {"--dry"}:
        return check("--dry" in argv)
    if argv == ["status"]:
        return status()
    if argv == ["install"]:
        return install()
    print("usage: auto.py check [--dry] | status | install")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
