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

MAX_BINARY_BYTES = 2_000_000  # larger art, sound and builds are skipped, and counted in the output
UTF16_MARKS = (b"\xff\xfe", b"\xfe\xff")
SECRET = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|\bgh[pousr]_[A-Za-z0-9]{36}|\bgithub_pat_[A-Za-z0-9_]{60}"
                    rb"|\b(?:AKIA|ASIA)[0-9A-Z]{16}\b|\bsk-(?:ant|proj|svcacct|admin)-[A-Za-z0-9_-]{20}|\bAIza[0-9A-Za-z_-]{35}|\bxox[abprs]-[A-Za-z0-9-]{10}"
                    rb"|\bglpat-[A-Za-z0-9_-]{20}|\bnpm_[A-Za-z0-9]{36}|\bpypi-AgE[A-Za-z0-9_-]{50}|\bhf_[A-Za-z0-9]{34}"
                    rb"|\bGOCSPX-[A-Za-z0-9_-]{20}|\b[rs]k_live_[A-Za-z0-9]{20}"
                    rb"|\bhooks\.slack\.com/services/T[A-Z0-9]+/B[A-Z0-9]+/[A-Za-z0-9]{20}"
                    rb"|\bdiscord(?:app)?\.com/api/webhooks/[0-9]{17,}/[A-Za-z0-9_-]{60}"
                    rb"|(?i:\baws_secret_access_key)[\"']?\s*[=:]\s*[\"']?[A-Za-z0-9/+]{40}"
                    rb"|\b(?:UNITY|STEAM)_(?:PASSWORD|SERIAL)[\"']?\s*[=:]\s*[\"']?[^\s\"'$<{*]{6}"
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
    if data.startswith(UTF16_MARKS):  # Windows PowerShell's `>` writes UTF-16
        data = data.replace(b"\0", b"")
    return [n for n, line in enumerate(data.split(b"\n"), 1) if SECRET.search(line)]


def find_in_log(log: bytes) -> list[str]:
    """Places in `git log -p` output where an added line holds a secret."""
    found, commit, name, in_header = [], "", "", False
    for line in log.split(b"\n"):
        if line.startswith(b"commit "):
            commit = line[7:14].decode()
        elif line.startswith(b"diff --"):
            in_header = True
        elif line.startswith(b"@@ "):
            in_header = False  # from here a line that starts with "+++ " is an added line, not the file's name
        elif in_header and line.startswith(b"+++ "):
            name = line[4:].decode("utf-8", errors="replace").removeprefix("b/")
        elif line.startswith(b"+") and SECRET.search(line.replace(b"\0", b"")):
            found.append(f"{commit} {name}: looks like a credential")
    return found


def is_large_binary(path: Path) -> bool:
    if path.stat().st_size <= MAX_BINARY_BYTES:
        return False
    with path.open("rb") as file:
        start = file.read(8000)
    return b"\0" in start and not start.startswith(UTF16_MARKS)


def scan_commits(commits: str) -> int:
    log = subprocess.run(["git", "log", "-p", "-m", "--no-color", "--no-ext-diff", "--no-textconv", "--text", "--format=commit %H", "--end-of-options", commits],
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
    found, skipped = [], 0
    for name in filter(None, listed.stdout.decode("utf-8").split("\0")):
        path = root / name
        if not path.is_file():
            continue
        if is_large_binary(path):
            skipped += 1
        else:
            found += [f"{name}:{n}: looks like a credential" for n in find(path.read_bytes())]
    print("\n".join(found) or "No credentials found.")
    if skipped:
        print(f"Not checked: {skipped} binary files over 2 MB.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
