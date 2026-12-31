---
name: setup
description: Sets up a game project for the gamedev plugin. Copies the process files into docs/process/, fills in the settings with the user, and offers the GitHub labels, the pre-push checks and the rules that keep agents off the main branch. Use when the user installs the plugin, asks to set up or configure it, or when another gamedev skill reports that docs/process/process.json is missing.
compatibility: Needs Python 3.11 or newer as `python`, git and an authenticated GitHub CLI (gh). The Unity checks run on Windows only.
---

# Set up a project

Work at the root of the game's git repository. Change nothing outside it.

1. **Check the tools.** `python --version`, `git remote -v`, `gh auth status`. If one is missing, say which and what it is needed for.
2. **Copy the files.** `python "${CLAUDE_PLUGIN_ROOT}/skills/setup/scripts/init_project.py"`. It never replaces a file. Show what it created and kept.
3. **Fill in `docs/process/process.json`.** Look in the project first, and ask only what it can't tell you:

   | Key | What it is |
   |---|---|
   | `base_branch` | The branch pull requests merge into |
   | `merge_method` | `merge`, `squash` or `rebase` |
   | `design_doc` | The file with the game's design. If there is none, offer to start one: `generate-board` plans from it |
   | `checks` | The project's own checks: `{"name": "tests", "paths": ["Assets/**"], "commands": [["dotnet", "test"]], "timeout": 600}`. `--fast` runs one when a changed file matches `paths`. Look for every kind of test the project has, Python ones too. Secrets, workflow and `.meta` checks are built in |
   | `lint_skills` | `true` checks the project's own skills and agents in `.claude/`, if it has any |
   | `unity` | `editor_folder`: the folder that holds the Unity versions, only if `verify.py --unity` can't find Unity: it already looks where Unity Hub installs. `player`: where the test build goes, inside `Build/`. `rewritten_files`: settings files Unity rewrites on every run; add any others `git status` shows after `verify.py --full --unity` |
   | `risk_areas` | Paths that need a second, independent review. Point them at the real folders |

4. **Offer the rest.** Ask once, listing all three, and do only what the user says yes to:
   - **Labels** on GitHub: `python "${CLAUDE_PLUGIN_ROOT}/scripts/create_labels.py"`
   - **Pre-push hook**, which runs every check before a push: `python "${CLAUDE_PLUGIN_ROOT}/scripts/verify.py" --install-hook`.
     `--remove-hook` takes it out.
   - **Rules for agents** in the project's `.claude/settings.json`, added to `permissions.deny` next to what is there
     (put the base branch in place of `main`):

     ```json
     ["Bash(git push origin main:*)", "Bash(git push origin HEAD:main:*)", "Bash(git push --force:*)", "Bash(git push -f:*)",
      "Bash(git push --no-verify:*)", "Bash(git commit --no-verify:*)", "Bash(gh secret:*)", "Bash(gh repo delete:*)"]
     ```

     These stop the usual spellings of a command, not every one. Branch protection on GitHub is the real guard: recommend it.
5. **Check.** `python "${CLAUDE_PLUGIN_ROOT}/scripts/verify.py" --full`. Report what passed and what failed. Leave the new files
   uncommitted unless the user asks for a commit, and suggest `/gamedev:generate-board` as the next step.
