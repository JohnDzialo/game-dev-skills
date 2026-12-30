# Agents: who does what

One session is the lead: it picks issues, starts agents, decides findings and merges (`dev-loop`). This plugin's agents
(`gamedev:<name>`) each do one job, and nobody reviews their own work.

| Agent | Display name | Job | Model |
|---|---|---|---|
| `architect` | Professor Pipeworks | One-page spec for risky work | Opus |
| `systems` | Madame Perihelion | Physics, simulation, saves, platform, tools | Sonnet |
| `ui-content` | Countess Contrast | Scenes, input, overlay, puzzles, story text | Sonnet |
| `qa` | Inspector Softlock | Critical tests from the spec | Sonnet |
| `reviewer` | Warden Cipherlock | Full review, or a focused review of one risk | Opus |

- **Every PR gets one full review.** Physics, saves, puzzles and security also get a second reviewer, who looks only at that risk and
  doesn't see the first review. The merge check refuses a PR without both.
- Two tries at the same problem, then a five-line report to the lead.
- If more than one in five issues needs a second agent, move `systems` to Opus.
- Display names go first in an Agent call's `description`, for agent viewers.
