#!/usr/bin/env python3
"""Check triage draft cards (bug / feedback) before they go on the board.

Usage: python skills/triage-feedback/scripts/validate_bugs.py draft.json      (or - to read stdin)
Input: {"cards": [{"kind": "bug"|"feedback", "title", "tester_words", bug fields: "build", "repro", "expected", "actual", "severity", "reproducibility"}]}
Output: JSON {"ok", "errors"}. Exit 0 = ok, 1 = errors to fix, 2 = unreadable input."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
import gamedev_process as rp  # noqa: E402

rp.use_utf8_stdio()


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate triage draft cards.")
    parser.add_argument("draft", help="draft JSON file, or - for stdin")
    args = parser.parse_args()
    try:
        draft = rp.read_json_arg(args.draft)
    except (OSError, ValueError) as exc:
        print(f"error: could not read draft JSON: {exc}", file=sys.stderr)
        return 2
    result = rp.validate_bugs(draft, rp.load_rules_or_exit())
    rp.emit(result)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
