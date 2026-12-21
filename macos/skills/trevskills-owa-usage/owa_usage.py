#!/usr/bin/env python3
"""OWA Claude account usage split between two Macs. Stdlib only, runs on Python 3.9.

  count --since ISO --until ISO [--owa-only] [--account owa|main] [--by-day]
                                               JSON token totals for [since, until), or {day: weighted}
  week [--now ISO]                             current OWA week per Mac
  report [--now ISO]                           upsert the week row in iCloud Drive
  month-text ALIAS [--preview] [--now ISO]     monthly info text of one person's share
  install                                      write and load the hourly LaunchAgent
"""
import argparse
import fcntl
import datetime as dt
import json
import os
import plistlib
import re
import shlex
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PLAN_USD = 200
WEIGHTS = {"input": 1, "output": 5, "cache_write": 1.25, "cache_read": 0.1}
RESET_WEEKDAY = 2  # Wednesday
RESET_HOUR = 11
# ssh aliases from ~/.ssh/config (no personal names in this public repo).
DEFAULT_OTHER = ["chang", "weslee", "korbin"]
MAIN_HOSTS = ["shopmac", "chang", "korbin", "weslee"]
LABEL = "com.trevskills.owa-usage"
USAGE_FIELDS = {
    "input": "input_tokens",
    "output": "output_tokens",
    "cache_write": "cache_creation_input_tokens",
    "cache_read": "cache_read_input_tokens",
}


def home():
    return Path.home()


def report_dir():
    return home() / "Library/Mobile Documents/com~apple~CloudDocs/Claude Usage"


def parse_iso(s):
    t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    return t.astimezone()  # naive input is read as local time


def bounds_from_start(day):
    """Week starting on local date `day` at RESET_HOUR. Naive .astimezone() applies local DST."""
    start = dt.datetime(day.year, day.month, day.day, RESET_HOUR).astimezone()
    end_day = day + dt.timedelta(days=7)
    end = dt.datetime(end_day.year, end_day.month, end_day.day, RESET_HOUR).astimezone()
    return start, end


def week_bounds(now):
    local = now.astimezone()
    day = local.date() - dt.timedelta(days=(local.weekday() - RESET_WEEKDAY) % 7)
    start, end = bounds_from_start(day)
    if start > local:
        start, end = bounds_from_start(day - dt.timedelta(days=7))
    return start, end


def utc_key(t):
    # Transcript timestamps are UTC "YYYY-MM-DDTHH:MM:SS.mmmZ", so string order is time order.
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def main_marker():
    """Return is_main(session_id, ts) -> bool for records on the main account.

    ~/.claude/session-accounts.log lines "<UTC YYYY-MM-DDTHH:MM:SSZ> <session_id> <main|owa>": a record
    takes the account of the latest line for its session at or before its time (to the second).
    With no such line, a session in ~/.claude-main/session-env but not ~/.claude/session-env is main.
    Missing or bad log lines are skipped, never raised."""
    by_sid = {}
    try:
        with open(str(home() / ".claude/session-accounts.log"), "rb") as fh:
            raw = fh.read()
    except OSError:
        raw = b""
    for n, line in enumerate(raw.splitlines()):
        try:
            parts = line.decode("utf-8").split()
            if len(parts) != 3 or parts[2] not in ("main", "owa"):
                continue
            when = dt.datetime.strptime(parts[0], "%Y-%m-%dT%H:%M:%SZ").strftime("%Y-%m-%dT%H:%M:%S")
        except ValueError:  # includes UnicodeDecodeError
            continue
        by_sid.setdefault(parts[1], []).append((when, n, parts[2]))
    for entries in by_sid.values():
        entries.sort()
    main_env = home() / ".claude-main/session-env"
    own_env = home() / ".claude/session-env"
    dirs = {}

    def main_only(sid):
        if sid not in dirs:
            try:
                dirs[sid] = (main_env / sid).is_dir() and not (own_env / sid).is_dir()
            except (OSError, ValueError):
                dirs[sid] = False
        return dirs[sid]

    def is_main(session_id, ts):
        if not isinstance(session_id, str):
            return False
        account = None
        for when, _n, acct in by_sid.get(session_id, ()):
            if when <= ts[:19]:
                account = acct
            else:
                break
        if account is None:
            return main_only(session_id)
        return account == "main"

    return is_main


def local_day(ts):
    """Local date string of a transcript UTC timestamp, or None when it does not parse."""
    try:
        t = dt.datetime.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc)
    except ValueError:
        return None
    return t.astimezone().strftime("%Y-%m-%d")


def count(since, until, owa_only, account="owa", by_day=False):
    main = account == "main"
    totals = {k: 0 for k in WEIGHTS}
    allowed = None
    excluded = None
    if owa_only:
        env_dir = home() / ".claude-owa/session-env"
        names = {p.name for p in env_dir.iterdir() if p.is_dir()} if env_dir.is_dir() else set()
        if main:
            excluded = names
        else:
            allowed = names
            if not allowed:
                return {} if by_day else finish(totals)
    lo, hi = utc_key(since), utc_key(until)
    min_mtime = since.timestamp()
    # --account main --owa-only is this Mac's rule: every session outside the OWA env counts, no main marker.
    is_main = None if owa_only else main_marker()
    found = {}  # (message.id, requestId) -> (usage dict, ts), first copy wins
    main_keys = set()  # keys marked main in any transcript
    for root, _dirs, files in os.walk(str(home() / ".claude/projects")):
        for name in files:
            if not name.endswith(".jsonl"):
                continue
            path = os.path.join(root, name)
            try:
                if os.path.getmtime(path) < min_mtime:  # untouched since the window opened
                    continue
                fh = open(path, encoding="utf-8", errors="replace")
            except OSError:
                continue
            with fh:
                for line in fh:
                    if '"usage"' not in line:
                        continue
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue
                    msg = rec.get("message")
                    if not isinstance(msg, dict) or not isinstance(msg.get("usage"), dict):
                        continue
                    ts = rec.get("timestamp")
                    if not isinstance(ts, str) or not (lo <= ts < hi):
                        continue
                    if allowed is not None and rec.get("sessionId") not in allowed:
                        continue
                    if excluded is not None and rec.get("sessionId") in excluded:
                        continue
                    key = (msg.get("id"), rec.get("requestId"))
                    if main and is_main is not None:
                        if is_main(rec.get("sessionId"), ts):
                            found.setdefault(key, (msg["usage"], ts))
                    elif is_main is not None and is_main(rec.get("sessionId"), ts):
                        main_keys.add(key)
                    elif key not in found:
                        found[key] = (msg["usage"], ts)
    per_day = {}
    for key, (usage, ts) in found.items():
        if key in main_keys:
            continue
        bucket = totals
        if by_day:
            day = local_day(ts)
            if day is None:
                continue
            bucket = per_day.setdefault(day, {k: 0 for k in WEIGHTS})
        for k, field in USAGE_FIELDS.items():
            v = usage.get(field)
            if isinstance(v, int):
                bucket[k] += v
    if by_day:
        return {d: finish(t)["weighted"] for d, t in sorted(per_day.items())}
    return finish(totals)


def finish(totals):
    totals["weighted"] = round(sum(totals[k] * w for k, w in WEIGHTS.items()))
    return totals


def env_hosts(name, default):
    """Host list from env var `name` (comma separated, empty = none), or a copy of `default` when unset."""
    env = os.environ.get(name)
    if env is None:
        return list(default)
    return [h.strip() for h in env.split(",") if h.strip()]


def other_hosts():
    """Other Macs: OWA_USAGE_OTHER (comma separated, empty = none) or DEFAULT_OTHER."""
    return env_hosts("OWA_USAGE_OTHER", DEFAULT_OTHER)


def main_hosts():
    """Hosts counted for the main account: OWA_USAGE_MAIN_HOSTS (comma separated, empty = none) or MAIN_HOSTS."""
    return env_hosts("OWA_USAGE_MAIN_HOSTS", MAIN_HOSTS)


def remote_count(host, args):
    """Run this script on another Mac as `count <args>` over ssh: parsed JSON, or None when unreachable or ssh failed."""
    if host.startswith("-"):
        return None
    cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "--", host,
           "python3", "-", "count", *args]
    try:
        with open(os.path.abspath(__file__), "rb") as src:
            res = subprocess.run(cmd, stdin=src, capture_output=True, timeout=300)
        data = json.loads(res.stdout.decode())
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return data if res.returncode == 0 else None


def other_mac(host, since, until):
    """One other Mac's count dict, or None when it is unreachable."""
    data = remote_count(host, ["--since", since.isoformat(), "--until", until.isoformat()])
    if not isinstance(data, dict) or not isinstance(data.get("weighted"), int):
        return None
    return data


def remote_days(host, since, until, account):
    """{day: weighted} counted on another Mac, or None when it is unreachable."""
    data = remote_count(host, ["--by-day", "--account", account,
                               "--since", since.isoformat(), "--until", until.isoformat()])
    if not isinstance(data, dict) or not all(isinstance(k, str) and isinstance(v, int) for k, v in data.items()):
        return None
    return data


def seven_day():
    """(used_percentage, resets_at, written_at) from usage.json, or None."""
    try:
        data = json.loads((home() / ".claude-owa/usage.json").read_text())
        sd = data["rate_limits"]["seven_day"]
        pct, resets, written = sd["used_percentage"], sd.get("resets_at"), data.get("written_at")
        if not isinstance(pct, (int, float)):
            return None
        return pct, resets, written
    except (OSError, ValueError, KeyError, TypeError):
        return None


def fmt_pct(x):
    return "{:.1f}%".format(x)


def cmd_week(now):
    start, end = week_bounds(now)
    mine = count(start, end, True)["weighted"]
    ups, down = [], []
    for host in other_hosts():
        got = other_mac(host, start, end)
        if got:
            ups.append((host, got["weighted"]))
        else:
            down.append(host)
    total = mine + sum(w for _h, w in ups)
    sd = seven_day()
    print("OWA week {} -> {}".format(start.strftime("%a %Y-%m-%d %H:%M"), end.strftime("%a %Y-%m-%d %H:%M")))
    rows = [("this Mac ({})".format(socket.gethostname()), mine)]
    for host, w in ups:
        rows.append(("other Mac ({})".format(host), w))
    for label, w in rows:
        share = w / total if total else (1.0 if len(rows) == 1 else 0.0)
        pts = "{:.1f} pts".format(share * sd[0]) if sd else "- pts"
        print("{:<40} {:>16,} weighted  {:>6}  {:>9}  ${:.2f}".format(
            label, w, fmt_pct(share * 100), pts, PLAN_USD * share))
    if down:
        print("other Mac unreachable")
        for host in down:
            print("  down: {}".format(host))
    if sd and isinstance(sd[2], (int, float)):
        when = dt.datetime.fromtimestamp(sd[2]).strftime("%Y-%m-%d %H:%M")
        print("7d: {}% (as of {})".format(sd[0], when))
    else:
        print("7d: unknown")


LUMP = "other (before split)"


def parse_cell(c):
    return None if c == "-" else int(c.replace(",", ""))


DATALESS = 0x40000000


def is_dataless(path):
    """True when iCloud evicted the file (SF_DATALESS in st_flags)."""
    try:
        return bool(getattr(os.stat(str(path)), "st_flags", 0) & DATALESS)
    except OSError:
        return False


def ensure_local(path, timeout=60, sleep=time.sleep):
    """Ask iCloud to download an evicted file and wait until it reads (about 60 s at most)."""
    if not is_dataless(path):
        return
    deadline = time.monotonic() + timeout
    try:
        subprocess.run(["brctl", "download", "--", str(path)], capture_output=True,
                       timeout=max(0.1, deadline - time.monotonic()))
    except (OSError, subprocess.SubprocessError) as e:
        print("brctl download failed for {}: {}".format(path, e), file=sys.stderr)
    while is_dataless(path) and time.monotonic() < deadline:
        sleep(1)


def parse_rows(path):
    """Rows of a month file keyed by week start date string.

    Each row: mine, hosts (alias -> tokens or None, one key per host column of
    its file), lump (old lumped other-Mac tokens or None), pct, status.
    Reads the per-host format and the old 9-cell "Other Mac" format."""
    rows = {}
    if not path.exists():
        return rows
    ensure_local(path)
    names = ["Other Mac"]
    for line in path.read_text().splitlines():
        if line.startswith("| Week"):
            head = [c.strip() for c in line.strip().strip("|").split("|")]
            if "Other Mac" not in head and "This Mac %" in head:
                names = head[2:head.index("This Mac %")]
            continue
        if not line.startswith("| 20"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        n = len(names)
        if len(cells) != 3 * n + 6:
            continue
        try:
            old = names == ["Other Mac"]
            toks = [parse_cell(cells[3] if old else c) for c in ([""] if old else cells[2:2 + n])]
            mine = int(cells[1].replace(",", ""))
        except ValueError:
            continue
        rows[cells[0].split()[0]] = {
            "mine": mine,
            "hosts": {} if old else {h: t for h, t in zip(names, toks) if h != LUMP},
            "lump": toks[0] if old else (toks[names.index(LUMP)] if LUMP in names else None),
            "pct": cells[5] if old else cells[2 * n + 3],
            "status": cells[-1],
        }
    return rows


def cents_split(values, total_cents):
    """Round shares of total_cents so they sum exactly (largest remainder)."""
    s = sum(values)
    if not s:
        return [0] * len(values)
    raw = [total_cents * v / s for v in values]
    out = [int(r) for r in raw]
    order = sorted(range(len(raw)), key=lambda i: raw[i] - out[i], reverse=True)
    for i in order[: total_cents - sum(out)]:
        out[i] += 1
    return out


def money(c):
    return "${}.{:02d}".format(c // 100, c % 100)


def render(month, rows):
    keys = sorted(rows)
    hosts = list(other_hosts())
    for k in keys:
        hosts += [h for h in rows[k]["hosts"] if h not in hosts]
    lump = any(rows[k]["lump"] is not None for k in keys)
    names = ["This Mac"] + hosts + ([LUMP] if lump else [])

    def cells_of(r):
        return [r["mine"]] + [r["hosts"].get(h) for h in hosts] + ([r["lump"]] if lump else [])

    vals = [v or 0 for k in keys for v in cells_of(rows[k])]
    cents = cents_split(vals, PLAN_USD * 100)
    w = len(names)
    month_total = sum(vals)
    tops = []
    for j, name in enumerate(names):
        pj = 100 * sum(vals[j::w]) / month_total if month_total else 0
        tops.append("{} {} ({})".format("this Mac" if j == 0 else name, money(sum(cents[j::w])), fmt_pct(pj)))
    out = ["# Claude Usage {}".format(month), "",
           "Total ${}: {}".format(PLAN_USD, ", ".join(tops)), "",
           "| " + " | ".join(["Week"] + names + [n + " %" for n in names] + ["7d %"]
                             + [n + " $" for n in names] + ["Status"]) + " |",
           "|---|" + "---:|" * (3 * w + 1) + "---|"]
    for i, k in enumerate(keys):
        r = rows[k]
        cs = cells_of(r)
        week_total = sum(c or 0 for c in cs)
        end = dt.date.fromisoformat(k) + dt.timedelta(days=7)
        toks = ["-" if c is None else "{:,}".format(c) for c in cs]
        shares = ["-" if c is None else fmt_pct(100 * c / week_total if week_total else 0) for c in cs]
        money_cells = [money(c) for c in cents[w * i:w * i + w]]
        out.append("| " + " | ".join(["{} -> {}".format(k, end.isoformat())] + toks + shares
                                      + [r["pct"]] + money_cells + [r["status"]]) + " |")
    return "\n".join(out) + "\n"


def recount(start, end, now, old):
    mine = count(start, end, True)["weighted"]
    pending = False
    fresh = False
    prev = old["hosts"] if old else {}
    hosts = {}
    for host in other_hosts():
        got = other_mac(host, start, end)
        if got is None:
            pending = True
            hosts[host] = prev.get(host)
        else:
            fresh = True
            hosts[host] = got["weighted"]
    for host, v in prev.items():
        hosts.setdefault(host, v)
    # An old lumped number is dropped once any host is counted fresh; with every host down it cannot be split.
    lump = None if fresh or not old else old["lump"]
    pct = old["pct"] if old else "-"
    sd = seven_day()
    if sd and isinstance(sd[1], (int, float)) and abs(sd[1] - end.timestamp()) < 60:
        pct = "{}%".format(sd[0])
    status = "other Mac pending" if pending else ("in progress" if now < end else "final")
    return {"mine": mine, "hosts": hosts, "lump": lump, "pct": pct, "status": status}


def cmd_report(now):
    out_dir = report_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    start, end = week_bounds(now)
    cur_month = end.strftime("%Y-%m")
    files = {p.stem: parse_rows(p) for p in out_dir.glob("[0-9][0-9][0-9][0-9]-[0-9][0-9].md")}
    files.setdefault(cur_month, {})
    cur_key = start.date().isoformat()
    files[cur_month].setdefault(cur_key, None)
    # The seed reads rows as they were before this recount, which drops an old lump once chang answers.
    before = {m: dict(files.get(m, {})) for m in SEED_MONTHS}
    # Until days.json is seeded, the rows seed_days reads keep their lump; they are recounted after a successful seed.
    held = set()
    if not is_seeded():
        held = {(m, k) for m in SEED_MONTHS for k, v in files.get(m, {}).items()
                if v is not None and k <= SEED_LAST_START}

    def recount_rows(only_held):
        for month, rows in files.items():
            changed = False
            for key, old in list(rows.items()):
                if old is not None and old["status"] == "final":
                    continue
                if ((month, key) in held) != only_held:
                    continue
                s, e = bounds_from_start(dt.date.fromisoformat(key))
                rows[key] = recount(s, e, now, old)
                changed = True
            if changed:
                (out_dir / (month + ".md")).write_text(render(month, rows))

    recount_rows(False)
    print("wrote {}".format(out_dir / (cur_month + ".md")))
    try:
        down = update_days(now, before)
    except Exception as e:  # the cache never fails report
        print("days.json not updated: {}".format(e), file=sys.stderr)
        down = [("cache", "days.json")]  # unknown: hold like a down host
    else:
        if held:
            recount_rows(True)
    try:
        queue_texts(now, down)
    except Exception as e:  # the monthly text never fails report
        print("monthly text not queued: {}".format(e), file=sys.stderr)


DAYS_WINDOW = 35
SEED_LAST_START = "2026-11-27"  # weeks starting on or before this ended by 2026-12-04
SEED_HOST = "chang"
SEED_MONTHS = ("2026-11", "2026-12")


def days_path():
    return home() / "Library/Application Support/owa-usage/days.json"


def is_seeded():
    """True when days.json says the one-time seed ran. A missing, unreadable or non-object file is not seeded."""
    try:
        store = json.loads(days_path().read_text())
    except (OSError, ValueError):
        return False
    return isinstance(store, dict) and bool(store.get("seeded"))


def merge_days(store, account, host, days):
    """Keep the larger of each stored and recounted day. days None (host down) changes nothing."""
    if days is None:
        return
    mine = store.setdefault(account, {}).setdefault(host, {})
    for day, w in days.items():
        if w > mine.get(day, 0):
            mine[day] = w


def seed_days(store, before):
    """One time: lift owa.chang days so each early week's days reach its old lumped Other Mac number.

    before maps month to its rows as read before this report recounted them."""
    stored = store.setdefault("owa", {}).setdefault(SEED_HOST, {})
    for month in SEED_MONTHS:
        for key, row in sorted(before.get(month, {}).items()):
            if row is None or key > SEED_LAST_START:
                continue
            number = row["lump"] if row["lump"] is not None else row["hosts"].get(SEED_HOST)
            if number is None:
                continue
            first = dt.date.fromisoformat(key)
            week = [(first + dt.timedelta(days=i)).isoformat() for i in range(7)]
            have = [d for d in week if d in stored]
            excess = number - sum(stored[d] for d in have)
            if excess > 0:
                target = have[0] if have else key
                stored[target] = stored.get(target, 0) + excess
    store["seeded"] = True


def update_days(now, before):
    local = now.astimezone()
    first = (dt.datetime(local.year, local.month, local.day) - dt.timedelta(days=DAYS_WINDOW)).astimezone()
    path = days_path()
    gathered = [("owa", "this", count(first, local, True, "owa", True)),
                ("main", "this", count(first, local, True, "main", True))]
    jobs = [("owa", host) for host in other_hosts()] + [("main", host) for host in main_hosts()]
    if jobs:
        with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
            futures = [pool.submit(remote_days, host, first, local, account) for account, host in jobs]
            gathered.extend((account, host, f.result()) for (account, host), f in zip(jobs, futures))
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(str(path.parent / "days.json.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            store = {"owa": {}, "main": {}}
            if path.exists():
                store = json.loads(path.read_text())
                if not isinstance(store, dict):
                    raise ValueError("{} is not a JSON object".format(path))
            for account, host, days in gathered:
                merge_days(store, account, host, days)
            down = [(account, host) for account, host, days in gathered if days is None]
            if not store.get("seeded"):
                seed_days(store, before)
            tmp = path.with_name("days.json.tmp{}".format(os.getpid()))
            try:
                tmp.write_text(json.dumps(store, indent=1, sort_keys=True))
                os.replace(str(tmp), str(path))
            except BaseException:
                try:
                    tmp.unlink()
                except OSError:
                    pass
                raise
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
    return down


TEXT_WAIT_DAYS = 3


def texts_path():
    return home() / ".config/owa-usage/texts.json"


def month_start(year, month, start_day):
    """Date of `start_day` in a month; a start_day past the month's length means its last day."""
    nxt = dt.date(year + month // 12, month % 12 + 1, 1)
    return dt.date(year, month, min(start_day, (nxt - dt.timedelta(days=1)).day))


def period_for(today, start_day, first_day):
    """(start, end) dates of the last full period as of `today`, or None when it starts before first_day.

    A period runs from start_day of one month to the day before start_day of the next."""
    year, month = today.year, today.month
    nxt = month_start(year, month, start_day)
    if nxt > today:
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)
        nxt = month_start(year, month, start_day)
    year, month = (year - 1, 12) if month == 1 else (year, month - 1)
    start = month_start(year, month, start_day)
    if start < first_day:
        return None
    return start, nxt - dt.timedelta(days=1)


def day_label(d):
    return "{} {}".format(d.strftime("%b"), d.day)


def month_text(person, period):
    """The info text for one person over (start, end); shares come from days.json."""
    start, end = period
    try:
        store = json.loads(days_path().read_text())
    except (OSError, ValueError):
        store = {}
    if not isinstance(store, dict):
        store = {}
    lo, hi = start.isoformat(), end.isoformat()
    parts = []
    for account, label in (("owa", "OWA"), ("main", "Main")):
        hosts = store.get(account)
        hosts = hosts if isinstance(hosts, dict) else {}
        sums = {h: sum(w for d, w in days.items() if lo <= d <= hi and isinstance(w, (int, float)))
                for h, days in hosts.items() if isinstance(days, dict)}
        total = sum(sums.values())
        share = sums.get(person["alias"], 0) / total if total else 0.0
        parts.append("{} account {}, about ${:.2f} of the ${} plan.".format(
            label, fmt_pct(share * 100), share * PLAN_USD, PLAN_USD))
    return ("Hey {}, here's your Claude use for {} to {}: {} Just so you can see it, nothing to pay."
            .format(person["name"], day_label(start), day_label(end), " ".join(parts)))


def send_epoch(now):
    ten = now.replace(hour=10, minute=0, second=0, microsecond=0)
    return int(now.timestamp() if now >= ten else ten.timestamp())


def write_pair(person, text, now):
    """Queue one iMessage: .txt first, .to last because the poller globs it."""
    d = home() / ".claude/scheduled-texts"
    d.mkdir(parents=True, exist_ok=True)
    digits = re.sub(r"\D", "", person["to"])
    base = "imsg-at.{}.{}".format(send_epoch(now), digits[-4:])
    (d / (base + ".txt")).write_text(text)
    (d / (base + ".to")).write_text(person["to"])


def read_texts():
    data = json.loads(texts_path().read_text())
    if not isinstance(data, dict):
        raise ValueError("{} is not a JSON object".format(texts_path()))
    return data


def person_of(alias, entry):
    if not isinstance(entry, dict):
        raise ValueError("no texts.json entry for {}".format(alias))
    p = dict(entry)
    p["alias"] = alias
    for key in ("name", "to"):
        if not isinstance(p.get(key), str) or not p[key]:
            raise ValueError("texts.json entry {} has no {}".format(alias, key))
    return p


def period_of(person, today):
    return period_for(today, int(person["start_day"]), dt.date.fromisoformat(person["first_day"]))


def mark_sent(alias, start):
    """Set last_sent_period for alias in texts.json, atomically under a lock."""
    path = texts_path()
    with open(str(path.parent / "texts.json.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            data = read_texts()
            data[alias]["last_sent_period"] = start.isoformat()
            tmp = path.with_name("texts.json.tmp{}".format(os.getpid()))
            try:
                tmp.write_text(json.dumps(data, indent=1, sort_keys=True))
                os.replace(str(tmp), str(path))
            except BaseException:
                try:
                    tmp.unlink()
                except OSError:
                    pass
                raise
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def queue_texts(now, down):
    """Queue each person's monthly text once per period. A missing texts.json queues nothing.

    While any host is down and today is under TEXT_WAIT_DAYS past the next start day, retry next run."""
    if not texts_path().exists():
        return
    local = now.astimezone()
    today = local.date()
    for alias, entry in sorted(read_texts().items()):
        try:
            person = person_of(alias, entry)
            if person.get("auto_send") is not True:
                continue
            period = period_of(person, today)
            if period is None:
                continue
            start, end = period
            if person.get("last_sent_period") == start.isoformat():
                continue
            if down and (today - end).days - 1 < TEXT_WAIT_DAYS:
                continue
            write_pair(person, month_text(person, period), local)
            mark_sent(alias, start)
        except Exception as e:  # one person's error never stops the others
            print("monthly text for {} not queued: {}".format(alias, e), file=sys.stderr)


def cmd_month_text(alias, preview, now):
    local = now.astimezone()
    try:
        person = person_of(alias, read_texts().get(alias))
        period = period_of(person, local.date())
    except (OSError, ValueError, KeyError, TypeError) as e:
        print("month-text {}: {}".format(alias, e), file=sys.stderr)
        return 1
    if period is None:
        print("month-text {}: no full period yet".format(alias), file=sys.stderr)
        return 1
    text = month_text(person, period)
    print(text)
    if not preview:
        write_pair(person, text, local)
        mark_sent(alias, period[0])
    return 0


def cmd_install():
    h = home()
    script = h / ".claude/skills/trevskills-owa-usage/owa_usage.py"
    plist = h / "Library/LaunchAgents" / (LABEL + ".plist")
    log = h / "Library/Logs/owa-usage.log"
    plist.parent.mkdir(parents=True, exist_ok=True)
    log.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "Label": LABEL,
        "ProgramArguments": ["/bin/bash", "-c", "exec /usr/bin/python3 {} report".format(shlex.quote(str(script)))],
        "StartInterval": 3600,
        "StartCalendarInterval": {"Weekday": 3, "Hour": 10, "Minute": 55},
        "StandardOutPath": str(log),
        "StandardErrorPath": str(log),
    }
    with open(str(plist), "wb") as fh:
        plistlib.dump(data, fh)
    domain = "gui/{}".format(os.getuid())
    subprocess.run(["launchctl", "bootout", domain + "/" + LABEL], capture_output=True)
    res = subprocess.run(["launchctl", "bootstrap", domain, str(plist)], capture_output=True, text=True)
    if not script.exists():
        print("warning: {} is missing; sync the skill first".format(script))
    if res.returncode != 0:
        print("launchctl bootstrap failed: {}".format(res.stderr.strip()), file=sys.stderr)
        return 1
    print("installed {}".format(plist))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("count")
    c.add_argument("--since", required=True)
    c.add_argument("--until", required=True)
    c.add_argument("--owa-only", action="store_true")
    c.add_argument("--account", choices=("owa", "main"), default="owa")
    c.add_argument("--by-day", action="store_true")
    for name in ("week", "report"):
        sub.add_parser(name).add_argument("--now")
    m = sub.add_parser("month-text")
    m.add_argument("alias")
    m.add_argument("--preview", action="store_true")
    m.add_argument("--now")
    sub.add_parser("install")
    a = ap.parse_args(argv)
    if a.cmd == "count":
        print(json.dumps(count(parse_iso(a.since), parse_iso(a.until), a.owa_only, a.account, a.by_day)))
        return 0
    if a.cmd == "install":
        return cmd_install()
    now = parse_iso(a.now) if a.now else dt.datetime.now().astimezone()
    if a.cmd == "month-text":
        return cmd_month_text(a.alias, a.preview, now)
    if a.cmd == "week":
        cmd_week(now)
    else:
        cmd_report(now)
    return 0


if __name__ == "__main__":
    sys.exit(main())
