#!/usr/bin/env python3
"""Run the EditMode tests, build the Windows player and start it, in this checkout. Close its Editor first.

Usage: python unity_checks.py      Exit 0 = all passed, 1 = something failed.
The Editor is $UNITY_EDITOR, the full path of a Unity.exe, if that is set. Otherwise it is the version ProjectSettings asks for, in
the first of these folders that has it: `unity.editor_folder` in process.json, the folder set in Unity Hub, Unity Hub's usual one.
The build is a Windows one, so this needs Windows and its build support.
Unity rewrites a few tracked settings files when it runs in batch mode: list them in process.json as
`unity.rewritten_files`, and they are put back if they were clean before.
Anything else that changed meanwhile is left alone and listed."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gamedev_process import find_repo_root, load_rules_or_exit  # noqa: E402
import programs  # noqa: E402, F401 - programs start from PATH only

STAYS_UP_SECONDS = 15
UNITY_TIMEOUT = 1800  # per Unity run; the first import of a fresh worktree takes several minutes
RESULTS = "TestResults/verify.xml"
DEFAULT_PLAYER = "Build/verify/Game.exe"
BAD_LINE = re.compile(r"error CS\d+|^[\w.+]*Exception(?:: |$)|Crash!!!|BuildFailedException", re.MULTILINE)


def player_path(root: Path, setting: str) -> Path:
    """Where the test build goes. Its whole folder is emptied first, so it must be a folder of its own inside Build/."""
    build, player = (root / "Build").resolve(), (root / setting).resolve()
    if build not in player.parent.parents:
        raise SystemExit(f"unity.player in process.json must look like {DEFAULT_PLAYER}, in its own folder under Build/, not {setting}")
    return player


def hub_folder() -> str:
    """The install folder chosen in Unity Hub's preferences, or "" when none was."""
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return ""
    record = Path(appdata) / "UnityHub" / "secondaryInstallPath.json"
    try:
        folder = json.loads(record.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return ""
    return folder if isinstance(folder, str) and Path(folder).is_absolute() else ""


def editor(root: Path, folder: str = "") -> Path:
    """`folder` holds one folder per Unity version, like Unity Hub's."""
    if folder and not Path(folder).is_absolute():
        raise SystemExit(f"unity.editor_folder in process.json must be a full path, not {folder}")
    asked = root / "ProjectSettings" / "ProjectVersion.txt"
    if not asked.is_file():
        raise SystemExit(f"{root} is not a Unity project: it has no ProjectSettings/ProjectVersion.txt")
    text = asked.read_text(encoding="utf-8")
    version = re.search(r"m_EditorVersion: (\S+)", text).group(1)
    folders = [f for f in (folder, hub_folder(), "C:/Program Files/Unity/Hub/Editor") if f]
    places = [os.environ.get("UNITY_EDITOR", ""), *(f"{f}/{version}/Editor/Unity.exe" for f in folders)]
    found = next((Path(p) for p in places if p and Path(p).is_file()), None)
    if not found:
        raise SystemExit(f"Unity {version} not found in {', '.join(folders)}. Install it with Unity Hub, set unity.editor_folder in "
                         "process.json to the folder that holds your Unity versions, or set UNITY_EDITOR to its Unity.exe")
    return found


def problems(log: Path) -> str:
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines() if log.is_file() else ["no log was written"]
    return "\n".join([line for line in lines if BAD_LINE.search(line)][:20] or lines[-20:])


def test_failures(results: Path) -> list[str]:
    """What is wrong with an NUnit results file. No tests counts as a failure."""
    if not results.is_file():
        return ["no test results were written"]
    run = ET.parse(results).getroot()
    failed = [f"FAILED {c.get('fullname')}: {(c.findtext('failure/message') or '').strip()[:300]}"
              for c in run.iter("test-case") if c.get("result") == "Failed"]
    if not failed and int(run.get("passed", 0)) == 0:
        return ["no tests ran"]
    return failed or ([] if run.get("result", "").startswith("Passed") else [f"the test run ended as {run.get('result')}"])


def test_summary(results: Path) -> str:
    run = ET.parse(results).getroot()
    return f"{run.get('passed', 0)} passed, {run.get('skipped', 0)} skipped"


def dirty(root: Path) -> set[str]:
    out = subprocess.run(["git", "diff", "--name-only", "-z", "HEAD"], cwd=root, capture_output=True, text=True,
                         encoding="utf-8", check=True).stdout
    return set(filter(None, out.split("\0")))


def run_unity(command: list[str], log: Path) -> int:
    """Its exit code. The timeout is here, on Unity's direct parent, so that a hung Unity is really stopped."""
    try:
        return subprocess.run([*command, "-logFile", str(log)], timeout=UNITY_TIMEOUT).returncode
    except subprocess.TimeoutExpired:
        print(f"Unity was stopped after {UNITY_TIMEOUT} seconds")
        return 1


def run_checks(root: Path, unity: Path, player: Path) -> list[str]:
    results = root / RESULTS
    logs = root / "Logs"
    logs.mkdir(exist_ok=True)
    results.unlink(missing_ok=True)
    shutil.rmtree(player.parent, ignore_errors=True)
    base = [str(unity), "-batchmode", "-projectPath", str(root)]
    log = logs / "verify-editmode.log"
    # Never -quit with -runTests: Unity would exit before the tests run.
    code = run_unity([*base, "-runTests", "-testPlatform", "EditMode", "-testResults", str(results)], log)
    failures = test_failures(results)
    if code or failures:
        return ["EditMode tests failed", *failures, *([problems(log)] if not results.is_file() else [])]
    log = logs / "verify-build.log"
    code = run_unity([*base, "-nographics", "-quit", "-buildTarget", "Win64", "-buildWindows64Player", str(player)], log)
    if code or not player.is_file():
        return ["the Windows build failed", problems(log)]
    log = logs / "verify-player.log"
    log.unlink(missing_ok=True)
    try:
        code = subprocess.run([str(player), "-batchmode", "-nographics", "-logFile", str(log)], timeout=STAYS_UP_SECONDS).returncode
        return [f"the game stopped by itself with exit code {code}", problems(log)]
    except subprocess.TimeoutExpired:
        pass  # still running, which is what we want; run() has stopped it
    if not log.is_file() or BAD_LINE.search(log.read_text(encoding="utf-8", errors="replace")):
        return ["the game started with errors", problems(log)]
    return []


def restore(root: Path, changed: set[str], rewritten: set[str]) -> None:
    """Puts back all of `rewritten`, not just what is in `changed`: `git diff` doesn't list a file whose line endings alone
    changed, but `git status` does."""
    ours = subprocess.run(["git", "ls-files", "-z", "--", *sorted(rewritten)], cwd=root, capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout.split("\0")[:-1] if rewritten else []
    if ours:
        subprocess.run(["git", "checkout", "-q", "HEAD", "--", *ours], cwd=root, check=True)
    if others := sorted(changed - rewritten):
        print("Changed while the checks ran, left as they are:", *others, sep="\n  ")


def main() -> int:
    settings = load_rules_or_exit().get("unity", {})
    root = find_repo_root()
    player = player_path(root, settings.get("player", DEFAULT_PLAYER))
    unity, before = editor(root, settings.get("editor_folder", "")), dirty(root)
    extra = root / "ProjectSettings" / "Packages"
    had_extra = extra.exists()
    try:
        failures = run_checks(root, unity, player)
    finally:
        restore(root, dirty(root) - before, set(settings.get("rewritten_files", [])) - before)
        if not had_extra:
            shutil.rmtree(extra, ignore_errors=True)
    print("\n".join(failures) or f"EditMode tests: {test_summary(root / RESULTS)}. Windows build and game start: OK")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
