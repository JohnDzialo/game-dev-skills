"""A program planted in the project must not run in place of the real one."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STARTS_PROGRAMS = [p for folder in ("scripts", "skills", "hooks") for p in (ROOT / folder).rglob("*.py")
                   if p.name != "programs.py" and any(w in p.read_text(encoding="utf-8") for w in ("subprocess", "shutil.which"))]


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows looks in the working directory")
def test_a_planted_program_does_not_run(tmp_path) -> None:
    shutil.copy(Path(os.environ["SYSTEMROOT"]) / "System32" / "whoami.exe", tmp_path / "git.exe")
    (tmp_path / "planted.cmd").write_text("@echo planted\n", encoding="utf-8")
    code = ("import subprocess, programs; print(programs.find_program('git')); print(programs.find_program('planted'));"
            "print(programs.find_program('./planted.cmd'));"
            "print(subprocess.run(['git', '--version'], capture_output=True, text=True).stdout)")
    env = {k: v for k, v in os.environ.items() if k.upper() != "NODEFAULTCURRENTDIRECTORYINEXEPATH"}
    env["PYTHONPATH"] = str(ROOT / "scripts")
    out = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=env, capture_output=True, text=True, check=True).stdout
    git, planted, explicit, version = out.split("\n")[:4]
    assert Path(git).is_absolute() and Path(git).parent != tmp_path
    assert planted == "None"
    assert explicit.replace("\\", "/") == "./planted.cmd"
    assert version.startswith("git version")


@pytest.mark.parametrize("script", STARTS_PROGRAMS, ids=lambda p: p.name)
def test_every_script_that_starts_programs_is_covered(script: Path) -> None:
    text = script.read_text(encoding="utf-8")
    assert "import programs" in text or "from programs import" in text
    assert "shutil.which" not in text
