from __future__ import annotations

import json
import subprocess

import pytest

import check_secrets
import merge_check
import unity_checks


@pytest.mark.parametrize(("xml", "problem"), [
    ('<test-run result="Passed" passed="3"/>', None),
    ('<test-run result="Passed" passed="0"/>', "no tests ran"),
    ('<test-run result="Failed(Child)" passed="1"><test-case fullname="A.B" result="Failed"><failure><message>off by 2'
     '</message></failure></test-case></test-run>', "A.B: off by 2"),
    ('<test-run result="Failed(Child)" passed="0"><test-case fullname="A.Only" result="Failed"><failure><message>off by 3'
     '</message></failure></test-case></test-run>', "A.Only: off by 3"),
    ('<test-run result="Failed(Error)" passed="1"/>', "ended as Failed(Error)"),
])
def test_unity_results(tmp_path, xml: str, problem: str | None) -> None:
    results = tmp_path / "r.xml"
    results.write_text(xml, encoding="utf-8")
    failures = unity_checks.test_failures(results)
    assert failures == [] if problem is None else problem in failures[0]


def test_missing_unity_results_fail(tmp_path) -> None:
    assert unity_checks.test_failures(tmp_path / "none.xml")


def test_unity_is_found_in_the_order_the_docs_give(tmp_path, monkeypatch) -> None:
    def install(folder: str):
        unity = tmp_path / folder / "6000.0.1f1/Editor/Unity.exe"
        unity.parent.mkdir(parents=True)
        unity.touch()
        return unity

    (tmp_path / "ProjectSettings").mkdir()
    (tmp_path / "ProjectSettings/ProjectVersion.txt").write_text("m_EditorVersion: 6000.0.1f1\n", encoding="utf-8")
    monkeypatch.delenv("UNITY_EDITOR", raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    record = tmp_path / "UnityHub/secondaryInstallPath.json"
    record.parent.mkdir()
    for bad in ("", '""', "{", "[1]"):
        record.write_text(bad, encoding="utf-8")
        with pytest.raises(SystemExit, match="unity.editor_folder"):
            unity_checks.editor(tmp_path)
    hub = install("hub")
    record.write_text(json.dumps(str(tmp_path / "hub")), encoding="utf-8")
    assert unity_checks.editor(tmp_path) == hub
    own = install("own")
    assert unity_checks.editor(tmp_path, str(tmp_path / "own")) == own
    with pytest.raises(SystemExit, match="must be a full path"):
        unity_checks.editor(tmp_path, "own")
    monkeypatch.setenv("UNITY_EDITOR", str(hub))
    assert unity_checks.editor(tmp_path, str(tmp_path / "own")) == hub


def test_secrets_are_found_by_line() -> None:
    token = b"ghp_" + b"a1" * 18  # built here so this file doesn't trip the check
    assert check_secrets.find(b"x = 1\nkey = " + token + b"\n") == [2]
    assert check_secrets.find(b"${{ secrets.GITHUB_TOKEN }}") == []


def test_a_secret_removed_again_is_still_found() -> None:
    token = b"ghp_" + b"a1" * 18
    header = b"diff --git a/a.txt b/a.txt\n+++ b/a.txt\n@@ -1 +1 @@\n"
    log = b"commit 1234567890\n" + header + b"+++ key " + token + b"\ncommit abcdef1234\n" + header + b"-++ key " + token + b"\n"
    assert check_secrets.find_in_log(log) == ["1234567 a.txt: looks like a credential"]


def test_secrets_in_utf16_files_are_found() -> None:
    text = ("key = ghp_" + "a1" * 18 + "\n").encode("utf-16")
    assert check_secrets.find(text) == [1]
    log = b"commit 1234567890\ndiff --git a/a b/a\n+++ b/a\n@@ -0,0 +1 @@\n+" + text
    assert check_secrets.find_in_log(log) == ["1234567 a: looks like a credential"]


def test_only_large_binaries_are_skipped(tmp_path) -> None:
    text, binary = tmp_path / "a.log", tmp_path / "a.png"
    text.write_bytes(b"x" * (check_secrets.MAX_BINARY_BYTES + 1))
    binary.write_bytes(bytes(check_secrets.MAX_BINARY_BYTES + 1))
    assert [check_secrets.is_large_binary(p) for p in (text, binary)] == [False, True]


def test_unity_checks_keep_edits_made_meanwhile(tmp_path, capsys) -> None:
    setting = tmp_path / "ProjectSettings" / "GraphicsSettings.asset"
    setting.parent.mkdir()
    code = tmp_path / "work.cs"
    for path in (setting, code):
        path.write_text("old", encoding="utf-8")
    for command in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "x"]):
        subprocess.run(["git", *command], cwd=tmp_path, check=True)
    for path in (setting, code):
        path.write_text("new", encoding="utf-8")
    unity_checks.restore(tmp_path, unity_checks.dirty(tmp_path), {"ProjectSettings/GraphicsSettings.asset"})
    assert (setting.read_text(encoding="utf-8"), code.read_text(encoding="utf-8")) == ("old", "new")
    assert "work.cs" in capsys.readouterr().out


def test_unity_checks_put_back_a_file_with_only_new_line_endings(tmp_path) -> None:
    def git(*command: str) -> str:
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *command], cwd=tmp_path, check=True,
                              capture_output=True, text=True).stdout

    setting = tmp_path / "Settings.asset"
    setting.write_bytes(b"a\r\nb\r\n")
    git("init", "-q")
    git("config", "core.autocrlf", "true")
    git("add", ".")
    git("commit", "-qm", "x")
    setting.write_bytes(b"a\nb\n")
    assert "Settings.asset" in git("status", "--porcelain")
    unity_checks.restore(tmp_path, unity_checks.dirty(tmp_path), {"Settings.asset", "NotInThisProject.asset"})
    assert git("status", "--porcelain") == ""


def test_only_one_merge_check_at_a_time(tmp_path) -> None:
    held = merge_check.take_lock(tmp_path / "lock")
    with pytest.raises(RuntimeError, match="another merge check"):
        merge_check.take_lock(tmp_path / "lock")
    held.close()
    merge_check.take_lock(tmp_path / "lock").close()
