# game-dev-skills

`gamedev` is a Claude Code plugin that runs a small game team for a Unity project on GitHub. It turns your design doc into
issues, builds them in small pull requests, reviews each one, and merges only when the checks pass. It grew out of making a
real game.

## Install

```
claude plugin marketplace add JohnDzialo/game-dev-skills
claude plugin install gamedev@game-dev-skills
```

Then open Claude Code in your game's repository and run `/gamedev:setup`.

**You need** Claude Code, git, the [GitHub CLI](https://cli.github.com) signed in, and Python 3.11 or newer that runs as
`python`. The scripts use only the standard library. Building and testing with Unity works on Windows only; everything else
also runs on Linux.

## Skills

| Skill | What it does |
|---|---|
| `/gamedev:setup` | Copies the process files into your project and helps you fill in the settings |
| `/gamedev:generate-board` | Splits a milestone of your design doc into small GitHub issues |
| `/gamedev:work-card` | Builds one issue with its critical tests and opens a pull request |
| `/gamedev:review-pr` | Reviews a pull request, adds a second review for risky changes, and merges when the checks pass |
| `/gamedev:triage-feedback` | Turns playtest notes and crash logs into bug and feedback issues |
| `/gamedev:dev-loop` | Runs the others in turn until the milestone is done or needs you |

You can also just ask: "review PR 12" or "break M2 into issues".

## Agents

| Agent | Job |
|---|---|
| `gamedev:architect` | Writes a short spec for risky work before anyone builds it |
| `gamedev:systems` | Simulation, saves, platform code and tools |
| `gamedev:ui-content` | What the player sees and does |
| `gamedev:qa` | Critical tests, written from the spec and not from the code |
| `gamedev:reviewer` | Reviews pull requests, read-only |

## What it changes in your project

Setup adds `docs/process/` (settings and short process docs), a pull request template and one line in `.gitignore`. It never
replaces a file. It asks before it adds GitHub labels, a pre-push hook or rules for agents.

While you work, the skills create issues, branches, pull requests and reviews on GitHub, and **`review-pr` and `dev-loop` merge
pull requests** when the reviews and checks pass. Put the label `hold` on a pull request to stop its merge. Turn on branch
protection for your main branch as well.

The plugin also shortens long test and log output before Claude reads it. Failures are kept.

## Settings

`docs/process/process.json` holds them all. The ones most projects change:

- `base_branch`, `merge_method`, `design_doc`
- `risk_areas`: paths that get a second, independent review
- `unity`: where the test build goes, and settings files that Unity rewrites on every run
- `checks`: your own checks, run before each push and merge

```json
"checks": [
  {"name": "tests", "paths": ["Assets/**", "tests/**"], "commands": [["dotnet", "test", "tests"]], "timeout": 600}
]
```

`paths` decides when a quick run (`--fast`) includes the check. Commands run in order from the project's root. A leaked-secret
check, a GitHub workflow check and a Unity `.meta` check are built in.

## Work on the plugin

```
uvx pytest
python scripts/lint_skills.py
claude plugin validate . --strict
```

Raise `version` in `.claude-plugin/plugin.json` with each release; installed copies update only when it changes.

## License

[MIT](LICENSE)
