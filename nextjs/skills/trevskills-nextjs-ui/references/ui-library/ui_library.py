#!/usr/bin/env python3
"""Drop a UI library piece into a site, and list the copies that differ from the library.

ui_library.py add <piece> <repo folder> [--force]
ui_library.py check [folder]        (default ~/Developer/repos)
"""
import argparse
import os
import sys
from pathlib import Path

LIBRARY = Path(__file__).resolve().parent
MARKER = b"// ui-library: "
COPY_SUFFIXES = (".tsx", ".ts", ".jsx", ".js")
SKIP_FOLDERS = {"node_modules", ".next", "worktrees", ".git", "ui-library"}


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


def marked_piece(path):
    """The piece a file's first line names, or None when it is not a copy."""
    with open(path, "rb") as handle:
        line = handle.readline(256)
    if line.startswith(b"\xef\xbb\xbf"):
        line = line[3:]
    if not line.startswith(MARKER):
        return None
    return line[len(MARKER):].strip().decode("utf-8", "backslashreplace")


def check(folder):
    root = Path.home() / "Developer" / "repos" if folder is None else Path(folder)
    if folder == "" or not root.is_dir():
        return fail("not a folder: {!r}".format(str(root) if folder is None else folder))
    pieces = library_pieces()
    listed, unread = [], []

    def note_unread(error):
        unread.append("cannot read {}: {}".format(error.filename, error.strerror))

    for parent, folders, names in os.walk(str(root), onerror=note_unread):
        folders[:] = [name for name in folders if name not in SKIP_FOLDERS]
        for name in names:
            path = os.path.join(parent, name)
            # isfile is false for a dangling link and for a pipe, which would block the read.
            if not name.endswith(COPY_SUFFIXES) or not os.path.isfile(path):
                continue
            try:
                piece = marked_piece(path)
                if piece is None:
                    continue
                if piece not in pieces:
                    listed.append((path, "unknown piece {!r}".format(piece)))
                elif Path(path).read_bytes() != pieces[piece].read_bytes():
                    listed.append((path, "differs from {}".format(piece)))
            except OSError as error:
                note_unread(error)
    for path, reason in sorted(listed):
        print("{}: {}".format(path, reason))
    for message in unread:
        fail(message)
    return 1 if listed or unread else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Plug and play UI pieces.")
    commands = parser.add_subparsers(dest="command", required=True)
    add_parser = commands.add_parser("add", help="copy a piece into a repo")
    add_parser.add_argument("piece")
    add_parser.add_argument("repo_folder")
    add_parser.add_argument("--force", action="store_true", help="overwrite a copy that differs")
    check_parser = commands.add_parser("check", help="list the copies that differ from the library")
    check_parser.add_argument("folder", nargs="?")
    args = parser.parse_args(argv)
    if args.command == "check":
        return check(args.folder)
    return add(args.piece, args.repo_folder, args.force)


if __name__ == "__main__":
    sys.exit(main())
