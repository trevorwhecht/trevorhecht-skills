"""Restart advice in `report`. Run: python3 -m unittest discover -s macos/skills/trevskills-mac-cleanup -p 'test_*.py'"""
import json, os, subprocess, tempfile, unittest
from pathlib import Path

TOP = "Processes: 600 total\nPhysMem: 31G used\n\nPID    COMMAND          MEM\n4766   next-server (v15 23G\n"
# ps stub: `ps -o ppid=,comm= -p <pid>` and `ps -o etime= -p <pid>`. 4766 is next-server, or the Virtualization VM
# when the test asks for it; its parent is launchd (orphan),
# ghostty's zsh (900) or a claude CLI (700) whose parent is launchd; 4766 is 2 days old unless `etime` says otherwise.
PS = """#!/bin/sh
for a; do p="$a"; done
if [ "$2" = "etime=" ]; then [ "$p" = 4766 ] && printf '%s\\n' '{etime}'; exit 0; fi
case "$p" in
  4766) echo "{ppid} {name}" ;;
  900) echo "  800 /bin/zsh" ;;
  800) echo "    1 /Applications/Ghostty.app/Contents/MacOS/ghostty" ;;
  700) echo "    1 /Users/x/.local/bin/claude" ;;
esac
"""
# lsof stub: `lsof -a -d cwd -p <pid> -Fn` prints the cwd as an `n` line, or nothing when `cwd` is empty;
# `lsof -p <pid> -Fn` (no `-d cwd`) prints the open files from the `vmfiles` file beside it.
LSOF = """#!/bin/sh
case " $* " in
  *" cwd "*) [ -n '{cwd}' ] && printf 'p4766\\nfcwd\\nn%s\\n' '{cwd}'; exit 0 ;;
esac
cat "$(dirname "$0")/vmfiles" 2>/dev/null
exit 0
"""
VM = "/System/Library/Frameworks/Virtualization.framework/Versions/A/XPCServices/com.apple.Virtualization.VirtualMachine.xpc/Contents/MacOS/com.apple.Virtualization.VirtualMachine"
DOCKER_RAW = "/Users/x/Library/Containers/com.docker.docker/Data/vms/0/data/Docker.raw"
PARENT = {"launchd": "    1", "ghostty": "  900", "claude": "  700"}

def report(up, swap_mb, owned=False, chain="launchd", etime="2-03:04:05", cwd="/Users/x/repo", code=False,
           name="next-server (v15.1.0)", vm_files=(), projects=None, skills=None, free_disk=None):
    # stub uptime, swap, top, ps, lsof; throwaway HOME because report writes ~/.mac-cleanup. `projects` maps a repo
    # name to its scrum/project.md text (listed in ~/.claude/trevskills-scrum/projects.json); `skills` maps a skill
    # name to its SKILL.md text under ~/.claude/skills, the default SKILL_DIRS.
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        if projects is not None:
            (t / ".claude/trevskills-scrum").mkdir(parents=True)
            for repo, text in projects.items():
                (t / repo / "scrum").mkdir(parents=True); (t / repo / "scrum/project.md").write_text(text)
            (t / ".claude/trevskills-scrum/projects.json").write_text(json.dumps([str(t / r) for r in projects]))
        for skill, text in (skills or {}).items():
            (t / ".claude/skills" / skill).mkdir(parents=True); (t / ".claude/skills" / skill / "SKILL.md").write_text(text)
        if free_disk is not None:
            video = t / "Developer/vid-img-editing/motion/video"
            video.mkdir(parents=True); (video / "free_disk.py").write_text(free_disk)
        (t / "vmfiles").write_text("p4766\n" + "".join(f"fREG\nn{f}\n" for f in vm_files))
        stubs = {"uptime": f"#!/bin/sh\necho '13:38  up {up}, 6 users'\n",
                 "sysctl": f"#!/bin/sh\necho 'total = 24576.00M  used = {swap_mb}.00M'\n",
                 "top": f"#!/bin/sh\nprintf '{TOP}'\n",
                 "ps": PS.replace("{ppid}", PARENT["ghostty" if owned else chain]).replace("{etime}", etime).replace("{name}", name),
                 "lsof": LSOF.replace("{cwd}", cwd)}
        for stub, body in stubs.items():
            Path(tmp, stub).write_text(body); Path(tmp, stub).chmod(0o755)
        env = dict(os.environ, HOME=tmp, PATH=f"{tmp}:{os.environ['PATH']}")
        run = subprocess.run(["bash", str(Path(__file__).with_name("trevskills-mac-cleanup.sh")), "report"],
                             env=env, capture_output=True, text=True)
        return (run.stdout, run.returncode) if code else run.stdout

class RestartBanner(unittest.TestCase):
    def test_restart_advice(self):  # (uptime, swap MB, restart banner + plan line, "will not help" note)
        for up, swap, restart, note in (("4:36", 3300, False, True), ("2 days,  4:36", 3300, True, False),
                                        ("8 days,  4:36", 100, True, False), ("4:36", 100, False, False)):
            out = report(up, swap)
            got = ("RESTART RECOMMENDED" in out, "RESTART NOW-ISH" in out, "a restart will not help" in out)
            self.assertEqual(got, (restart, restart, note), f"up {up}, swap {swap} MB")

class FinishedVideo(unittest.TestCase):
    def test_free_disk_report_lines(self):
        line = "Finished video folder over 1 GB: motion/video/instaReels/a (2.0 GB)"
        script = "import sys\nif sys.argv[1:] == ['report']: print('{}')\n"
        out = report("4:36", 100, free_disk=script.format(line))
        self.assertIn(f"== Finished video folders ==\n  {line}\n", out)
        for quiet in (None, script.format("nothing to do"), "raise SystemExit('unreadable board')\n"):
            out = report("4:36", 100, free_disk=quiet)
            self.assertNotIn("Finished video", out, quiet)
            self.assertNotIn("nothing to do", out, quiet)
            self.assertIn("== Memory & uptime ==", out, quiet)

class MemoryHolder(unittest.TestCase):
    def test_orphan_named_and_stop_advised_before_restart(self):  # the 2026-11-22 case: 1 day up, 20 GB swap
        out = report("1 day,  4:36", 20000)
        self.assertIn("Biggest memory holder: next-server (v15.1.0) (pid 4766) at 23G", out)
        self.assertIn("ORPHAN", out)
        self.assertLess(out.index("STOP IT FIRST: kill 4766"), out.index("RESTART RECOMMENDED"))
        self.assertLess(out.index("STOP FIRST: next-server (v15.1.0) (pid 4766, 23G, orphan)"),
                        out.index("RESTART NOW-ISH"))

    def test_owned_holder_names_its_app(self):
        out = report("1 day,  4:36", 20000, owned=True)
        self.assertIn("Biggest memory holder: next-server (v15.1.0) (pid 4766) at 23G", out)
        self.assertNotIn("ORPHAN", out)
        self.assertIn("Started under ghostty", out)
        self.assertIn("STOP FIRST: next-server (v15.1.0) (pid 4766, 23G, started under ghostty)", out)

    def test_no_holder_line_when_swap_low(self):
        out = report("8 days,  4:36", 100)
        self.assertNotIn("Biggest memory holder", out)
        self.assertNotIn("STOP FIRST", out)

    def assert_live(self, out, reason):
        self.assertIn("Biggest memory holder: next-server (v15.1.0) (pid 4766) at 23G", out)
        self.assertIn(f"  It is live work ({reason}): let it finish; not a stop target.", out)
        for word in ("ORPHAN", "Started under", "STOP IT FIRST", "STOP FIRST:"):
            self.assertNotIn(word, out)

    def test_holder_under_claude_is_not_a_stop_target(self):
        out = report("1 day,  4:36", 20000, chain="claude")
        self.assert_live(out, "under claude")
        self.assertIn("RESTART RECOMMENDED", out)
        self.assertIn("RESTART NOW-ISH", out)

    def test_holder_in_scrum_worktree_is_not_a_stop_target(self):
        out = report("1 day,  4:36", 20000, cwd="/Users/x/repo/.claude/worktrees/scrum-1979-foo/app")
        self.assert_live(out, "scrum worktree")

    def test_young_holder_is_not_a_stop_target(self):
        self.assert_live(report("1 day,  4:36", 20000, etime="00:07"), "started 7s ago")
        self.assert_live(report("1 day,  4:36", 20000, etime="09:59"), "started 599s ago")
        out = report("1 day,  4:36", 20000, etime="10:00")
        self.assertIn("ORPHAN", out)
        self.assertIn("STOP FIRST: next-server (v15.1.0) (pid 4766, 23G, orphan)", out)
        self.assertNotIn("live work", out)

    def test_missing_cwd_and_bad_etime_fall_back_to_orphan(self):
        for etime in ("", "garbage", "1:xx"):
            out, rc = report("1 day,  4:36", 20000, etime=etime, cwd="", code=True)
            self.assertEqual(rc, 0, f"etime {etime!r}")
            self.assertIn("ORPHAN", out, f"etime {etime!r}")
            self.assertIn("STOP IT FIRST: kill 4766", out, f"etime {etime!r}")
            self.assertNotIn("live work", out, f"etime {etime!r}")

class VmHolder(unittest.TestCase):  # 2026-12-04: the holder was Docker Desktop's VM, which runs the scrum dev databases
    HOLDER = "Biggest memory holder: com.apple.Virtualization.VirtualMachine (pid 4766) at 23G"

    def assert_not_stop_target(self, out):
        for word in ("STOP IT FIRST", "STOP FIRST:", "ORPHAN"):
            self.assertNotIn(word, out)

    def test_used_docker_vm_is_not_a_stop_target(self):
        out = report("1 day,  4:36", 20000, name=VM, vm_files=["/usr/lib/dyld", DOCKER_RAW],
                     projects={"billrepo": "local Docker Postgres on 5433\n"})
        self.assertIn(self.HOLDER, out)
        line = next(l for l in out.splitlines() if "Docker Desktop's VM" in l)
        self.assertIn("USED BY: billrepo (scrum/project.md)", line)
        self.assertIn("not a stop target", line)
        self.assertIn("  • RESTART Docker Desktop when idle: its VM (pid 4766, 23G) likely holds the swap.", out)
        self.assert_not_stop_target(out)

    def test_unused_vm_app_names_the_app(self):
        out = report("1 day,  4:36", 20000, name=VM, vm_files=[DOCKER_RAW], projects={})
        self.assertIn(self.HOLDER, out)
        self.assertIn("STOP IT FIRST: kill 4766", out)
        self.assertIn("STOP FIRST: com.apple.Virtualization.VirtualMachine (pid 4766, 23G, VM of Docker Desktop)", out)
        self.assertNotIn("USED BY", out)
        self.assertNotIn("when idle", out)

    def test_used_utm_vm_is_not_a_stop_target(self):
        out = report("1 day,  4:36", 20000, name=VM,
                     vm_files=["/Users/x/Library/Containers/com.utmapp.UTM/Data/Documents/Linux.utm/Data/disk.img"],
                     skills={"vmbox": "boots the test image in UTM\n"})
        self.assertIn(self.HOLDER, out)
        line = next(l for l in out.splitlines() if "UTM's VM" in l)
        self.assertIn("USED BY: vmbox (SKILL.md)", line)
        self.assertIn("  • RESTART UTM when idle: its VM (pid 4766, 23G) likely holds the swap.", out)
        self.assert_not_stop_target(out)

    def test_unknown_vm_falls_back_to_current_advice(self):
        for files in ([], ["/usr/lib/dyld", "/private/var/folders/xy/T/vm.sock"]):
            out, rc = report("1 day,  4:36", 20000, name=VM, vm_files=files, code=True,
                             projects={"billrepo": "local Docker Postgres on 5433\n"})
            self.assertEqual(rc, 0, files)
            self.assertIn(self.HOLDER, out, files)
            self.assertIn("Started under com.apple.Virtualization.VirtualMachine", out, files)
            self.assertIn("STOP IT FIRST: kill 4766", out, files)
            self.assertIn("STOP FIRST: com.apple.Virtualization.VirtualMachine (pid 4766, 23G, started under "
                          "com.apple.Virtualization.VirtualMachine)", out, files)
            self.assertNotIn("VM of", out, files)
            self.assertNotIn("when idle", out, files)

    def test_non_vm_holder_skips_the_app_lookup(self):
        out = report("1 day,  4:36", 20000, vm_files=[DOCKER_RAW], projects={"billrepo": "local Docker Postgres\n"})
        self.assertIn("STOP FIRST: next-server (v15.1.0) (pid 4766, 23G, orphan)", out)
        self.assertNotIn("VM of", out)
        self.assertNotIn("Docker Desktop", out)

    def test_skill_md_documents_vm_holder(self):
        text = Path(__file__).with_name("SKILL.md").read_text()
        self.assertIn("com.apple.Virtualization.VirtualMachine", text)
        self.assertIn("restart that app when idle", text)

if __name__ == "__main__":
    unittest.main()
