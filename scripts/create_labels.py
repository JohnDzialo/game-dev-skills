#!/usr/bin/env python3
"""Create or update the GitHub labels the agent workflow uses. Safe to re-run.

Labels come from the project's docs/process/process.json. A label that already exists under the same name gets that
file's color and description; other labels are left alone.
Requires the GitHub CLI, signed in (`gh auth login`). Run anywhere in the project:
    python create_labels.py
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gamedev_process import load_rules_or_exit  # noqa: E402
from programs import find_program  # noqa: E402


def main() -> int:
    if find_program("gh") is None:
        print("GitHub CLI (gh) not found. Install it: https://cli.github.com", file=sys.stderr)
        return 1
    labels = load_rules_or_exit()["labels"]
    failed = 0
    for label in labels:
        result = subprocess.run(
            ["gh", "label", "create", label["name"], "--color", label["color"],
             "--description", label["description"], "--force"],
            capture_output=True, text=True,
        )
        if result.returncode == 0:
            print(f"ok      {label['name']}")
        else:
            failed += 1
            print(f"FAILED  {label['name']}: {result.stderr.strip()}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
