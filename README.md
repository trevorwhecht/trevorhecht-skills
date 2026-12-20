# trevorhecht-skills

Claude Code skills and commands I use daily, packaged as three installable plugins.

Opinionated by design — these encode how *I* work (npm, TypeScript, Tailwind + shadcn, Prisma, Next.js App Router). Fork and edit freely.

---

## Install

### Quickest — as plugins

```
/plugin marketplace add trevorwhecht/trevorhecht-skills
```

Then install whichever you want:

```
/plugin install global@trevorhecht-skills
/plugin install nextjs@trevorhecht-skills
/plugin install macos@trevorhecht-skills
```

That's it. Skills become available immediately, and update later with `/plugin marketplace update trevorhecht-skills`.

> **Naming note:** installed as a plugin, skills are namespaced — `trevskills-nextjs-ui` becomes `/nextjs:trevskills-nextjs-ui`. If you'd rather type the bare names, use the manual install below.

### Manual — copy into `~/.claude`

Keeps the original unnamespaced names (`/trevskills-nextjs-ui`):

```bash
git clone https://github.com/trevorwhecht/trevorhecht-skills.git
cd trevorhecht-skills

# skills (flatten all three categories into one folder)
mkdir -p ~/.claude/skills
cp -R global/skills/*  ~/.claude/skills/
cp -R nextjs/skills/*  ~/.claude/skills/
cp -R macos/skills/*   ~/.claude/skills/

# slash commands
mkdir -p ~/.claude/commands
cp global/commands/*.md ~/.claude/commands/
cp nextjs/commands/*.md ~/.claude/commands/
```

Restart Claude Code afterward.

---

## What's inside

### `global` — stack-agnostic

| | |
|---|---|
| **trevskills-backlog** | Capture one-line ideas into the project's `BACKLOG.md` and read them back. Works in any repo, any language. |
| **trevskills-mine** | Mines interactive Claude Code chats that are new since the last run for unfinished work, facts that never reached a doc, and dropped findings. Jev ranks the sessions, one Opus reader reads the top ~20, and the results are queued as backlog items and knowledge saves. `mine.py archive` lists mined sessions older than 30 days; with `--apply` it uploads them xz-compressed to Google Drive and deletes each local copy once its size and md5 match. Ships `mine.py` (stdlib Python); needs a Jev ranking script at `~/.claude/scripts/jev-rank.py`, and rclone with a `gdrive:` remote for `archive --apply`. |
| **trevskills-owa-message-check** | `/trevskills-owa-message-check` answers "who still needs a reply" for One With Arts work in one pass over texts (iMessage/SMS from `chat.db`), the business Gmail and Instagram DMs. It merges each person across channels into one row, skips vendors, friends, 2FA and newsletters, checks the call log for calls that may have sorted it, and prints tables (order asks, other replies, stale threads, maybe sorted by a call) with a draft reply per row in the owner's voice. It sends nothing before the owner's OK; an approved Instagram reply past 24 h goes out from the web inbox. Yes/no calls go to Jev, drafts to `trevskills-email`. macOS only. |
| **trevskills-prospect** | `/trevskills-prospect <project>` finds nearby businesses likely to buy from a project's business. It reads `prospect/profile.json` in the project, scrapes Google Maps locally and free, checks the scraped fields aren't broken (a haiku spot-check drops any that are), scores and ranks each place by expected value, optionally drafts outreach emails (email only, never sent by the skill), and posts the leads to the project's `/api/leads/ingest`. `--dry-run` prints the ranked leads instead. A `post` mode turns one pasted Facebook or Instagram post into a lead. Ships `prospect.py` (stdlib Python) and an example profile; needs Docker (it runs the `gosom/google-maps-scraper` image). |
| **trevskills-leads-finder** | `/trevskills-leads-finder <website url or business description>` works out the business's ideal customer, finds people and businesses who talk about that need in public (web search, public forum threads, public business pages), and writes a lead report file: each lead's pains, dreams and objections as verbatim quotes with their URLs, an email only when the lead's own page prints it, and a short draft email built from those quotes with address and opt-out placeholders. Drafts only, never sends; never scrapes Facebook, Instagram, LinkedIn or X; obeys robots.txt. Markdown only: no scripts, Docker or API keys. How it compares with `trevskills-prospect`: `research/leads-finder-vs-prospect.md`. |
| **trevskills-transcript-mining** | Counts process signals in headless scrum transcripts: turns, tokens and wall time per role, tool-call loops, repeated failing commands, re-reads, stuck agents and orchestrator retries. Jev picks which outliers flailed, scrum complaints from interactive chats are collected too, and everything lands in `transcript-signals.md` for the scrum digest. It never proposes scrum edits itself. Ships `transcript_signals.py` (stdlib Python); Jev is optional. |
| **trevskills-owa-feedback** | `/trevskills-owa-feedback` lists what One With Arts work still needs Trevor's feedback on (from `onewitharts/docs/feedback-needed.md`), then asks one item at a time and saves each answer through a scrum knowledge-save job that also removes the answered row. Never invents an item. |
| **trevskills-reddit-thread** | `/trevskills-reddit-thread <url>` prints one Reddit thread (post plus indented comments) as plain text through Reddit's official OAuth API: no mirrors or scraping, read only. Ships `reddit_thread.py` (stdlib Python); needs a Reddit "script" app's client id and secret in `~/.config/trevskills-reddit/.env`. |
| **trevskills-screenprint** | Domain reference for garment screen-print production: head budgets, underbase, flashes, dryer rates, cure times, setup time and manual vs automatic fit, each number with its source in `reference.md`. For estimating code, specs and shop questions. |
| **trevskills-skill-scan** | Scans installed skills, agents, commands and plugins (or one path or git URL before you install it) with NVIDIA SkillSpector's static checks for prompt injection, hidden instructions and key exfiltration, and writes a worst-first report. Read-only; no API key. Ships `scan.sh`; installs SkillSpector with `uv tool` on first run. |
| **trevskills-todo-report** | Scans the codebase for `TODO[priority]` comments and returns them ranked 1–10. Pairs with the TODO format in `rules/performance.md`. |
| **/trevskills-commitpush** | Reviews every change, runs the repo's own build as a gate (or none, if the repo has no build), writes a high-level summary commit message, then commits and pushes. Hands off to a stack-specific variant, like `/trevskills-commitpush-nextjs`, when one matches the repo. |
| **/trevskills-migrate** | A Prisma migration behind real safety checks: duplicate-column detection, a best-practices pass, SQL generated and reviewed before it's applied, a data-loss scan with live row counts, an auto-generated rollback script, then dev → gate → production. |
| **/trevskills-datafix** | Runs a prod data script (backfill, repair, sync) dev-first: dry run, snapshot, undo step and idempotence check on dev, a go/no-go gate, then the identical command on prod. Never deletes rows unless the task asked for it, and never changes the schema (that's `/trevskills-migrate`). |

### `nextjs`

| | |
|---|---|
| **trevskills-nextjs-ui** | Component selection, modal patterns, styling rules, layout, tables, accessibility, and mobile responsiveness for Next.js + Tailwind with HeroUI or shadcn/ui. A short index plus one reference file per topic. |
| **trevskills-twilio-email-setup** | Twilio email/SMS wiring for Next.js: env vars, domain authentication, correct request shapes, and the common 400 errors with their causes. |
| **/trevskills-commitpush-nextjs** | The Next.js variant of `/trevskills-commitpush`: same flow, with the build command from commitpush Step 3 (scrum `Build:` line, then the lockfile's package manager) as a required gate. Needs the `global` plugin. |

### `macos`

| | |
|---|---|
| **trevskills-mac-cleanup** | Disk space, bloated "System Data", sluggishness, runaway processes, Adobe junk, iCloud offloading, adware persistence checks. Ships two shell scripts. **Deletes files — read the warning below.** |
| **trevskills-link-mac** | Brings another Mac online as a scrum worker: SSH alias and allow rule, headless Claude login over SSH with `claude setup-token` (no walk to the machine), then `shop.py setup`. Ships `setup_token.py` (stdlib Python 3). |
| **trevskills-owa-usage** | `/trevskills-owa-usage` shows how the shared OWA Claude account's current week (Wednesday 11:00 to Wednesday 11:00) splits between two Macs: weighted tokens, share, points of the 7d limit and $ of the $200 plan. The other Mac is counted over `ssh`. `report` keeps a monthly `Claude Usage/YYYY-MM.md` in iCloud Drive with one row per week, and `install` loads a LaunchAgent that runs it hourly. Ships `owa_usage.py` (stdlib Python 3.9+). |
| **trevskills-timecard** | Turns pasted "Time in" / "Time out" timestamps into Apple Calendar events for a work shift. |

> **After adding or editing a skill,** run `/claude-api prompt-audit` on it to catch text written for older models and facts that have gone stale.
---


## Rules (manual step)

Three rule files shape how Claude writes code:

- **`global/rules/performance.md`** — speed, cost, and data-efficiency requirements, plus the `TODO[priority]` format that `trevskills-todo-report` scans for.
- **`nextjs/rules/scalable-template.md`** — component boundaries, framework isolation, CSS-variable theming, `src/` structure.
- **`nextjs/rules/dashboard-nav.md`** — every dashboard side-nav page also appears in the logged-in user dropdown, from one shared nav config.

Plugins can't auto-install rules, so copy them yourself and reference them from your own `CLAUDE.md`:

```bash
mkdir -p ~/.claude/rules
cp global/rules/*.md nextjs/rules/scalable-template.md nextjs/rules/dashboard-nav.md ~/.claude/rules/
```

Then add to `~/.claude/CLAUDE.md`:

```markdown
*Rules in `~/.claude/rules/` (performance.md, scalable-template.md, dashboard-nav.md) auto-load with this file.*
```

---

## Before you use these

Read this section first — several of these skills take real action.

- **`trevskills-mac-cleanup` deletes files.** It empties cache directories and can thin Time Machine local snapshots via `sudo`. Destructive steps are gated behind an `APPLY` flag, but read `trevskills-mac-cleanup.sh` before running it with that flag set.
- **`/trevskills-commitpush` commits and pushes without asking.** By design — invoking it *is* the confirmation. It will push to your current branch, including a default branch.
- **`/trevskills-migrate` writes to your production database.** It runs dev first, then a go/no-go gate, then production in the same pass. It takes a `pg_dump` backup and refuses to continue if any check fails, but understand the flow before running it. Destructive Prisma flags and database resets are refused at every step.
- **`trevskills-timecard` has placeholders to fill in.** In `macos/skills/trevskills-timecard/SKILL.md`, line 23 reads `$0.00/hr` — set it to yours or totals come out as zero. Replace `<WORKER NAME>` (lines 15 and 43, the event title) with the worker's name, and `<CALENDAR NAME>` (lines 27 and 42) with your Apple Calendar's exact name, or AppleScript fails to find the calendar.

My own setup also hard-blocks database resets and history-rewriting git commands through a `PreToolUse` hook. That hook isn't included here — these skills assume you've made your own call about guardrails.

---

## License

MIT — see [LICENSE](LICENSE). Use them, fork them, change them. No attribution needed.
