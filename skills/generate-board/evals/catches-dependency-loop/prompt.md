---
tags: [gamedev, generate-board]
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Bash, Write]
---

here's a draft i wrote by hand, can you check it before we put it on the board?

```json
{"done": [], "cards": [
 {"id": "M1-01", "title": "Vector3d", "kind": "feature", "list": "Ready", "files": ["Assets/_Project/Scripts/Physics/Vector3d.cs"], "tests": ["Vector3d arithmetic"], "acceptance": ["Vector3d supports + - * dot cross"], "depends_on": ["M1-03"], "labels": ["area:physics"]},
 {"id": "M1-02", "title": "Integrator", "kind": "feature", "list": "Backlog", "files": ["Assets/_Project/Scripts/Physics/Integrator.cs"], "tests": ["energy drift"], "acceptance": ["velocity Verlet"], "depends_on": ["M1-01"], "labels": ["area:physics"]},
 {"id": "M1-03", "title": "Simulation", "kind": "feature", "list": "Backlog", "files": ["Assets/_Project/Scripts/Physics/Simulation.cs"], "tests": ["determinism"], "acceptance": ["fixed step"], "depends_on": ["M1-02"], "labels": ["area:physics"]}
]}
```
