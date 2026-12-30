# Card format

Skills draft cards as JSON, check them with a script (`validate_cards.py` or `validate_bugs.py`), then render the
GitHub issue body with `render_card.py`. The rules behind the checks (kinds, limits, which kinds need which
fields) are in `process.json`.

## JSON fields

```json
{
  "id": "M1-03",
  "title": "Velocity Verlet integrator",
  "kind": "feature",
  "stage": "pre-production",
  "list": "Ready",
  "goal": "One sentence: what exists after this card that didn't before.",
  "files": ["Assets/Scripts/Physics/Integrator.cs", "Assets/Tests/EditMode/"],
  "out_of_scope": ["Rendering"],
  "acceptance": ["Concrete, checkable outcome"],
  "tests": ["EnergyDrift_StaysBelow1e-9_Over1e4Orbits (EditMode)"],
  "depends_on": ["M1-01", "M1-02"],
  "labels": [],
  "estimated_lines": 180,
  "references": ["DESIGN.md, physics"]
}
```

- `kind`: feature | prototype | spike | playtest | bug | feedback | content | tech-debt (see `game-sdlc.md`).
- `files`: required for feature, prototype, bug, content and tech-debt cards. parallel builders must not share them.
- `tests`: required for feature, bug and tech-debt cards. Critical ones only (`definition-of-done.md`). Give numeric tests a tolerance.
- `labels`: add `needs-unity` when the Editor is needed (scenes, prefabs, assets, PlayMode).

## Bug and feedback cards (triage-feedback)

```json
{
  "kind": "bug",
  "title": "Crash on reset at max time warp",
  "tester_words": "game crashed when I set time warp to max and then reset",
  "build": "0.1.3-a1b2c3d",
  "repro": ["Set time warp to max", "Press reset"],
  "expected": "The simulation resets",
  "actual": "The game crashes to desktop",
  "severity": "critical",
  "reproducibility": "always",
  "files": ["Assets/Scripts/Game/"],
  "tests": ["Regression test for reset at max warp"]
}
```

A `feedback` card needs only `title` and `tester_words`, plus whatever context helps.
