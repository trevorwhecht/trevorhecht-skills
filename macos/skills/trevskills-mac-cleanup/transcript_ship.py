#!/usr/bin/python3
"""Ship ~/.claude/transcript-archive to the shop Mac as AES-encrypted tar bundles, and bring sessions back.

CLI: transcript_ship.py ship | pull-session <sid> | fetch <YYYY-MM>
Stdlib only (runs under /usr/bin/python3 3.9). The key stays on this Mac:
openssl gets it through its own child env, the shop only ever holds ciphertext.
"""
import datetime
import fcntl
import hashlib
import os
import re
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time

KEY_NAME = "TRANSCRIPT_ARCHIVE_KEY"
TS_RE = re.compile(rb'"timestamp"\s*:\s*"(\d{4}-\d\d-\d\d)')
HOST_BAD = re.compile(r"[^A-Za-z0-9._-]")


class Fail(Exception):
    pass


def archive_dir():
    return os.path.expanduser("~/.claude/transcript-archive")


def key_path():
    return os.path.expanduser("~/.config/secrets/transcript-archive.env")


def index_path():
    return os.path.join(archive_dir(), "shipped.tsv")


def ssh_base():
    """ssh argv prefix, or None when shipping is off."""
    raw = os.environ.get("TRANSCRIPT_SHIP_SSH", "ssh shopmac").strip() or "ssh shopmac"
    if raw == "off":
        return None
    return shlex.split(raw) + ["-o", "BatchMode=yes", "-o", "ConnectTimeout=5"]


def remote_dir():
    host = os.environ.get("TRANSCRIPT_SHIP_HOST") or socket.gethostname().split(".")[0]
    host = HOST_BAD.sub("-", host).lstrip("-.") or "mac"
    return '"$HOME/claude-archive/%s"' % host


def remote_cmd(cmd):
    return 'export PATH="$HOME/.local/bin:$PATH"; ' + cmd


def ssh_run(base, cmd, timeout=600):
    return subprocess.run(base + [remote_cmd(cmd)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, timeout=timeout)


def _write_key_file(folder, path, replace):
    """New key in a 0600 temp file, fsynced, then put at `path` (os.replace over an empty file, os.link for a new one so a racing creator is never clobbered)."""
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".key-")
    try:
        with os.fdopen(fd, "w") as f:
            f.write("%s=%s\n" % (KEY_NAME, secrets.token_hex(32)))
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        if replace:
            os.replace(tmp, path)
        else:
            try:
                os.link(tmp, path)
            except FileExistsError:
                pass
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


def _read_key(path):
    """(key or None, has_other_content)."""
    other = False
    with open(path) as f:
        for line in f:
            if line.startswith(KEY_NAME + "="):
                val = line.split("=", 1)[1].strip()
                if val:
                    return val, True
            elif line.strip():
                other = True
    return None, other


def get_key():
    path = key_path()
    folder = os.path.dirname(path)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    os.chmod(folder, 0o700)
    if not os.path.exists(path):
        _write_key_file(folder, path, False)
    key, other = _read_key(path)
    if key:
        return key
    if not other:
        _write_key_file(folder, path, True)
        key, other = _read_key(path)
        if key:
            return key
    raise Fail("key file %s has no %s" % (path, KEY_NAME))


KDF_SETS = {"pbkdf2": ["-pbkdf2"], "sha256": ["-md", "sha256"]}
_KDF = []


def kdf_name():
    """'pbkdf2' where this openssl has it; the Mac's LibreSSL 2.8 does not, so 'sha256' (-md sha256; the key is 256 random bits, so the KDF adds nothing).
    TRANSCRIPT_SHIP_FORCE_KDF (pbkdf2 | sha256) overrides the probe; tests use it to ship with the other set."""
    forced = os.environ.get("TRANSCRIPT_SHIP_FORCE_KDF")
    if forced in KDF_SETS:
        return forced
    if not _KDF:
        r = subprocess.run(["openssl", "enc", "-e", "-aes-256-cbc", "-pbkdf2", "-pass", "pass:x"], input=b"", capture_output=True)
        _KDF.append("pbkdf2" if r.returncode == 0 else "sha256")
    return _KDF[0]


def kdf_flags():
    return KDF_SETS[kdf_name()]


def openssl_cmd(decrypt, flags=None):
    return ["openssl", "enc", "-d" if decrypt else "-e", "-aes-256-cbc"] + (kdf_flags() if flags is None else flags) + ["-pass", "env:" + KEY_NAME]


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_index():
    rows = []
    try:
        with open(index_path()) as f:
            for line in f:
                parts = line.rstrip("\n").split("\t")
                if len(parts) == 8:
                    rows.append(parts + [""])
                elif len(parts) == 9:
                    rows.append(parts)
    except FileNotFoundError:
        pass
    return rows


def session_of(rel):
    first = rel.split("/")[0]
    return first[:-6] if first.endswith(".jsonl") else first


def date_span(path, mtime):
    import gzip
    first = last = None
    try:
        with gzip.open(path, "rb") as g:
            for line in g:
                m = TS_RE.search(line)
                if m:
                    d = m.group(1).decode()
                    if first is None:
                        first = d
                    last = d
    except (OSError, EOFError):
        pass
    fb = time.strftime("%Y-%m-%d", time.localtime(mtime))
    return first or fb, last or fb


def list_archive():
    """[(project, jsonl relpath, abs path)] of every finished .gz; odd names are noted and skipped."""
    arc = archive_dir()
    out = []
    for proj in sorted(os.listdir(arc)):
        base = os.path.join(arc, proj)
        if proj.startswith(".") or not os.path.isdir(base) or os.path.islink(base):
            continue
        for d, dirs, files in os.walk(base):
            dirs[:] = sorted(x for x in dirs if not x.startswith("."))
            for name in sorted(files):
                p = os.path.join(d, name)
                if not name.endswith(".gz") or name.startswith(".") or os.path.islink(p):
                    continue
                rel = os.path.relpath(p, base)[:-3]
                if any(c in proj + rel for c in "\t\n\r"):
                    print("   skipped %r: tab or newline in the name" % p)
                    continue
                out.append((proj, rel, p))
    return out


def lock_archive(block):
    fd = open(os.path.join(archive_dir(), ".ship.lock"), "a")
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | (0 if block else fcntl.LOCK_NB))
    except OSError:
        fd.close()
        return None
    return fd


def drop_part(base, rdir, name):
    try:
        ssh_run(base, 'rm -f %s/%s' % (rdir, shlex.quote(name + ".part")), 30)
    except Exception:
        pass


def send_bundle(base, rdir, name, members, key, kdf):
    """Stream tar|openssl to the shop; returns the sha256 of the encrypted stream once the remote copy matches."""
    arc = archive_dir()
    lst = tempfile.NamedTemporaryFile("w", dir=arc, prefix=".ship-list-", delete=False)
    procs = []
    try:
        with lst:
            for m in members:
                lst.write(m + "\n")
        env = dict(os.environ, COPYFILE_DISABLE="1")
        tar = subprocess.Popen(["tar", "-cf", "-", "-C", arc, "-T", lst.name], stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, env=env)
        procs.append(tar)
        enc = subprocess.Popen(openssl_cmd(False, KDF_SETS[kdf]), stdin=tar.stdout, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, env=dict(os.environ, **{KEY_NAME: key}))
        procs.append(enc)
        tar.stdout.close()
        ssh = subprocess.Popen(base + [remote_cmd('mkdir -p %s && cat > %s/%s' % (rdir, rdir, shlex.quote(name + ".part")))],
                               stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs.append(ssh)
        h = hashlib.sha256()
        try:
            for chunk in iter(lambda: enc.stdout.read(1 << 20), b""):
                h.update(chunk)
                ssh.stdin.write(chunk)
            ssh.stdin.close()
        except OSError:
            for p in procs:
                p.kill()
            for p in procs:
                p.wait()
            raise Fail("copy to the shop failed")
        rcs = [p.wait() for p in procs]
        if any(rcs):
            raise Fail("copy to the shop failed")
        r = ssh_run(base, 'shasum -a 256 %s/%s' % (rdir, shlex.quote(name + ".part")), 600)
        got = r.stdout.decode(errors="replace").split()[:1]
        if r.returncode != 0 or got != [h.hexdigest()]:
            raise Fail("shop copy does not match (sha256 mismatch)")
        return h.hexdigest()
    finally:
        for p in procs:
            if p.poll() is None:
                p.kill()
                p.wait()
        os.unlink(lst.name)


def ship():
    arc = archive_dir()
    base = ssh_base()
    if base is None:
        print("transcripts ship: skipped (TRANSCRIPT_SHIP_SSH=off)")
        return 0
    if not os.path.isdir(arc):
        print("transcripts ship: nothing to ship (no archive folder)")
        return 0
    lock = lock_archive(False)
    if lock is None:
        print("transcripts ship: skipped (another ship is running)")
        return 0
    try:
        return _ship_locked(arc, base)
    except Fail as e:
        print("transcripts ship: failed: %s; every local file kept" % e)
        return 1
    finally:
        lock.close()


def bundles_on_shop(base, names):
    """{bundle: True (present, non-empty) | False (absent) | None (could not tell)}; one `test -s` per bundle, stops asking after the first ssh error."""
    rdir = remote_dir()
    out = {}
    failed = False
    for b in names:
        if failed or "/" in b or b.startswith("-") or not b:
            out[b] = None
            continue
        try:
            rc = ssh_run(base, 'test -s %s/%s' % (rdir, shlex.quote(b)), 30).returncode
        except (OSError, subprocess.SubprocessError):
            rc = None
        if rc == 0:
            out[b] = True
        elif rc == 1:
            out[b] = False
        else:
            out[b] = None
            failed = True
    if any(v is None for v in out.values()):
        print("   could not check the shop for %d bundle(s); local files for them kept" % sum(v is None for v in out.values()))
    return out


def _ship_locked(arc, base):
    known = {(r[1], r[5]): (r[6], r[0]) for r in read_index()}
    fresh, listed_done = [], []
    for proj, rel, p in list_archive():
        if (proj, rel) in known and sha_file(p) == known[(proj, rel)][0]:
            listed_done.append((proj, rel, p, known[(proj, rel)][1]))
        else:
            fresh.append((proj, rel, p))
    done = []
    if listed_done:
        present = bundles_on_shop(base, sorted({x[3] for x in listed_done}))
        for proj, rel, p, b in listed_done:
            if present.get(b) is True:
                done.append(p)
            elif present.get(b) is False:
                print("   %s is gone from the shop; sending it again" % os.path.basename(p))
                fresh.append((proj, rel, p))
    if fresh:
        try:
            min_gb = float(os.environ.get("TRANSCRIPT_SHIP_MIN_GB", "50"))
        except ValueError:
            raise Fail("TRANSCRIPT_SHIP_MIN_GB is not a number")
        try:
            r = ssh_run(base, 'df -Pk "$HOME"', 30)
            avail_kb = int(r.stdout.decode().strip().splitlines()[-1].split()[3])
            if r.returncode != 0:
                raise ValueError("df failed")
        except (OSError, subprocess.SubprocessError, ValueError, IndexError):
            print("transcripts ship: skipped (shop Mac unreachable); every local file kept")
            return 0
        if avail_kb < min_gb * 1024 * 1024:
            print("transcripts ship: skipped (shop has %.1f GB free, needs %g); every local file kept"
                  % (avail_kb / 1024 / 1024, min_gb))
            return 0
    removed = 0
    for p in done:
        try:
            os.remove(p)
            removed += 1
        except OSError:
            pass
    if removed:
        print("   removed %d local file(s) already on the shop" % removed)
    if not fresh:
        print("transcripts ship: nothing new to send")
        return 0
    key = get_key()
    listed = []
    for proj, rel, p in fresh:
        st = os.stat(p)
        first, last = date_span(p, st.st_mtime)
        listed.append({"proj": proj, "rel": rel, "path": p, "size": st.st_size, "mtime": st.st_mtime_ns,
                       "sha": sha_file(p), "first": first, "last": last})
    rdir = remote_dir()
    now = datetime.datetime.now()
    name = None
    for i in range(10):
        cand = (now + datetime.timedelta(minutes=i)).strftime("%Y-%m-%d-%H%M") + ".tar.enc"
        r = ssh_run(base, 'test -e %s/%s' % (rdir, shlex.quote(cand)), 30)
        if r.returncode == 1:
            name = cand
            break
        if r.returncode not in (0, 1):
            raise Fail("shop check failed")
    if name is None:
        raise Fail("no free bundle name")
    kdf = kdf_name()
    members = ["./%s/%s.gz" % (x["proj"], x["rel"]) for x in listed]
    try:
        send_bundle(base, rdir, name, members, key, kdf)
        r = ssh_run(base, 'mv %s/%s %s/%s' % (rdir, shlex.quote(name + ".part"), rdir, shlex.quote(name)), 60)
        if r.returncode != 0:
            raise Fail("could not finish the bundle on the shop")
    except (Fail, OSError, subprocess.SubprocessError) as e:
        drop_part(base, rdir, name)
        raise Fail(str(e) if isinstance(e, Fail) else "copy to the shop failed")
    rows, keep = [], []
    for x in listed:
        try:
            st = os.stat(x["path"])
            same = st.st_size == x["size"] and st.st_mtime_ns == x["mtime"]
        except OSError:
            same = False
        if not same:
            keep.append(x["path"])
            continue
        rows.append(x)
    with open(index_path(), "a") as f:
        for x in rows:
            f.write("\t".join([name, x["proj"], session_of(x["rel"]), x["first"], x["last"], x["rel"],
                               x["sha"], str(x["size"]), kdf]) + "\n")
        f.flush()
        os.fsync(f.fileno())
    for x in rows:
        os.remove(x["path"])
    for p in keep:
        print("   kept %s (changed while shipping)" % p)
    print("transcripts ship: sent %d file(s) as %s" % (len(rows), name))
    return 0


def pull(rows, label):
    """Fetch the bundles holding `rows` (index rows) into the archive; all or nothing."""
    arc = archive_dir()
    want = []
    latest = {}
    for r in rows:
        latest[(r[1], r[5])] = r
    for (proj, rel), r in sorted(latest.items()):
        if not os.path.lexists(os.path.join(arc, proj, rel + ".gz")):
            want.append(r)
    if not want:
        return 0
    base = ssh_base()
    if base is None:
        print("transcripts %s: cannot fetch from the shop (TRANSCRIPT_SHIP_SSH=off)" % label)
        return 1
    lock = lock_archive(True)
    tmp = None
    try:
        key = get_key()
        tmp = tempfile.mkdtemp(dir=arc, prefix=".pull-")
        rdir = remote_dir()
        bundles = {}
        for r in want:
            bundles.setdefault(r[0], []).append(r)
        for bundle, items in sorted(bundles.items()):
            if "/" in bundle or bundle.startswith("-"):
                raise Fail("bad bundle name in the index")
            names = os.path.join(tmp, "members.txt")
            with open(names, "w") as f:
                for r in items:
                    f.write("./%s/%s.gz\n" % (r[1], r[5]))
            first = items[0][8] or kdf_name()
            order = [first] + [k for k in KDF_SETS if k != first]
            ok = False
            for kname in order:
                ssh = subprocess.Popen(base + [remote_cmd('cat %s/%s' % (rdir, shlex.quote(bundle)))], stdout=subprocess.PIPE,
                                       stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                dec = subprocess.Popen(openssl_cmd(True, KDF_SETS[kname]), stdin=ssh.stdout, stdout=subprocess.PIPE,
                                       stderr=subprocess.DEVNULL, env=dict(os.environ, **{KEY_NAME: key}))
                ssh.stdout.close()
                tar = subprocess.Popen(["tar", "-xf", "-", "-C", tmp, "-T", names], stdin=dec.stdout,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                dec.stdout.close()
                rcs = [tar.wait(), dec.wait(), ssh.wait()]
                if not any(rcs):
                    ok = True
                    break
            if not ok:
                raise Fail("could not read %s (wrong key or damaged bundle)" % bundle)
        for r in want:
            got = os.path.join(tmp, r[1], r[5] + ".gz")
            if not os.path.isfile(got) or sha_file(got) != r[6]:
                raise Fail("%s/%s does not match the index" % (r[1], r[5]))
        placed = 0
        linked = []
        for r in want:
            got = os.path.join(tmp, r[1], r[5] + ".gz")
            final = os.path.join(arc, r[1], r[5] + ".gz")
            try:
                os.makedirs(os.path.dirname(final), exist_ok=True)
                os.link(got, final)
                linked.append(final)
                placed += 1
            except FileExistsError:
                print("   kept existing %s" % final)
            except OSError:
                for done_path in linked:
                    try:
                        os.remove(done_path)
                    except OSError:
                        pass
                raise
        print("transcripts %s: placed %d file(s) in the archive" % (label, placed))
        return 0
    except (Fail, OSError, subprocess.SubprocessError) as e:
        print("transcripts %s: failed: %s; nothing placed" % (label, e))
        return 1
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        if lock:
            lock.close()


def pull_session(sid):
    if not sid or "/" in sid or sid.startswith("-") or sid in (".", ".."):
        print("transcripts restore: bad session id %r" % sid)
        return 1
    if not os.path.isdir(archive_dir()):
        return 0
    rows = [r for r in read_index() if r[2] == sid]
    return pull(rows, "restore") if rows else 0


def fetch_month(ym):
    if not re.fullmatch(r"\d{4}-\d\d", ym or ""):
        print("transcripts fetch: give a month as YYYY-MM")
        return 1
    if not os.path.isdir(archive_dir()):
        print("transcripts fetch: no sessions indexed for %s" % ym)
        return 0
    sids = {r[2] for r in read_index() if r[3].startswith(ym)}
    rows = [r for r in read_index() if r[2] in sids]
    if not rows:
        print("transcripts fetch: no sessions indexed for %s" % ym)
        return 0
    return pull(rows, "fetch")


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "ship" and len(argv) == 2:
        return ship()
    if cmd == "pull-session" and len(argv) == 3:
        return pull_session(argv[2])
    if cmd == "fetch" and len(argv) == 3:
        return fetch_month(argv[2])
    print("usage: transcript_ship.py ship | pull-session <sid> | fetch <YYYY-MM>")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
