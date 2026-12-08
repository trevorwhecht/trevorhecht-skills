---
description: Next.js variant of /trevskills-commitpush — same flow, with the build from commitpush Step 3 as a required gate
---

Follow `/trevskills-commitpush` exactly, every step and every rule, with only these overrides. If neither `/trevskills-commitpush` nor `/global:trevskills-commitpush` is in this session's command list, STOP and report that it is missing. Do not reconstruct it from memory.

## Overrides

- **Step 0.5 — skip it.** You are already in the tailored variant. Do not defer again, so the two commands never hand off to each other in a loop.
- **Step 3 — the build command is the one commitpush Step 3 selects** (the `Build:` line in `scrum/project.md` first, then the `build` script of the package manager the lockfile names). Do not substitute `npm run build`. A failing build is a hard gate: STOP, do not commit or push, and report the build errors. When Step 3 finds no build command, follow its no-build-gate rule.

Nothing else changes.
