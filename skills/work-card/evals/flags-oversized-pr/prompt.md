---
tags: [gamedev, work-card]
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Bash, Write]
---

i'm finishing M1-03 (simulation loop). before i open the PR, check it. the card lists Assets/_Project/Scripts/Physics/ and Assets/_Project/Tests/EditMode/ as its files. here's git diff --numstat origin/main:

```
212	4	Assets/_Project/Scripts/Physics/Simulation.cs
96	0	Assets/_Project/Tests/EditMode/SimulationTests.cs
40	2	Assets/_Project/Scripts/Game/SandboxBootstrap.cs
-	-	Assets/_Project/Art/orbit.png
```
