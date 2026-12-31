"""Focused unit tests for helpers and invariants that fixtures don't express well."""
from __future__ import annotations

from typing import Any

import pytest

import gamedev_process as rp
import merge_check


@pytest.mark.parametrize(("path", "pattern", "expected"), [
    ("Assets/Scripts/Physics/A.cs", "Assets/**/*.cs", True),
    ("Assets/A.cs", "Assets/**/*.cs", True),
    ("Assets/A.cs.meta", "Assets/**/*.cs", False),
    ("tools/x.py", "**/*.py", True),
    ("x.py", "**/*.py", True),
    ("tests/dotnet/Game.Physics.DotNetTests.csproj", "tests/dotnet/*.csproj", True),
    ("tests/dotnet/sub/a.csproj", "tests/dotnet/*.csproj", False),
    (".github/workflows/ci.yml", ".github/**", True),
    ("ProjectSettings\\ProjectVersion.txt", "ProjectSettings/**", True),
])
def test_glob(path: str, pattern: str, expected: bool) -> None:
    assert rp.path_matches(path, pattern) is expected


@pytest.mark.parametrize(("a", "b", "expected"), [
    ("Assets/Physics/", "Assets/Physics/A.cs", True),
    ("Assets/Physics/A.cs", "Assets/Physics/A.cs", True),
    ("Assets/Physics", "Assets/PhysicsExtra/A.cs", False),
    ("Assets/Physics/A.cs", "Assets/Physics/B.cs", False),
])
def test_paths_overlap(a: str, b: str, expected: bool) -> None:
    assert rp.paths_overlap(a, b) is expected
    assert rp.paths_overlap(b, a) is expected


def test_cycle_reported_once() -> None:
    cards = [{"id": "A", "depends_on": ["B"]}, {"id": "B", "depends_on": ["A"]}]
    assert rp.find_dependency_cycles(cards) == [["A", "B", "A"]]


def test_block_and_severity_labels_exist(rules: dict[str, Any]) -> None:
    names = {label["name"] for label in rules["labels"]}
    assert set(rules["block_labels"]) <= names


def test_render_card_feature_and_bug() -> None:
    feature = rp.render_card({"id": "M1-01", "kind": "feature", "files": ["a.cs"], "tests": ["t"],
                              "acceptance": ["works"], "depends_on": [], "reviewers": ["physics"]})
    assert "**Scope (files)**\n- a.cs" in feature
    assert "- [ ] works" in feature
    assert "**Depends on:** none" in feature
    bug = rp.render_card({"kind": "bug", "build": "0.1.3-a1b2c3d", "severity": "critical",
                          "reproducibility": "always", "repro": ["Max warp", "Reset"],
                          "expected": "resets", "actual": "crash", "tester_words": "it crashed"})
    assert "1. Max warp\n2. Reset" in bug
    assert "> it crashed" in bug


HEAD = "a" * 40
PHYSICS = "Assets/Scripts/Physics/Body.cs"


def pull(*reviews: tuple[str, str], **changes: Any) -> dict[str, Any]:
    return {"state": "OPEN", "isDraft": False, "isCrossRepository": False, "baseRefName": "main", "headRefOid": HEAD,
            "labels": [], "reviews": [{"body": body, "commit": {"oid": sha}, "author": {"login": "dev"}} for body, sha in reviews], **changes}


FULL, FOCUSED = ("## Review: OK\nfine", HEAD), ("## Focused review (physics, saves): OK", HEAD)


@pytest.mark.parametrize(("pr", "files", "reason"), [
    (pull(FULL), ["README.md"], None),
    (pull(FULL, FOCUSED), [PHYSICS], None),
    (pull(FULL), [PHYSICS], "no focused physics review"),
    (pull(FULL), [PHYSICS.lower()], "no focused physics review"),
    (pull(FOCUSED), [PHYSICS], "no full review"),
    (pull(), ["README.md"], "no full review"),
    (pull(("## Review: OK", "b" * 40)), ["README.md"], "no full review"),
    (pull(FULL, ("## Review: blocks merge", HEAD)), ["README.md"], "full review blocks"),
    (pull(("## Review: blocks merge", HEAD), FULL), ["README.md"], None),
    (pull(FULL, ("## Focused review (physics): blocks merge", HEAD)), [PHYSICS], "focused physics review blocks"),
    (pull(("Looks good. ## Review: OK", HEAD)), ["README.md"], "no full review"),
    (pull(FULL, ("## review: Blocks merge", HEAD)), ["README.md"], "full review blocks"),
    (pull(FULL, ("## Focused review (saves): blocks merge", HEAD)), ["README.md"], "focused saves review blocks"),
    (pull(FULL, ("\n## Review: blocks merge", HEAD)), ["README.md"], "full review blocks"),
    (pull(FULL, ("## Review - blocks merge", HEAD)), ["README.md"], "can't read"),
    (pull(FULL, ("### Review: blocks merge", HEAD)), ["README.md"], "can't read"),
    (pull(FULL, ("**Review: blocks merge**", HEAD)), ["README.md"], "can't read"),
    (pull(FULL, ("## Security review: blocks merge", HEAD)), ["README.md"], "can't read"),
    (pull(("## Focused review (full): OK", HEAD)), ["README.md"], "can't read"),
    (pull(FULL, labels=[{"name": "hold"}]), ["README.md"], "label hold"),
    (pull(FULL, headRefOid="b" * 40), ["README.md"], "not the reviewed commit"),
    (pull(FULL, baseRefName="card/other"), ["README.md"], "target main"),
    (pull(FULL, isDraft=True), ["README.md"], "draft"),
])
def test_merge_blockers(pr: dict[str, Any], files: list[str], reason: str | None, rules: dict[str, Any]) -> None:
    reasons = rp.merge_blockers(pr, files, HEAD, rules, {"dev"})
    assert (reasons == []) if reason is None else any(reason in r for r in reasons), reasons


def test_a_dismissed_review_does_not_count(rules: dict[str, Any]) -> None:
    pr = pull(FULL)
    pr["reviews"][0]["state"] = "DISMISSED"
    assert rp.merge_blockers(pr, ["README.md"], HEAD, rules, {"dev"})


@pytest.mark.parametrize("author", [{"login": "stranger"}, {}, None])
def test_a_strangers_review_neither_approves_nor_blocks(author: dict[str, str] | None, rules: dict[str, Any]) -> None:
    pr = pull(FULL)
    pr["reviews"][0]["author"] = author
    assert rp.merge_blockers(pr, ["README.md"], HEAD, rules, {"dev"})
    pr = pull(FULL, ("## Review: blocks merge", HEAD))
    pr["reviews"][1] |= {"author": author, "state": "CHANGES_REQUESTED"}
    assert rp.merge_blockers(pr, ["README.md"], HEAD, rules, {"dev"}) == []


def test_only_reviewers_with_write_access_are_trusted(monkeypatch: pytest.MonkeyPatch, rules: dict[str, Any]) -> None:
    access = {"dev": "write", "reader": "read"}
    monkeypatch.setattr(merge_check, "run", lambda *cmd: access[cmd[2].split("/")[-2]] + "\n")
    for login, association, ok in [("dev", "OWNER", True), ("reader", "COLLABORATOR", False), ("dev", "NONE", False)]:
        pr = pull(FULL)
        pr["reviews"][0] |= {"author": {"login": login}, "authorAssociation": association}
        monkeypatch.setattr(merge_check, "fetch_pr", lambda number, pr=pr: pr)
        assert (merge_check.blockers(1, ["README.md"], HEAD, rules) == []) is ok, (login, association)


def test_the_merge_rules_guard_themselves(rules: dict[str, Any]) -> None:
    for path in ("tools/merge_check.py", "tools/verify.py", "tools/build.py", "docs/process/process.json",
                 ".claude/settings.json", ".github/workflows/release.yml", "docs/process/severity.md", "tools/tests/conftest.py",
                 "Assets/csc.rsp", "sub/CLAUDE.md", "Assets/Plugins/x86_64/a.so"):
        assert "security" in rp.risk_areas([path], rules), path
