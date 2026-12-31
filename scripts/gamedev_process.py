"""Shared, deterministic process rules for the gamedev skills.

Pure functions only: JSON-like data in, JSON-like data out. Nothing here calls GitHub or git,
so every rule can be unit-tested offline. The rules themselves (limits, kinds, risk areas, labels)
come from the project's docs/process/process.json, the single source of truth. /gamedev:setup writes that file.

The skill scripts in skills/*/scripts/ are thin command-line wrappers around these functions.
"""
from __future__ import annotations

import json
import os
import re
import xml.etree.ElementTree as ET
import sys
from functools import cache
from pathlib import Path
from typing import Any

RULES_RELATIVE_PATH = Path("docs/process/process.json")


# --------------------------------------------------------------------------- rules + paths

def find_repo_root(start: Path | None = None) -> Path:
    """The project's root: the nearest folder at or above the working directory that holds the rules file.

    The working directory comes before $CLAUDE_PROJECT_DIR, so a worktree is checked and not the main checkout."""
    here = (start or Path.cwd()).resolve()
    for folder in [here, *here.parents]:
        if (folder / RULES_RELATIVE_PATH).is_file():
            return folder
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env and (Path(env) / RULES_RELATIVE_PATH).is_file():
        return Path(env)
    raise FileNotFoundError(
        f"no {RULES_RELATIVE_PATH.as_posix()} at or above {here}: run /gamedev:setup in the project first")


@cache
def load_rules(path: str | None = None) -> dict[str, Any]:
    rules_path = Path(path) if path else find_repo_root() / RULES_RELATIVE_PATH
    with open(rules_path, encoding="utf-8") as handle:
        return json.load(handle)


def load_rules_or_exit() -> dict[str, Any]:
    """For the command-line wrappers: a project without readable rules is unreadable input, exit 2."""
    try:
        return load_rules()
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)


def glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Repo-path glob: `**` spans folders, `*` and `?` stay inside one folder. Paths use forward slashes."""
    out, i = [], 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("^" + "".join(out) + "$")


def path_matches(path: str, pattern: str) -> bool:
    return bool(glob_to_regex(pattern).match(normalize_path(path)))


def normalize_path(path: str) -> str:
    return path.replace("\\", "/").removeprefix("./")


def paths_overlap(a: str, b: str) -> bool:
    """True if one path is the other, or a folder containing it (folders may end with '/')."""
    a, b = normalize_path(a).rstrip("/"), normalize_path(b).rstrip("/")
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


# --------------------------------------------------------------------------- cards

def validate_cards(board: dict[str, Any], rules: dict[str, Any]) -> dict[str, Any]:
    """Check a draft of cards before anything is created on GitHub.

    board = {"cards": [card, ...], "done": ["M1-01", ...]}   (done = IDs of closed issues)
    Returns {"ok": bool, "errors": [{"card", "message"}], "warnings": [...]}.
    """
    cards: list[dict[str, Any]] = board.get("cards", [])
    done = set(board.get("done", []))
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    def err(card_id: str, message: str) -> None:
        errors.append({"card": card_id, "message": message})

    id_re = re.compile(rules["card_id_pattern"])
    ids = [c.get("id", "") for c in cards]
    seen: set[str] = set()
    for card_id in ids:
        if card_id in seen:
            err(card_id, "duplicate card ID")
        seen.add(card_id)
    known = set(ids) | done

    for card in cards:
        cid = card.get("id", "<no id>")
        kind = card.get("kind")
        if not id_re.match(cid):
            err(cid, f"ID must match {rules['card_id_pattern']} (e.g. M1-03)")
        if not str(card.get("title", "")).strip():
            err(cid, "title is empty")
        if kind not in rules["card_kinds"]:
            err(cid, f"kind '{kind}' is not one of: {', '.join(rules['card_kinds'])}")
        if card.get("list", "Backlog") not in rules["lists"]:
            err(cid, f"list '{card.get('list')}' is not one of: {', '.join(rules['lists'])}")
        if kind in rules["kinds_needing_files"] and not card.get("files"):
            err(cid, "list the files or folders this card will touch (parallel builders must not share files)")
        if kind in rules["kinds_needing_tests"] and not card.get("tests"):
            err(cid, "list the tests this card adds (no test, not done)")
        if kind in rules["kinds_needing_acceptance"] and not card.get("acceptance"):
            err(cid, "add at least one acceptance criterion")
        for dep in card.get("depends_on", []):
            if dep not in known:
                err(cid, f"depends on {dep}, which is neither in this draft nor Done")
            if dep == cid:
                err(cid, "depends on itself")
        estimate = card.get("estimated_lines")
        if isinstance(estimate, (int, float)) and estimate > rules["pr_max_changed_lines"]:
            err(cid, f"estimated {estimate} changed lines is over the {rules['pr_max_changed_lines']}-line PR limit; split it")
        if kind == "bug":
            errors.extend({"card": cid, "message": m} for m in bug_problems(card, rules))
        if _touches_editor_assets(card.get("files", [])) and rules["needs_unity_label"] not in card.get("labels", []):
            warnings.append({"card": cid, "message": f"touches scenes/prefabs/assets; should it be labelled {rules['needs_unity_label']}?"})

    for loop in find_dependency_cycles(cards):
        err(loop[0], "dependency loop: " + " -> ".join(loop))

    ready_ahead: set[str] = set()
    for card in cards:
        cid = card.get("id", "")
        if card.get("list") == "Ready":
            for dep in card.get("depends_on", []):
                if dep not in done and dep not in ready_ahead:
                    err(cid, f"can't be Ready: depends on {dep}, which is not Done or ahead of it in Ready")
            ready_ahead.add(cid)

    return {"ok": not errors, "errors": errors, "warnings": warnings}


def bug_problems(card: dict[str, Any], rules: dict[str, Any]) -> list[str]:
    """Bug cards must be actionable: build, repro steps, expected vs actual, severity, reproducibility."""
    problems = []
    if not str(card.get("build", "")).strip():
        problems.append("bug needs a build ID (version + short commit hash)")
    if not card.get("repro"):
        problems.append("bug needs numbered repro steps")
    if not str(card.get("expected", "")).strip() or not str(card.get("actual", "")).strip():
        problems.append("bug needs both expected and actual behaviour")
    if card.get("severity") not in rules["severities"]:
        problems.append(f"severity '{card.get('severity')}' is not one of: {', '.join(rules['severities'])}")
    if card.get("reproducibility") not in rules["reproducibility"]:
        problems.append(f"reproducibility '{card.get('reproducibility')}' is not one of: {', '.join(rules['reproducibility'])}")
    return problems


def validate_bugs(draft: dict[str, Any], rules: dict[str, Any]) -> dict[str, Any]:
    """Triage drafts: bug and feedback cards only. Feedback needs the tester's words; bugs the full bug fields."""
    errors: list[dict[str, str]] = []
    for card in draft.get("cards", []):
        cid = card.get("id") or card.get("title") or "<untitled>"
        kind = card.get("kind")
        if kind not in ("bug", "feedback"):
            errors.append({"card": cid, "message": f"triage cards are 'bug' or 'feedback', not '{kind}'"})
            continue
        if not str(card.get("title", "")).strip():
            errors.append({"card": cid, "message": "title is empty"})
        if not str(card.get("tester_words", "")).strip():
            errors.append({"card": cid, "message": "keep the tester's original words in tester_words"})
        if kind == "bug":
            errors.extend({"card": cid, "message": m} for m in bug_problems(card, rules))
    return {"ok": not errors, "errors": errors}


def _touches_editor_assets(files: list[str]) -> bool:
    return any(re.search(r"(\.unity|\.prefab|\.asset|/Scenes/?|/Prefabs/?)($|/)", normalize_path(f)) for f in files)


def find_dependency_cycles(cards: list[dict[str, Any]]) -> list[list[str]]:
    """Each cycle once, as [a, b, ..., a], following depends_on edges."""
    graph = {c.get("id", ""): list(c.get("depends_on", [])) for c in cards}
    cycles: list[list[str]] = []
    seen_keys: set[frozenset[str]] = set()
    state: dict[str, int] = {}  # 1 = on stack, 2 = finished
    stack: list[str] = []

    def visit(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for dep in graph.get(node, []):
            if dep not in graph:
                continue
            if state.get(dep) == 1:
                cycle = stack[stack.index(dep):] + [dep]
                key = frozenset(cycle)
                if key not in seen_keys:
                    seen_keys.add(key)
                    cycles.append(cycle)
            elif state.get(dep) is None:
                visit(dep)
        stack.pop()
        state[node] = 2

    for node in graph:
        if state.get(node) is None:
            visit(node)
    return cycles


def render_card(card: dict[str, Any]) -> str:
    """GitHub issue body (Markdown) from card JSON, following docs/process/card-template.md."""
    def bullets(items: list[str], check: bool = False) -> str:
        mark = "- [ ] " if check else "- "
        return "\n".join(mark + str(i) for i in items) if items else "- (none)"

    lines = [f"**Kind:** {card.get('kind', '')}" + (f" · **Stage:** {card['stage']}" if card.get("stage") else "")]
    if card.get("kind") == "bug":
        lines += [
            f"**Build:** {card.get('build', '')} · **Severity:** {card.get('severity', '')} · **Reproducibility:** {card.get('reproducibility', '')}",
            "", "**Repro**", "\n".join(f"{n}. {s}" for n, s in enumerate(card.get("repro", []), 1)),
            "", f"**Expected:** {card.get('expected', '')}", f"**Actual:** {card.get('actual', '')}",
        ]
        if card.get("tester_words"):
            lines += ["", "**Reported as:**", "> " + str(card["tester_words"]).replace("\n", "\n> ")]
    else:
        if card.get("goal"):
            lines += ["", f"**Goal:** {card['goal']}"]
        lines += ["", "**Scope (files)**", bullets(card.get("files", []))]
        if card.get("out_of_scope"):
            lines += ["Out of scope: " + "; ".join(card["out_of_scope"])]
        lines += ["", "**Acceptance criteria**", bullets(card.get("acceptance", []), check=True)]
        lines += ["", "**Tests**", bullets(card.get("tests", []), check=True)]
        if card.get("tester_words"):
            lines += ["", "**Reported as:**", "> " + str(card["tester_words"]).replace("\n", "\n> ")]
    lines += ["", f"**Depends on:** {', '.join(card.get('depends_on', [])) or 'none'}"]
    if card.get("references"):
        lines.append(f"**References:** {'; '.join(card['references'])}")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- PRs

def parse_numstat(text: str) -> list[dict[str, Any]]:
    """Parse `git diff --numstat` output (tab-separated; space-separated pastes also work).
    Binary files ('-') count as 0 lines."""
    rows = []
    for raw in text.splitlines():
        parts = raw.strip().split("\t") if "\t" in raw else raw.strip().split(maxsplit=2)
        if len(parts) != 3:
            continue
        added, deleted, path = parts
        binary = added == "-" or deleted == "-"
        if not binary and not (added.isdigit() and deleted.isdigit()):
            continue
        rows.append({"path": normalize_path(path.strip()), "added": 0 if binary else int(added),
                     "deleted": 0 if binary else int(deleted), "binary": binary})
    return rows


def check_pr(numstat: str, card_files: list[str], rules: dict[str, Any]) -> dict[str, Any]:
    """Is this change one small PR inside the card's scope?"""
    rows = parse_numstat(numstat)
    counted = [r for r in rows if not any(path_matches(r["path"], p) for p in rules["line_count_ignore"])]
    total = sum(r["added"] + r["deleted"] for r in counted)
    limit = rules["pr_max_changed_lines"]
    out_of_scope = [r["path"] for r in rows
                    if not r["path"].endswith(".meta")
                    and not any(paths_overlap(r["path"], f) or path_matches(r["path"], f) for f in card_files)]
    return {
        "ok": total <= limit and not out_of_scope,
        "changed_lines": total,
        "limit": limit,
        "over_limit": total > limit,
        "out_of_scope": out_of_scope,
        "binary_files": [r["path"] for r in rows if r["binary"]],
    }


def risk_areas(files: list[str], rules: dict[str, Any]) -> list[str]:
    """The areas of process.json "risk_areas" a change touches. Each one needs a second, focused review.
    Case-folded: Windows checkouts ignore case."""
    return [area for area, spec in rules["risk_areas"].items()
            if any(path_matches(normalize_path(f).casefold(), p.casefold()) for f in files for p in spec["paths"])]


def merge_blockers(pr: dict[str, Any], files: list[str], reviewed_sha: str, rules: dict[str, Any],
                   trusted: set[str]) -> list[str]:
    """Why this PR may not merge yet; empty = it may. pr is `gh pr view --json` output, files every changed path,
    trusted the logins that may write to the repo. Anyone can review a PR in a public repo, so reviews by others are
    ignored, whatever they say.

    Only submitted reviews of the head commit count. The last full review there must say OK, and so must the last focused
    review of every risk area: "## Review: OK", "## Focused review (physics, saves): OK". A focused review that wasn't
    required still blocks when it says so, and so does a review heading that can't be read.
    """
    head = pr["headRefOid"]
    reasons = []
    if head != reviewed_sha:
        reasons.append(f"head {head[:7]} is not the reviewed commit {reviewed_sha[:7]}: review it again")
    if pr["state"] != "OPEN" or pr["isDraft"]:
        reasons.append("the PR is a draft or not open")
    base = rules.get("base_branch", "main")
    if pr["baseRefName"] != base or pr["isCrossRepository"]:
        reasons.append(f"the PR must come from this repo and target {base}")
    reasons += [f"label {label['name']} is set" for label in pr["labels"] if label["name"] in rules["block_labels"]]
    verdicts: dict[str, bool] = {}
    for review in pr["reviews"]:
        if (review.get("author") or {}).get("login") not in trusted:
            continue
        first = review["body"].lstrip("\ufeff \t\r\n").split("\n", 1)[0].strip().casefold()
        if (review.get("commit") or {}).get("oid") != head or review.get("state") in ("DISMISSED", "PENDING"):
            continue
        if review.get("state") == "CHANGES_REQUESTED":
            reasons.append("a review requests changes")
        if not (first.startswith(("#", "*")) and "review" in first):
            continue  # an ordinary comment
        match = re.fullmatch(r"## (?:review|focused review \(([a-z, -]+)\)): (ok|blocks merge)", first)
        areas = [a.strip() for a in match.group(1).split(",")] if match and match.group(1) else ["full"]
        if not match or (match.group(1) and not set(areas) <= set(rules["risk_areas"])):
            reasons.append(f"can't read the review heading '{first}'")
            continue
        for area in areas:
            verdicts[area] = match.group(2) == "ok"
    for area in dict.fromkeys(["full", *risk_areas(files, rules), *verdicts]):
        name = "full review" if area == "full" else f"focused {area} review"
        if area not in verdicts:
            reasons.append(f"no {name} on the head commit by someone with write access")
        elif not verdicts[area]:
            reasons.append(f"the {name} blocks the merge")
    return reasons


# --------------------------------------------------------------------------- CLI helpers

def use_utf8_stdio() -> None:
    """Windows consoles default to a legacy code page; card text and review bodies need UTF-8."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def read_json_arg(arg: str) -> Any:
    """Read JSON from a file path, or from stdin when arg is '-'."""
    if arg == "-":
        return json.load(sys.stdin)
    with open(arg, encoding="utf-8") as handle:
        return json.load(handle)


def read_text_arg(arg: str) -> str:
    if arg == "-":
        return sys.stdin.read()
    with open(arg, encoding="utf-8") as handle:
        return handle.read()


def emit(result: Any) -> None:
    print(json.dumps(result, indent=2, ensure_ascii=False))


# --------------------------------------------------------------------------- workflow lint

USES = re.compile(r"""(?:^\s*(?:-\s+)?|[{,]\s*)uses:\s*['"]?([^\s'",}#]+)['"]?([^#\n]*)(#.*)?$""")
IMAGE = re.compile(r"""(?:^\s*(?:-\s+)?|[{,]\s*)image:\s*['"]?([^\s'",}#]+)""")
CONTAINER_SHORTHAND = re.compile(r"""^\s*container:\s*['"]?([^\s'"#{]+)""")
CHECKOUT = re.compile(r"""\buses:\s*['"]?actions/checkout@""", re.IGNORECASE)
PERSIST = re.compile(r"""\bpersist-credentials['"]?:\s*['"]?(?:true|false)\b""")
ALL_SCOPES = re.compile(r"""(?:^|\bpermissions['"]?:)\s*['"]?(?:write|read)-all\b""")
UNTRUSTED_EVENT = re.compile(r"\bpull_request_target\b")
SCRIPT_KEY = re.compile(r"""(?:^\s*(?:-\s+)?|[{,]\s*)(?=['"]?(?:run|script)['"]?:(?:\s|$))""")
# Text an outsider can write. Numbers, IDs and commit SHAs are safe.
UNTRUSTED_TEXT = re.compile(r"\$\{\{[^}]*\bgithub\.(?:head_ref\b|event\b(?!\.(?:[\w-]+\.)*(?:number|id|sha)\b))", re.IGNORECASE)
DOCKER_CMD = re.compile(r"\bdocker\s+(?:(?:container|image)\s+)?(?:run|pull|create)\b")


def _strip_comment(line: str) -> str:
    """The line without a YAML comment: a '#' after whitespace and outside quotes."""
    quote = ""
    for i, ch in enumerate(line):
        if quote:
            quote = "" if ch == quote else quote
        elif ch in "'\"":
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1].isspace()):
            return line[:i]
    return line
DIGEST = re.compile(r"@sha256:[0-9a-f]{64}")


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _script_lines(lines: list[str]) -> set[int]:
    """Indexes of the lines that belong to a `run:` or `script:` value."""
    found: set[int] = set()
    key = -1
    for i, line in enumerate(lines):
        if key >= 0 and (not line.strip() or _indent(line) > key):
            found.add(i)
            continue
        start = SCRIPT_KEY.search(line)
        key = start.end() if start else -1
        if start:
            found.add(i)
    return found


def _step(lines: list[str], at: int) -> list[str]:
    """The lines of the step that line `at` is in."""
    first = at
    while first > 0 and not (lines[first].lstrip().startswith("- ") and (first == at or _indent(lines[first]) < _indent(lines[at]))):
        first -= 1
    last = first + 1
    while last < len(lines) and (not _strip_comment(lines[last]).strip() or _indent(lines[last]) > _indent(lines[first])):
        last += 1
    return lines[first:last]


def lint_workflows(data: dict[str, Any]) -> dict[str, Any]:
    """Checks a script owns, so reviewer agents don't re-derive them.

    data = {"workflows": {"<path>": "<yaml>"}, "actions": {"<path>": "<action.yml>"}, "projects": {"<path>": "<csproj>"}}
    Fails on: an action not pinned to a full commit SHA (local ./ actions excepted) or pinned without a `# vX`
    comment (Dependabot keeps it current), including flow-style steps and steps inside local composite actions; a
    docker:// action, `image:` (container, services) or `docker run|pull|create` image without a sha256 digest; a
    workflow with no top-level `permissions:`, or with write-all/read-all anywhere; `pull_request_target`; text an
    outsider can write (`github.event...`, `github.head_ref`) placed straight into a `run:` or `script:`; a checkout
    that doesn't say whether to keep its credentials; and NUnit at major 4+ (Unity's NUnit is a 3.x fork).
    It reads line by line, not as YAML, so unusual layouts can still get past it."""
    problems: list[str] = []
    files = [(p, t, True) for p, t in (data.get("workflows") or {}).items()]
    files += [(p, t, False) for p, t in (data.get("actions") or {}).items()]
    for path, text, is_workflow in sorted(files):
        lines = str(text).splitlines()
        if is_workflow:
            top = [line for line in lines if line.startswith("permissions:")]
            if not top:
                problems.append(f"{path}: no top-level 'permissions:' block (default the token to least privilege)")
            elif any(re.search(r"\b(?:write|read)-all\b", line) for line in top):
                problems.append(f"{path}: top-level permissions must list scopes, not write-all/read-all")
        scripts = _script_lines(lines)
        for n, line in enumerate(lines, 1):
            code = _strip_comment(line)
            if is_workflow and ALL_SCOPES.search(code) and not line.startswith("permissions:"):
                problems.append(f"{path}:{n}: permissions must list scopes, not write-all/read-all")
            if is_workflow and UNTRUSTED_EVENT.search(code):
                problems.append(f"{path}:{n}: pull_request_target gives a stranger's pull request the repo's token and secrets; use pull_request")
            if n - 1 in scripts and UNTRUSTED_TEXT.search(line):  # the whole line: expressions in comments are filled in too
                problems.append(f"{path}:{n}: text from outside goes straight into a script; pass it through env: instead")
            if CHECKOUT.search(code) and not any(PERSIST.search(_strip_comment(part)) for part in _step(lines, n - 1)):
                problems.append(f"{path}:{n}: checkout needs 'persist-credentials: false' (or true, if a later step has to push)")
            for m in USES.finditer(line):
                ref, comment = m.group(1), m.group(3) or ""
                if ref.startswith("./"):
                    continue
                if ref.startswith("docker://"):
                    if not DIGEST.search(ref):
                        problems.append(f"{path}:{n}: {ref} is not pinned to a sha256 digest")
                    continue
                _, _, version = ref.partition("@")
                if not re.fullmatch(r"[0-9a-f]{40}", version):
                    problems.append(f"{path}:{n}: {ref} is not pinned to a full commit SHA")
                elif not re.match(r"#\s*v\d", comment):
                    problems.append(f"{path}:{n}: {ref} needs a '# vX.Y.Z' comment naming the pinned release")
            images = [m.group(1) for m in IMAGE.finditer(code)]
            shorthand = CONTAINER_SHORTHAND.match(code)
            if shorthand:
                images.append(shorthand.group(1))
            for image in images:
                if not DIGEST.search(image):
                    problems.append(f"{path}:{n}: image {image} is not pinned to a sha256 digest")
            # Every docker command on the line needs its own digest: split at each command and check each part.
            starts = [m.start() for m in DOCKER_CMD.finditer(code)]
            for i, start in enumerate(starts):
                if not DIGEST.search(code[start:starts[i + 1] if i + 1 < len(starts) else len(code)]):
                    problems.append(f"{path}:{n}: docker image is not pinned to a sha256 digest")
    for path, text in sorted((data.get("projects") or {}).items()):
        try:
            root = ET.fromstring(str(text))
        except ET.ParseError:
            problems.append(f"{path}: not valid XML, so the NUnit hold can't be checked")
            continue
        for el in root.iter():
            if el.tag.rsplit("}", 1)[-1] not in ("PackageReference", "PackageVersion"):
                continue
            if (el.get("Include") or el.get("Update") or "").strip().lower() != "nunit":
                continue
            children = {c.tag.rsplit("}", 1)[-1]: (c.text or "") for c in el}
            version = (el.get("Version") or el.get("VersionOverride") or children.get("Version")
                       or children.get("VersionOverride") or "").strip().lstrip("[(")
            if not version:
                continue  # central package management with no override: the PackageVersion carries it, checked there
            major = re.match(r"\d+", version)
            if not major:
                problems.append(f"{path}: NUnit version '{version}' can't be checked; use a literal 3.x version")
            elif int(major.group()) >= 4:
                problems.append(f"{path}: NUnit {major.group()}.x - Unity's NUnit is a 3.x fork, stay on 3.x")
    return {"ok": not problems, "problems": problems}
