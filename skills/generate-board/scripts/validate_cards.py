#!/usr/bin/env python3
"""Check a draft of board cards before anything is created on GitHub.

Usage: python skills/generate-board/scripts/validate_cards.py draft.json      (or - to read stdin)
Input: {"cards": [...], "done": ["M1-01", ...]}  - card fields: docs/process/card-template.md
Output: JSON {"ok", "errors", "warnings"}. Exit 0 = ok, 1 = errors to fix, 2 = unreadable input."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
import gamedev_process as rp  # noqa: E402

rp.use_utf8_stdio()


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate draft cards against docs/process/process.json.")
    parser.add_argument("draft", help="draft JSON file, or - for stdin")
    args = parser.parse_args()
    try:
        draft = rp.read_json_arg(args.draft)
    except (OSError, ValueError) as exc:
        print(f"error: could not read draft JSON: {exc}", file=sys.stderr)
        return 2
    result = rp.validate_cards(draft, rp.load_rules_or_exit())
    rp.emit(result)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
