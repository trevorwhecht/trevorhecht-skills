"""Tests for owa_usage.py. Run: python3 -m unittest discover -s macos/skills/trevskills-owa-usage -p 'test_*.py'"""
import datetime as dt
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "owa_usage.py"
PY = "/usr/bin/python3" if os.path.exists("/usr/bin/python3") else sys.executable  # 3.9 on macOS
TZ = "America/Los_Angeles"
OWA_SID = "11111111-aaaa-bbbb-cccc-000000000001"
OTHER_SID = "22222222-aaaa-bbbb-cccc-000000000002"

sys.path.insert(0, str(HERE))
import owa_usage  # noqa: E402


def setUpModule():
    os.environ["TZ"] = TZ
    time.tzset()


def rec(sid, mid, rid, ts, i=0, o=0, cw=0, cr=0):
    return json.dumps({
        "type": "assistant", "sessionId": sid, "requestId": rid, "timestamp": ts,
        "message": {"id": mid, "usage": {
            "input_tokens": i, "output_tokens": o,
            "cache_creation_input_tokens": cw, "cache_read_input_tokens": cr}},
    }) + "\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.home = self.tmp / "home"
        self.other = self.tmp / "other"
        self.bin = self.tmp / "bin"
        for p in (self.home, self.other, self.bin):
            p.mkdir()
        (self.home / ".claude-owa/session-env" / OWA_SID).mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(str(self.tmp))

    def write(self, home, rel, *lines):
        p = home / ".claude/projects/proj" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(str(p), "a") as fh:
            fh.write("".join(lines))

    def usage(self, pct, resets, written=1794893924):
        (self.home / ".claude-owa/usage.json").write_text(json.dumps(
            {"rate_limits": {"seven_day": {"used_percentage": pct, "resets_at": resets}}, "written_at": written}))

    def fake_ssh(self, reachable):
        body = ("#!/bin/sh\nexit 255\n" if not reachable else
                "#!{py}\nimport os, subprocess, sys\na = sys.argv[1:]\ni = a.index('python3')\n"
                "env = dict(os.environ, HOME={home!r})\n"
                "sys.exit(subprocess.call([{py!r}] + a[i + 1:], env=env))\n").format(py=PY, home=str(self.other))
        p = self.bin / "ssh"
        p.write_text(body)
        p.chmod(0o755)

    def run_cli(self, *args, other="fake@host"):
        env = dict(os.environ, HOME=str(self.home), TZ=TZ, OWA_USAGE_OTHER=other,
                   PATH=str(self.bin) + os.pathsep + os.environ["PATH"])
        return subprocess.run([PY, str(SCRIPT)] + list(args), env=env, capture_output=True, text=True)

    def month_file(self, month):
        return self.home / "Library/Mobile Documents/com~apple~CloudDocs/Claude Usage" / (month + ".md")


class TestCount(Base):
    def test_weights_dedup_window(self):
        a = rec(OWA_SID, "msg_a", "req_a", "2026-11-12T10:00:00.000Z", 100, 10, 1000, 10000)
        self.write(self.home, OWA_SID + ".jsonl",
                   a, a,  # same message written twice (one line per content block)
                   rec(OWA_SID, "msg_d", "req_d", "2026-11-11T19:00:00.000Z", 1, 1, 4, 10),  # == since
                   rec(OWA_SID, "msg_b", "req_b", "2026-11-11T18:59:59.999Z", 7, 7, 7, 7),  # before since
                   rec(OWA_SID, "msg_c", "req_c", "2026-11-18T19:00:00.000Z", 9, 9, 9, 9))  # == until
        self.write(self.home, "resumed.jsonl", a)  # resumed transcript repeats the parent's record
        r = self.run_cli("count", "--since", "2026-11-11T11:00:00-08:00", "--until", "2026-11-18T11:00:00-08:00")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), {
            "input": 101, "output": 11, "cache_write": 1004, "cache_read": 10010,
            "weighted": 2412})  # 100+50+1250+1000 + 1+5+5+1

    def test_owa_only_filter(self):
        self.write(self.home, OWA_SID + ".jsonl", rec(OWA_SID, "m1", "r1", "2026-11-12T10:00:00Z", 100))
        self.write(self.home, OWA_SID + "/subagents/agent-x.jsonl", rec(OWA_SID, "m2", "r2", "2026-11-12T10:00:00Z", 20))
        self.write(self.home, OTHER_SID + ".jsonl", rec(OTHER_SID, "m3", "r3", "2026-11-12T10:00:00Z", 3000))
        args = ("count", "--since", "2026-11-11T11:00:00-08:00", "--until", "2026-11-18T11:00:00-08:00")
        r = self.run_cli(*args, "--owa-only")
        self.assertEqual(json.loads(r.stdout)["weighted"], 120)
        self.assertEqual(json.loads(self.run_cli(*args).stdout)["weighted"], 3120)
        shutil.rmtree(str(self.home / ".claude-owa/session-env"))
        r = self.run_cli(*args, "--owa-only")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["weighted"], 0)


ARGS = ("count", "--since", "2026-11-11T11:00:00-08:00", "--until", "2026-11-18T11:00:00-08:00")


class TestMainLeftOut(Base):
    def log(self, *lines):
        p = self.home / ".claude/session-accounts.log"
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(str(p), "wb") as fh:
            for ln in lines:
                fh.write(ln if isinstance(ln, bytes) else ln.encode())

    def weighted(self, *extra):
        r = self.run_cli(*(ARGS + extra))
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["weighted"]

    def test_default_other_hosts(self):
        old = os.environ.pop("OWA_USAGE_OTHER", None)
        try:
            self.assertEqual(owa_usage.other_hosts(), ["chang", "weslee", "korbin"])
        finally:
            if old is not None:
                os.environ["OWA_USAGE_OTHER"] = old
        self.assertNotIn("MacBook-Air", SCRIPT.read_text())

    def test_account_log_skips_main(self):
        s = "33333333-aaaa-bbbb-cccc-000000000003"
        self.write(self.home, s + ".jsonl",
                   rec(s, "m1", "r1", "2026-11-12T10:00:00.900Z", 1),   # owa line at same second
                   rec(s, "m2", "r2", "2026-11-12T11:00:00Z", 10),      # before main line
                   rec(s, "m3", "r3", "2026-11-12T12:00:00.100Z", 100),  # main line at same second
                   rec(s, "m4", "r4", "2026-11-12T13:00:00Z", 1000))
        self.write(self.home, s + "/subagents/agent-a.jsonl", rec(s, "m5", "r5", "2026-11-12T14:00:00Z", 10000))
        self.log("2026-11-12T10:00:00Z " + s + " owa\n", "2026-11-12T12:00:00Z " + s + " main\n")
        self.assertEqual(self.weighted(), 11)
        self.assertEqual(self.weighted("--owa-only"), 0)  # unchanged: not in .claude-owa

    def test_main_config_dir_sessions_skipped(self):
        a, b, c = "4444-a", "4444-b", "4444-c"
        for sid in (a, b, c):
            self.write(self.home, sid + ".jsonl", rec(sid, "m" + sid, "r" + sid, "2026-11-12T10:00:00Z", 1))
        (self.home / ".claude-main/session-env" / a).mkdir(parents=True)
        (self.home / ".claude-main/session-env" / b).mkdir(parents=True)
        (self.home / ".claude/session-env" / b).mkdir(parents=True)
        self.assertEqual(self.weighted(), 2)  # b and c
        self.log("2026-11-12T09:00:00Z " + b + " main\n", "2026-11-12T09:00:00Z " + a + " owa\n")
        self.assertEqual(self.weighted(), 2)  # a counted by log, c; b left out by log

    def test_account_log_missing_or_malformed(self):
        s = "5555-a"
        self.write(self.home, s + ".jsonl", rec(s, "m1", "r1", "2026-11-12T10:00:00Z", 7),
                   rec(s, "m2", "r2", "2026-11-12T12:00:00Z", 70))
        self.assertEqual(self.weighted(), 77)  # no log
        self.log(b"\xff\xfe bad bytes\n", "only two\n", "2026-11-12T09:00:00Z " + s + " guest\n",
                 "notatime " + s + " main\n", "a b c d\n",
                 b"2026-11-12T09:00:00Z " + s.encode() + b" ma\xffin\n",
                 "2026-11-12T11:00:00Z " + s + " main\n")
        self.assertEqual(self.weighted(), 7)  # good line still applies
        (self.home / ".claude/session-accounts.log").unlink()
        (self.home / ".claude/session-accounts.log").mkdir()  # unreadable (a directory)
        self.assertEqual(self.weighted(), 77)

    def test_main_record_repeated_in_another_transcript(self):
        s_main, s_owa = "6666-main", "6666-owa"
        self.log("2026-11-12T09:00:00Z " + s_main + " main\n")
        r_main = rec(s_main, "mx", "rx", "2026-11-12T10:00:00Z", 500)
        r_copy = rec(s_owa, "mx", "rx", "2026-11-12T10:00:00Z", 500)
        for first, second in (("a.jsonl", "b.jsonl"), ("b.jsonl", "a.jsonl")):
            shutil.rmtree(str(self.home / ".claude/projects"), ignore_errors=True)
            self.write(self.home, first, r_main)
            self.write(self.home, second, r_copy)
            self.assertEqual(self.weighted(), 0, (first, second))


class TestWeeks(unittest.TestCase):
    def local(self, s):
        return dt.datetime.fromisoformat(s).astimezone()

    def test_week_bounds_and_month(self):
        cases = [
            ("2026-11-11 10:59", "2026-11-04 11:00"),  # Wednesday before reset
            ("2026-11-11 11:00", "2026-11-11 11:00"),  # Wednesday at reset
            ("2026-11-17 23:00", "2026-11-11 11:00"),  # Tuesday night
        ]
        for now, want in cases:
            start, end = owa_usage.week_bounds(self.local(now))
            self.assertEqual(start.strftime("%Y-%m-%d %H:%M"), want, now)
            self.assertEqual(end - start, dt.timedelta(days=7), now)
            self.assertEqual(end.strftime("%a %H:%M"), "Wed 11:00", now)
        start, end = owa_usage.week_bounds(self.local("2026-10-30 09:00"))
        self.assertEqual(start.strftime("%Y-%m-%d %H:%M"), "2026-10-28 11:00")
        self.assertEqual(end.strftime("%Y-%m-%d %H:%M %z"), "2026-11-04 11:00 -0800")  # PST after DST ends
        self.assertEqual(start.strftime("%z"), "-0700")
        self.assertEqual(end.strftime("%Y-%m"), "2026-11")


class TestWeek(Base):
    def seed(self):
        self.write(self.home, OWA_SID + ".jsonl", rec(OWA_SID, "m1", "r1", "2026-11-12T00:00:00Z", 100, 10, 1000, 10000))
        self.write(self.other, "x.jsonl", rec("any", "m2", "r2", "2026-11-13T00:00:00Z", 600))

    def test_both_macs_and_unreachable(self):
        self.seed()
        self.usage(40, 1795028400)
        self.fake_ssh(True)
        r = self.run_cli("week", "--now", "2026-11-16T12:00")
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.splitlines()
        mine = [l for l in lines if l.startswith("this Mac")]
        other = [l for l in lines if l.startswith("other Mac (fake@host)")]
        self.assertEqual(len(mine), 1, r.stdout)
        self.assertEqual(len(other), 1, r.stdout)
        for want in ("2,400 weighted", "80.0%", "32.0 pts", "$160.00"):
            self.assertIn(want, mine[0])
        for want in ("600 weighted", "20.0%", "8.0 pts", "$40.00"):
            self.assertIn(want, other[0])
        self.assertEqual(lines[-1], "7d: 40% (as of 2026-11-16 21:38)")
        self.assertNotIn("unreachable", r.stdout)

        self.fake_ssh(False)
        (self.home / ".claude-owa/usage.json").write_text("{not json")
        r = self.run_cli("week", "--now", "2026-11-16T12:00")
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.splitlines()
        mine = [l for l in lines if l.startswith("this Mac")]
        self.assertIn("100.0%", mine[0])
        self.assertIn("$200.00", mine[0])
        self.assertFalse([l for l in lines if l.startswith("other Mac (")], r.stdout)
        self.assertIn("other Mac unreachable", lines)
        self.assertEqual(lines[-1], "7d: unknown")

        (self.home / ".claude-owa/usage.json").unlink()
        self.assertEqual(self.run_cli("week", "--now", "2026-11-16T12:00").stdout.splitlines()[-1], "7d: unknown")


    def test_two_other_macs(self):
        self.seed()
        self.usage(40, 1795028400)
        third = self.tmp / "third"
        third.mkdir()
        self.write(third, "y.jsonl", rec("any", "m9", "r9", "2026-11-13T00:00:00Z", 1000))
        homes = {"a@one": self.other, "b@two": third}
        body = ("#!{py}\nimport os, subprocess, sys\na = sys.argv[1:]\nh = a[a.index('--') + 1]\n"
                "homes = {homes!r}\n"
                "if h not in homes: sys.exit(255)\n"
                "sys.exit(subprocess.call([{py!r}] + a[a.index('python3') + 1:], env=dict(os.environ, HOME=homes[h])))\n"
                ).format(py=PY, homes={k: str(v) for k, v in homes.items()})
        ssh = self.bin / "ssh"
        ssh.write_text(body)
        ssh.chmod(0o755)
        r = self.run_cli("week", "--now", "2026-11-16T12:00", other="a@one,b@two")
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.splitlines()
        self.assertEqual(len([l for l in lines if l.startswith("other Mac (")]), 2, r.stdout)
        mine = [l for l in lines if l.startswith("this Mac")][0]
        for want in ("2,400 weighted", "60.0%", "$120.00"):
            self.assertIn(want, mine)
        self.assertIn("1,000 weighted", [l for l in lines if l.startswith("other Mac (b@two)")][0])
        self.assertNotIn("unreachable", r.stdout)
        r = self.run_cli("week", "--now", "2026-11-16T12:00", other="a@one,c@down")
        lines = r.stdout.splitlines()
        self.assertEqual(len([l for l in lines if l.startswith("other Mac (")]), 1, r.stdout)
        self.assertIn("other Mac unreachable", lines)
        self.assertIn("  down: c@down", lines)
        self.assertNotIn("  down: a@one", lines)
        # report: one column per host; pending when any is down, old value kept
        self.assertEqual(self.run_cli("report", "--now", "2026-11-16T12:00", other="a@one,b@two").returncode, 0)
        text = self.month_file("2026-11").read_text()
        self.assertIn("| 2026-11-11 -> 2026-11-18 | 2,400 | 600 | 1,000 | 60.0% | 15.0% | 25.0% |", text)
        self.assertIn("in progress |", text)
        self.assertEqual(self.run_cli("report", "--now", "2026-11-16T12:00", other="a@one,c@down").returncode, 0)
        text = self.month_file("2026-11").read_text()
        self.assertIn("| 2026-11-11 -> 2026-11-18 | 2,400 | 600 | - | 1,000 | 60.0% | 15.0% | - | 25.0% |", text)
        self.assertIn("other Mac pending |", text)

    def test_empty_override_means_no_other(self):
        self.seed()
        self.fake_ssh(True)
        r = self.run_cli("week", "--now", "2026-11-16T12:00", other="")
        self.assertFalse([l for l in r.stdout.splitlines() if l.startswith("other Mac")], r.stdout)


W1_END = 1793818800  # 2026-11-04 11:00 PST
W2_END = 1794423600  # 2026-11-11 11:00 PST


class TestReport(Base):
    def seed(self):
        self.write(self.home, OWA_SID + ".jsonl",
                   rec(OWA_SID, "a1", "r", "2026-10-29T00:00:00Z", 300),
                   rec(OWA_SID, "a2", "r", "2026-11-05T00:00:00Z", 100))
        self.write(self.other, "x.jsonl",
                   rec("s", "b1", "r", "2026-10-30T00:00:00Z", 100),
                   rec("s", "b2", "r", "2026-11-06T00:00:00Z", 500))

    def test_row_and_totals(self):
        self.seed()
        self.fake_ssh(True)
        self.usage(90, W1_END)
        self.assertEqual(self.run_cli("report", "--now", "2026-11-03T12:00").returncode, 0)
        self.usage(55, W2_END)
        r = self.run_cli("report", "--now", "2026-11-10T12:00")
        self.assertEqual(r.returncode, 0, r.stderr)
        text = self.month_file("2026-11").read_text()
        lines = text.splitlines()
        self.assertIn("Total $200: this Mac $80.00 (40.0%), fake@host $120.00 (60.0%)", lines[:3])
        rows = [l for l in lines if l.startswith("| 20")]
        self.assertEqual(rows, [
            "| 2026-10-28 -> 2026-11-04 | 300 | 100 | 75.0% | 25.0% | 90% | $60.00 | $20.00 | final |",
            "| 2026-11-04 -> 2026-11-11 | 100 | 500 | 16.7% | 83.3% | 55% | $20.00 | $100.00 | in progress |",
        ])
        dollars = [float(c.strip()[1:]) for l in rows for c in l.split("|")[7:9]]
        self.assertAlmostEqual(sum(dollars), 200.0, delta=0.01)

    def test_cents_sum_with_thirds(self):
        self.assertEqual(sum(owa_usage.cents_split([1, 1, 1, 1, 1, 1, 1], 20000)), 20000)
        self.assertEqual(owa_usage.cents_split([1, 1, 1], 20000), [6667, 6667, 6666])

    def test_rerun_no_duplicate_and_backfill(self):
        self.seed()
        self.fake_ssh(False)
        self.assertEqual(self.run_cli("report", "--now", "2026-11-10T12:00").returncode, 0)
        f = self.month_file("2026-11")
        first = f.read_text()
        self.assertIn("| 2026-11-04 -> 2026-11-11 | 100 | - | 100.0% | - | - | $200.00 | $0.00 | other Mac pending |", first)
        self.run_cli("report", "--now", "2026-11-10T12:00")
        self.assertEqual(f.read_text(), first)
        self.assertEqual(first.count("| 2026-11-04 "), 1)

        self.fake_ssh(True)
        self.run_cli("report", "--now", "2026-11-12T12:00")
        rows = [l for l in f.read_text().splitlines() if l.startswith("| 20")]
        self.assertEqual(rows[0], "| 2026-11-04 -> 2026-11-11 | 100 | 500 | 16.7% | 83.3% | - | $33.33 | $166.67 | final |")
        self.assertTrue(rows[1].startswith("| 2026-11-11 -> 2026-11-18 | 0 |"), rows[1])
        self.assertTrue(rows[1].endswith("| in progress |"), rows[1])

        # A final row is never recounted, even when new records land in its window.
        self.write(self.home, OWA_SID + ".jsonl", rec(OWA_SID, "late", "r", "2026-11-07T00:00:00Z", 9999))
        self.run_cli("report", "--now", "2026-11-12T12:00")
        self.assertEqual([l for l in f.read_text().splitlines() if l.startswith("| 2026-11-04")], rows[:1])


    def fake_ssh_hosts(self, homes):
        """ssh shim: homes maps host alias -> home dir of that Mac, or None when it is down."""
        lines = ["#!" + PY, "import os, subprocess, sys",
                 "a = sys.argv[1:]", "host = a[a.index('--') + 1]",
                 "homes = {!r}".format(dict((h, str(v) if v else None) for h, v in homes.items())),
                 "if not homes.get(host): sys.exit(255)",
                 "i = a.index('python3')",
                 "sys.exit(subprocess.call([{!r}] + a[i + 1:], env=dict(os.environ, HOME=homes[host])))".format(PY)]
        p = self.bin / "ssh"
        p.write_text("\n".join(lines) + "\n")
        p.chmod(0o755)

    def two_macs(self):
        self.chang, self.wes = self.tmp / "chang", self.tmp / "wes"
        self.write(self.home, OWA_SID + ".jsonl", rec(OWA_SID, "a2", "r", "2026-11-05T00:00:00Z", 100))
        self.write(self.chang, "x.jsonl", rec("s", "b1", "r", "2026-11-06T00:00:00Z", 200))
        self.write(self.wes, "y.jsonl", rec("s", "b2", "r", "2026-11-06T00:00:00Z", 300))

    def rows_of(self, month):
        return [l for l in self.month_file(month).read_text().splitlines() if l.startswith("| 20")]

    def test_one_column_per_host_sums_to_200(self):
        self.two_macs()
        self.fake_ssh_hosts({"chang": self.chang, "weslee": self.wes})
        r = self.run_cli("report", "--now", "2026-11-10T12:00", other="chang,weslee")
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = self.month_file("2026-11").read_text().splitlines()
        self.assertIn("Total $200: this Mac $33.33 (16.7%), chang $66.67 (33.3%), weslee $100.00 (50.0%)", lines)
        self.assertIn("| Week | This Mac | chang | weslee | This Mac % | chang % | weslee % | 7d % "
                      "| This Mac $ | chang $ | weslee $ | Status |", lines)
        self.assertEqual(self.rows_of("2026-11"), [
            "| 2026-11-04 -> 2026-11-11 | 100 | 200 | 300 | 16.7% | 33.3% | 50.0% | - "
            "| $33.33 | $66.67 | $100.00 | in progress |"])

    def test_cents_sum_exactly_with_two_hosts(self):
        self.two_macs()
        self.write(self.chang, "z.jsonl", rec("s", "b3", "r", "2026-11-07T00:00:00Z", 1))
        self.fake_ssh_hosts({"chang": self.chang, "weslee": self.wes})
        self.run_cli("report", "--now", "2026-11-10T12:00", other="chang,weslee")
        cells = [c.strip() for l in self.rows_of("2026-11") for c in l.split("|")[9:12]]
        total = sum(int(c.replace("$", "").replace(".", "")) for c in cells)
        self.assertEqual(total, 20000)

    def test_one_host_down_keeps_old_number(self):
        self.two_macs()
        self.fake_ssh_hosts({"chang": self.chang, "weslee": None})
        self.run_cli("report", "--now", "2026-11-10T12:00", other="chang,weslee")
        row = self.rows_of("2026-11")[0]
        self.assertTrue(row.startswith("| 2026-11-04 -> 2026-11-11 | 100 | 200 | - |"), row)
        self.assertTrue(row.endswith("| other Mac pending |"), row)
        self.fake_ssh_hosts({"chang": None, "weslee": self.wes})
        self.run_cli("report", "--now", "2026-11-10T12:00", other="chang,weslee")
        row = self.rows_of("2026-11")[0]
        self.assertTrue(row.startswith("| 2026-11-04 -> 2026-11-11 | 100 | 200 | 300 |"), row)
        self.assertTrue(row.endswith("| other Mac pending |"), row)
        self.fake_ssh_hosts({"chang": self.chang, "weslee": self.wes})
        self.run_cli("report", "--now", "2026-11-10T12:00", other="chang,weslee")
        self.assertTrue(self.rows_of("2026-11")[0].endswith("| in progress |"))

    OLD_HEAD = ("| Week | This Mac | This Mac % | Other Mac | Other Mac % | 7d % "
                "| This Mac $ | Other Mac $ | Status |")

    def old_file(self, rows, month="2026-11"):
        f = self.month_file(month)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("# Claude Usage {}\n\nTotal $200: x\n\n{}\n|---|\n{}\n".format(
            month, self.OLD_HEAD, "\n".join(rows)))
        return f

    def test_old_format_rows(self):
        self.two_macs()
        self.fake_ssh_hosts({"chang": self.chang, "weslee": self.wes})
        f = self.old_file([
            "| 2026-10-28 -> 2026-11-04 | 300 | 75.0% | 100 | 25.0% | 90% | $60.00 | $20.00 | final |",
            "| 2026-11-04 -> 2026-11-11 | 100 | 16.7% | 500 | 83.3% | - | $33.33 | $166.67 | in progress |"])
        r = self.run_cli("report", "--now", "2026-11-10T12:00", other="chang,weslee")
        self.assertEqual(r.returncode, 0, r.stderr)
        text = f.read_text()
        self.assertIn("| Week | This Mac | chang | weslee | other (before split) | This Mac % ", text)
        rows = self.rows_of("2026-11")
        self.assertTrue(rows[0].startswith("| 2026-10-28 -> 2026-11-04 | 300 | - | - | 100 |"), rows[0])
        self.assertTrue(rows[1].startswith("| 2026-11-04 -> 2026-11-11 | 100 | 200 | 300 | - |"), rows[1])
        self.assertIn("other (before split) $", text.splitlines()[2])
        # A file with no old final row has no such column.
        g = self.month_file("2026-12")
        self.assertNotIn("before split", self.month_file("2026-11").read_text().replace(text, "") + "")
        self.run_cli("report", "--now", "2026-12-09T12:00", other="chang,weslee")
        self.assertNotIn("before split", g.read_text())

    def test_old_in_progress_all_hosts_down_keeps_lump(self):
        self.two_macs()
        self.fake_ssh_hosts({"chang": None, "weslee": None})
        self.old_file(["| 2026-11-04 -> 2026-11-11 | 100 | 16.7% | 500 | 83.3% | - | $33.33 | $166.67 | in progress |"])
        self.run_cli("report", "--now", "2026-11-10T12:00", other="chang,weslee")
        row = self.rows_of("2026-11")[0]
        self.assertTrue(row.startswith("| 2026-11-04 -> 2026-11-11 | 100 | - | - | 500 |"), row)

    def test_all_final_file_not_rewritten(self):
        self.fake_ssh_hosts({"chang": None})
        f = self.old_file(["| 2026-10-28 -> 2026-11-04 | 300 | 75.0% | 100 | 25.0% | 90% | $60.00 | $20.00 | final |"],
                          month="2026-10")
        os.utime(str(f), (1000000000, 1000000000))
        before = f.read_bytes()
        self.run_cli("report", "--now", "2026-11-10T12:00", other="chang")
        self.assertEqual(f.read_bytes(), before)
        self.assertEqual(int(f.stat().st_mtime), 1000000000)

    def test_extra_host_column_kept(self):
        self.two_macs()
        self.fake_ssh_hosts({"chang": self.chang})
        f = self.month_file("2026-11")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("# Claude Usage 2026-11\n\nTotal\n\n"
                     "| Week | This Mac | chang | gone | This Mac % | chang % | gone % | 7d % "
                     "| This Mac $ | chang $ | gone $ | Status |\n|---|\n"
                     "| 2026-10-28 -> 2026-11-04 | 300 | 100 | 50 | 66.7% | 22.2% | 11.1% | 90% "
                     "| $1.00 | $1.00 | $1.00 | final |\n")
        self.run_cli("report", "--now", "2026-11-10T12:00", other="chang")
        text = f.read_text()
        self.assertIn("| Week | This Mac | chang | gone | This Mac % | chang % | gone % |", text)
        rows = self.rows_of("2026-11")
        self.assertTrue(rows[0].startswith("| 2026-10-28 -> 2026-11-04 | 300 | 100 | 50 |"), rows[0])
        self.assertTrue(rows[1].startswith("| 2026-11-04 -> 2026-11-11 | 100 | 200 | - |"), rows[1])


class TestInstall(Base):
    @unittest.skipUnless(shutil.which("plutil"), "plutil is macOS-only")
    def test_plist(self):
        log = self.tmp / "launchctl.log"
        p = self.bin / "launchctl"
        p.write_text("#!/bin/sh\necho \"$@\" >> '{}'\n".format(log))
        p.chmod(0o755)
        r = self.run_cli("install")
        self.assertEqual(r.returncode, 0, r.stderr)
        plist = self.home / "Library/LaunchAgents/com.trevskills.owa-usage.plist"
        self.assertEqual(subprocess.run(["plutil", "-lint", str(plist)], capture_output=True).returncode, 0)
        with open(str(plist), "rb") as fh:
            data = plistlib.load(fh)
        args = data["ProgramArguments"]
        self.assertEqual(args, ["/bin/bash", "-c", "exec /usr/bin/python3 {}/.claude/skills/trevskills-owa-usage/owa_usage.py report".format(self.home)])
        for path in [data["StandardOutPath"], data["StandardErrorPath"]]:
            self.assertTrue(path.startswith("/"), path)
            self.assertNotIn(str(HERE), path)
        self.assertTrue(data["StandardOutPath"].startswith(str(self.home) + "/"))
        self.assertEqual(data["StartInterval"], 3600)
        self.assertEqual(data["StartCalendarInterval"], {"Weekday": 3, "Hour": 10, "Minute": 55})
        self.assertIn("bootstrap gui/{} {}".format(os.getuid(), plist), log.read_text())


class TestDataless(Base):
    def test_downloads_before_read(self):
        f = self.tmp / "2026-12.md"
        f.write_text("")
        state = {"dataless": True}
        calls = []
        orig_run = owa_usage.subprocess.run

        def fake_run(cmd, **kw):
            calls.append(cmd)
            state["dataless"] = False
            return subprocess.CompletedProcess(cmd, 0)

        with mock.patch.object(owa_usage, "is_dataless", lambda p: state["dataless"]), \
                mock.patch.object(owa_usage.subprocess, "run", fake_run):
            owa_usage.parse_rows(f)
        self.assertEqual(calls, [["brctl", "download", "--", str(f)]])

    def test_local_file_not_downloaded(self):
        f = self.tmp / "2026-12.md"
        f.write_text("")
        with mock.patch.object(owa_usage.subprocess, "run") as run:
            owa_usage.parse_rows(f)
        run.assert_not_called()

    def test_waits_until_readable(self):
        f = self.tmp / "2026-12.md"
        f.write_text("")
        n = {"left": 3}

        def dataless(p):
            n["left"] -= 1
            return n["left"] > 0

        sleeps = []
        with mock.patch.object(owa_usage, "is_dataless", dataless), \
                mock.patch.object(owa_usage.subprocess, "run"):
            owa_usage.ensure_local(f, sleep=sleeps.append)
        self.assertEqual(len(sleeps), 1)
    def test_one_deadline_shared_by_brctl_and_poll(self):
        f = self.tmp / "2026-12.md"
        f.write_text("")
        clock = {"t": 1000.0}
        seen = {}

        def fake_run(cmd, **kw):
            seen["timeout"] = kw["timeout"]
            clock["t"] += 50
            return subprocess.CompletedProcess(cmd, 0)

        def sleep(n):
            clock["t"] += n
            slept.append(n)

        slept = []
        with mock.patch.object(owa_usage, "is_dataless", lambda p: True), \
                mock.patch.object(owa_usage.subprocess, "run", fake_run), \
                mock.patch.object(owa_usage.time, "monotonic", lambda: clock["t"]):
            owa_usage.ensure_local(f, sleep=sleep)
        self.assertEqual(seen["timeout"], 60)
        self.assertLessEqual(sum(slept), 10)
        self.assertLessEqual(clock["t"] - 1000.0, 60)

MAIN_SID = "33333333-aaaa-bbbb-cccc-000000000003"
DIR_MAIN_SID = "44444444-aaaa-bbbb-cccc-000000000004"


class TestDays(Base):
    def log_main(self, home, sid):
        p = home / ".claude/session-accounts.log"
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(str(p), "a") as fh:
            fh.write("2026-11-01T00:00:00Z {} main\n".format(sid))

    def cli(self, *args, other="a@one", main="a@one"):
        env = dict(os.environ, HOME=str(self.home), TZ=TZ, OWA_USAGE_OTHER=other, OWA_USAGE_MAIN_HOSTS=main,
                   PATH=str(self.bin) + os.pathsep + os.environ["PATH"])
        return subprocess.run([PY, str(SCRIPT)] + list(args), env=env, capture_output=True, text=True)

    def days(self):
        return json.loads((self.home / "Library/Application Support/owa-usage/days.json").read_text())

    def test_by_day_split_at_midnight(self):
        a = rec(OWA_SID, "ma", "ra", "2026-11-17T07:59:59.000Z", 100)
        b = rec(OWA_SID, "mb", "rb", "2026-11-17T08:00:00.000Z", 20, 2)
        self.write(self.home, OWA_SID + ".jsonl", a, b)
        self.write(self.home, "resumed.jsonl", b)
        r = self.run_cli(*ARGS, "--by-day")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), {"2026-11-16": 100, "2026-11-17": 30})

    def test_main_vs_owa_records(self):
        (self.home / ".claude-main/session-env" / DIR_MAIN_SID).mkdir(parents=True)
        self.log_main(self.home, MAIN_SID)
        ts = "2026-11-12T10:00:00.000Z"
        self.write(self.home, "a.jsonl", rec(OWA_SID, "m1", "r1", ts, 1), rec(MAIN_SID, "m2", "r2", ts, 20),
                   rec(DIR_MAIN_SID, "m3", "r3", ts, 300), rec(OTHER_SID, "m4", "r4", ts, 4000),
                   rec(MAIN_SID, "m1", "r1", ts, 1), rec(OWA_SID, "m5", "r5", ts, 50000))  # a key marked main in any transcript is main
        w = lambda *a: json.loads(self.run_cli(*ARGS, *a).stdout)["weighted"]
        self.assertEqual(w(), 54000)
        self.assertEqual(w("--account", "main"), 321)
        self.assertEqual(w("--account", "main", "--owa-only"), 4321)
        shutil.rmtree(str(self.home / ".claude-owa/session-env" / OWA_SID))
        self.assertEqual(w("--account", "main", "--owa-only"), 54321)

    def two_homes(self):
        self.write(self.home, OWA_SID + ".jsonl", rec(OWA_SID, "h1", "r", "2026-11-10T20:00:00Z", 100))
        self.write(self.home, "m.jsonl", rec(MAIN_SID, "h2", "r", "2026-11-11T20:00:00Z", 10))
        self.log_main(self.home, MAIN_SID)
        self.write(self.other, "o.jsonl", rec("s", "o1", "r", "2026-11-12T20:00:00Z", 1000),
                   rec(MAIN_SID, "o2", "r", "2026-11-13T20:00:00Z", 7))
        self.log_main(self.other, MAIN_SID)
        body = ("#!{py}\nimport os, subprocess, sys\na = sys.argv[1:]\n"
                "sys.exit(subprocess.call([{py!r}] + a[a.index('python3') + 1:], env=dict(os.environ, HOME={h!r})))\n"
                ).format(py=PY, h=str(self.other))
        (self.bin / "ssh").write_text(body)
        (self.bin / "ssh").chmod(0o755)

    def test_report_fills_both_accounts(self):
        self.two_homes()
        r = self.cli("report", "--now", "2026-11-16T12:00")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = self.days()
        self.assertEqual(d["owa"]["this"], {"2026-11-10": 100})
        self.assertEqual(d["owa"]["a@one"], {"2026-11-12": 1000})
        self.assertEqual(d["main"]["this"], {"2026-11-11": 10})
        self.assertEqual(d["main"]["a@one"], {"2026-11-13": 7})
        self.assertTrue(d["seeded"])

    def test_down_host_and_smaller_recount_keep_days(self):
        self.two_homes()
        self.cli("report", "--now", "2026-11-16T12:00")
        self.fake_ssh(False)
        self.assertEqual(self.cli("report", "--now", "2026-11-16T12:00").returncode, 0)
        d = self.days()
        self.assertEqual(d["owa"]["a@one"], {"2026-11-12": 1000})
        self.assertEqual(d["main"]["a@one"], {"2026-11-13": 7})
        self.two_homes()
        (self.other / ".claude/projects/proj/o.jsonl").write_text(
            rec("s", "o1", "r", "2026-11-12T20:00:00Z", 400) + rec("s", "o3", "r", "2026-11-14T20:00:00Z", 50))
        self.assertEqual(self.cli("report", "--now", "2026-11-16T12:00").returncode, 0)
        self.assertEqual(self.days()["owa"]["a@one"], {"2026-11-12": 1000, "2026-11-14": 50})

    def test_seed_adds_only_difference(self, ssh_up=False):
        old = TestReport.OLD_HEAD
        def month(m, rows):
            f = self.month_file(m)
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("# Claude Usage {}\n\nTotal $200: x\n\n{}\n|---|\n{}\n".format(m, old, "\n".join(rows)))
        month("2026-11", [
            "| 2026-11-25 -> 2026-12-02 | 5 | 1.0% | 65,633,309 | 99.0% | - | $1.00 | $199.00 | other Mac pending |",
            "| 2026-11-18 -> 2026-11-25 | 5 | 1.0% | 1,000 | 99.0% | - | $1.00 | $199.00 | final |"])
        month("2026-12", ["| 2026-12-02 -> 2026-12-09 | 5 | 1.0% | 999,999,999 | 99.0% | - | $1.00 | $199.00 | final |"])
        store = self.home / "Library/Application Support/owa-usage/days.json"
        store.parent.mkdir(parents=True)
        store.write_text(json.dumps({"owa": {"chang": {
            "2026-11-26": 30000000, "2026-11-28": 30000000, "2026-11-19": 5000, "2026-12-03": 1}}}))
        want = {"2026-11-26": 35633309, "2026-11-28": 30000000, "2026-11-19": 5000, "2026-12-03": 1}
        if ssh_up:
            self.two_homes()  # chang answers, with only a 2026-11-12 record of 1000
            want["2026-11-12"] = 1000
        else:
            self.fake_ssh(False)
        r = self.cli("report", "--now", "2026-12-04T12:00", other="chang", main="")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.days()["owa"]["chang"], want)
        if ssh_up:  # the recount really dropped the lump from the month file before the seed ran
            self.assertNotIn("65,633,309", self.month_file("2026-11").read_text())
        self.assertTrue(self.days()["seeded"])
        self.cli("report", "--now", "2026-12-04T12:00", other="chang", main="")
        self.assertEqual(self.days()["owa"]["chang"], want)

    def test_first_run_failure_keeps_lump(self):
        old = TestReport.OLD_HEAD
        f = self.month_file("2026-11")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("# Claude Usage 2026-11\n\nTotal $200: x\n\n{}\n|---|\n{}\n".format(old,
            "| 2026-11-25 -> 2026-12-02 | 5 | 1.0% | 65,633,309 | 99.0% | - | $1.00 | $199.00 | other Mac pending |"))
        store = self.home / "Library/Application Support/owa-usage/days.json"
        store.parent.mkdir(parents=True)
        store.write_text("not json")
        self.two_homes()
        r = self.cli("report", "--now", "2026-12-04T12:00", other="chang", main="")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("days.json not updated", r.stderr)
        self.assertIn("65,633,309", f.read_text())
        store.write_text(json.dumps({"owa": {"chang": {"2026-11-26": 30000000, "2026-11-28": 30000000}}}))
        r = self.cli("report", "--now", "2026-12-04T12:00", other="chang", main="")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = self.days()
        self.assertEqual(d["owa"]["chang"]["2026-11-26"], 35633309)
        self.assertEqual(d["owa"]["chang"]["2026-11-28"], 30000000)
        self.assertTrue(d["seeded"])

    def test_remote_days_run_in_parallel(self):
        import threading
        barrier = threading.Barrier(3, timeout=30)

        def fake(host, since, until, account):
            barrier.wait()
            return {"2026-11-12": len(host)}

        with mock.patch.dict(os.environ, {"HOME": str(self.home), "OWA_USAGE_OTHER": "a,bb",
                                          "OWA_USAGE_MAIN_HOSTS": "ccc"}), \
                mock.patch.object(owa_usage, "remote_days", fake):
            owa_usage.update_days(dt.datetime(2026, 11, 16, 12, 0).astimezone(), {})
        d = self.days()
        self.assertEqual(d["owa"]["a"], {"2026-11-12": 1})
        self.assertEqual(d["owa"]["bb"], {"2026-11-12": 2})
        self.assertEqual(d["main"]["ccc"], {"2026-11-12": 3})

    def test_failed_write_removes_tmp(self):
        self.two_homes()
        d = self.home / "Library/Application Support/owa-usage"
        with mock.patch.dict(os.environ, {"HOME": str(self.home), "OWA_USAGE_OTHER": "", "OWA_USAGE_MAIN_HOSTS": ""}), \
                mock.patch.object(owa_usage.os, "replace", side_effect=OSError("boom")):
            with self.assertRaises(OSError):
                owa_usage.update_days(dt.datetime(2026, 11, 16, 12, 0).astimezone(), {})
        self.assertEqual(list(d.glob("days.json.tmp*")), [])

    def test_seed_uses_lump_read_before_recount_when_host_answers(self):
        self.test_seed_adds_only_difference(ssh_up=True)

    def test_cache_error_does_not_fail_report(self):
        self.two_homes()
        store = self.home / "Library/Application Support/owa-usage/days.json"
        store.parent.mkdir(parents=True)
        store.write_text("not json")
        r = self.cli("report", "--now", "2026-11-16T12:00")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("days.json not updated", r.stderr)
        self.assertEqual(store.read_text(), "not json")
        self.assertTrue(self.month_file("2026-11").exists())
        shutil.rmtree(str(store.parent))
        store.parent.write_text("a file")
        r = self.cli("report", "--now", "2026-11-16T12:00")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("days.json not updated", r.stderr)

class TestMonthText(Base):
    TO = "+15550001234"

    def cli(self, *args, other="", main=""):
        env = dict(os.environ, HOME=str(self.home), TZ=TZ, OWA_USAGE_OTHER=other, OWA_USAGE_MAIN_HOSTS=main,
                   PATH=str(self.bin) + os.pathsep + os.environ["PATH"])
        return subprocess.run([PY, str(SCRIPT)] + list(args), env=env, capture_output=True, text=True)

    def texts_file(self):
        return self.home / ".config/owa-usage/texts.json"

    def set_texts(self, auto_send=False, last=None):
        p = self.texts_file()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"chang": {
            "name": "Pat", "to": self.TO, "start_day": 16, "first_day": "2026-11-16",
            "auto_send": auto_send, "last_sent_period": last}}))

    def set_days(self, owa, main):
        p = self.home / "Library/Application Support/owa-usage/days.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"owa": owa, "main": main, "seeded": True}))

    def queued(self, suffix):
        return sorted((self.home / ".claude/scheduled-texts").glob("imsg-at.*." + suffix))

    def fake_down_ssh(self):
        (self.bin / "ssh").write_text("#!/bin/sh\nexit 255\n")
        (self.bin / "ssh").chmod(0o755)

    def test_period_math(self):
        d = dt.date
        self.assertEqual(owa_usage.period_for(d(2026, 12, 18), 16, d(2026, 11, 16)), (d(2026, 11, 16), d(2026, 12, 15)))
        self.assertIsNone(owa_usage.period_for(d(2026, 12, 10), 16, d(2026, 11, 16)))
        self.assertEqual(owa_usage.period_for(d(2027, 3, 31), 31, d(2026, 1, 1)), (d(2027, 2, 28), d(2027, 3, 30)))
        self.assertEqual(owa_usage.period_for(d(2027, 2, 28), 31, d(2026, 1, 1)), (d(2027, 1, 31), d(2027, 2, 27)))
        self.assertEqual(owa_usage.period_for(d(2027, 1, 16), 16, d(2026, 1, 1)), (d(2026, 12, 16), d(2027, 1, 15)))

    def share_setup(self):
        self.set_texts()
        self.set_days(
            {"chang": {"2026-11-15": 5000, "2026-11-16": 60, "2026-12-15": 40, "2026-12-16": 7000},
             "this": {"2026-11-20": 900, "2026-12-20": 1}},
            {"chang": {"2026-11-20": 25}, "shopmac": {"2026-12-01": 975}})

    def test_share_and_dollars_text(self):
        self.share_setup()
        r = self.cli("month-text", "chang", "--preview", "--now", "2026-12-18T12:00")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, (
            "Hey Pat, here's your Claude use for Nov 16 to Dec 15: OWA account 10.0%, about $20.00 of the $200 plan. "
            "Main account 2.5%, about $5.00 of the $200 plan. Just so you can see it, nothing to pay.\n"))
        self.set_days({"chang": {"2026-12-16": 5}}, {})
        r = self.cli("month-text", "chang", "--preview", "--now", "2026-12-18T12:00")
        self.assertIn("OWA account 0.0%, about $0.00 of the $200 plan. Main account 0.0%, about $0.00 of", r.stdout)

    def test_preview_writes_nothing(self):
        self.share_setup()
        before = self.texts_file().read_text()
        r = self.cli("month-text", "chang", "--preview", "--now", "2026-12-18T12:00")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.home / ".claude/scheduled-texts").exists())
        self.assertEqual(self.texts_file().read_text(), before)
        for ch in "-\u2013\u2014":
            self.assertNotIn(ch, r.stdout)
        r = self.cli("month-text", "nobody", "--preview", "--now", "2026-12-18T12:00")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("nobody", r.stderr)

    def test_one_pair_per_period(self):
        self.share_setup()
        self.set_texts(auto_send=True)
        self.assertEqual(self.cli("report", "--now", "2026-12-18T12:00").returncode, 0)
        (to,), (txt,) = self.queued("to"), self.queued("txt")
        sent_to, sent_txt = to.read_text(), txt.read_text()
        self.assertEqual(self.cli("report", "--now", "2026-12-18T13:00").returncode, 0)
        self.assertEqual(len(self.queued("to")), 1)  # same period, no second pair
        to.unlink()  # the poller took it
        txt.unlink()
        for now in ("2026-12-18T14:00", "2026-12-19T09:00"):
            r = self.cli("report", "--now", now)
            self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.queued("to"), [])
        self.assertRegex(to.name, r"^imsg-at\.\d+\.1234\.to$")
        self.assertEqual(sent_to, self.TO)
        self.assertIn("OWA account", sent_txt)
        self.assertEqual(json.loads(self.texts_file().read_text())["chang"]["last_sent_period"], "2026-11-16")

    def test_auto_send_false_sends_nothing(self):
        self.share_setup()
        before = self.texts_file().read_text()
        self.assertEqual(self.cli("report", "--now", "2026-12-18T12:00").returncode, 0)
        self.assertEqual(self.queued("to"), [])
        self.set_texts(auto_send=True)
        before = self.texts_file().read_text()
        self.assertEqual(self.cli("report", "--now", "2026-12-10T12:00").returncode, 0)  # no full period yet
        self.assertEqual(self.cli("report", "--now", "2026-12-15T12:00").returncode, 0)
        self.assertEqual(self.queued("to"), [])
        self.assertEqual(self.texts_file().read_text(), before)

    def test_down_host_waits_three_days(self):
        self.share_setup()
        self.set_texts(auto_send=True)
        self.fake_down_ssh()
        for now in ("2026-12-16T12:00", "2026-12-18T12:00"):
            r = self.cli("report", "--now", now, other="x@down")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(self.queued("to"), [])
        r = self.cli("report", "--now", "2026-12-19T12:00", other="x@down")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(self.queued("to")), 1)
        self.assertEqual(len(self.queued("txt")), 1)

    def test_bad_texts_json_does_not_fail_report(self):
        self.share_setup()
        self.texts_file().write_text("not json")
        r = self.cli("report", "--now", "2026-12-18T12:00")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("monthly text not queued", r.stderr)
        self.assertEqual(self.queued("to"), [])


if __name__ == "__main__":
    unittest.main()
