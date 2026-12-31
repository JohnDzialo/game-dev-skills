#!/usr/bin/env python3
"""Lint skills and agents against the Agent Skills spec and our own conventions: this plugin's, or a project's own.

Checks every skills/*/SKILL.md (in a project: .claude/skills/*/SKILL.md):
  - frontmatter has name + description; name is 1-64 chars of [a-z0-9-], no leading/trailing/double hyphen,
    and matches the folder name; description <= 1024 chars; compatibility <= 500 chars (spec limits)
  - body under 500 lines (Anthropic guidance)
  - every path it mentions in backticks (docs/..., .github/..., scripts/..., ...) exists: project paths in templates/,
    the rest in the skill or the plugin. In a project: in the skill or the project
  - every eval case folder has prompt.md, case.yaml and at least one grader
Checks every agents/*.md (in a project: .claude/agents/**/*.md): name + description present, name has no ':'.

Usage:  python lint_skills.py              the plugin this script belongs to
        python lint_skills.py --project    the project in the working directory; `lint_skills` in process.json adds it to verify.py
Exit 0 = clean, 1 = problems, 2 = not in a project.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gamedev_process import find_repo_root  # noqa: E402

NAME_RE = re.compile(r"^(?!-)(?!.*--)[a-z0-9-]{1,64}(?<!-)$")
PATH_RE = re.compile(r"`((?:docs|\.github|scripts|tests|templates|hooks|agents|skills)/[^`\s*<>]+)`")
PROJECT_PATH_RE = re.compile(r"`((?:docs|tools|\.github|scripts|tests)/[^`\s*<>]+)`")
MAX_DESCRIPTION, MAX_COMPATIBILITY, MAX_BODY_LINES = 1024, 500, 500


def frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Minimal frontmatter reader: top-level `key: value` lines between the first two '---' lines, each with the indented
    lines under it."""
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---", 4)
    if end == -1:
        return {}, text
    fields: dict[str, str] = {}
    key = ""
    for line in text[4:end].splitlines():
        match = re.match(r"^([A-Za-z][\w-]*):\s*(.*)$", line)
        if match:
            key, value = match.group(1), match.group(2).strip()
            if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            fields[key] = "" if re.fullmatch(r"[>|][+-]?", value) else value
        elif key and line.startswith((" ", "\t")):
            fields[key] = f"{fields[key]} {line.strip()}".strip()
    return fields, text[end + 4:]


def lint_skill(skill_dir: Path, root: Path, project: bool = False) -> list[str]:
    problems: list[str] = []
    skill_md = skill_dir / "SKILL.md"
    where = skill_md.relative_to(root).as_posix()
    if not skill_md.is_file():
        return [f"{skill_dir.relative_to(root).as_posix()}: missing SKILL.md"]
    text = skill_md.read_text(encoding="utf-8")
    fields, body = frontmatter(text)
    name, description = fields.get("name", ""), fields.get("description", "")
    if not name:
        problems.append(f"{where}: frontmatter has no name")
    elif not NAME_RE.match(name):
        problems.append(f"{where}: name '{name}' must be 1-64 chars of a-z, 0-9 and single hyphens")
    elif name != skill_dir.name:
        problems.append(f"{where}: name '{name}' must match its folder '{skill_dir.name}'")
    if not description:
        problems.append(f"{where}: frontmatter has no description")
    elif len(description) > MAX_DESCRIPTION:
        problems.append(f"{where}: description is {len(description)} chars (max {MAX_DESCRIPTION})")
    if len(fields.get("compatibility", "")) > MAX_COMPATIBILITY:
        problems.append(f"{where}: compatibility is over {MAX_COMPATIBILITY} chars")
    if body.count("\n") >= MAX_BODY_LINES:
        problems.append(f"{where}: body is {body.count(chr(10))} lines (keep it under {MAX_BODY_LINES})")
    places = [skill_dir, root] if project else [skill_dir, root, root / "templates"]
    for ref in sorted(set((PROJECT_PATH_RE if project else PATH_RE).findall(body))):
        targets = [place / ref for place in places] + ([] if project else [root / "templates" / Path(ref).name])
        if not any(target.exists() for target in targets):
            problems.append(f"{where}: mentions `{ref}`, which does not exist")
    evals = skill_dir / "evals"
    if evals.is_dir():
        for case in sorted(p for p in evals.iterdir() if p.is_dir() and p.name not in ("results", "files")):
            for required in ("prompt.md", "case.yaml"):
                if not (case / required).is_file():
                    problems.append(f"{case.relative_to(root).as_posix()}: missing {required}")
            if not any((case / "graders").glob("*.md")):
                problems.append(f"{case.relative_to(root).as_posix()}: no graders")
    return problems


def lint_agent(agent_md: Path, root: Path) -> list[str]:
    fields, _ = frontmatter(agent_md.read_text(encoding="utf-8"))
    where = agent_md.relative_to(root).as_posix()
    problems = []
    if not fields.get("name"):
        problems.append(f"{where}: frontmatter has no name")
    elif ":" in fields["name"] or fields["name"].startswith("-"):
        problems.append(f"{where}: name must not contain ':' or start with '-'")
    if not fields.get("description"):
        problems.append(f"{where}: frontmatter has no description")
    model = fields.get("model")
    if model is not None and model not in ("opus", "sonnet", "haiku", "fable", "inherit") and not model.startswith("claude-"):
        problems.append(f"{where}: model '{model}' is not opus, sonnet, haiku, fable, inherit or a claude-* model ID")
    if "maxTurns" in fields and not (fields["maxTurns"].isdigit() and int(fields["maxTurns"]) > 0):
        problems.append(f"{where}: maxTurns must be a positive integer")
    known = ("name", "description", "tools", "disallowedTools", "model", "permissionMode", "maxTurns", "skills",
             "mcpServers", "hooks", "memory", "background", "effort", "isolation", "color", "initialPrompt",
             "omitClaudeMd", "autoCompactWindow", "experimental")
    for key in fields:
        match = next((k for k in known if k.lower() == key.lower() and k != key), None)
        if match:
            problems.append(f"{where}: '{key}' should be spelled '{match}' (Claude Code ignores unknown fields)")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description="Lint skills and agents.")
    parser.add_argument("--project", action="store_true", help="the project's .claude folder, not this plugin")
    project = parser.parse_args().project
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        root = find_repo_root() if project else Path(__file__).resolve().parent.parent
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    home = root / ".claude" if project else root
    problems: list[str] = []
    skills = sorted(p for p in (home / "skills").glob("*") if p.is_dir())
    for skill_dir in skills:
        problems += lint_skill(skill_dir, root, project)
    agents = sorted((home / "agents").glob("**/*.md" if project else "*.md"))
    for agent_md in agents:
        problems += lint_agent(agent_md, root)
    for problem in problems:
        print(problem)
    if problems:
        print(f"{len(problems)} problem(s).", file=sys.stderr)
        return 1
    print(f"Lint passed: {len(skills)} skills, {len(agents)} agents.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
