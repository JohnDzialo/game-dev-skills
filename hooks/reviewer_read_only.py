#!/usr/bin/env python3
"""PreToolUse hook (Bash): the reviewer agent can read git and GitHub, not change them.

It refuses git commands that change history or a remote, and every gh command that isn't a known read. Other agents and
the main session are untouched. This stops mistakes and plain attempts, for example after a pull request's text talked
the reviewer into something. It is not a sandbox: a script the reviewer runs can still do what your account can do, and
writing files isn't blocked. Anything unexpected prints nothing and exits 0. Standard library only."""
from __future__ import annotations

import json
import re
import shlex
import sys

REVIEWER = "gamedev:reviewer"
OPERATORS = set("();<>|&\n")
SHELLS = {"bash", "sh", "eval", "cmd", "pwsh", "powershell"}
GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
GIT_WRITES = {"push", "commit", "commit-tree", "merge", "rebase", "revert", "cherry-pick", "am", "reset", "update-ref", "send-email"}
# These read only with one of these words (or, for tag and remote, with nothing after them).
GIT_READ_FORMS = {"tag": {"", "-l", "--list", "--contains", "--points-at"}, "remote": {"", "-v", "show", "get-url"},
                  "config": {"-l", "--list", "--get", "--get-all", "get", "list"}, "stash": {"list", "show"}}
GH_READS = {"pr": {"view", "list", "diff", "checks", "status"}, "issue": {"view", "list", "status"}, "run": {"view", "list", "watch"},
            "workflow": {"view", "list"}, "release": {"view", "list"}, "repo": {"view", "list"}, "label": {"list"},
            "ruleset": {"view", "list", "check"}}
GH_API_WRITES = re.compile(r"-[fF]|--(?:field|raw-field|input)(?:=|$)")


def _tokens(command: str) -> list[str]:
    text = command.replace("\\\n", " ").replace("`", " $( ")
    lexer = shlex.shlex(text, posix=True, punctuation_chars="".join(OPERATORS))
    lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \t\r", True, ""
    try:
        return list(lexer)
    except ValueError:  # quotes that don't pair up, as in a here-document: read every word as if it were bare
        return re.sub(r"([();<>|&\n])", r" \1 ", re.sub(r"[\"']", " ", text)).split(" ")


def _name(token: str) -> str:
    return token.rsplit("/", 1)[-1].lower().removesuffix(".exe")


def _git_changes(args: list[str]) -> bool:
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in GIT_OPTIONS_WITH_VALUE else 1
    sub, rest = (args[i], args[i + 1:]) if i < len(args) else ("", [])
    if sub in GIT_READ_FORMS:
        return not GIT_READ_FORMS[sub] & set(rest or [""])
    return sub in GIT_WRITES


def _gh_changes(args: list[str]) -> bool:
    if args and args[0] in ("-R", "--repo"):
        args = args[2:]
    if not args or args[0] in ("search", "help", "--help", "--version", "version"):
        return False
    if args[0] != "api":
        return len(args) > 1 and args[1] not in GH_READS.get(args[0], set()) | {"--help"}
    method = re.search(r"(?:^|\n)(?:-X|--method)[\n=]?(\w+)", "\n".join(args))
    if method:
        return method.group(1).upper() != "GET"
    return any(GH_API_WRITES.match(arg) for arg in args)


def changes_something(command: str) -> bool:
    tokens = [t for t in _tokens(command) if t]
    in_shell = False
    for i, token in enumerate(tokens):
        if set(token) <= OPERATORS:
            in_shell = False
            continue
        name = _name(token)
        if "$(" in token or (in_shell and re.search(r"\s", token)):  # a command inside a quoted string
            if token != command and changes_something(token.replace("$(", "\n")):
                return True
        if name in ("git", "gh"):
            end = next((j for j in range(i + 1, len(tokens)) if set(tokens[j]) <= OPERATORS), len(tokens))
            if (_git_changes if name == "git" else _gh_changes)(tokens[i + 1:end]):
                return True
        in_shell = in_shell or name in SHELLS
    return False


def main() -> int:
    try:
        event = json.loads(sys.stdin.buffer.read().decode("utf-8", errors="replace") or "{}")
        command = event["tool_input"]["command"]
        refuse = event.get("agent_type") == REVIEWER and event.get("tool_name") == "Bash" and changes_something(command)
    except (ValueError, KeyError, TypeError, AttributeError):
        return 0
    if refuse:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": "The reviewer only reads: no commits, pushes, posts or other changes in git or on GitHub. "
                                        "Put it in your report instead."}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
