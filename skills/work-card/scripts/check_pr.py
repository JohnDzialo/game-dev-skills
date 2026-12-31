#!/usr/bin/env python3
"""Check a change is one small PR inside its card's scope.

Usage: git diff --numstat origin/main | python skills/work-card/scripts/check_pr.py --files <path> [<path> ...] -
Output: JSON {"ok", "changed_lines", "limit", "over_limit", "out_of_scope", "binary_files"}.
Exit 0 = ok, 1 = over the limit or out of scope, 2 = unreadable input."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
import gamedev_process as rp  # noqa: E402

rp.use_utf8_stdio()


def main() -> int:
    parser = argparse.ArgumentParser(description="Check PR size and scope against the card.")
    parser.add_argument("numstat", help="file with `git diff --numstat` output, or - for stdin")
    parser.add_argument("--files", nargs="+", required=True, help="the card's listed files/folders")
    args = parser.parse_args()
    try:
        numstat = rp.read_text_arg(args.numstat)
    except OSError as exc:
        print(f"error: could not read numstat: {exc}", file=sys.stderr)
        return 2
    result = rp.check_pr(numstat, args.files, rp.load_rules_or_exit())
    rp.emit(result)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
