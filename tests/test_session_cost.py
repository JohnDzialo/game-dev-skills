from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

import gamedev_process as rp
import session_cost as sc


def row(msg_id: str, *, read: int = 0, output: int = 0, hour: int = 0, five: int = 0, day: str = "2026-12-22") -> str:
    usage = {"input_tokens": 10, "cache_creation_input_tokens": hour + five, "cache_read_input_tokens": read,
             "output_tokens": output, "cache_creation": {"ephemeral_1h_input_tokens": hour, "ephemeral_5m_input_tokens": five}}
    return json.dumps({"timestamp": f"{day}T10:00:00Z",
                       "message": {"id": msg_id, "model": "m", "usage": usage, "content": "SECRET TEXT"}})


def write_log(folder: Path, name: str, *rows: str, description: str = "") -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.jsonl").write_text("\n".join(rows), encoding="utf-8")
    if description:
        (folder / f"{name}.meta.json").write_text(json.dumps({"description": description}), encoding="utf-8")


def test_cost_weighs_each_token_type() -> None:
    call = sc.read_calls([row("a", read=1000, output=20, hour=100, five=40)])["a"]
    assert sc.weigh(call["tokens"]) == pytest.approx(10 + 40 * 1.25 + 100 * 2 + 1000 * 0.1 + 20 * 5)


def test_writes_without_a_breakdown_count_as_five_minute() -> None:
    assert sc.split_usage({"cache_creation_input_tokens": 7})["write_5m"] == 7


def test_repeated_message_counts_once_with_its_last_usage() -> None:
    calls = sc.read_calls([row("a", output=1), row("a", output=9)])
    assert len(calls) == 1 and calls["a"]["tokens"]["output"] == 9


def test_cut_off_and_unrelated_lines_are_skipped() -> None:
    assert sc.read_calls(['{"message": {"id"', "[]", '{"type": "user", "message": {"content": "hi"}}']) == {}


def test_since_drops_earlier_calls() -> None:
    assert set(sc.read_calls([row("old", day="2026-12-20"), row("new")], since="2026-12-21")) == {"new"}


def test_copied_calls_count_once_and_belong_to_the_main_session(tmp_path: Path) -> None:
    write_log(tmp_path / "s" / "subagents", "agent-1", row("a"), row("b"))
    write_log(tmp_path, "session", row("a"))
    runs = {r["name"]: r["calls"] for r in sc.collect([tmp_path])}
    assert runs == {"session": 1, "agent-1": 1}


def test_only_a_subagent_naming_one_card_is_put_on_that_card(tmp_path: Path) -> None:
    write_log(tmp_path, "agent-1", row("a"), description="Work card M0-115 with Unity")
    write_log(tmp_path, "agent-2", row("b"), description="Review M0-01 and M0-02")
    write_log(tmp_path, "agent-3", row("c"))
    result = sc.report(sc.collect([tmp_path]))
    assert result["subagents_by_card"] == {"M0-115": 10}
    assert result["by_kind"] == {"subagent": 30}


@pytest.mark.parametrize(("call", "expected"), [
    ({"read": 200_000}, 100_000 * 0.1 + 10),       # the 10 uncached input tokens sit on top
    ({"hour": 300_000}, 200_000 * 2 + 10),         # a rewrite of the whole context after the cache expired
    ({"read": 60_000, "five": 60_000}, 20_000 * 1.25 + 10),
    ({"read": 50_000}, 0),
])
def test_over_cap_prices_all_input_above_the_cap(tmp_path: Path, call: dict[str, int], expected: float) -> None:
    write_log(tmp_path, "session", row("a", output=500, **call))
    assert sc.collect([tmp_path], cap=100_000)[0]["over_cap"] == expected


def test_over_cap_with_no_cap_is_the_whole_input_cost(tmp_path: Path) -> None:
    write_log(tmp_path, "session", row("a", read=1000, hour=100, five=40))
    run = sc.collect([tmp_path], cap=0)[0]
    assert run["over_cap"] == run["cost"]


@pytest.mark.parametrize("text", ["12/20/2026", "2026-12-5", "20261205", "2026-13-01", "yesterday"])
def test_a_bad_since_date_is_a_usage_error(monkeypatch, capsys, text: str) -> None:
    monkeypatch.setattr(sys, "argv", ["session_cost.py", "--since", text])
    with pytest.raises(SystemExit) as error:
        sc.main()
    assert error.value.code == 2 and "--since" in capsys.readouterr().err


def test_a_good_since_date_is_kept() -> None:
    assert sc.iso_date("2026-12-05") == "2026-12-05"


def test_default_folders_take_worktrees_but_not_similar_repos(tmp_path: Path) -> None:
    slug = "".join(c if c.isalnum() else "-" for c in str(Path("x/game")))
    for name in (slug, f"{slug}--claude-worktrees-a", f"{slug}-wt-b", f"{slug}-bomb"):
        (tmp_path / name).mkdir()
    assert {p.name for p in sc.default_folders(Path("x/game"), tmp_path)} == {slug, f"{slug}--claude-worktrees-a", f"{slug}-wt-b"}


@pytest.mark.parametrize("extra", [[], ["--json"]])
def test_output_never_contains_message_text(tmp_path: Path, monkeypatch, extra: list[str]) -> None:
    write_log(tmp_path, "session", row("a", output=5))
    monkeypatch.setattr(sys, "argv", ["session_cost.py", "--logs", str(tmp_path), *extra])
    monkeypatch.setattr(sys, "stdout", open(tmp_path / "out.txt", "w", encoding="utf-8"))
    assert sc.main() == 0
    sys.stdout.close()
    text = (tmp_path / "out.txt").read_text(encoding="utf-8")
    assert "session" in text and "SECRET" not in text


def test_no_logs_exits_2(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(sys, "argv", ["session_cost.py", "--logs", str(tmp_path), "--since", "2026-12-01"])
    monkeypatch.setattr(sys, "stdout", open(tmp_path / "out.txt", "w", encoding="utf-8"))
    assert sc.main() == 2
    assert "since 2026-12-01" in capsys.readouterr().err


@pytest.mark.parametrize(("card_id", "ok"), [("M0-99", True), ("M0-115", True), ("M1-3", False), ("M0-1150", False)])
def test_card_ids_have_two_or_three_digits(card_id: str, ok: bool, rules) -> None:
    messages = [e["message"] for e in rp.validate_cards({"cards": [{"id": card_id}]}, rules)["errors"]]
    assert not any("ID must match" in m for m in messages) == ok
