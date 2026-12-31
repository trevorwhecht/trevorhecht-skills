# Save Trevor's full-run ink rule to the ink notes
UI surface: no
Hard stops: none
Human setup: none
Lane: fast
Complex: no

## Problem
On 2026-12-30 Trevor told us by phone that he never puts ink on the screen until every shirt for that ink's whole run is in the shop, because a part run adds a whole extra cleaning. The screenprint ink notes do not say this yet: at origin/main, `global/skills/trevskills-screenprint/notes/ink/ink.md` has no "extra cleaning" line.

## Scope
In: add one bullet to the "## Shop ink groups (Trevor, 2026-10-26)" section of `global/skills/trevskills-screenprint/notes/ink/ink.md`.
Out: every other edit. That covers other lines in ink.md or in other notes, the Holly Electric 594 job status and the S&S order 79043999 details. Those are job state, not shop knowledge, and feature.md says to make only the one edit.

## Acceptance criteria
1. The "## Shop ink groups (Trevor, 2026-10-26)" section of `global/skills/trevskills-screenprint/notes/ink/ink.md` has this bullet, word for word, as its last bullet (after the "Stock red is 179 C" bullet and before the first `OPEN:` line): `- Never put ink on the screen unless every shirt for that ink's whole run is in the shop, because it adds a whole extra cleaning (Trevor, 2026-12-30).` (verify: `git diff origin/main -- global/skills/trevskills-screenprint/notes/ink/ink.md` shows only that one added line inside that section)
2. The diff adds no other line and removes none, in ink.md or in any other file. (verify: `git diff --stat origin/main` lists only ink.md, with 1 insertion and 0 deletions)
3. The bullet appears exactly once in ink.md. If the job is re-run or reworked, the bullet is not added twice. (verify: `grep -c "whole extra cleaning" global/skills/trevskills-screenprint/notes/ink/ink.md` prints 1)

## Likely files
- `global/skills/trevskills-screenprint/notes/ink/ink.md`

## Assumptions
- The new line goes at the end of the section's bullet list (after the "Stock red is 179 C" bullet), above the `OPEN:` lines. Those lines are open questions, not facts.
- No test reads ink.md: grepping the repo's `*.py` files for "Shop ink groups", "whole run" and "extra cleaning" found nothing. So no test file changes.
- Lane is fast, copied from the orchestrator's `Lane: simple` line.
