"""Smoke tests: each skill script runs as a command, reads JSON, and uses the documented exit codes
(0 = ok, 1 = problems found, 2 = unreadable input). Also runs the skill linter."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
PROJECT = ROOT / "templates"  # has a docs/process/process.json, like a project that was set up


def run(script: str, *args: str, stdin: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(SKILLS / script), *args], input=stdin,
                          capture_output=True, text=True, cwd=PROJECT, encoding="utf-8")


def fixture_input(name: str) -> str:
    return json.dumps(json.loads((Path(__file__).parent / "fixtures" / name).read_text(encoding="utf-8"))["input"])


@pytest.mark.parametrize(("script", "fixture", "code"), [
    ("generate-board/scripts/validate_cards.py", "validate_cards/valid-draft.json", 0),
    ("generate-board/scripts/validate_cards.py", "validate_cards/dependency-loop.json", 1),
    ("triage-feedback/scripts/validate_bugs.py", "validate_bugs/valid-bug-and-feedback.json", 0),
    ("triage-feedback/scripts/validate_bugs.py", "validate_bugs/bug-missing-build.json", 1),
])
def test_json_scripts(script: str, fixture: str, code: int) -> None:
    result = run(script, "-", stdin=fixture_input(fixture))
    assert result.returncode == code, result.stderr
    json.loads(result.stdout)


@pytest.mark.parametrize("script", [
    "generate-board/scripts/validate_cards.py", "triage-feedback/scripts/validate_bugs.py",
    "generate-board/scripts/render_card.py",
])
def test_bad_json_exits_2(script: str) -> None:
    result = run(script, "-", stdin="{not json")
    assert result.returncode == 2
    assert "error" in result.stderr


def test_check_pr_cli() -> None:
    case = json.loads((Path(__file__).parent / "fixtures/check_pr/over-limit-and-out-of-scope.json").read_text(encoding="utf-8"))
    result = run("work-card/scripts/check_pr.py", "-", "--files", *case["input"]["files"], stdin=case["input"]["numstat"])
    assert result.returncode == 1
    assert json.loads(result.stdout)["changed_lines"] == 354


def test_render_scripts_cli() -> None:
    card = run("generate-board/scripts/render_card.py", "-",
               stdin=json.dumps({"id": "M1-01", "kind": "feature", "files": ["a.cs"]}))
    assert card.returncode == 0 and "**Scope (files)**" in card.stdout


def test_agent_lint_checks_model_and_max_turns(tmp_path: Path) -> None:
    import importlib.util
    spec = importlib.util.spec_from_file_location("lint_skills", ROOT / "scripts" / "lint_skills.py")
    lint = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lint)
    agent = tmp_path / "agents" / "x.md"
    agent.parent.mkdir(parents=True)
    agent.write_text("---\nname: x\ndescription: d\nmodel: opuss\nmaxturns: 25\nmaxTurns: zero\n---\nbody\n", encoding="utf-8")
    problems = "\n".join(lint.lint_agent(agent, tmp_path))
    assert "model 'opuss'" in problems and "maxTurns must be a positive integer" in problems and "'maxturns' should be spelled 'maxTurns'" in problems


def test_skills_lint_clean() -> None:
    result = subprocess.run([sys.executable, str(ROOT / "scripts" / "lint_skills.py")],
                            capture_output=True, text=True, cwd=ROOT, encoding="utf-8")
    assert result.returncode == 0, result.stdout + result.stderr
