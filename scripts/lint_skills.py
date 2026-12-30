#!/usr/bin/env python3
"""Lint this plugin's skills and agents against the Agent Skills spec and our own conventions (for working on the plugin).

Checks every skills/*/SKILL.md:
  - frontmatter has name + description; name is 1-64 chars of [a-z0-9-], no leading/trailing/double hyphen,
    and matches the folder name; description <= 1024 chars; compatibility <= 500 chars (spec limits)
  - body under 500 lines (Anthropic guidance)
  - every path it mentions in backticks (docs/..., .github/..., scripts/..., ...) exists: project paths in templates/,
    the rest in the skill or the plugin
  - every eval case folder has prompt.md, case.yaml and at least one grader
Checks every agents/*.md: name + description present, name has no ':'.

Usage:  python scripts/lint_skills.py      Exit 0 = clean, 1 = problems.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

NAME_RE = re.compile(r"^(?!-)(?!.*--)[a-z0-9-]{1,64}(?<!-)$")
PATH_RE = re.compile(r"`((?:docs|\.github|scripts|tests|templates|hooks|agents|skills)/[^`\s*<>]+)`")
MAX_DESCRIPTION, MAX_COMPATIBILITY, MAX_BODY_LINES = 1024, 500, 500


def frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Minimal frontmatter reader: top-level `key: value` lines between the first two '---' lines."""
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---", 4)
    if end == -1:
        return {}, text
    fields = {}
    for line in text[4:end].splitlines():
        match = re.match(r"^([A-Za-z][\w-]*):\s*(.*)$", line)
        if match:
            fields[match.group(1)] = match.group(2).strip()
    return fields, text[end + 4:]


def lint_skill(skill_dir: Path, root: Path) -> list[str]:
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
    for ref in sorted(set(PATH_RE.findall(body))):
        if not any(target.exists() for target in (skill_dir / ref, root / ref, root / "templates" / ref,
                                                  root / "templates" / Path(ref).name)):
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
    root = Path(__file__).resolve().parent.parent
    problems: list[str] = []
    skills = sorted(p for p in (root / "skills").iterdir() if p.is_dir())
    for skill_dir in skills:
        problems += lint_skill(skill_dir, root)
    agents = sorted((root / "agents").glob("*.md"))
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
