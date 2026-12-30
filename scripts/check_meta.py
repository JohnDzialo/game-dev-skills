#!/usr/bin/env python3
"""Check that Unity .meta files match the files and folders under Assets/.

A missing .meta means Unity generates a new GUID on another machine and silently breaks references.
An orphaned .meta usually means a file was deleted or renamed outside Unity.
Unity ignores names starting with "." or ending with "~", so those (and everything under them) are skipped.

Usage (in the project's root):  python check_meta.py [--root Assets]
Exit code 0 = consistent, 1 = problems found (printed as GitHub Actions annotations).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path


def is_ignored(name: str) -> bool:
    return name.startswith(".") or name.endswith("~")


def find_problems(root: Path) -> list[str]:
    problems: list[str] = []
    for path in sorted(root.rglob("*")):
        rel_parts = path.relative_to(root).parts
        if any(is_ignored(part) for part in rel_parts):
            continue
        if path.suffix == ".meta":
            if not path.with_suffix("").exists():
                problems.append(f"::error file={path.as_posix()}::Orphaned .meta: {path.as_posix()} has no matching file or folder")
        elif not Path(f"{path}.meta").exists():
            problems.append(f"::error file={path.as_posix()}::Missing .meta for {path.as_posix()} (import it in Unity and commit the .meta)")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default="Assets", type=Path, help="Unity Assets folder (default: Assets)")
    args = parser.parse_args()

    if not args.root.is_dir():
        print(f"No {args.root}/ folder yet - nothing to check.")
        return 0

    problems = find_problems(args.root)
    for line in problems:
        print(line)
    if problems:
        print(f"{len(problems)} .meta problem(s) found.", file=sys.stderr)
        return 1
    print(".meta check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
