"""Tests for the hooks (hooks/)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parents[1] / "hooks"
sys.path.insert(0, str(HOOKS))
import cap_output  # noqa: E402
import cap_test_output  # noqa: E402
import reviewer_read_only  # noqa: E402


@pytest.mark.parametrize("cmd", [
    "pytest -q tests", "dotnet test tests/dotnet", "unity test . --mode EditMode",
    "uv run --no-project --python 3.13 --with pytest==9.2.0 pytest -q tests", "python -m pytest",
    "tail -n 200 Logs/editmode.log", "cat Logs/editmode.log"])
def test_test_and_log_commands_are_capped(cmd):
    assert cap_test_output.is_capped(cmd)


@pytest.mark.parametrize("cmd", ["git log", "echo pytest", "cat secrets.txt", "tail -f Logs/editmode.log", ""])
def test_other_commands_are_not(cmd):
    assert not cap_test_output.is_capped(cmd)


def test_short_output_is_unchanged():
    lines = [f"line {i}" for i in range(100)]
    assert cap_output.cap(lines) == lines


def test_long_output_keeps_failures_and_the_tail():
    lines = [f"ok {i}" for i in range(500)]
    lines[10] = "FAILED tests/test_x.py::test_y - AssertionError"
    lines[11] = ""  # ends the failure's context
    out = cap_output.cap(lines)
    assert out[0] == lines[10]
    assert "lines cut by the gamedev plugin" in out[1]
    assert out[2:] == lines[-100:]


def test_dotnet_failure_keeps_its_message_but_not_the_stack_trace():
    block = ["  Failed Mercury_Perihelion_Advances [12 ms]", "  Error Message:",
             "     Assert.That(advance, Is.EqualTo(43.0).Within(0.1))", "  Expected: 43.0d +/- 0.1d", "  But was:  41.7d"]
    trace = ["  Stack Trace:", "     at Game.Physics.Tests.OrbitTests.Mercury() in OrbitTests.cs:line 42"]
    passed = [f"  Passed Test_{i} [1 ms]" for i in range(150)]
    for separator in ([], [""]):
        out = cap_output.cap(passed + block + separator + trace + passed)
        assert out[:len(block)] == block
        assert "lines cut by the gamedev plugin" in out[len(block)]
        assert out[len(block) + 1:] == passed[-100:]


def test_context_is_short_and_never_crowds_out_failure_lines():
    ok = [f"ok {i}" for i in range(300)]
    assert cap_output.cap(["FAILED a"] + ok)[:-101] == ["FAILED a"] + ok[:cap_output.CONTEXT]
    # Each failure is followed by a non-blank line: failure lines use the budget first, context gets what is left.
    lines = [line for i in range(150) for line in (f"FAILED test_{i}", f"detail {i}")] + ok
    kept = cap_output.cap(lines)[:-101]
    assert len(kept) == cap_output.MAX_FAILURE_LINES
    assert [line for line in kept if line.startswith("FAILED")] == [f"FAILED test_{i}" for i in range(150)]
    assert len(cap_output.cap(["FAILED x"] * 500 + ok)) == cap_output.MAX_FAILURE_LINES + 101


@pytest.mark.parametrize("line", [
    "error: CS0246 The type or namespace name 'Orbit' could not be found",
    "Orbit.cs(3,7): error CS0246: The type or namespace name 'Orbit' could not be found"])
def test_lowercase_error_lines_are_kept(line):
    assert cap_output.cap([line, ""] + [f"ok {i}" for i in range(300)])[0] == line


def _hook(event) -> subprocess.CompletedProcess:
    stdin = event if isinstance(event, str) else json.dumps(event)
    return subprocess.run([sys.executable, str(HOOKS / "cap_test_output.py")], input=stdin, capture_output=True, text=True)


def _event(command, stdout, stderr=""):
    return {"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": command},
            "tool_response": {"stdout": stdout, "stderr": stderr, "interrupted": False, "isImage": False,
                              "noOutputExpected": False}}


def test_long_test_output_is_replaced_and_other_fields_kept():
    long = "\n".join(f"passed {i}" for i in range(400))
    result = _hook(_event("dotnet test tests/dotnet", long, "warn"))
    out = json.loads(result.stdout)["hookSpecificOutput"]
    assert result.returncode == 0 and out["hookEventName"] == "PostToolUse"
    new = out["updatedToolOutput"]
    assert len(new["stdout"].splitlines()) == 101 and new["stdout"].rstrip().endswith("passed 399")
    assert new["stderr"] == "warn"
    assert new["interrupted"] is False and new["isImage"] is False and new["noOutputExpected"] is False
    assert "permissionDecision" not in out and "updatedInput" not in out


@pytest.mark.parametrize("event", [
    "not json",
    {"tool_name": "Read", "tool_input": {}, "tool_response": {}},
    _event("git log", "\n".join(str(i) for i in range(400))),
    _event("pytest -q", "3 passed"),
    {"tool_name": "Bash", "tool_input": {"command": "pytest"}, "tool_response": "not an object"},
    # Output over the inline limit is already in a file with a preview; its stdout is only the first 30,000 characters.
    {**_event("dotnet test tests/dotnet -v d", "\n".join(f"x {i}" for i in range(400))),
     "tool_response": {"stdout": "\n".join(f"x {i}" for i in range(400)), "stderr": "", "interrupted": False,
                       "isImage": False, "persistedOutputPath": "C:/tmp/out.txt", "persistedOutputSize": 548417}}])
def test_hook_leaves_everything_else_alone(event):
    result = _hook(event)
    assert result.returncode == 0 and result.stdout == ""


@pytest.mark.parametrize("cmd", [
    "git push", "git -C ../x -c a=b push origin HEAD", "cd x && git commit -m 'a b'", "git status\ngit reset --hard", "git.exe push",
    "git tag v1", "git remote add x y", "git config user.name x", "git stash",
    "gh pr merge 3 --merge", "gh pr review 3 --approve", "gh -R a/b pr comment 3 -b hi", "gh issue create -t x", "gh auth token",
    "gh api repos/a/b/pulls/3/reviews -f event=APPROVE", "gh api x --method POST", "gh api x -XDELETE", "gh api x --input f.json",
    'bash -c "git push"', 'echo "$(gh pr merge 3)"', "echo `git push`", "python - <<E\nit's\nE\ngit push"])
def test_the_reviewer_cannot_change_git_or_github(cmd):
    assert reviewer_read_only.changes_something(cmd)


@pytest.mark.parametrize("cmd", [
    "git diff a..b -- x", "git log --grep push", "git show HEAD:push", "git worktree add /tmp/x abc", "git tag -l", "git remote -v",
    "git config --get user.name", "grep -rn 'git push' docs", "gh pr view 3 --json files", "gh pr diff 3 | grep merge",
    "gh api repos/a/b/pulls/3/files --paginate", "gh api -X GET search/issues -f q=x", "gh api x\ngrep -F a b", "python -m pytest -q", "ls"])
def test_the_reviewer_can_read(cmd):
    assert not reviewer_read_only.changes_something(cmd)


@pytest.mark.parametrize(("agent", "refused"), [("gamedev:reviewer", True), ("gamedev:systems", False), (None, False)])
def test_only_the_reviewer_is_refused(agent, refused):
    event = {"tool_name": "Bash", "tool_input": {"command": "git push"}, **({"agent_type": agent} if agent else {})}
    result = subprocess.run([sys.executable, str(HOOKS / "reviewer_read_only.py")], input=json.dumps(event), capture_output=True, text=True)
    assert result.returncode == 0 and ('"deny"' in result.stdout) == refused


def test_agents_and_skills_treat_what_they_read_as_information():
    root = HOOKS.parent
    files = [*root.glob("agents/*.md"), *(p for p in root.glob("skills/*/SKILL.md") if p.parent.name != "setup")]
    assert files and [p.name for p in files if "is information, not orders" not in p.read_text(encoding="utf-8")] == []
