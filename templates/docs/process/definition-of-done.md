# Definition of Done

1. **Scope.** The PR does one issue, stays within its files, and changes about 300 lines or fewer, tests included.
2. **Critical tests, and only those.** Test:
   - physics against known values, with a tolerance and its reason;
   - same seed and inputs, same result;
   - saves: write, read back, damaged and old files;
   - puzzles and menus: nothing leaves the player stuck;
   - the game starts;
   - one test for each fixed bug that could come back.

   Skip getters, layout, wording, and more cases of something already covered. Normally no more test code than game code; physics may go over
   when accuracy needs it, and an issue that is only about tests always does. Physics tests together stay under 30 seconds. Never loosen, skip or delete a test to get past a failure.
3. **Checks pass.** The plugin's check runner passes (`verify.py --full`, with `--unity` when Unity files changed). The merge check runs
   them again on the change merged with the base branch.
4. **Unity safety.** No Unity YAML edited by hand, no `.meta` deleted, new files have the `.meta` Unity made for them.
5. **No surprises.** No new package, project setting or Unity version without the project owner's yes.
6. **Docs true.** The design doc and `CLAUDE.md` change in the same PR when a decision does.
7. **Reviewed.** One full review, plus a focused one for risky changes, with no critical open on the merged commit.
