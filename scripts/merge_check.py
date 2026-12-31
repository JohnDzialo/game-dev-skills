#!/usr/bin/env python3
"""The merge check: is this PR reviewed, and does it pass every check once merged with the latest base branch?

Usage: python merge_check.py <PR number> --reviewed-sha <full SHA of the commit the reviews judged>
It merges the PR with the base branch in its own worktree (.claude/worktrees/merge-check, wiped each time) and runs
verify.py --full there, with --unity when a file in `unity_paths` changed. Rules: merge_blockers in gamedev_process.py, with the
settings from the base branch on GitHub, so a PR can't loosen its own rules. The checks themselves come from the merged result:
keep docs/process/process.json in the `security` risk area so a change to them gets a second review.
Nothing is pushed or merged: on success it prints the merge command.
Exit 0 = merge with the printed command, 1 = not yet (reasons printed), 2 = it couldn't run (git, gh, or another check is running)."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from gamedev_process import find_repo_root, load_rules, merge_blockers, path_matches, use_utf8_stdio  # noqa: E402
import programs  # noqa: E402, F401 - programs start from PATH only

MERGE_METHODS = ("merge", "squash", "rebase")
TRUSTED_ASSOCIATIONS = ("OWNER", "MEMBER", "COLLABORATOR")
FIELDS = "state,isDraft,isCrossRepository,baseRefName,headRefOid,labels,reviews"


def run(*cmd: str, cwd: Path | None = None) -> str:
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True, encoding="utf-8").stdout


def fetch_pr(number: int) -> dict:
    return json.loads(run("gh", "pr", "view", str(number), "--json", FIELDS))


def trusted_reviewers(pr: dict) -> set[str]:
    """The PR's reviewers who may write to the repo. (A collaborator can be read-only, so ask for each one's permission.)"""
    logins = {(r.get("author") or {}).get("login") for r in pr["reviews"]} - {None, ""}
    return {login for login in logins
            if run("gh", "api", f"repos/{{owner}}/{{repo}}/collaborators/{login}/permission", "--jq", ".permission").strip()
            in ("admin", "write")}


def blockers(number: int, files: list[str], reviewed_sha: str, rules: dict) -> list[str]:
    pr = fetch_pr(number)
    # First by association: an app's review can carry the same login as a person's.
    pr["reviews"] = [r for r in pr["reviews"] if r.get("authorAssociation") in TRUSTED_ASSOCIATIONS]
    return merge_blockers(pr, files, reviewed_sha, rules, trusted_reviewers(pr))


def changed_files(number: int) -> list[str]:
    """Every changed path, with both names of a rename. (`gh pr view --json files` stops at 100.)"""
    pages = json.loads(run("gh", "api", f"repos/{{owner}}/{{repo}}/pulls/{number}/files?per_page=100", "--paginate", "--slurp"))
    return [path for page in pages for f in page for path in (f["filename"], f.get("previous_filename")) if path]


def take_lock(path: Path):
    """An open file no other merge check can lock. Windows and Linux release it when this process ends, however it ends."""
    handle = open(path, "a+b")
    try:
        if sys.platform == "win32":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        handle.close()
        raise RuntimeError("another merge check is running: wait for it to finish") from exc
    return handle


def merged_worktree(sha: str, base: str, main_checkout: Path) -> tuple[Path, bool]:
    """(the worktree with the base branch + sha, whether they merged cleanly)"""
    tree = main_checkout / ".claude" / "worktrees" / "merge-check"
    if not tree.exists():
        run("git", "worktree", "add", "--detach", str(tree), f"origin/{base}")
    if Path(run("git", "rev-parse", "--show-toplevel", cwd=tree).strip()) != tree:
        raise RuntimeError(f"{tree} is not a worktree of its own")  # never clean another checkout
    run("git", "reset", "-q", "--hard", cwd=tree)
    run("git", "clean", "-ffdq", cwd=tree)  # keeps ignored files, so Unity's Library stays warm
    run("git", "checkout", "-q", "--detach", f"origin/{base}", cwd=tree)
    merged = subprocess.run(["git", "merge", "-q", "--no-ff", "--no-edit", sha], cwd=tree, capture_output=True)
    if merged.returncode:
        subprocess.run(["git", "merge", "--abort"], cwd=tree, capture_output=True)
    return tree, merged.returncode == 0


def main() -> int:
    use_utf8_stdio()
    parser = argparse.ArgumentParser(description="Check that a PR is reviewed and passes once merged with the base branch.")
    parser.add_argument("pr", type=int)
    parser.add_argument("--reviewed-sha", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.reviewed_sha):
        parser.error("--reviewed-sha must be the full 40-character commit SHA")
    try:
        root = find_repo_root()
        base = load_rules().get("base_branch", "main")
        git_dir = Path(run("git", "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
        lock = take_lock(git_dir / "merge-check.lock")  # noqa: F841 - held until the process ends
        run("git", "fetch", "-q", "origin", base, f"refs/pull/{args.pr}/head")
        run("git", "fetch", "-q", "origin", base)
        base_sha = run("git", "rev-parse", f"origin/{base}").strip()
        rules = json.loads(run("git", "show", f"origin/{base}:docs/process/process.json"))
        if rules.get("base_branch", "main") != base:
            raise RuntimeError(f"process.json here says the base branch is {base}, the one on GitHub disagrees: pull first")
        method = rules.get("merge_method", "merge")
        if method not in MERGE_METHODS:
            raise RuntimeError(f"merge_method in process.json must be one of {', '.join(MERGE_METHODS)}, not {method!r}")
        files = changed_files(args.pr)
        reasons = blockers(args.pr, files, args.reviewed_sha, rules)
        if not reasons and subprocess.run([sys.executable, str(HERE / "check_secrets.py"),
                                           f"origin/{base}..{args.reviewed_sha}"], cwd=root).returncode:
            reasons = ["the PR's commits may hold a credential: if it is real, change it, and never merge those commits"]
        if not reasons:
            tree, clean = merged_worktree(args.reviewed_sha, base, git_dir.parent)
            if not clean:
                reasons = [f"conflicts with {base}: merge {base} into the branch and review again"]
            else:
                unity = any(path_matches(f, p) for f in files for p in rules.get("unity_paths", []))
                print(f"Checking PR {args.pr} merged with {base} {base_sha[:7]}{' (with Unity, a few minutes)' if unity else ''}", flush=True)
                checks = [sys.executable, str(HERE / "verify.py"), "--full", *(["--unity"] if unity else [])]
                env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}  # only the worktree's own settings
                tested = run("git", "rev-parse", "HEAD", cwd=tree)
                if subprocess.run(checks, cwd=tree, env=env).returncode:
                    reasons = ["the checks failed on the merged result"]
                elif run("git", "rev-parse", "HEAD", cwd=tree) != tested:
                    reasons = ["the merge-check worktree changed while the checks ran: run this again"]
        if not reasons:  # the checks take a while: look again
            run("git", "fetch", "-q", "origin", base)
            if run("git", "rev-parse", f"origin/{base}").strip() != base_sha:
                reasons = [f"{base} moved while the checks ran: run this again"]
            else:
                reasons = blockers(args.pr, files, args.reviewed_sha, rules)
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        print(f"error: {getattr(exc, 'stderr', '') or exc!r}", file=sys.stderr)
        return 2
    if reasons:
        print("Don't merge:\n" + "\n".join(f"- {r}" for r in reasons))
        return 1
    print(f"OK. Merge with:\ngh pr merge {args.pr} --{method} --delete-branch --match-head-commit {args.reviewed_sha}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
