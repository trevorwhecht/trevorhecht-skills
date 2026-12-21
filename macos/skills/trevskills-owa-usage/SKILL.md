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
- `owa_usage.py count --since ISO --until ISO [--owa-only] [--account owa|main] [--by-day]`: raw JSON totals (what `ssh` runs on the other Mac). `--by-day` prints `{"YYYY-MM-DD": weighted}` per local day of the Mac that runs it (days with no records left out). `--account main` (default `owa`) counts only main account records, with the same `(message.id, requestId)` dedup; with `--owa-only` it counts every session outside `~/.claude-owa/session-env` (this Mac's rule).

## Per day cache

Every `report` run, after the month files, updates `~/Library/Application Support/owa-usage/days.json`: `{"owa": {host: {day: weighted}}, "main": {host: {day: weighted}}, "seeded": true}`. Host `this` is this Mac; OWA hosts are the other Macs (`OWA_USAGE_OTHER`); main hosts come from `OWA_USAGE_MAIN_HOSTS` (comma separated, empty = none) or `MAIN_HOSTS` (`shopmac`, `chang`, `korbin`, `weslee`). Each host is recounted over the last 35 days with one `count --by-day` ssh call per host per account. Merge: stored day = max(stored, recount), so deleted transcripts never lower a day; a host that is unreachable keeps its days. The read-merge-write runs under an exclusive lock on `days.json.lock` and writes atomically. A cache error is printed to stderr and `report` still exits 0; a `days.json` that is not a JSON object is left untouched.

One time seed (while `seeded` is absent): for each week row of `2026-11.md` and `2026-12.md` that started on or before 2026-11-27, take the row's Other Mac number (the old lumped value, else the `chang` column); if it exceeds the sum of stored `owa.chang` days in that week, add the difference to the earliest stored day in the week (or the week's start date when none).

## Monthly text

`owa_usage.py month-text <alias> [--preview]` prints an info text of that person's share of the OWA account and of the main account for the last full period, with $ = share × $200 (percent one decimal, $ two decimals, 0.0% and $0.00 when an account total is 0). Share = the alias's host in `days.json` summed over the period's days, over all hosts of that account. `--preview` prints only; without it the text is also queued now as a manual send and `last_sent_period` is set. An unknown alias exits non zero with a stderr message.

People live in `~/.config/owa-usage/texts.json` (outside git), an object keyed by alias (the alias is also the host name in `days.json`), each with `name`, `to` (the iMessage address), `start_day`, `first_day` (YYYY-MM-DD), `auto_send` and `last_sent_period` (period start date or null). A period runs from `start_day` of one month to the day before `start_day` of the next; a `start_day` past a month's length means its last day; a period starting before `first_day` does not exist.

Each `report` run, after the day cache, queues the text for every person whose `auto_send` is true when today is on or after the period's next start day and `last_sent_period` is not this period's start date: it writes `~/.claude/scheduled-texts/imsg-at.<epoch>.<last4>.txt`, then `.to` (last, because the poller globs it), where `<last4>` is the last 4 digits of `to` and `<epoch>` is today 10:00 local, or now once that has passed. Then it sets `last_sent_period` atomically under a lock. While any host of either account did not answer, nothing is queued until 3 days after the next start day; after that it queues with the cache as it is. A missing or malformed `texts.json`, or a queueing error, is printed to stderr and `report` still exits 0.
