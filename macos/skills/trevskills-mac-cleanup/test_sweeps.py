"""worktrees and transcripts sweeps. Run: python3 -m unittest discover -s macos/skills/trevskills-mac-cleanup -p 'test_*.py'"""
import gzip, json, os, stat, subprocess, tempfile, time, unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("trevskills-mac-cleanup.sh")
SKILL = Path(__file__).with_name("SKILL.md")


def env_for(home, registry):
    return dict(os.environ, HOME=str(home), SCRUM_REGISTRY=str(registry), TRANSCRIPT_SHIP_SSH="off",
                GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
                GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com",
                GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")


def run(env, *args):
    return subprocess.run(["bash", str(SCRIPT), *args], env=env, capture_output=True, text=True).stdout


def git(env, repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], env=env, check=True, capture_output=True, text=True)


def make_repo(t, env, jobs):
    """A git repo with scrum/board.json holding `jobs`, and an initial commit on main."""
    repo = t / "repo"
    (repo / "scrum").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], env=env, check=True)
    (repo / "README").write_text("x\n")
    git(env, repo, "add", "README")
    git(env, repo, "commit", "-q", "-m", "init")
    (repo / "scrum" / "board.json").write_text(json.dumps({"jobs": jobs}))
    (repo / ".claude" / "worktrees").mkdir(parents=True)
    return repo


def add_wt(env, repo, name, branch=None):
    path = repo / ".claude" / "worktrees" / name
    if branch:
        git(env, repo, "worktree", "add", "-q", "-b", branch, str(path))
    else:
        git(env, repo, "worktree", "add", "-q", "--detach", str(path))
    return path


def listed(out):
    return [l for l in out.splitlines() if l.strip().startswith("would remove")]


class Sweeps(unittest.TestCase):
    def test_script_defines_both_sweeps(self):
        src = SCRIPT.read_text()
        for needle in ("worktrees)   stale_worktrees", "transcripts) archive_transcripts",
                       "stale_worktrees() {", "archive_transcripts() {",
                       "report | worktrees | transcripts"):
            self.assertIn(needle, src)

    def test_skill_md_documents_sweeps(self):
        doc = SKILL.read_text()
        self.assertIn("`./trevskills-mac-cleanup.sh worktrees [--apply]`", doc)
        self.assertIn("`./trevskills-mac-cleanup.sh transcripts [--apply]`", doc)
        self.assertIn("Always run the safe cache set, the build caches and both sweeps, and apply them, no approval step", doc)
        self.assertIn("Only `system-caches`, offload, archive, snapshots, app or app data removal and audit removals keep the dry-run-then-approve gate", doc)
        self.assertIn("never a shorter cutoff", doc)
        self.assertIn("scrum-<id>-base", doc)

    def test_commands_dispatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = env_for(tmp, Path(tmp) / "projects.json")
            for cmd in ("worktrees", "transcripts"):
                out = run(env, cmd)
                self.assertNotIn("Unknown command", out)
                self.assertIn("DRY RUN", out)
            out = run(env, "nope")
            self.assertIn("Unknown command", out)
            self.assertIn("| report | worktrees | transcripts", out)

    def test_worktrees_dry_run_lists_stale_and_base_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            env = env_for(t, t / "projects.json")
            repo = make_repo(t, env, [
                {"id": "1-done", "stage": "done", "worktree": "x"},
                {"id": "2-aborted", "stage": "aborted", "worktree": None},
                {"id": "3-build", "stage": "build"},
            ])
            (t / "projects.json").write_text(json.dumps([str(repo)]))
            wts = [add_wt(env, repo, "scrum-1-done", "scrum/1-done"),
                   add_wt(env, repo, "scrum-1-done-base"),
                   add_wt(env, repo, "scrum-2-aborted", "scrum/2-aborted"),
                   add_wt(env, repo, "scrum-3-build", "scrum/3-build"),
                   add_wt(env, repo, "scrum-3-build-base"),
                   add_wt(env, repo, "scrum-99-gone", "scrum/99-gone"),
                   add_wt(env, repo, "other", "other")]
            out = run(env, "worktrees")
            names = sorted(l.split()[-2] for l in listed(out))
            self.assertEqual(names, ["scrum-1-done", "scrum-1-done-base", "scrum-2-aborted"])
            self.assertIn("3 stale worktree(s)", out)
            for p in wts:
                self.assertTrue(p.is_dir(), p)

    def test_worktrees_repo_path_with_tab_quote_newline_not_misread_as_unlisted(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp) / 'odd\t"dir\nname'
            t.mkdir()
            env = env_for(t, t / "projects.json")
            repo = make_repo(t, env, [{"id": "1-done", "stage": "done"}])
            (t / "projects.json").write_text(json.dumps([str(repo)]))
            add_wt(env, repo, "scrum-1-done", "scrum/1-done")
            out = run(env, "worktrees")
            self.assertNotIn("would move to ~/.Trash", out)
            self.assertIn("would remove", out)
            self.assertIn("1 stale worktree(s)", out)

    def test_worktrees_apply_removes_and_keeps_unmerged(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            env = env_for(t, t / "projects.json")
            repo = make_repo(t, env, [
                {"id": "1-done", "stage": "done"},
                {"id": "4-done", "stage": "done"},
                {"id": "3-build", "stage": "build"},
            ])
            (t / "projects.json").write_text(json.dumps([str(repo)]))
            merged = add_wt(env, repo, "scrum-1-done", "scrum/1-done")
            base = add_wt(env, repo, "scrum-1-done-base")
            unmerged = add_wt(env, repo, "scrum-4-done", "scrum/4-done")
            (unmerged / "new.txt").write_text("y\n")
            git(env, unmerged, "add", "new.txt")
            git(env, unmerged, "commit", "-q", "-m", "unmerged work")
            live = add_wt(env, repo, "scrum-3-build", "scrum/3-build")
            out = run(env, "worktrees", "--apply")
            self.assertFalse(merged.exists())
            self.assertFalse(base.exists())
            self.assertFalse(unmerged.exists())
            self.assertTrue(live.is_dir())
            branches = subprocess.run(["git", "-C", str(repo), "branch", "--format=%(refname:short)"],
                                      env=env, capture_output=True, text=True).stdout.split()
            self.assertNotIn("scrum/1-done", branches)
            self.assertIn("scrum/4-done", branches)
            self.assertIn("scrum/3-build", branches)
            self.assertIn("branch scrum/4-done kept as unmerged", out)
            self.assertIn("branch scrum/1-done deleted", out)
            base_line = next(l for l in out.splitlines() if "scrum-1-done-base" in l)
            self.assertNotIn("branch", base_line)
            wt_list = subprocess.run(["git", "-C", str(repo), "worktree", "list"],
                                     env=env, capture_output=True, text=True).stdout
            self.assertNotIn("scrum-1-done-base", wt_list)

    def test_worktrees_dir_git_does_not_list_goes_to_trash(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            env = env_for(t, t / "projects.json")
            repo = make_repo(t, env, [
                {"id": "5-done", "stage": "done"},
                {"id": "6-aborted", "stage": "aborted"},
                {"id": "7-build", "stage": "build"},
            ])
            (t / "projects.json").write_text(json.dumps([str(repo)]))
            wt_root = repo / ".claude" / "worktrees"
            # Only test-results left behind; git never knew it or has forgotten it.
            orphan = wt_root / "scrum-5-done"
            (orphan / "test-results").mkdir(parents=True)
            (orphan / "test-results" / "r.txt").write_text("r\n")
            # A .git pointer at a pre-move repo path that no longer exists.
            moved = wt_root / "scrum-6-aborted"
            moved.mkdir()
            (moved / ".git").write_text("gitdir: /nonexistent/old/repo/.git/worktrees/scrum-6-aborted\n")
            live = wt_root / "scrum-7-build"
            live.mkdir()
            known = add_wt(env, repo, "scrum-5-done-base")
            dry = run(env, "worktrees")
            trash_lines = [l for l in dry.splitlines() if "would move to ~/.Trash" in l]
            self.assertEqual(len(trash_lines), 2)
            self.assertIn("  scrum-5-done  [done]", trash_lines[0] + trash_lines[1])
            self.assertIn("  scrum-6-aborted  [aborted]", trash_lines[0] + trash_lines[1])
            for l in trash_lines:
                self.assertIn("git does not list it as a worktree", l)
            self.assertEqual([l.split()[-2] for l in listed(dry)], ["scrum-5-done-base"])
            self.assertTrue(orphan.is_dir() and moved.is_dir())
            out = run(env, "worktrees", "--apply")
            self.assertNotIn("FAILED", out)
            self.assertNotIn("is not a working tree", out)
            self.assertFalse(orphan.exists())
            self.assertFalse(moved.exists())
            self.assertFalse(known.exists())
            self.assertTrue(live.is_dir())
            trash = t / ".Trash"
            self.assertEqual((trash / "scrum-5-done" / "test-results" / "r.txt").read_text(), "r\n")
            self.assertTrue((trash / "scrum-6-aborted" / ".git").is_file())
            moved_line = next(l for l in out.splitlines() if "scrum-5-done " in l)
            self.assertIn("moved to ~/.Trash", moved_line)
            self.assertIn("git does not list it as a worktree", moved_line)
            self.assertNotIn("kept as unmerged", moved_line)  # its branch never existed
            base_line = next(l for l in out.splitlines() if "scrum-5-done-base" in l)
            self.assertIn("removed", base_line)
            self.assertNotIn("Trash", base_line)
            # A second run finds nothing left, and a same-name dir in the Trash is not overwritten.
            self.assertIn("0 stale worktree(s)", run(env, "worktrees", "--apply"))
            (orphan / "x").mkdir(parents=True)
            run(env, "worktrees", "--apply")
            self.assertFalse(orphan.exists())
            self.assertTrue((trash / "scrum-5-done" / "test-results").is_dir())
            self.assertEqual(len([p for p in trash.iterdir() if p.name.startswith("scrum-5-done")]), 2)

    def test_worktrees_bad_registry_or_board_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            env = env_for(t, t / "missing.json")
            out = run(env, "worktrees", "--apply")
            self.assertIn("note: scrum registry", out)
            self.assertIn("skipped", out)
            (t / "projects.json").write_text("{not json")
            out = run(env_for(t, t / "projects.json"), "worktrees", "--apply")
            self.assertIn("note: scrum registry", out)
            env = env_for(t, t / "projects.json")
            repo = make_repo(t, env, [])
            wt = add_wt(env, repo, "scrum-1-done", "scrum/1-done")
            (repo / "scrum" / "board.json").write_text("{broken")
            (t / "projects.json").write_text(json.dumps([str(repo)]))
            out = run(env, "worktrees", "--apply")
            self.assertIn("unreadable or malformed", out)
            self.assertIn("0 stale worktree(s)", out)
            self.assertTrue(wt.is_dir())
            (repo / "scrum" / "board.json").write_text(json.dumps({"jobs": {"1-done": "done"}}))
            out = run(env, "worktrees", "--apply")
            self.assertIn("unreadable or malformed", out)
            self.assertTrue(wt.is_dir())

    def test_transcripts_dry_run_and_apply(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            env = env_for(t, t / "projects.json")
            proj = t / ".claude" / "projects" / "p1"
            (proj / "memory").mkdir(parents=True)
            (proj / "sub").mkdir()
            old = proj / "old.jsonl"; old.write_text('{"a": 1}\n' * 50)
            nested = proj / "sub" / "deep.jsonl"; nested.write_text('{"b": 2}\n')
            new = proj / "new.jsonl"; new.write_text("{}\n")
            mem = proj / "memory" / "old.jsonl"; mem.write_text("{}\n")
            txt = proj / "old.txt"; txt.write_text("x\n")
            aged = time.time() - 86400 * 31
            for p in (old, nested, mem, txt):
                os.utime(p, (aged, aged))
            out = run(env, "transcripts")
            lines = [l for l in out.splitlines() if l.startswith("   ") and l.split()[-1].startswith("/")]
            self.assertEqual(sorted(l.split()[-1] for l in lines), sorted([str(old), str(nested)]))
            self.assertIn("2 file(s)", out)
            self.assertTrue(old.exists())
            out = run(env, "transcripts", "--apply")
            arc = t / ".claude" / "transcript-archive" / "p1"
            self.assertEqual(gzip.open(arc / "old.jsonl.gz").read(), b'{"a": 1}\n' * 50)
            self.assertEqual(gzip.open(arc / "sub" / "deep.jsonl.gz").read(), b'{"b": 2}\n')
            self.assertFalse(old.exists())
            self.assertFalse(nested.exists())
            self.assertTrue(new.exists())
            self.assertTrue(mem.exists())
            self.assertTrue(txt.exists())
            self.assertIn("2 archived", out)


    def _stub_board(self, t, digest_age_days=None, e2e_since_days=-100, e2e_before=False):
        """A temp HOME holding a stub board.py (the real helpers' shape) and one registered repo with one digest."""
        env = env_for(t, t / "projects.json")
        skill = t / ".claude" / "skills" / "trevskills-scrum"
        skill.mkdir(parents=True)
        (skill / "board.py").write_text(
            "import json, os\nfrom pathlib import Path\n"
            "def registry_path():\n    return Path(os.environ['SCRUM_REGISTRY'])\n"
            "def projects():\n    return {'demo': Path(json.loads(registry_path().read_text())[0])}\n"
            f"FAST_E2E_SINCE = {time.time() - 86400 * e2e_since_days}\nE2E_WEEK_S = 7 * 86400\n"
            + ("E2E_BEFORE = 1\n" if e2e_before else "") +
            "def _trevor_previous(root, n):\n"
            "    ds = sorted((Path(root) / 'digests').iterdir())\n    return ds[-1] if ds else None\n")
        repo = t / "repo"
        dig = repo / "scrum" / "digests" / "005"
        dig.mkdir(parents=True)
        (t / "projects.json").write_text(json.dumps([str(repo)]))
        if digest_age_days is not None:
            # a stub reads st_birthtime else st_mtime; set mtime and rely on it when no birthtime
            os.utime(dig, (time.time() - 86400 * digest_age_days,) * 2)
        proj = t / ".claude" / "projects" / "p1"
        proj.mkdir(parents=True)
        return env, proj

    def test_transcripts_cutoff_waits_for_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            env, proj = self._stub_board(t, digest_age_days=40)
            kept, gone = proj / "kept.jsonl", proj / "gone.jsonl"
            kept.write_text("{}\n"); gone.write_text("{}\n")
            os.utime(kept, (time.time() - 86400 * 20,) * 2)  # older than 10 days, after the digest
            os.utime(gone, (time.time() - 86400 * 50,) * 2)  # older than both
            out = run(env, "transcripts", "--apply")
            self.assertIn("(demo digest 005)", out)
            self.assertTrue(kept.exists())
            self.assertFalse(gone.exists())

    def test_transcripts_cutoff_keeps_e2e_week(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            env, proj = self._stub_board(t, e2e_since_days=5)  # before week starts 12 days ago
            kept, gone = proj / "kept.jsonl", proj / "gone.jsonl"
            kept.write_text("{}\n"); gone.write_text("{}\n")
            os.utime(kept, (time.time() - 86400 * 11,) * 2)
            os.utime(gone, (time.time() - 86400 * 13,) * 2)
            out = run(env, "transcripts", "--apply")
            self.assertIn("(e2e week)", out)
            self.assertTrue(kept.exists())
            self.assertFalse(gone.exists())

    def test_transcripts_cutoff_drops_e2e_week_once_e2e_before_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            env, proj = self._stub_board(t, e2e_since_days=5, e2e_before=True)
            old, new = proj / "old.jsonl", proj / "new.jsonl"
            old.write_text("{}\n"); new.write_text("{}\n")
            os.utime(old, (time.time() - 86400 * 11,) * 2)
            os.utime(new, (time.time() - 86400 * 5,) * 2)
            out = run(env, "transcripts", "--apply")
            self.assertIn("cutoff 10 days", out)
            self.assertNotIn("e2e week", out)
            self.assertFalse(old.exists())
            self.assertTrue(new.exists())

    def test_transcripts_digest_newer_than_ten_days_uses_ten(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            env, proj = self._stub_board(t)  # digest made just now
            old, new = proj / "old.jsonl", proj / "new.jsonl"
            old.write_text("{}\n"); new.write_text("{}\n")
            os.utime(old, (time.time() - 86400 * 11,) * 2)
            os.utime(new, (time.time() - 86400 * 5,) * 2)
            out = run(env, "transcripts", "--apply")
            self.assertIn("cutoff 10 days", out)
            self.assertFalse(old.exists())
            self.assertTrue(new.exists())

    def test_transcripts_unreadable_board_uses_30_days(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            env, proj = self._stub_board(t)
            (t / "projects.json").write_text("not json")
            mid, old = proj / "mid.jsonl", proj / "old.jsonl"
            mid.write_text("{}\n"); old.write_text("{}\n")
            os.utime(mid, (time.time() - 86400 * 20,) * 2)
            os.utime(old, (time.time() - 86400 * 31,) * 2)
            out = run(env, "transcripts")
            self.assertIn("cannot read the digest windows", out)
            self.assertIn("using 30 days", out)
            self.assertIn("30 days (fallback)", out)
            self.assertIn("1 file(s)", out)
            (t / ".claude" / "skills" / "trevskills-scrum" / "board.py").unlink()
            out = run(env, "transcripts")
            self.assertIn("using 30 days", out)
            self.assertIn("1 file(s)", out)

    def _archived(self, t):
        env = env_for(t, t / "projects.json")
        arc = t / ".claude" / "transcript-archive" / "p1"
        (arc / "abc" / "subagents").mkdir(parents=True)
        with gzip.open(arc / "abc.jsonl.gz", "wb") as f:
            f.write(b'{"main": 1}\n')
        with gzip.open(arc / "abc" / "subagents" / "agent-1.jsonl.gz", "wb") as f:
            f.write(b'{"sub": 2}\n')
        return env, t / ".claude" / "projects" / "p1"

    def test_transcripts_restore_exact_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            env, proj = self._archived(t)
            out = run(env, "transcripts", "restore", "abc")
            self.assertIn("2 file(s) restored", out)
            self.assertEqual((proj / "abc.jsonl").read_bytes(), b'{"main": 1}\n')
            self.assertEqual((proj / "abc" / "subagents" / "agent-1.jsonl").read_bytes(), b'{"sub": 2}\n')

    def test_transcripts_restore_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            env, proj = self._archived(t)
            proj.mkdir(parents=True)
            (proj / "abc.jsonl").write_text("mine\n")
            out = run(env, "transcripts", "restore", "abc")
            self.assertIn(f"refusing to overwrite {proj / 'abc.jsonl'}", out)
            self.assertEqual((proj / "abc.jsonl").read_text(), "mine\n")
            self.assertFalse((proj / "abc").exists())

    def _build_cache_env(self, t):
        env = env_for(t, t / "projects.json")
        (t / "projects.json").write_text("[]")
        return env

    def test_build_caches_keeps_open_dir_and_removes_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp).resolve()
            env = self._build_cache_env(t)
            busy, idle = t / "Developer" / "a" / ".next", t / "Developer" / "b" / ".turbo"
            for d in (busy, idle):
                d.mkdir(parents=True)
                (d / "f").write_text("x\n")
            holder = subprocess.Popen(["bash", "-c", 'exec 3<"$1"; sleep 30', "x", str(busy / "f")])
            try:
                time.sleep(0.5)
                out = run(env, "clean", "build-caches", "--apply")
            finally:
                holder.kill(); holder.wait()
            self.assertIn(f"[in use, kept] {busy}", out)
            self.assertTrue(busy.exists())
            self.assertFalse(idle.exists())

    def test_build_caches_keeps_live_job_worktree_dirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp).resolve()
            env = self._build_cache_env(t)
            repo = t / "Developer" / "r"
            (repo / "scrum").mkdir(parents=True)
            (repo / "scrum" / "board.json").write_text(json.dumps({"jobs": [
                {"id": "5-e2e", "stage": "check"}, {"id": "6-old", "stage": "done"}]}))
            live = repo / ".claude" / "worktrees" / "scrum-5-e2e" / ".next-e2e-build"
            dead = repo / ".claude" / "worktrees" / "scrum-6-old" / ".next"
            for d in (live, dead):
                d.mkdir(parents=True)
                (d / "f").write_text("x\n")
            out = run(env, "clean", "build-caches", "--apply")
            self.assertIn(f"[live job, kept] {live}", out)
            self.assertTrue(live.exists())
            self.assertFalse(dead.exists())


MB = 1024 * 1024


class EmptyTrash(unittest.TestCase):
    """Every run uses a temporary HOME: the command deletes for good."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve() / "home"
        self.trash = self.home / ".Trash"
        self.cloud = self.home / "Library" / "Mobile Documents" / ".Trash"
        self.trash.mkdir(parents=True)
        self.cloud.mkdir(parents=True)
        self.volumes = self.home.parent / "Volumes"
        self.volumes.mkdir()
        # Without the override a test run would empty the real external drives' Trash.
        self.env = dict(env_for(self.home, self.home / "projects.json"), MAC_CLEANUP_VOLUMES=str(self.volumes))

    def tearDown(self):
        self.tmp.cleanup()

    def sh(self, *args):
        return subprocess.run(["bash", str(SCRIPT), "empty-trash", *args], env=self.env, capture_output=True, text=True)

    def test_empty_trash_empties_only_my_trash_on_external_drives(self):
        mine = self.volumes / "USB Stick" / ".Trashes" / str(os.getuid())
        other = self.volumes / "USB Stick" / ".Trashes" / str(os.getuid() + 1)
        keep = [other / "theirs.bin", self.volumes / "USB Stick" / "file.txt", self.home / ".Trashes" / str(os.getuid()) / "k"]
        for p in [mine / "old.bin", *keep]:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("x")
        (self.volumes / "Macintosh HD").symlink_to(self.home)  # the startup disk is a symlink to /
        (self.volumes / "No Trash").mkdir()
        linked = self.home / "elsewhere" / str(os.getuid()) / "k"  # behind a drive's symlinked .Trashes
        linked.parent.mkdir(parents=True)
        linked.write_text("x")
        (self.volumes / "Linked").mkdir()
        (self.volumes / "Linked" / ".Trashes").symlink_to(self.home / "elsewhere")
        keep.append(linked)
        dry = self.sh()
        self.assertIn(f"would remove 4.0K  {mine / 'old.bin'}\n", dry.stdout)
        self.assertTrue((mine / "old.bin").exists())
        r = self.sh("--apply")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(list(mine.iterdir()), [])
        self.assertIn("1 item(s) removed", r.stdout)
        for p in keep:
            self.assertTrue(p.exists(), p)
        self.env["MAC_CLEANUP_VOLUMES"] = str(self.volumes / "gone")
        r = self.sh("--apply")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_empty_trash_dry_run_keeps_apply_removes_and_reports(self):
        items = [self.trash / "a.bin", self.trash / ".hidden", self.trash / "folder", self.cloud / "c.bin"]
        items[2].mkdir()
        (items[0]).write_bytes(b"x" * 20 * MB)
        (items[1]).write_text("h")
        (items[2] / "deep.bin").write_bytes(b"x" * 10 * MB)
        (items[3]).write_text("c")  # just made: there is no minimum age
        (self.trash / ".DS_Store").write_text("d")
        dry = self.sh()
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        for p in items:
            self.assertIn(f"  {p}\n", dry.stdout)
            self.assertTrue(p.exists())
        self.assertTrue((self.trash / ".DS_Store").exists())
        self.assertNotIn(".DS_Store", dry.stdout)
        r = self.sh("--apply")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(list(self.trash.iterdir()), [])
        self.assertEqual(list(self.cloud.iterdir()), [])
        self.assertIn(f"removed 20.0M  {items[0]}\n", r.stdout)
        self.assertIn(f"removed 10.0M  {items[2]}\n", r.stdout)
        for p in items:
            self.assertIn(f"  {p}\n", r.stdout)
        self.assertNotIn(".DS_Store", r.stdout)
        self.assertIn("4 item(s) removed, 0.03 GB\n", r.stdout)
        self.assertRegex(r.stdout, r"Free: \d+\.\d\d GB before, \d+\.\d\d GB after")

    def test_empty_trash_touches_only_the_trash(self):
        outside = self.home / "Documents"
        (outside / "dir").mkdir(parents=True)
        keep = [outside / "file.txt", outside / "dir" / "inner.txt"]
        for p in keep:
            p.write_text("keep")
        (self.trash / "junk").write_text("j")
        for args in (("--force",), ("--apply", "--force"), ("--apply", str(outside)), ("apply",)):
            r = self.sh(*args)
            self.assertNotEqual(r.returncode, 0, args)
            self.assertTrue((self.trash / "junk").exists(), args)
        (self.trash / "file-link").symlink_to(keep[0])
        (self.trash / "dir-link").symlink_to(outside / "dir")
        (self.trash / "folder").mkdir()
        (self.trash / "folder" / "nested-link").symlink_to(outside)
        r = self.sh("--apply")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(list(self.trash.iterdir()), [])
        for p in keep:
            self.assertEqual(p.read_text(), "keep")
        self.cloud.rmdir()
        self.cloud.symlink_to(outside)
        r = self.sh("--apply")
        self.assertIn(f"note: {self.cloud} is a symlink; skipped", r.stdout)
        self.assertNotIn("is empty", r.stdout)
        self.assertTrue(self.cloud.is_symlink())
        for p in keep:
            self.assertEqual(p.read_text(), "keep")

    @unittest.skipIf(not hasattr(os, "chflags") or os.geteuid() == 0, "os.chflags is macOS-only and root reads chmod 0 folders")
    def test_empty_trash_unreadable_locked_and_empty(self):
        r = self.sh("--apply")
        self.assertEqual((r.returncode, "Trash is empty, 0.00 GB\n" in r.stdout), (0, True), r.stdout + r.stderr)
        self.cloud.rmdir()
        self.trash.rmdir()
        r = self.sh("--apply")
        self.assertEqual((r.returncode, "Trash is empty, 0.00 GB\n" in r.stdout), (0, True), r.stdout + r.stderr)

        self.trash.mkdir()
        self.cloud.mkdir()
        (self.trash / "secret").write_text("s")
        self.trash.chmod(0)
        self.addCleanup(lambda: self.trash.exists() and self.trash.chmod(0o755))
        for args in ((), ("--apply",)):
            r = self.sh(*args)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("System Settings > Privacy & Security > Full Disk Access", r.stdout)
            self.assertIn("turn on the app or program that ran this command", r.stdout)
            self.assertNotIn("is empty", r.stdout)
        self.trash.chmod(0o755)
        self.assertEqual((self.trash / "secret").read_text(), "s")

        locked = self.trash / "a-locked"  # sorts first, so a stop at its error would leave the rest
        locked.write_bytes(b"x" * 30 * MB)
        os.chflags(locked, stat.UF_IMMUTABLE)
        self.addCleanup(lambda: locked.exists() and os.chflags(locked, 0))
        (self.trash / "b-folder").mkdir()
        inner = self.trash / "b-folder" / "locked-inner"
        inner.write_text("i")
        os.chflags(inner, stat.UF_IMMUTABLE)
        self.addCleanup(lambda: inner.exists() and os.chflags(inner, 0))
        (self.trash / "z.bin").write_bytes(b"x" * 20 * MB)
        r = self.sh("--apply")
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn(f"[not removed] {locked}\n", r.stdout)
        self.assertIn(f"[not removed] {self.trash / 'b-folder'}\n", r.stdout)
        self.assertTrue(locked.exists() and inner.exists())
        self.assertTrue(os.lstat(locked).st_flags & stat.UF_IMMUTABLE)
        self.assertFalse((self.trash / "z.bin").exists())
        self.assertFalse((self.trash / "secret").exists())
        self.assertIn("2 item(s) removed, 0.02 GB\n", r.stdout)
        r = self.sh("--apply")  # only the two stuck items are left
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("is empty", r.stdout)

    @unittest.skipUnless(hasattr(os, "chflags"), "os.chflags is macOS-only")
    def test_empty_trash_log_keeps_earlier_runs(self):
        log = self.home / ".mac-cleanup" / "emptied.log"
        (self.trash / "first.bin").write_bytes(b"x" * 20 * MB)
        self.sh()
        (self.trash / ".DS_Store").write_text("d")
        self.assertFalse(log.exists())  # a dry run logs nothing
        self.sh("--apply")
        one = log.read_text()
        self.assertRegex(one, r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\n")
        self.assertTrue(one.endswith("  total: 1 item(s), 0.02 GB\n"), one)
        self.assertIn(f"  20.0M  {self.trash / 'first.bin'}\n", one)
        (self.trash / ".DS_Store").write_text("d")
        self.sh("--apply")  # nothing listed: no entry
        self.assertEqual(log.read_text(), one)
        half = self.trash / "half"  # one file of the folder can go, one is locked
        half.mkdir()
        (half / "goes").write_text("g")
        stays = half / "stays"
        stays.write_text("s")
        os.chflags(stays, stat.UF_IMMUTABLE)
        self.addCleanup(lambda: stays.exists() and os.chflags(stays, 0))
        self.sh("--apply")
        two = log.read_text()
        self.assertTrue(two.startswith(one), two)
        self.assertIn(f"  [partly removed]  {half}\n", two[len(one):])
        (self.trash / "second").write_text("2")
        self.sh("--apply")
        three = log.read_text()
        self.assertTrue(three.startswith(two), three)
        self.assertIn(f"  4.0K  {self.trash / 'second'}\n", three[len(two):])

    def test_empty_trash_log_survives_a_run_that_breaks_midway(self):
        names = [f"{i:03d}-{'n' * 150}" for i in range(600)]  # more output than a pipe holds
        for name in names:
            (self.trash / name).write_text("x")
        p = subprocess.Popen(["bash", str(SCRIPT), "empty-trash", "--apply"], text=True, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, env=dict(self.env, PYTHONUNBUFFERED="1"))
        for line in p.stdout:
            if line.startswith("   removed"):
                break
        p.stdout.close()  # the reader goes away, so the run dies at its next line
        self.assertNotEqual(p.wait(timeout=60), 0)
        left = {p.name for p in self.trash.iterdir()}
        gone = [name for name in names if name not in left]
        self.assertTrue(gone and left, (len(gone), len(left)))
        log = (self.home / ".mac-cleanup" / "emptied.log").read_text()
        self.assertEqual([name for name in gone if f"{self.trash / name}\n" not in log], [])


class MessagesMedia(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.env = env_for(self.home, self.home / "projects.json")
        self.att = self.home / "Library" / "Messages" / "Attachments" / "ab" / "11"
        self.att.mkdir(parents=True)
        self.files = {}
        for name, days in (("old.MOV", 40), ("old.heic", 45), ("new.jpg", 5), ("old.pdf", 40), ("old.ai", 40),
                           ("mid.mp4", 60), ("old.JPEG", 31)):
            self.add(self.att / name, days)
        self.db = self.home / "Library" / "Messages" / "chat.db"
        self.add(self.db, 400)

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, path, days):
        path.write_bytes(b"x" * 1024)
        t = time.time() - days * 86400
        os.utime(path, (t, t))

    def test_dry_run_lists_old_media_and_deletes_nothing(self):
        out = run(self.env, "messages-media")
        self.assertIn("DRY RUN", out)
        self.assertIn("would remove " + str(self.att / "old.MOV"), out)
        self.assertIn("would remove " + str(self.att / "old.heic"), out)
        self.assertIn("would remove " + str(self.att / "old.JPEG"), out)
        self.assertIn("would remove " + str(self.att / "mid.mp4"), out)
        self.assertNotIn("new.jpg", out)
        self.assertNotIn("old.pdf", out)
        self.assertIn("4 Messages media file(s), 0.00 GB", out)
        for name in ("old.MOV", "old.heic", "old.JPEG", "mid.mp4", "old.pdf"):
            self.assertTrue((self.att / name).exists())

    def test_apply_deletes_only_old_media(self):
        out = run(self.env, "messages-media", "--apply")
        self.assertIn("4 Messages media file(s)", out)
        for name in ("old.MOV", "old.heic", "old.JPEG", "mid.mp4"):
            self.assertFalse((self.att / name).exists(), name)
        for name in ("new.jpg", "old.pdf", "old.ai"):
            self.assertTrue((self.att / name).exists(), name)
        self.assertTrue(self.db.exists())
        self.assertFalse((self.home / ".Trash").exists())

    def test_days_env_keeps_younger_files(self):
        out = run(dict(self.env, MESSAGES_MEDIA_DAYS="90"), "messages-media", "--apply")
        self.assertIn("0 Messages media file(s)", out)
        self.assertTrue((self.att / "mid.mp4").exists())
        self.assertTrue((self.att / "old.MOV").exists())
        out = run(dict(self.env, MESSAGES_MEDIA_DAYS="50"), "messages-media", "--apply")
        self.assertFalse((self.att / "mid.mp4").exists())
        self.assertTrue((self.att / "old.MOV").exists())  # 40 days < 50

    def test_symlink_out_of_folder_not_followed(self):
        outside = self.home / "elsewhere"
        outside.mkdir()
        self.add(outside / "keep.mov", 100)
        (self.att / "link").symlink_to(outside)
        (self.att / "linkfile.mov").symlink_to(outside / "keep.mov")
        run(self.env, "messages-media", "--apply")
        self.assertTrue((outside / "keep.mov").exists())

    def test_missing_folder_is_skipped(self):
        with tempfile.TemporaryDirectory() as t:
            out = run(env_for(Path(t), Path(t) / "p.json"), "messages-media", "--apply")
            self.assertIn("0 Messages media file(s)", out)


if __name__ == "__main__":
    unittest.main()
