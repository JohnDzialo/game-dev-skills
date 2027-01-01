# game-dev-skills

`gamedev` is a Claude Code plugin that runs a small game team for a Unity project on GitHub. It turns your design doc into
issues, builds them in small pull requests, reviews each one, and merges only when the checks pass. It grew out of making a
real game.

**Status: beta.** Version 1.0 comes after the skills have been used to make a full game. Until then, expect changes between
versions.

## Prerequisites (Windows)

Install these in PowerShell, then open a new terminal so they are found:

| Tool | Needed for | Install |
|---|---|---|
| [Claude Code](https://code.claude.com/docs) | Running the plugin | `winget install -e --id Anthropic.ClaudeCode` |
| [Git for Windows](https://git-scm.com/download/win) | Branches, the pre-push hook, and Git Bash, which the commands run in | `winget install -e --id Git.Git` |
| [GitHub CLI](https://cli.github.com) | Issues, pull requests and merges | `winget install -e --id GitHub.cli` |
| [Python](https://www.python.org/downloads/) 3.11 or newer | All the scripts; no extra packages | `winget install -e --id Python.Python.3.13` |
| [Unity Hub](https://unity.com/download) | Installing the Unity Editor | `winget install -e --id Unity.UnityHub` |

Then:

1. Sign in to GitHub: `gh auth login`. Your game needs a GitHub repository.
2. In Unity Hub, install the Editor version your project uses (it is in `ProjectSettings/ProjectVersion.txt`) and activate a
   license. If the project builds with IL2CPP, add the module **Windows Build Support (IL2CPP)**.
3. An Editor that Unity Hub installed is found by itself. If yours is somewhere else, set `unity.editor_folder` (see
   [Settings](#settings)), or the environment variable `UNITY_EDITOR` to the full path of its `Unity.exe`.
4. Check that `python --version` shows 3.11 or newer. If it opens the Microsoft Store instead, turn off the `python.exe` alias in
   Windows Settings under "App execution aliases".

**Only if you need it:** the [.NET SDK](https://dotnet.microsoft.com/download) if your own checks use `dotnet test`
(`winget install -e --id Microsoft.DotNet.SDK.10`), and [uv](https://docs.astral.sh/uv/) to run this plugin's own tests
(`winget install -e --id astral-sh.uv`).

On Linux everything works except the Unity build and tests.

## Optional tools for art, sound and debugging

The plugin runs without any of these. Install one when your game needs it. Except for REAPER and FMOD Studio, they are free and
open source.

| Tool | Good for | Install |
|---|---|---|
| **3D** | | |
| [Blender](https://www.blender.org) | Models, rigs and animation. Export to FBX: Unity opens `.blend` files only on computers that have Blender | `winget install -e --id BlenderFoundation.Blender` |
| **Images** | | |
| [Krita](https://krita.org) | Drawing, concept art and painted textures | `winget install -e --id KDE.Krita` |
| [GIMP](https://www.gimp.org) | Editing photos and textures | `winget install -e --id GIMP.GIMP.3` |
| [Inkscape](https://inkscape.org) | Vector art: icons, logos and UI shapes | `winget install -e --id Inkscape.Inkscape` |
| [ImageMagick](https://imagemagick.org) | Resizing and converting many images from the command line | `winget install -e --id ImageMagick.ImageMagick` |
| **Sound** | | |
| [Audacity](https://www.audacityteam.org) | Recording, trimming and cleaning up sounds | `winget install -e --id Audacity.Audacity` |
| [REAPER](https://www.reaper.fm) | Music and many-track editing. Paid, with a free trial | `winget install -e --id Cockos.REAPER` |
| [FMOD Studio](https://www.fmod.com) | Sound that reacts to the game. Unity's own audio is enough to start with. Check its license terms | From its website; needs an account |
| **Video and debugging** | | |
| [FFmpeg](https://ffmpeg.org) | Converting sound and video from the command line | `winget install -e --id Gyan.FFmpeg` |
| [OBS Studio](https://obsproject.com) | Recording playtests and trailers | `winget install -e --id OBSProject.OBSStudio` |
| [RenderDoc](https://renderdoc.org) | Finding out why a frame is drawn wrong or slowly | `winget install -e --id BaldurKarlsson.RenderDoc` |

**Not sure?** Start with Blender for a 3D game or Krita for a 2D one, and add Audacity when you need sound.

- **Claude can run some of them for you:** Blender (through Python scripts, without opening its window), ImageMagick and FFmpeg work
  from the command line. If a command isn't found after installing, give Claude the program's full path.
- **Large files:** keep models, textures and sound in [Git LFS](https://git-lfs.com). Git for Windows normally includes it; check
  with `git lfs version`. Set it up before you commit the first large file.
- **Downloaded or AI-made assets:** check each license and keep a note of it, because some require a credit in the game. Steam asks
  you to disclose AI-made content that ships with your game.

## Install

```
claude plugin marketplace add JohnDzialo/game-dev-skills
claude plugin install gamedev@game-dev-skills
```

Then open Claude Code in your game's repository and run `/gamedev:setup`.

To update later, run these and restart Claude Code. What changed is in the
[releases](https://github.com/JohnDzialo/game-dev-skills/releases).

```
claude plugin marketplace update game-dev-skills
claude plugin update gamedev@game-dev-skills
```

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
| `gamedev:reviewer` | Reviews pull requests; it can't change git or GitHub |

## What it changes in your project

Setup adds `docs/process/` (settings and short process docs), a pull request template and one line in `.gitignore`. It never
replaces a file. It asks before it adds GitHub labels, a pre-push hook or rules for agents.

While you work, the skills create issues, branches, pull requests and reviews on GitHub, and **`review-pr` and `dev-loop` merge
pull requests** when the reviews and checks pass. Put the label `hold` on a pull request to stop its merge. Turn on branch
protection for your main branch as well.

The plugin also shortens long test and log output before Claude reads it. Failures are kept.

A second hook refuses `git` and `gh` commands of the reviewer agent that would change something. It catches mistakes and plain
attempts; it is not a sandbox. The agents run code from your pull requests on your computer, with your account, so look at a
stranger's pull request yourself before you have it reviewed.

## Settings

`docs/process/process.json` holds them all. The ones most projects change:

- `base_branch`, `merge_method`, `design_doc`
- `risk_areas`: paths that get a second, independent review
- `unity`: where the test build goes, settings files that Unity rewrites on every run, and `editor_folder`: the folder that holds
  your Unity versions (one folder each, like `6000.0.1f1`), as a full path. Leave it empty unless Unity isn't found
- `lint_skills`: `true` also checks the skills and agents in your project's `.claude` folder, such as paths they mention that
  don't exist. Off when missing
- `checks`: your own checks, run before each push and merge

```json
"checks": [
  {"name": "tests", "paths": ["Assets/**", "tests/**"], "commands": [["dotnet", "test", "tests"]], "timeout": 600},
  {"name": "tool tests", "paths": ["tools/**"], "commands": [["python", "-m", "pytest", "-q"]]}
]
```

`python` is the one that runs the checks. If it has no pytest, use uv:
`["uv", "run", "--no-project", "--with", "pytest", "python", "-m", "pytest", "-q"]`.

`paths` decides when a quick run (`--fast`) includes the check. Commands run in order from the project's root. Programs are
looked up on `PATH` only; to run one from the project, write its folder, as in `./build.cmd`. A leaked-secret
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
