#!/usr/bin/env python3
"""Drop a UI library piece into a site.

ui_library.py add <piece> <repo folder> [--force]
"""
import argparse
import sys
from pathlib import Path

LIBRARY = Path(__file__).resolve().parent


def library_pieces():
    return {path.stem: path for path in LIBRARY.glob("*.tsx")}


def fail(message):
    print(message, file=sys.stderr)
    return 1


def add(piece, repo_folder, force):
    pieces = library_pieces()
    if piece not in pieces:
        return fail("the library has no piece {!r} (it has: {})".format(piece, ", ".join(sorted(pieces))))
    repo = Path(repo_folder)
    # Path("") is the current folder, which an empty argument must not mean.
    if not repo_folder.strip() or not repo.is_dir():
        return fail("not a folder: {!r}".format(repo_folder))
    data = pieces[piece].read_bytes()
    base = repo / "src" if (repo / "src").is_dir() else repo
    dest = base / "components" / "ui" / (piece + ".tsx")
    try:
        if not force and dest.exists() and dest.read_bytes() != data:
            return fail("{} differs from the library; pass --force to overwrite it".format(dest))
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    except OSError as error:
        return fail("cannot write {}: {}".format(dest, error.strerror))
    print("added: {}".format(dest))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Plug and play UI pieces.")
    commands = parser.add_subparsers(dest="command", required=True)
    add_parser = commands.add_parser("add", help="copy a piece into a repo")
    add_parser.add_argument("piece")
    add_parser.add_argument("repo_folder")
    add_parser.add_argument("--force", action="store_true", help="overwrite a copy that differs")
    args = parser.parse_args(argv)
    return add(args.piece, args.repo_folder, args.force)


if __name__ == "__main__":
    sys.exit(main())
