#!/usr/bin/env python3
"""Run the project's checks locally: what a change must pass before it merges.

Usage: python verify.py --fast            only the checks your changes can affect (against the base branch)
       python verify.py --full            every check that needs no Unity (seconds)
       python verify.py --full --unity    also the EditMode tests, a Windows build and a start of the game (minutes)
       python verify.py --install-hook    run --full before each git push (keeps the Git LFS hook)
       python verify.py --remove-hook

Run it anywhere in the project. The checks are `checks` in docs/process/process.json, plus the built-in ones: secrets,
workflow files, Unity's .meta files and, with `lint_skills` on, the project's own skills and agents. Checks run at the same time.
A passing check prints one line, with the number of tests when it ran any; a failing one prints its failure lines and its last lines.
Before a merge, merge_check.py runs all of it on the PR merged with the base branch.
Exit 0 = all passed, 1 = a check failed or couldn't run, 2 = bad arguments or git failure."""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "hooks")]
import gamedev_process as rp  # noqa: E402
from cap_output import cap  # noqa: E402
from programs import find_program  # noqa: E402

TAIL = 30
TIMEOUT = 600
# How dotnet test, pytest and unity_checks.py report tests that passed and tests that were skipped.
COUNTS = (re.compile(r"Failed: +\d+, Passed: +(\d+), Skipped: +(\d+)"),
          re.compile(r"^=*\s*(\d+) passed(?:, (\d+) skipped)?.* in [\d.:]+s?", re.MULTILINE),
          re.compile(r"^EditMode tests: (\d+) passed, (\d+) skipped", re.MULTILINE))
BEGIN, END = "# >>> gamedev verify", "# <<< gamedev verify"
# A push that only deletes branches skips the checks. Git LFS reads the same stdin, so it is saved and handed on.
# A plugin update moves this script to a new version's folder, so the hook then looks for the plugin beside the old one.
HOOK = f"""{BEGIN}
refs=$(cat)
if [ -f docs/process/process.json ] && printf '%s\\n' "$refs" | grep -Eqv '^(\\(delete\\) .*)?$'; then
  verify={shlex.quote((HERE / "verify.py").as_posix())}
  if [ ! -f "$verify" ]; then
    newest=""
    for manifest in {shlex.quote(HERE.parent.parent.as_posix())}/*/.claude-plugin/plugin.json; do
      if grep -qs '"name": "gamedev"' "$manifest" && {{ [ -z "$newest" ] || [ "$manifest" -nt "$newest" ]; }}; then
        newest="$manifest"
      fi
    done
    verify="${{newest%/.claude-plugin/plugin.json}}/scripts/verify.py"
  fi
  if [ ! -f "$verify" ]; then
    echo "The gamedev plugin moved or was removed. Run /gamedev:setup again, or take the gamedev block out of this hook." >&2
    exit 1
  fi
  python=$(command -v python || command -v python3)
  "$python" "$verify" --full </dev/null || exit 1
fi
exec <<REFS
$refs
REFS
{END}
"""


@dataclass(frozen=True)
class Check:
    name: str
    paths: tuple[str, ...]  # --fast runs the check when a changed file matches
    commands: tuple[tuple[str, ...], ...]  # run in order, stopping at the first failure
    timeout: int = TIMEOUT


def resolve(command: list[str]) -> tuple[str, ...]:
    """`python` means the Python running this; other names are looked up, which also finds Windows .cmd tools."""
    first = sys.executable if command[0] == "python" else find_program(command[0]) or command[0]
    return (first, *command[1:])


def project_checks(rules: dict[str, Any]) -> list[Check]:
    """The project's own checks, from `checks` in docs/process/process.json."""
    found = []
    for entry in rules.get("checks", []):
        commands = entry.get("commands") if isinstance(entry, dict) else None
        if not commands or not entry.get("name") or not all(
                isinstance(c, list) and c and all(isinstance(part, str) for part in c) for c in commands):
            raise ValueError(f"{rp.RULES_RELATIVE_PATH.as_posix()}: a check needs a name and commands like "
                             f'[["dotnet", "test"]], not {json.dumps(entry)}')
        found.append(Check(entry["name"], tuple(entry.get("paths", ["**"])), tuple(resolve(c) for c in commands),
                           entry.get("timeout", TIMEOUT)))
    return found


def checks() -> list[Check]:
    """The project's checks, then the ones every project gets."""
    root = rp.find_repo_root()
    found = project_checks(rp.load_rules())
    found.append(Check("secrets", ("**",), ((sys.executable, str(HERE / "check_secrets.py")),)))
    if (root / ".github" / "workflows").is_dir():
        found.append(Check("workflow lint", (".github/**", "**/*.csproj", "**/Directory.*.props"),
                           ((sys.executable, str(HERE / "lint_workflows.py")),)))
    if rp.load_rules().get("lint_skills") and any((root / ".claude" / f).is_dir() for f in ("skills", "agents")):
        # ** because removing any file can break a path that a skill mentions
        found.append(Check("skill files", ("**",), ((sys.executable, str(HERE / "lint_skills.py"), "--project"),)))
    if (root / "Assets").is_dir() and (root / "ProjectSettings").is_dir():
        found.append(Check(".meta files", ("Assets/**", "Packages/**"), ((sys.executable, str(HERE / "check_meta.py")),)))
    return found


# unity_checks.py has its own, shorter limit on each Unity run.
UNITY = Check("unity", (), ((sys.executable, str(HERE / "unity_checks.py")),), timeout=4000)


def select(all_checks: list[Check], changed: list[str]) -> list[Check]:
    return [c for c in all_checks if any(rp.path_matches(f, p) for f in changed for p in c.paths)]


def clean_env() -> dict[str, str]:
    """Git sets GIT_DIR and friends for hooks; a check that calls git in another folder must not inherit them."""
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=rp.find_repo_root(), env=clean_env(), capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout


def changed_files() -> list[str]:
    """Committed since the base branch, plus uncommitted and untracked. Renames list both paths."""
    base = git("merge-base", f"origin/{rp.load_rules().get('base_branch', 'main')}", "HEAD").strip()
    out = git("diff", "--name-only", "--no-renames", "-z", base) + git("ls-files", "--others", "--exclude-standard", "-z")
    return sorted({name for name in out.split("\0") if name})


def test_count(text: str) -> tuple[int, int]:
    """(passed, skipped) tests in a check's output, added up over its test projects."""
    found = [match.groups(default="0") for pattern in COUNTS for match in pattern.finditer(text)]
    return sum(int(passed) for passed, _ in found), sum(int(skipped) for _, skipped in found)


def run_check(check: Check) -> tuple[bool, float, str]:
    """(passed, seconds, the number of tests or the shortened output of the command that failed)."""
    start = time.monotonic()
    passed = skipped = 0
    root = rp.find_repo_root()
    for command in check.commands:
        try:
            done = subprocess.run(command, cwd=root, env=clean_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, timeout=check.timeout)
            code, text = done.returncode, done.stdout.decode("utf-8", errors="replace")
        except FileNotFoundError:
            code, text = 1, f"{command[0]} is not installed, so this check did not run"
        except subprocess.TimeoutExpired:
            code, text = 1, f"stopped after {check.timeout} seconds"
        if code:
            detail = "\n".join(cap(text.splitlines(), tail=TAIL, max_failures=TAIL))
            return False, time.monotonic() - start, f"$ {' '.join(command)}\n{detail}"
        counted = test_count(text)
        passed, skipped = passed + counted[0], skipped + counted[1]
    tests = f"{passed} tests passed" + (f", {skipped} skipped" if skipped else "") if passed or skipped else ""
    return True, time.monotonic() - start, tests


def run_all(selected: list[Check]) -> bool:
    with ThreadPoolExecutor(max_workers=max(1, len(selected))) as pool:
        results = list(pool.map(run_check, selected))
    for check, (ok, seconds, output) in zip(selected, results):
        line = f"{'PASS' if ok else 'FAIL'}  {check.name}  {seconds:.0f}s"
        print(line + (f"  {output}" if ok and output else f"\n{output}\n" if output else ""))
    return all(ok for ok, _, _ in results)


def with_hook(text: str, install: bool) -> str:
    """The pre-push hook with our block added after the first line, or taken out. Everything else is kept."""
    if BEGIN in text and END in text:
        before, rest = text.split(BEGIN, 1)
        text = before + rest.split(END, 1)[1].removeprefix("\n")
    if not install:
        return text
    first, _, rest = (text or "#!/bin/sh\n").partition("\n")
    return f"{first}\n{HOOK}{rest}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the project's checks locally.")
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--fast", "--full", "--install-hook", "--remove-hook"):
        mode.add_argument(flag, action="store_true")
    parser.add_argument("--unity", action="store_true", help="also run the Unity checks")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        if args.install_hook or args.remove_hook:
            path = Path(git("rev-parse", "--path-format=absolute", "--git-path", "hooks/pre-push").strip())
            old = path.read_text(encoding="utf-8") if path.is_file() else ""
            path.write_text(with_hook(old, args.install_hook), encoding="utf-8", newline="\n")
            path.chmod(0o755)
            print(f"{'Installed in' if args.install_hook else 'Removed from'} {path} (every worktree of this repo uses it)")
            return 0
        selected = checks() if args.full else select(checks(), changed_files())
        if args.unity:
            selected.append(UNITY)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not selected:
        print("No check covers the changed files.")
    return 0 if run_all(selected) else 1


if __name__ == "__main__":
    sys.exit(main())
