from __future__ import annotations

import json
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

import gamedev_process as rp
import verify


@pytest.fixture(autouse=True)
def project(tmp_path, monkeypatch):
    """A small Unity project with one check of its own."""
    for folder in ("docs/process", "Assets", "ProjectSettings", ".github/workflows"):
        (tmp_path / folder).mkdir(parents=True)
    rules = {"checks": [{"name": "physics", "paths": ["Assets/Physics/**"], "commands": [["python", "-c", "pass"]]}]}
    (tmp_path / "docs/process/process.json").write_text(json.dumps(rules), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    rp.load_rules.cache_clear()
    yield tmp_path
    rp.load_rules.cache_clear()


@pytest.mark.parametrize(("path", "expected"), [
    ("Assets/Physics/Body.cs", {"physics", "secrets", ".meta files"}),
    ("tests/x.csproj", {"secrets", "workflow lint"}),
    ("docs/story.md", {"secrets"}),
])
def test_fast_runs_only_the_checks_a_change_can_affect(project, path: str, expected: set[str]) -> None:
    assert {c.name for c in verify.select(verify.checks(), [path])} == expected


@pytest.mark.parametrize("entry", ["pytest", {"name": "x"}, {"name": "x", "commands": ["pytest -q"]}, {"commands": [["pytest"]]}])
def test_a_check_written_wrongly_is_an_error(entry) -> None:
    with pytest.raises(ValueError, match="a check needs a name and commands"):
        verify.project_checks({"checks": [entry]})


def script(name: str, code: str) -> verify.Check:
    return verify.Check(name, (), ((sys.executable, "-c", code),))


def test_a_failure_is_reported_and_shortened(capsys) -> None:
    noisy = "print('AssertionError: seed 7'); [print('boot log', i) for i in range(5000)]; raise SystemExit(3)"
    assert not verify.run_all([script("good", "print('quiet')"), script("bad", noisy)])
    out = capsys.readouterr().out
    assert "PASS  good" in out and "quiet" not in out
    assert "FAIL  bad" in out and "seed 7" in out and len(out.splitlines()) < 60


@pytest.mark.parametrize(("output", "count"), [
    ("Passed!  - Failed:     0, Passed:   133, Skipped:     1, Total:   134\nPassed!  - Failed:     0, Passed:     7, Skipped:     0, Total: 7",
     (140, 1)),
    ("....\n4 passed in 0.31s", (4, 0)),
    ("=== 4 passed, 2 skipped, 1 warning in 65.10s (0:01:05) ===", (4, 2)),
    ("EditMode tests: 197 passed, 0 skipped. Windows build and game start: OK", (197, 0)),
    ("copied 4 files, 3 passed on", (0, 0)),
])
def test_the_number_of_tests_is_read_from_the_output(output: str, count: tuple[int, int]) -> None:
    assert verify.test_count(output) == count


def test_a_pass_shows_how_many_tests_ran(capsys) -> None:
    assert verify.run_all([script("good", "print('quiet'); print('3 passed, 1 skipped in 0.1s')")])
    out = capsys.readouterr().out
    assert "3 tests passed, 1 skipped" in out and "quiet" not in out


def test_the_projects_own_skills_are_checked_when_the_setting_is_on(project, monkeypatch) -> None:
    skill = project / ".claude/skills/deploy/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("---\nname: deploy\ndescription: >\n  Ships the\n  game.\n---\nRead `docs/gone.md`.\n", encoding="utf-8")
    assert "skill files" not in {c.name for c in verify.checks()}
    rules = project / "docs/process/process.json"
    rules.write_text(json.dumps({"lint_skills": True}), encoding="utf-8")
    rp.load_rules.cache_clear()
    check = next(c for c in verify.select(verify.checks(), ["docs/story.md"]) if c.name == "skill files")
    ok, _, output = verify.run_check(check)
    assert not ok and "docs/gone.md" in output and "description" not in output
    (project / "docs/gone.md").write_text("x", encoding="utf-8")
    assert verify.run_check(check)[0]


def test_a_missing_tool_fails_rather_than_being_skipped() -> None:
    ok, _, output = verify.run_check(verify.Check("x", (), (("no-such-tool-here",),)))
    assert not ok and "did not run" in output


def test_later_commands_do_not_run_after_a_failure() -> None:
    fail, never = (sys.executable, "-c", "raise SystemExit(1)"), (sys.executable, "-c", "print('RAN')")
    assert "RAN" not in verify.run_check(verify.Check("x", (), (fail, never)))[2]


def test_checks_do_not_inherit_the_hooks_git_dir(monkeypatch) -> None:
    monkeypatch.setenv("GIT_DIR", "/elsewhere")
    assert verify.run_check(script("x", "import os; raise SystemExit('GIT_DIR' in os.environ)"))[0]


LFS = '#!/bin/sh\ngit lfs pre-push "$@"\n'


def test_hook_keeps_the_lfs_hook_and_installs_once() -> None:
    once = verify.with_hook(LFS, install=True)
    assert once.startswith("#!/bin/sh\n" + verify.BEGIN) and once.endswith('git lfs pre-push "$@"\n')
    assert verify.with_hook(once, install=True) == once
    assert verify.with_hook(once, install=False) == LFS
    assert verify.with_hook("", install=True).startswith("#!/bin/sh\n")


def run_hook(project: Path, refs: str) -> tuple[int, str, str]:
    done = subprocess.run(["sh", "hook"], cwd=project, input=refs.encode(), capture_output=True)
    return done.returncode, done.stdout.decode().replace("\r", ""), done.stderr.decode()


def write_plugin(folder: Path, checks_exit: int) -> Path:
    (folder / ".claude-plugin").mkdir(parents=True)
    (folder / ".claude-plugin" / "plugin.json").write_text('{\n  "name": "gamedev"\n}\n', encoding="utf-8")
    path = folder / "scripts" / "verify.py"
    path.parent.mkdir()
    path.write_text(f"print('CHECKED'); raise SystemExit({checks_exit})", encoding="utf-8")
    return path


def write_hook(project: Path, plugin: Path) -> None:
    """The real hook, pointed at a stand-in plugin folder."""
    here = Path(verify.HERE)
    text = verify.with_hook("#!/bin/sh\necho LFS; cat\n", install=True)
    for real, fake in ((here / "verify.py", plugin / "scripts" / "verify.py"), (here.parent.parent, plugin.parent)):
        assert shlex.quote(real.as_posix()) in text
        text = text.replace(shlex.quote(real.as_posix()), shlex.quote(fake.as_posix()))
    (project / "hook").write_text(text, encoding="utf-8", newline="\n")


PUSH = "refs/heads/a 111 refs/heads/a 000\n"


@pytest.mark.parametrize(("refs", "checks_exit", "code", "ran"), [
    (PUSH, 0, 0, True),
    (PUSH, 1, 1, True),
    ("(delete) 000 refs/heads/a 111\n", 1, 0, False),
])
def test_hook_script(project, refs: str, checks_exit: int, code: int, ran: bool) -> None:
    """The real script in a real shell: it stops a push on failure, skips deletions, and still hands refs to LFS."""
    plugin = project / "plug ins" / "1.0.0"
    write_plugin(plugin, checks_exit)
    write_hook(project, plugin)
    got, out, _ = run_hook(project, refs)
    assert got == code and ("CHECKED" in out) == ran
    assert ("LFS\n" + refs in out) == (code == 0)


def test_hook_finds_the_plugin_after_an_update_and_says_when_it_is_gone(project) -> None:
    write_hook(project, project / "plug ins" / "1.0.0")
    code, _, err = run_hook(project, PUSH)
    assert code == 1 and "/gamedev:setup" in err
    write_plugin(project / "plug ins" / "1.1.0", 0)
    code, out, _ = run_hook(project, PUSH)
    assert code == 0 and "CHECKED" in out


def test_hook_leaves_branches_without_the_rules_file_alone(project) -> None:
    write_hook(project, project / "plug ins" / "1.0.0")
    (project / "docs/process/process.json").unlink()
    code, out, _ = run_hook(project, PUSH)
    assert code == 0 and "CHECKED" not in out and PUSH in out
