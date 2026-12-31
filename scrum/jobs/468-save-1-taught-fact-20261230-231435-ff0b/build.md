STATUS: READY
## Summary
Added one bullet to the "## Shop ink groups (Trevor, 2026-10-26)" section of `global/skills/trevskills-screenprint/notes/ink/ink.md`, after the "Stock red is 179 C" bullet and above the first `OPEN:` line. No other file or line changed.

## Acceptance criteria
1. Bullet is the section's last bullet, word for word — verified by `git diff origin/main -- global/skills/trevskills-screenprint/notes/ink/ink.md` (one `+` line, between the "Stock red is 179 C" bullet and the blank line before `OPEN: does Matsui...`) — PASS
2. No other line added or removed anywhere — verified by `git diff --stat origin/main HEAD`: `global/skills/trevskills-screenprint/notes/ink/ink.md | 1 +`, `1 file changed, 1 insertion(+)` — PASS
3. Bullet appears exactly once — verified by `grep -c "whole extra cleaning" global/skills/trevskills-screenprint/notes/ink/ink.md` → `1` (it printed `0` before the edit) — PASS

Focused tests: `/usr/bin/python3 -m unittest test_onboarding` in global/skills/trevskills-screenprint (the only *.py that names ink.md: `grep -rln 'ink\.md\|Shop ink groups\|extra cleaning' --include='*.py' .` → test_onboarding.py) — Ran 14 tests, OK, exit 0.

## Rulings
- Ruling: no RED/GREEN test was written; I checked the change with the spec's verify commands instead — a one-line prose save with no code behind it, and the spec says no test file changes — cost if wrong: none, since the doc has no behaviour to pin.
- Ruling: no `Last updated:` line was changed — ink.md has none (`grep -n -i 'last updated' ink.md` printed nothing), and the spec allows only the one added line — cost if wrong: none.

## Scrum map
- none

## Commits
- 29adc49 Save Trevor's full-run ink rule to the ink notes
