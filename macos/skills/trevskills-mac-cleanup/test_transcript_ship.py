"""transcript_ship.py: encrypted shipping of the transcript archive. Run: /usr/bin/python3 -m unittest discover -s macos/skills/trevskills-mac-cleanup -p 'test_*.py'"""
import gzip
import contextlib
import hashlib
import io
import os
import stat
import subprocess
import tempfile
import sys
import unittest
from unittest import mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import transcript_ship  # noqa: E402
from transcript_ship import kdf_flags, kdf_name  # noqa: E402

SHIP = HERE / "transcript_ship.py"
SCRIPT = HERE / "trevskills-mac-cleanup.sh"

FAKE_SSH = """#!/bin/sh
# fake ssh: drop "-o k=v -o k=v", run the remote command locally with HOME = the fake remote home
shift 4
case "$FAKE_MODE" in
  down) exit 255 ;;
  nocheck) case "$1" in *"test -s"*) exit 255 ;; esac ;;
  failcat) case "$1" in *"cat >"*) exit 1 ;; esac ;;
  corrupt) case "$1" in *shasum*) echo "0000 file"; exit 0 ;; esac ;;
esac
HOME="$FAKE_REMOTE_HOME" exec /bin/sh -c "$1"
"""

PLAIN = {"s1": b'{"timestamp": "2026-03-04T10:00:00Z", "n": 1}\n{"timestamp": "2026-03-09T10:00:00Z", "n": 2}\n',
         "s2": b'{"timestamp": "2026-04-01T10:00:00Z"}\n'}


class Case(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        t = self.t = Path(self._tmp.name)
        self.home = t / "home"
        self.remote = t / "remote"
        self.remote.mkdir()
        self.home.mkdir()
        fake = t / "fakessh"
        fake.write_text(FAKE_SSH)
        fake.chmod(0o755)
        self.env = dict(os.environ, HOME=str(self.home), FAKE_REMOTE_HOME=str(self.remote),
                        TRANSCRIPT_SHIP_SSH=str(fake), TRANSCRIPT_SHIP_HOST="testmac",
                        TRANSCRIPT_SHIP_MIN_GB="0.001")
        self.env.pop("FAKE_MODE", None)
        self.arc = self.home / ".claude" / "transcript-archive"
        self.files = {}
        for sid, data in PLAIN.items():
            p = self.arc / "proj" / (sid + ".jsonl.gz")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(gzip.compress(data, mtime=0))
            self.files[sid] = p
        sub = self.arc / "proj" / "s1" / "subagents" / "agent-1.jsonl.gz"
        sub.parent.mkdir(parents=True)
        sub.write_bytes(gzip.compress(b'{"sub": 1}\n', mtime=0))
        self.sub = sub

    def shim_path(self):
        """PATH with an `openssl` that runs -pbkdf2 as -md md5: both KDF sets work on any host and give different ciphertext keys."""
        d = self.t / "shim"
        d.mkdir(exist_ok=True)
        sh = d / "openssl"
        sh.write_text('#!/bin/sh\nfor a in "$@"; do shift; if [ "$a" = -pbkdf2 ]; then set -- "$@" -md md5; else set -- "$@" "$a"; fi; done\n'
                      'exec /usr/bin/openssl "$@"\n')
        sh.chmod(0o755)
        return str(d) + os.pathsep + os.environ["PATH"]

    def tearDown(self):
        self._tmp.cleanup()

    def ship_py(self, *args, **env):
        e = dict(self.env, **env)
        return subprocess.run(["/usr/bin/python3", str(SHIP), *args], env=e, capture_output=True, text=True)

    def bundles(self):
        d = self.remote / "claude-archive" / "testmac"
        return sorted(d.glob("*")) if d.is_dir() else []

    def rows(self):
        p = self.arc / "shipped.tsv"
        return [l.split("\t") for l in p.read_text().splitlines()] if p.exists() else []

    def all_gz(self):
        return sorted(str(p) for p in self.arc.rglob("*.gz"))

    def key(self):
        return (self.home / ".config" / "secrets" / "transcript-archive.env").read_text().split("=", 1)[1].strip()


class ShipTests(Case):
    def test_ship_copies_and_indexes(self):
        before = {p: p.read_bytes() for p in self.arc.rglob("*.gz")}
        r = self.ship_py("ship")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        b = self.bundles()
        self.assertEqual(len(b), 1)
        self.assertRegex(b[0].name, r"^\d{4}-\d\d-\d\d-\d{4}\.tar\.enc$")
        raw = b[0].read_bytes()
        for data in list(before.values()) + list(PLAIN.values()):
            self.assertNotIn(data, raw)
        self.assertEqual(self.all_gz(), [])
        rows = self.rows()
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertEqual(len(row), 9)
            self.assertEqual(row[0], b[0].name)
        by_rel = {row[5]: row for row in rows}
        s1 = by_rel["s1.jsonl"]
        self.assertEqual(s1[1:5], ["proj", "s1", "2026-03-04", "2026-03-09"])
        self.assertEqual(s1[6], hashlib.sha256(before[self.files["s1"]]).hexdigest())
        self.assertEqual(s1[7], str(len(before[self.files["s1"]])))
        self.assertEqual(by_rel["s1/subagents/agent-1.jsonl"][2], "s1")
        # no timestamp in the file: first and last date come from the mtime
        self.assertRegex(by_rel["s1/subagents/agent-1.jsonl"][3], r"^\d{4}-\d\d-\d\d$")

    def test_ship_records_kdf_column(self):
        self.ship_py("ship")
        self.assertEqual({row[8] for row in self.rows()}, {kdf_name()})
        other = "sha256" if kdf_name() == "pbkdf2" else "pbkdf2"
        (self.arc / "proj" / "s3.jsonl.gz").write_bytes(gzip.compress(b"{}\n"))
        r = self.ship_py("ship", TRANSCRIPT_SHIP_FORCE_KDF=other, PATH=self.shim_path())
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual([row[8] for row in self.rows() if row[5] == "s3.jsonl"], [other])

    def test_missing_bundle_keeps_and_reships(self):
        self.ship_py("ship")
        self.ship_py("fetch", "2026-03")
        for b in self.bundles():
            b.unlink()
        r = self.ship_py("ship")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.all_gz(), [])
        self.assertEqual(len(self.bundles()), 1)
        self.assertEqual(len(self.rows()), 5)
        self.assertEqual(self.ship_py("fetch", "2026-03").returncode, 0)
        self.assertTrue(self.files["s1"].exists())

    def test_zero_byte_bundle_keeps(self):
        self.ship_py("ship")
        self.ship_py("fetch", "2026-03")
        for b in self.bundles():
            b.write_bytes(b"")
        r = self.ship_py("ship")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(len(self.rows()), 5)
        self.assertEqual(sorted(b.stat().st_size > 0 for b in self.bundles()), [False, True])

    def test_check_unreachable_keeps(self):
        self.ship_py("ship")
        self.ship_py("fetch", "2026-03")
        before = self.all_gz()
        self.assertTrue(before)
        r = self.ship_py("ship", FAKE_MODE="nocheck")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("could not check", r.stdout)
        self.assertEqual(self.all_gz(), before)
        self.assertEqual(len(self.rows()), 3)

    def test_empty_key_file_recovers(self):
        kp = self.home / ".config" / "secrets" / "transcript-archive.env"
        for text in ("", "  \n\n", "TRANSCRIPT_ARCHIVE_KEY=\n"):
            kp.parent.mkdir(parents=True, exist_ok=True)
            kp.write_text(text)
            kp.chmod(0o600)
            for p in self.arc.glob("shipped.tsv"):
                p.unlink()
            r = self.ship_py("ship")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(len(self.key()), 64)
            self.assertEqual(stat.S_IMODE(kp.stat().st_mode), 0o600)
            for sid in ("s1", "s2"):
                self.files[sid].write_bytes(gzip.compress(PLAIN[sid], mtime=0))
            self.sub.write_bytes(gzip.compress(b'{"sub": 1}\n', mtime=0))

    def test_valid_key_kept(self):
        kp = self.home / ".config" / "secrets" / "transcript-archive.env"
        kp.parent.mkdir(parents=True)
        kp.write_text("TRANSCRIPT_ARCHIVE_KEY=" + "cd" * 32 + "\n")
        self.assertEqual(self.ship_py("ship").returncode, 0)
        self.assertEqual(kp.read_text(), "TRANSCRIPT_ARCHIVE_KEY=" + "cd" * 32 + "\n")

    def test_key_file_other_content_fails(self):
        kp = self.home / ".config" / "secrets" / "transcript-archive.env"
        kp.parent.mkdir(parents=True)
        kp.write_text("OTHER=1\n")
        r = self.ship_py("ship")
        self.assertEqual(r.returncode, 1)
        self.assertIn("has no", r.stdout)
        self.assertEqual(kp.read_text(), "OTHER=1\n")
        self.assertEqual(self.bundles(), [])

    def test_encrypted_with_key_only_here(self):
        self.ship_py("ship")
        key = self.key()
        enc = self.bundles()[0]
        dec = subprocess.run(["openssl", "enc", "-d", "-aes-256-cbc", *kdf_flags(), "-pass", "env:K"],
                             input=enc.read_bytes(), capture_output=True, env=dict(os.environ, K=key))
        self.assertEqual(dec.returncode, 0)
        self.assertIn(b"proj/s1.jsonl.gz", dec.stdout)
        self.assertFalse(any(key in p.read_text(errors="ignore") for p in self.remote.rglob("*") if p.is_file()))

    def test_failed_copy_keeps_local(self):
        before = self.all_gz()
        r = self.ship_py("ship", FAKE_MODE="failcat")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(len(r.stdout.strip().splitlines()), 1)
        self.assertEqual(self.all_gz(), before)
        self.assertEqual(self.rows(), [])
        self.assertEqual([p for p in self.bundles() if p.name.endswith(".part")], [])

    def test_interrupted_tar_keeps_local(self):
        fakebin = self.t / "bin"
        fakebin.mkdir()
        tar = fakebin / "tar"
        tar.write_text("#!/bin/sh\necho partial\nexit 1\n")
        tar.chmod(0o755)
        before = self.all_gz()
        r = self.ship_py("ship", PATH=str(fakebin) + os.pathsep + os.environ["PATH"])
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.all_gz(), before)
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.bundles(), [])

    def test_ssh_dies_early_big_bundle_does_not_hang(self):
        for i in range(4):
            (self.arc / "proj" / ("big%d.jsonl.gz" % i)).write_bytes(os.urandom(2 * 1024 * 1024))
        before = self.all_gz()
        r = subprocess.run(["/usr/bin/python3", str(SHIP), "ship"], env=dict(self.env, FAKE_MODE="failcat"),
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.all_gz(), before)
        self.assertEqual(self.rows(), [])

    def test_loose_secrets_folder_is_tightened(self):
        d = self.home / ".config" / "secrets"
        d.mkdir(parents=True)
        d.chmod(0o755)
        self.ship_py("ship")
        self.assertEqual(stat.S_IMODE(d.stat().st_mode), 0o700)

    def test_corrupt_remote_keeps_local(self):
        before = self.all_gz()
        r = self.ship_py("ship", FAKE_MODE="corrupt")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(len(r.stdout.strip().splitlines()), 1)
        self.assertEqual(self.all_gz(), before)
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.bundles(), [])

    def test_unreachable_skips(self):
        before = self.all_gz()
        r = self.ship_py("ship", FAKE_MODE="down")
        self.assertEqual(r.returncode, 0)
        self.assertIn("unreachable", r.stdout)
        self.assertEqual(len(r.stdout.strip().splitlines()), 1)
        self.assertEqual(self.all_gz(), before)

    def test_low_space_skips(self):
        before = self.all_gz()
        r = self.ship_py("ship", TRANSCRIPT_SHIP_MIN_GB="999999999")
        self.assertEqual(r.returncode, 0)
        self.assertIn("free", r.stdout)
        self.assertEqual(len(r.stdout.strip().splitlines()), 1)
        self.assertEqual(self.all_gz(), before)
        self.assertEqual(self.bundles(), [])

    def test_off_skips(self):
        before = self.all_gz()
        r = self.ship_py("ship", TRANSCRIPT_SHIP_SSH="off")
        self.assertEqual(r.returncode, 0)
        self.assertIn("TRANSCRIPT_SHIP_SSH=off", r.stdout)
        self.assertEqual(len(r.stdout.strip().splitlines()), 1)
        self.assertEqual(self.all_gz(), before)

    def test_odd_name_skipped(self):
        odd = self.arc / "proj" / "bad\tname.jsonl.gz"
        odd.write_bytes(gzip.compress(b"{}\n"))
        r = self.ship_py("ship")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("skipped", r.stdout)
        self.assertTrue(odd.exists())
        self.assertEqual(len(self.rows()), 3)

    def test_key_mode_and_not_printed(self):
        r = self.ship_py("ship")
        kp = self.home / ".config" / "secrets" / "transcript-archive.env"
        self.assertEqual(stat.S_IMODE(kp.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(kp.parent.stat().st_mode), 0o700)
        key = self.key()
        self.assertEqual(len(key), 64)
        self.assertNotIn(key, r.stdout + r.stderr)
        content = kp.read_text()
        # a second run neither rewrites nor prints it
        p = self.arc / "proj" / "s3.jsonl.gz"
        p.write_bytes(gzip.compress(b"{}\n"))
        r2 = self.ship_py("ship")
        self.assertEqual(kp.read_text(), content)
        self.assertNotIn(key, r2.stdout + r2.stderr)


class PullTests(Case):
    def shipped(self):
        self.orig = {str(p.relative_to(self.arc)): p.read_bytes() for p in self.arc.rglob("*.gz")}
        r = self.ship_py("ship")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.all_gz(), [])

    def test_fetch_roundtrip(self):
        self.shipped()
        r = self.ship_py("fetch", "2026-03")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.files["s1"].read_bytes(), self.orig["proj/s1.jsonl.gz"])
        self.assertEqual(self.sub.read_bytes(), self.orig["proj/s1/subagents/agent-1.jsonl.gz"])
        self.assertFalse(self.files["s2"].exists())
        self.assertEqual([p for p in self.arc.iterdir() if p.name.startswith(".pull-")], [])

    def test_restore_roundtrip(self):
        self.shipped()
        proj = self.home / ".claude" / "projects" / "proj"
        r = subprocess.run(["bash", str(SCRIPT), "transcripts", "restore", "s2"], env=self.env,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((proj / "s2.jsonl").read_bytes(), PLAIN["s2"])
        self.assertFalse(self.files["s1"].exists())  # only that session was pulled

    def test_wrong_key_places_nothing(self):
        self.shipped()
        kp = self.home / ".config" / "secrets" / "transcript-archive.env"
        kp.write_text("TRANSCRIPT_ARCHIVE_KEY=" + "ab" * 32 + "\n")
        before = (self.arc / "shipped.tsv").read_text()
        r = self.ship_py("fetch", "2026-03")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.all_gz(), [])
        self.assertEqual((self.arc / "shipped.tsv").read_text(), before)
        self.assertEqual(len(self.bundles()), 1)

    def _pull_other(self, legacy, cmd):
        other = "sha256" if kdf_name() == "pbkdf2" else "pbkdf2"
        sp = self.shim_path()
        r = self.ship_py("ship", TRANSCRIPT_SHIP_FORCE_KDF=other, PATH=sp)
        self.assertEqual(r.returncode, 0, r.stdout)
        tsv = self.arc / "shipped.tsv"
        rows = [l.split("\t") for l in tsv.read_text().splitlines()]
        self.assertEqual({x[8] for x in rows}, {other})
        if legacy:
            tsv.write_text("".join("\t".join(x[:8]) + "\n" for x in rows))
        r = self.ship_py(*cmd, PATH=sp, TRANSCRIPT_SHIP_FORCE_KDF=kdf_name())
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_pull_other_kdf_recorded(self):
        self._pull_other(False, ["fetch", "2026-03"])
        self.assertTrue(self.files["s1"].exists())

    def test_pull_other_kdf_legacy_row(self):
        self._pull_other(True, ["fetch", "2026-03"])
        self.assertTrue(self.files["s1"].exists() and self.sub.exists())

    def test_pull_session_other_kdf(self):
        for legacy in (False, True):
            self._pull_other(legacy, ["pull-session", "s2"])
            self.assertEqual(self.files["s2"].read_bytes(), gzip.compress(PLAIN["s2"], mtime=0))
            for p in self.arc.glob("shipped.tsv"):
                p.unlink()
            for p in self.arc.glob("proj/*.gz"):
                p.unlink()
            for b in self.bundles():
                b.unlink()
            for sid in ("s1", "s2"):
                self.files[sid].write_bytes(gzip.compress(PLAIN[sid], mtime=0))
            self.sub.write_bytes(gzip.compress(b'{"sub": 1}\n', mtime=0))

    def test_pull_oserror_undoes_placed(self):
        self.shipped()
        mine = self.files["s2"]
        mine.write_bytes(b"mine")
        real = os.link
        calls = []

        def flaky(a, b, *args, **kw):
            calls.append(b)
            if len(calls) == 2:
                raise OSError("disk trouble")
            return real(a, b, *args, **kw)

        out = io.StringIO()
        with mock.patch.dict(os.environ, self.env), mock.patch("os.link", flaky), contextlib.redirect_stdout(out):
            rc = transcript_ship.fetch_month("2026-03")
        self.assertEqual(rc, 1)
        self.assertIn("nothing placed", out.getvalue())
        self.assertEqual(len(calls), 2)
        self.assertEqual(self.all_gz(), [str(mine)])
        self.assertEqual(mine.read_bytes(), b"mine")

    def test_tampered_sha_places_nothing(self):
        self.shipped()
        tsv = self.arc / "shipped.tsv"
        tsv.write_text(tsv.read_text().replace(self.orig and hashlib.sha256(self.orig["proj/s2.jsonl.gz"]).hexdigest(), "0" * 64))
        r = self.ship_py("fetch", "2026-04")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.all_gz(), [])

    def test_no_overwrite(self):
        self.shipped()
        mine = self.files["s1"]
        mine.write_bytes(b"mine")
        r = self.ship_py("fetch", "2026-03")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(mine.read_bytes(), b"mine")
        self.assertEqual(self.sub.read_bytes(), self.orig["proj/s1/subagents/agent-1.jsonl.gz"])

    def test_reship_removes_fetched_without_resend(self):
        self.shipped()
        self.ship_py("fetch", "2026-03")
        self.assertTrue(self.files["s1"].exists())
        r = self.ship_py("ship")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.all_gz(), [])
        self.assertEqual(len(self.bundles()), 1)
        self.assertEqual(len(self.rows()), 3)


if __name__ == "__main__":
    unittest.main()
