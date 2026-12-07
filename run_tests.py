#!/usr/bin/env python3
"""Run every skill's unittest suite: one subprocess per folder holding a test_*.py under */skills/*/."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> int:
    folders = sorted({p.parent for p in ROOT.glob("*/skills/*/test_*.py")})
    if not folders:
        print("run_tests.py: no tests found under {}/*/skills/*/test_*.py".format(ROOT), file=sys.stderr)
        return 1
    failed = []
    for folder in folders:
        rel = folder.relative_to(ROOT).as_posix()
        print("=== {} ===".format(rel), flush=True)
        r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(folder), "-p", "test_*.py"], cwd=str(ROOT), env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        if r.returncode != 0:
            failed.append(rel)
    if failed:
        print("FAILED: {}".format(", ".join(failed)))
        return 1
    print("OK: {} test folders passed".format(len(folders)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
