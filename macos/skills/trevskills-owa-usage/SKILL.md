---
name: trevskills-owa-usage
description: Use when the user asks for "OWA usage", "usage per Mac", how the OWA Claude account's weekly limit or $200 plan splits between the two Macs, or runs /trevskills-owa-usage.
---

# OWA usage per Mac

The OWA Claude account (config dir `~/.claude-owa`) is shared by this Mac and the other Macs in `DEFAULT_OTHER`. This skill shows how much of the current OWA week each Mac used.

## Run

```bash
python3 ~/.claude/skills/trevskills-owa-usage/owa_usage.py week
```

Print its output as-is, with no rewording. It shows, per Mac, the weighted tokens, share, points of the account 7d % and $ (plan $200 × share), then `7d: <pct>% (as of <time>)` from `~/.claude-owa/usage.json`. One row per reachable other Mac; shares are over this Mac plus all reachable others. Each Mac that is asleep is named on a `  down: <host>` line under `other Mac unreachable`.

## How it counts

- OWA week: Wednesday 11:00 local to the next Wednesday 11:00.
- Assistant records in `~/.claude/projects/**/*.jsonl` inside the window, deduped by `(message.id, requestId)`.
- Weighted = input × 1 + output × 5 + cache write × 1.25 + cache read × 0.1.
- This Mac counts only sessions listed in `~/.claude-owa/session-env` (`--owa-only`). The other Macs (the `DEFAULT_OTHER` ssh aliases `chang`, `weslee`, `korbin`; override with `OWA_USAGE_OTHER`, a comma separated list, empty = no other Mac) are each reached over `ssh` and run `count` without `--owa-only`, which counts every session except main account usage. Main usage is left out two ways:
  - Account log `~/.claude/session-accounts.log`, one line `<UTC YYYY-MM-DDTHH:MM:SSZ> <session_id> <main|owa>` per session start, resume or clear. A record takes the account of the latest line for its session at or before the record's time (to the second); `main` records (subagent files included) are left out, so a session resumed on the other account counts only its records before the `main` line. Bad lines are skipped.
  - A session with a directory in `~/.claude-main/session-env` and none in `~/.claude/session-env`, when no log line applies.
  - A record left out as main is also left out when another transcript repeats it.
  - A session with no log line and no main-only directory is unmarked and counts as OWA, so history from before the log stays counted.

## Other commands

- `owa_usage.py report`: upserts this week's row in `~/Library/Mobile Documents/com~apple~CloudDocs/Claude Usage/YYYY-MM.md` (the month of the week's end date). The top line splits the month's $200 by Mac, one column per other Mac named by its ssh alias (plus any host found in older rows of the same file); each row holds tokens, shares, the account 7d %, each Mac's $ (200 × cell weighted / month weighted, largest remainder, so the month sums to exactly $200.00) and a status: `in progress`, `other Mac pending` (any other Mac unreachable; that Mac's old stored number is kept, or `-`) or `final`. Every non-`final` row is recounted per Mac on each run. A row written before the split (one lumped "Other Mac" number) is recounted the same way; a `final` one keeps its lumped number in an `other (before split)` column, which exists only in a file holding such a row. A month file whose rows are all `final` is never rewritten.
- `owa_usage.py install`: writes `~/Library/LaunchAgents/com.trevskills.owa-usage.plist` and loads it. It runs `report` hourly and on Wednesday at 10:55. Logs go to `~/Library/Logs/owa-usage.log`.
- `owa_usage.py count --since ISO --until ISO [--owa-only]`: raw JSON totals (what `ssh` runs on the other Mac).
