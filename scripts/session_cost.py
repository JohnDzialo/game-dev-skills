#!/usr/bin/env python3
"""Show where Claude Code tokens go: per session, per subagent and per card, from the local session logs.

Usage: python session_cost.py [--since YYYY-MM-DD] [--top 10] [--cap 150000] [--json] [--logs DIR ...]

Read-only and offline. Prints counts, IDs and agent descriptions, never message text. Without --logs it reads this
repo's folder under ~/.claude/projects, plus those of its worktrees.
Cost is in units of one uncached input token (WEIGHTS), so it compares runs on the same model; it is not money, and
it does not adjust for cheaper or dearer models (the `models` column shows which ran).
A main session works on many cards, so it is not split by card: only subagents that name exactly one card are.
Exit 0 = ok, 2 = bad arguments or no logged calls found."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import programs  # noqa: E402, F401 - programs start from PATH only

# Relative to one uncached input token.
WEIGHTS = {"input": 1.0, "write_5m": 1.25, "write_1h": 2.0, "read": 0.1, "output": 5.0}
CARD = re.compile(r"\bM\d+-\d{2,3}\b")


def split_usage(usage: dict[str, Any]) -> dict[str, int]:
    """One API call's usage as WEIGHTS keys. Cache writes with no 5m/1h breakdown count as 5m."""
    writes = usage.get("cache_creation_input_tokens") or 0
    hour = (usage.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
    return {"input": usage.get("input_tokens") or 0, "write_5m": max(0, writes - hour), "write_1h": hour,
            "read": usage.get("cache_read_input_tokens") or 0, "output": usage.get("output_tokens") or 0}


def weigh(tokens: dict[str, int]) -> float:
    return sum(WEIGHTS[key] * count for key, count in tokens.items())


def cost_above(tokens: dict[str, int], cap: int) -> float:
    """Cost of the input beyond `cap` tokens. The cached prefix comes first, so reads fill the space below the cap,
    then cache writes, then uncached input; what doesn't fit is priced at its own rate."""
    room, cost = cap, 0.0
    for key in ("read", "write_5m", "write_1h", "input"):
        fits = min(room, tokens[key])
        room -= fits
        cost += (tokens[key] - fits) * WEIGHTS[key]
    return cost


def iso_date(text: str) -> str:
    """argparse type: a real date written YYYY-MM-DD, so it compares correctly with the log timestamps."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text, re.ASCII):
        raise argparse.ArgumentTypeError(f"{text!r} is not a YYYY-MM-DD date")
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"{text!r} is not a real date: {exc}") from exc


def read_calls(lines: Iterable[str], since: str = "") -> dict[str, dict[str, Any]]:
    """API calls by message ID. A call is logged once per content block; the last line has the final usage."""
    calls: dict[str, dict[str, Any]] = {}
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue  # the last line of a running session can be cut off
        message = row.get("message") if isinstance(row, dict) else None
        if not isinstance(message, dict) or not message.get("id") or not isinstance(message.get("usage"), dict):
            continue
        if since and str(row.get("timestamp") or "") < since:
            continue
        calls[message["id"]] = {"tokens": split_usage(message["usage"]), "model": message.get("model") or "?"}
    return calls


def summarise(name: str, kind: str, label: str, calls: dict[str, dict[str, Any]], cap: int) -> dict[str, Any]:
    """Totals for one log. `over_cap` is the cost of all input above the cap: a ceiling on what a cap saves."""
    context = [sum(n for key, n in c["tokens"].items() if key != "output") for c in calls.values()]
    above = sum(cost_above(c["tokens"], cap) for c in calls.values())
    cards = sorted(set(CARD.findall(label)))
    return {"name": name, "kind": kind, "label": label, "card": cards[0] if len(cards) == 1 else "",
            "calls": len(calls), "cost": round(sum(weigh(c["tokens"]) for c in calls.values())),
            "avg_context": sum(context) // len(context), "peak_context": max(context),
            "over_cap": round(above), "models": sorted({c["model"] for c in calls.values()})}


def collect(folders: Iterable[Path], since: str = "", cap: int = 150_000) -> list[dict[str, Any]]:
    """One summary per log, dearest first. A call copied into a second log (a resume or fork) counts once."""
    paths = sorted((p for folder in folders for p in folder.rglob("*.jsonl")),
                   key=lambda p: (p.name.startswith("agent-"), p.as_posix()))
    seen: set[str] = set()
    runs = []
    for path in paths:
        with path.open(encoding="utf-8", errors="replace") as handle:
            calls = {key: call for key, call in read_calls(handle, since).items() if key not in seen}
        if not calls:
            continue
        seen.update(calls)
        kind, label = "main", ""
        if path.name.startswith("agent-"):
            kind = "subagent"
            try:
                label = str(json.loads(path.with_suffix(".meta.json").read_text(encoding="utf-8")).get("description") or "")
            except (OSError, ValueError, AttributeError):
                pass
        runs.append(summarise(path.stem, kind, label, calls, cap))
    return sorted(runs, key=lambda r: (-r["cost"], r["name"]))


def report(runs: list[dict[str, Any]]) -> dict[str, Any]:
    kinds: dict[str, int] = defaultdict(int)
    cards: dict[str, int] = defaultdict(int)
    for run in runs:
        kinds[run["kind"]] += run["cost"]
        if run["card"]:
            cards[run["card"]] += run["cost"]
    return {"total": sum(kinds.values()), "by_kind": dict(kinds), "over_cap": sum(r["over_cap"] for r in runs),
            "subagents_by_card": dict(sorted(cards.items(), key=lambda kv: -kv[1])), "runs": runs}


def default_folders(repo: Path, projects: Path) -> list[Path]:
    """This repo's log folders: its own, plus worktrees in .claude/worktrees or beside it as <repo>-wt-*."""
    slug = re.sub(r"[^A-Za-z0-9]", "-", str(repo))
    found = [projects / slug, *projects.glob(f"{slug}--claude-worktrees-*"), *projects.glob(f"{slug}-wt-*")]
    return [folder for folder in found if folder.is_dir()]


def main_checkout() -> Path:
    """The main checkout, even when run from a worktree: logs are filed under it."""
    out = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                         capture_output=True, text=True, check=True).stdout.strip()
    return Path(out).parent


def main() -> int:
    parser = argparse.ArgumentParser(description="Token cost per session, subagent and card, from local logs.")
    parser.add_argument("--logs", type=Path, nargs="+", help="log folders (default: this repo's)")
    parser.add_argument("--since", type=iso_date, default=None, help="only calls from this UTC date on, YYYY-MM-DD")
    parser.add_argument("--top", type=int, default=10, help="runs to list (default 10)")
    parser.add_argument("--cap", type=int, default=150_000, help="context size to test as a cap (default 150000)")
    parser.add_argument("--json", action="store_true", help="print everything as JSON")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    folders = args.logs or default_folders(main_checkout(), Path.home() / ".claude" / "projects")
    result = report(collect(folders, args.since or "", args.cap))
    if not result["runs"]:
        since = f" since {args.since}" if args.since else ""
        print(f"error: no logged calls found{since}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    total = result["total"] or 1
    print(f"Total {result['total']:,} units (1 = one uncached input token)")
    for kind, cost in sorted(result["by_kind"].items()):
        print(f"  {kind}: {cost / total:.0%} in {sum(r['kind'] == kind for r in result['runs'])} run(s)")
    print(f"  Context above {args.cap:,}: {result['over_cap'] / total:.0%} (the most a cap could save)")
    print("\nshare  calls  avg ctx  peak ctx  run")
    for r in result["runs"][:args.top]:
        print(f"{r['cost'] / total:5.1%}  {r['calls']:5}  {r['avg_context']:7,}  {r['peak_context']:8,}  "
              f"{r['name'][:16]} {r['label']} [{', '.join(r['models'])}]")
    if result["subagents_by_card"]:
        print("\nSubagent cost by card")
        for card, cost in list(result["subagents_by_card"].items())[:args.top]:
            print(f"{cost / total:5.1%}  {card}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
