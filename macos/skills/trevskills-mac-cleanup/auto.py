#!/usr/bin/env python3
"""Run the Mac cleanup skill by itself when disk, swap or RAM is short. `check [--dry]`, `install`.
Test seams: MAC_CLEANUP_AUTO_CLAUDE (claude binary), MAC_CLEANUP_AUTO_DIR (state dir), MAC_CLEANUP_AUTO_BOARD (board.py path),
MAC_CLEANUP_AUTO_NO_LAUNCHCTL (install writes the plist only)."""
import importlib.util, os, plistlib, shutil, subprocess, sys, time

LABEL = "com.trevskills.mac-cleanup-auto"
VOLUME = "/System/Volumes/Data"
MIN_GAP_S = 6 * 3600
DISK_MARGIN_GB = 5
SKILL = "~/.claude/skills/trevskills-mac-cleanup"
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


def readings(board):
    return {"disk": board.free_disk_gb(VOLUME), "swap": board.swap_used_pct(), "ram": board.free_ram_pct()}


def decide(r, board, last_run, now):
    """None, or the first trigger that holds in the order disk, ram, swap. An unknown (None) reading never triggers."""
    if last_run is not None and now - last_run < MIN_GAP_S:
        return None
    if r["disk"] is not None and r["disk"] < board.MIN_FREE_DISK_GB + DISK_MARGIN_GB:
        return "disk"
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
                    pid = int(open(path).read().strip())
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
        return float(open(path).read().strip())
    except (OSError, ValueError):
        return None


def search_path():
    """launchd's PATH is minimal; the native installer puts claude in ~/.local/bin, Homebrew in /opt/homebrew/bin."""
    return ":".join([os.path.join(home(), ".local/bin"), "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin",
                     os.environ.get("PATH", "")])


def run_claude(trigger, r, claude, d):
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR"}
    env["PATH"] = search_path()
    cmd = [claude, "-p", "--model", "sonnet", "--allowedTools", *allowed_tools(d), "--", prompt(trigger, r)]
    log = open(os.path.join(d, "run.log"), "a")
    return subprocess.Popen(cmd, env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                            start_new_session=True)


def check(dry):
    try:
        board = load_board()
        r = readings(board)
        cooling = board.cooling_down()
        board.MIN_FREE_DISK_GB, board.MIN_FREE_RAM_PCT, board.MAX_SWAP_PCT
    except Exception as e:
        print(f"mac-cleanup auto: board.py not usable ({type(e).__name__}: {e}); nothing run")
        return 0
    line = f"disk={fmt(r['disk'])} GB swap={fmt(r['swap'])}% ram={fmt(r['ram'])}%"
    if cooling:
        print(f"mac-cleanup auto: cooling down; nothing run ({line})")
        return 0
    d = state_dir()
    stamp = os.path.join(d, "last-run")
    if dry:
        trig = decide(r, board, read_stamp(stamp), time.time())
        print(f"mac-cleanup auto: {'would run: ' + trig if trig else 'no run'} ({line})")
        return 0
    claude = os.environ.get("MAC_CLEANUP_AUTO_CLAUDE") or shutil.which("claude", path=search_path())
    if not claude or not os.access(claude, os.X_OK):
        print("mac-cleanup auto: claude binary not found; nothing run")
        return 0
    os.makedirs(d, exist_ok=True)
    lock = os.path.join(d, "lock")
    if not take_lock(lock):
        print(f"mac-cleanup auto: another run holds the lock; nothing run ({line})")
        return 0
    child = None
    try:
        prev = read_stamp(stamp)
        now = time.time()
        trig = decide(r, board, prev, now)
        if not trig:
            print(f"mac-cleanup auto: no run ({line})")
            return 0
        with open(stamp, "w") as f:
            f.write(str(int(now)))
        try:
            child = run_claude(trig, r, claude, d)
        except OSError as e:
            if prev is None:
                os.unlink(stamp)
            else:
                with open(stamp, "w") as f:
                    f.write(str(int(prev)))
            print(f"mac-cleanup auto: could not start claude ({e}); nothing run")
            return 0
        os.replace(write_pid_file(lock, child.pid), lock)  # the lock now follows the run, so the next tick sees it live
        print(f"mac-cleanup auto: started a {trig} run, pid {child.pid} ({line})")
        return 0
    finally:
        if child is None and os.path.exists(lock):
            os.unlink(lock)


def install():
    h = home()
    plist = {
        "Label": LABEL,
        "ProgramArguments": ["/usr/bin/python3", f"{h}/.claude/skills/trevskills-mac-cleanup/auto.py", "check"],
        "StartInterval": 1800,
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
    if argv == ["install"]:
        return install()
    print("usage: auto.py check [--dry] | install")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
