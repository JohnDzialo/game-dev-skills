#!/usr/bin/env python3
"""Render one card's GitHub issue body (Markdown) from card JSON.

Usage: python skills/generate-board/scripts/render_card.py card.json      (or - to read stdin)
Prints Markdown. Exit 2 = unreadable input."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
import gamedev_process as rp  # noqa: E402

rp.use_utf8_stdio()


def main() -> int:
    parser = argparse.ArgumentParser(description="Render a card description from card JSON.")
    parser.add_argument("card", help="card JSON file, or - for stdin")
    args = parser.parse_args()
    try:
        card = rp.read_json_arg(args.card)
    except (OSError, ValueError) as exc:
        print(f"error: could not read card JSON: {exc}", file=sys.stderr)
        return 2
    print(rp.render_card(card), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
