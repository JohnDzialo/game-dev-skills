"""Copy the plugin's process files into the project in the working directory. Existing files are never changed,
except that .gitignore gets a line for .claude/worktrees/, where the merge check works.

Exit codes: 0 done, 2 not at the root of a git repository."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
import programs  # noqa: E402, F401 - programs start from PATH only

TEMPLATES = Path(__file__).resolve().parents[3] / "templates"
WORKTREES = ".claude/worktrees/"


def destination(source: Path, root: Path) -> Path:
    """The pull request template goes in .github/; everything else keeps its place."""
    relative = source.relative_to(TEMPLATES)
    return root / ".github" / relative if relative.name == "pull_request_template.md" else root / relative


def has_pr_template(root: Path) -> bool:
    """GitHub also reads the template from other folders, in any case."""
    return any(p.name.lower().startswith("pull_request_template") for folder in (root, root / ".github", root / "docs")
               if folder.is_dir() for p in folder.iterdir())


def init(root: Path) -> list[str]:
    """What was done, one line per file."""
    done = []
    for source in sorted(p for p in TEMPLATES.rglob("*") if p.is_file()):
        target = destination(source, root)
        name = target.relative_to(root).as_posix()
        if target.exists() or (source.name == "pull_request_template.md" and has_pr_template(root)):
            done.append(f"kept     {name} (already there)")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
        done.append(f"created  {name}")
    ignore = root / ".gitignore"
    text = ignore.read_text(encoding="utf-8") if ignore.is_file() else ""
    if not {WORKTREES, "/" + WORKTREES, ".claude/", "/.claude/"} & set(text.splitlines()):
        with open(ignore, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(("" if not text or text.endswith("\n") else "\n") + WORKTREES + "\n")
        done.append(f"added    {WORKTREES} to .gitignore")
    return done


def main() -> int:
    root = Path.cwd()
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=root, capture_output=True, text=True, encoding="utf-8")
    if top.returncode or Path(top.stdout.strip()).resolve() != root.resolve():
        print("error: run this at the root of the game's git repository", file=sys.stderr)
        return 2
    print("\n".join(init(root)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
