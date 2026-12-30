"""Data-driven tests: every JSON file in fixtures/<function>/ is one case for that function.

Fixture format:
  {"description": "...", "input": {...},
   "expect":   {key: value}           exact match on these top-level keys of the result,
   "contains": {key: ["substr", ...]} each substring must appear in that part of the result
              (a string or a list of messages)}
To add a case, add a JSON file. No Python needed.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import gamedev_process as rp

FIXTURES = Path(__file__).parent / "fixtures"

RUNNERS = {
    "validate_cards": lambda inp, rules: rp.validate_cards(inp, rules),
    "validate_bugs": lambda inp, rules: rp.validate_bugs(inp, rules),
    "check_pr": lambda inp, rules: rp.check_pr(inp["numstat"], inp["files"], rules),
    "lint_workflows": lambda inp, rules: rp.lint_workflows(inp),
}


def _cases() -> list[Any]:
    cases = []
    for path in sorted(FIXTURES.glob("*/*.json")):
        cases.append(pytest.param(path.parent.name, path, id=f"{path.parent.name}/{path.stem}"))
    return cases


def _texts(value: Any) -> list[str]:
    """Flatten a result part into strings to search: messages, reasons, or the value itself."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        out = []
        for item in value:
            out += [item.get("message") or item.get("reason") or json.dumps(item)] if isinstance(item, dict) else [str(item)]
        return out
    return [json.dumps(value)]


def test_every_function_has_fixtures() -> None:
    folders = {p.name for p in FIXTURES.iterdir() if p.is_dir()}
    assert folders == set(RUNNERS), f"fixture folders {sorted(folders)} vs runners {sorted(RUNNERS)}"


@pytest.mark.parametrize(("function", "path"), _cases())
def test_fixture(function: str, path: Path, rules: dict[str, Any]) -> None:
    case = json.loads(path.read_text(encoding="utf-8"))
    result = RUNNERS[function](case["input"], rules)

    for key, expected in case.get("expect", {}).items():
        assert key in result, f"{case['description']}: result has no '{key}': {result}"
        assert result[key] == expected, f"{case['description']}: {key} = {result[key]!r}, expected {expected!r}"

    for key, needles in case.get("contains", {}).items():
        haystack = _texts(result.get(key, []))
        for needle in needles:
            assert any(needle in text for text in haystack), \
                f"{case['description']}: no '{needle}' in {key}: {haystack}"
