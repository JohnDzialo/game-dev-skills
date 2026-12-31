#!/usr/bin/env python3
"""Lint GitHub workflows and .NET projects, so reviewers don't check these by hand:
actions pinned to a commit SHA with a version comment, docker images pinned by digest, a top-level `permissions:`
block in every workflow, and NUnit held at 3.x. The rules are in gamedev_process.py (lint_workflows).

Only tracked and new files count, so the projects Unity generates and git ignores are skipped.
Usage (anywhere in the project):  python lint_workflows.py
Exit code 0 = clean, 1 = problems (printed as GitHub Actions annotations)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gamedev_process as rp  # noqa: E402
import programs  # noqa: E402, F401 - programs start from PATH only


def main() -> int:
    root = rp.find_repo_root()
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=root,
                            capture_output=True, text=True, encoding="utf-8", check=True).stdout
    names = [n for n in sorted(set(listed.split("\0"))) if n and (root / n).is_file()]

    def read(*patterns: str) -> dict[str, str]:
        return {n: (root / n).read_text(encoding="utf-8-sig") for n in names if any(rp.path_matches(n, p) for p in patterns)}

    workflows = read(".github/workflows/*.yml", ".github/workflows/*.yaml")
    actions = read(".github/**/action.yml", ".github/**/action.yaml")
    projects = read("**/*.csproj", "**/Directory.*.props")
    result = rp.lint_workflows({"workflows": workflows, "actions": actions, "projects": projects})
    for problem in result["problems"]:
        where, _, message = problem.partition(": ")
        path, _, line = where.partition(":")
        print(f"::error file={path}{',line=' + line if line else ''}::{message}")
    print(f"{len(workflows)} workflows, {len(actions)} local actions, {len(projects)} projects: {len(result['problems'])} problems")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
