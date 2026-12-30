from __future__ import annotations

import init_project


def test_setup_copies_the_files_once_and_keeps_edits(tmp_path) -> None:
    (tmp_path / ".gitignore").write_text("Library/", encoding="utf-8")
    init_project.init(tmp_path)
    rules = tmp_path / "docs/process/process.json"
    assert rules.is_file() and (tmp_path / ".github/pull_request_template.md").is_file()
    rules.write_text("mine", encoding="utf-8")
    assert all(line.startswith("kept") for line in init_project.init(tmp_path))
    assert rules.read_text(encoding="utf-8") == "mine"
    assert (tmp_path / ".gitignore").read_text(encoding="utf-8") == "Library/\n.claude/worktrees/\n"


def test_setup_keeps_a_pull_request_template_kept_elsewhere(tmp_path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/PULL_REQUEST_TEMPLATE.md").write_text("mine", encoding="utf-8")
    init_project.init(tmp_path)
    assert not (tmp_path / ".github").exists()
