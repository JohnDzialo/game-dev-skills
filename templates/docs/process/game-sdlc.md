# Game development lifecycle

How a game's milestones map onto the usual production stages, and what each stage's exit gate is. The milestone
numbers are an example: use the ones in your design doc. **Gates matter more than dates.** A stage ends when its gate is met, not when the calendar says so.
The transitions that slip most often are alpha→beta and beta→gold.

## Stages and gates

1. **Pre-production: prototype** (for example M0 setup, M1 sandbox)
   - Purpose: prove the risky ideas (the hardest technical part, proven in a small sandbox).
   - Gate: each risky idea is shown working, or cut. The simulation core is production code from day one
     (tests, determinism). Sandbox scenes and dev UI are prototype code: cheap, disposable, and never shipped as-is.
2. **Pre-production: vertical slice** (M2)
   - Purpose: 15 minutes of the real game at close to final quality. It sets the production baseline:
     input, camera, UI framework, art direction, audio, asset workflow, and **performance budgets** (frame time on
     Steam Deck, memory).
   - Gate: fun for 15 minutes (playtested by someone who isn't the developer), and budgets written into the design doc.
     Watch out for a one-off "hero slice" that can't be repeated for the other worlds.
3. **Production** (M3 to M6)
   - Purpose: build the systems and content worlds on the slice's baseline.
   - Gate for **alpha**: every major system exists and the game is playable start to finish (rough is fine).
     Alpha without all major systems is really a delayed vertical slice.
4. **Alpha → Beta** (M7, first half)
   - From alpha on: content-complete push, wide playtesting, performance work, Steam Deck pass.
   - Gate for **beta**: content complete. **Feature freeze**: no new features after this, only fixes, polish
     and optimization. Beta with new features is really a delayed alpha.
5. **Beta → Gold / launch** (M7, second half)
   - Purpose: stability, release checklist (store page, age rating, privacy policy, crash reporting, Steam Deck Verified).
   - Gate for **gold**: zero open critical bugs, release checklist done, release candidate build tested.
6. **Certification and ports** (M8): platform holders' requirements (Nintendo / Sony) for each submission.
7. **Post-launch**: patches, playtest data, live updates; usually the longest stage.

## What this means for cards

- Tag every card with its stage through the milestone ID. Don't plan production cards before the vertical
  slice gate unless the card is part of the simulation core.
- Card kinds (put the kind in the title's tag or as a label):
  - `feature`: new behaviour, with tests. Not allowed after the beta feature freeze.
  - `prototype`: throwaway exploration. It answers a question, and its result is written up on the card. Keep it out of shipping assemblies.
  - `spike`: time-boxed research that produces a decision, not code.
  - `playtest`: a session with notes. Its output is a list of `bug`/`feedback` cards, made with the `triage-feedback` skill.
  - `feedback`: a player found something confusing, boring or too hard. It works as built, so it goes to gameplay or story, not a bug fix.
  - `bug`: needs a build ID, repro steps, expected vs actual, and a severity from the shared rubric.
  - `content`: worlds, puzzles, dialogue and notebook text. Puzzles also get a focused review.
  - `tech-debt`: usually created from deferred review findings.
- Every gate gets a card of its own ("M2 gate: vertical slice review") that lists the gate criteria above as acceptance criteria.
