# Review severity rubric

Every reviewer finding gets exactly one severity. When unsure between two, pick the higher and say why.

## critical — blocks merge
Must be fixed in this PR before it can merge.
- Wrong physics: incorrect equation, unit error, sign error, tolerance that hides a real failure.
- Determinism broken (unseeded randomness, frame-rate-dependent simulation, unordered iteration in sim code).
- Breaks a CLAUDE.md hard rule (Unity YAML edited as text, `.meta` deleted, a simulation or save change without tests).
- Security: secret committed, untrusted input reaching a file path or process, workflow that exposes secrets to forks.
- CI or build broken, or tests removed/disabled to go green.
- Story/content that contradicts the design doc or states something false as fact.
- Blocks the player: crash, softlock or progression blocker, save corruption or data loss.
- Blocks a player with a disability from finishing something: information carried by colour alone, an action with no
  controller binding, essential text below the Steam Deck legibility floor (9 px at 1280×800), an essential sound with no visual cue.

## moderate: goes to an issue
Worth fixing, but nothing breaks today. Not worked on in this PR unless the critical fix needs it, which keeps reviews short.
- A critical behaviour with no test, a magic number without a source.
- Allocations every frame, avoidable cost, a pattern that will fail on console.
- Naming or structure that will mislead the next change.
- An unpinned action or broader permissions than needed.
- A missing accessibility option that makes play harder but still possible.

## low: goes to an issue, or nowhere
Wording, small refactors. Drop it if nobody would miss it.

All moderates and lows from one PR share one issue. How findings are decided, reviewed again and merged: the `review-pr` skill.
