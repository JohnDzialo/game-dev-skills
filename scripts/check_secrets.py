#!/usr/bin/env python3
"""Fail if a tracked or new file holds something shaped like a credential. Prints the place, never the value.

Usage: python check_secrets.py                        the files as they are now
       python check_secrets.py origin/main..<commit>  every line those commits add, even if removed again later
Exit 0 = clean, 1 = found something, 2 = git failed. A few common patterns, not a full secret scanner."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import programs  # noqa: E402, F401 - programs start from PATH only

MAX_BYTES = 2_000_000
SECRET = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|\bgh[pousr]_[A-Za-z0-9]{36}|\bgithub_pat_[A-Za-z0-9_]{60}"
                    rb"|\bAKIA[0-9A-Z]{16}\b|\bsk-ant-[A-Za-z0-9_-]{20}|\bAIza[0-9A-Za-z_-]{35}|\bxox[abprs]-[A-Za-z0-9-]{10}"
                    rb"|\bUNITY_(?:PASSWORD|SERIAL)[\"']?\s*[=:]\s*[\"']?[^\s\"'$<{*]{6}"
                    rb"|<SerialHash Value=\"|<DeveloperData Value=\"")


def git_root() -> Path:
    """The checkout the working directory is in."""
    done = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        print(f"error: {done.stderr.strip()}", file=sys.stderr)
        sys.exit(2)
    return Path(done.stdout.strip())


def find(data: bytes) -> list[int]:
    """Line numbers that hold a secret."""
    return [n for n, line in enumerate(data.split(b"\n"), 1) if SECRET.search(line)]


def find_in_log(log: bytes) -> list[str]:
    """Places in `git log -p` output where an added line holds a secret."""
    found, commit, name = [], "", ""
    for line in log.split(b"\n"):
        if line.startswith(b"commit "):
            commit = line[7:14].decode()
        elif line.startswith(b"+++ "):
            name = line[4:].decode("utf-8", errors="replace").removeprefix("b/")
        elif line.startswith(b"+") and SECRET.search(line):
            found.append(f"{commit} {name}: looks like a credential")
    return found


def scan_commits(commits: str) -> int:
    log = subprocess.run(["git", "log", "-p", "-m", "--no-color", "--no-ext-diff", "--text", "--format=commit %H", "--end-of-options", commits],
                         cwd=git_root(), capture_output=True)
    if log.returncode:
        print(log.stderr.decode(errors="replace"), file=sys.stderr)
        return 2
    found = find_in_log(log.stdout)
    print("\n".join(found) or "No credentials found in the commits.")
    return 1 if found else 0


def main() -> int:
    if len(sys.argv) > 1:
        return scan_commits(sys.argv[1])
    root = git_root()
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=git_root(), capture_output=True)
    if listed.returncode:
        print(listed.stderr.decode(errors="replace"), file=sys.stderr)
        return 2
    found = []
    for name in filter(None, listed.stdout.decode("utf-8").split("\0")):
        path = root / name
        if path.is_file() and path.stat().st_size <= MAX_BYTES:
            found += [f"{name}:{n}: looks like a credential" for n in find(path.read_bytes())]
    print("\n".join(found) or "No credentials found.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
