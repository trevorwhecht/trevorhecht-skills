---
name: trevskills-mac-cleanup
description: Use when a Mac is low on disk space, "System Data" is huge, running slow / sluggish, high CPU or memory use, or the user wants to reclaim space or clean up processes — clearing caches, Adobe/Photoshop/Illustrator junk, stray "Asset" export files, offloading large files to iCloud, auditing questionable system data, reviewing/quitting running processes, or checking for malware/adware persistence. Also covers auditing connected accounts (OAuth) app grants and Chrome extensions, an account acting on its own (follows, posts or playlists the user didn't make), fixing iCloud Contacts not syncing to the Mac, and emptying the Trash when asked.
---

# Mac Cleanup

## Overview

Reclaims disk space and audits a Mac safely. **Dry-run first, always** (the one exception is emptying the Trash on his ask, below). Regenerable caches are deleted; user files (the "Asset" sweep) are moved to Trash, never `rm`'d; the audit is fully read-only; iCloud offload keeps files in the cloud. Message CONTENT and credentials are never touched, except the one `messages-media` sweep below. `empty-trash --apply` is the one command that deletes what is in the Trash, for good.

Two engines in this folder:
- `trevskills-mac-cleanup.sh` — cache cleanup, Asset sweep, iCloud offload. Dry-run by default.
- `deep-audit.sh` — read-only audit: malware/persistence, questionable system data, large files.

## Emptying the Trash

On the main Mac, when Trevor asks to empty the Trash, run `~/.claude/skills/trevskills-mac-cleanup/trevskills-mac-cleanup.sh empty-trash --apply` right then, with no dry run first and no second approval. Type it exactly so, as its own Bash call (no `cd`, pipe or `&&`), so an allow rule can match it. It permanently deletes everything in `~/.Trash`, the iCloud Drive Trash and the Trash of each external drive (`/Volumes/*/.Trashes/<uid>`), at any age. Report what was removed and the GB freed, plus any `[not removed]` item.

If macOS or Claude Code refuses, name the one step he must take and stop:
- macOS (`cannot read ...`): System Settings > Privacy & Security > Full Disk Access, turn on the app or program that ran the command.
- Claude Code refuses the command: an allow rule for exactly that command, `Bash(~/.claude/skills/trevskills-mac-cleanup/trevskills-mac-cleanup.sh empty-trash --apply)`.

Never delete the Trash another way (no `rm`, no Finder script, no `sudo`).

With no such ask, an ordinary cleanup leaves the Trash alone and its report gives the Trash size; the disk trigger (Auto mode) empties it on its own when disk is short.

## End every session with the report

Trevor wants a **full report every single time this skill is used**. Workflow:

1. **Before** applying any cleanup, capture the baseline free space:
   `df -k /System/Volumes/Data | tail -1 | awk '{print $4}'`  → remember this number (KB).
2. Do the work (clean / assets / offload / snapshots / audit, etc.).
2b. **Always include the process reset** — Trevor wants RAM/CPU hogs reset on every cleanup, not just disk reclaimed:
   `./trevskills-mac-cleanup.sh processes reset` (dry-run, show him the list) → `--apply`.
   This is the cheap alternative to a reboot: it clears a spinning helper without closing his work. Note it in the report.
2c. **Always run the asset sweep, and apply it** (decided 2026-08-24 — he wants this automatic, no approval step).
   **Why it's safe to automate:** `Asset N` files are throwaway exports Trevor generates from his `.ai` masters purely for quick sharing — the `.ai` file is the source of truth and always survives. They are temp files by definition, so there is nothing to preserve and no reason to ask. Regenerating one is a re-export, not a recovery.
   `./trevskills-mac-cleanup.sh assets scan` → then `./trevskills-mac-cleanup.sh assets trash --apply`.
   Run the `scan` first anyway and **print the file list in the report** — not as a gate, but so there's a record of what was removed.
   This applies **in shared iCloud folders too** — he was shown that removals there propagate to collaborators and chose it deliberately. Do not re-litigate it each run.
   The sweep always moves files to `~/.Trash`, never `rm`: they stay there only until the Trash is emptied, which the disk trigger does on its own. The `.ai` master is what makes the automatic sweep acceptable; never "optimize" the move into a delete.
2d. **Always run the safe cache set, the build caches and both sweeps, and apply them, no approval step** (Trevor 2026-12-14: "I want you to not ask me anymore for mac clean up just clean what should be cleaned"):
   `./trevskills-mac-cleanup.sh clean`, `clean build-caches`, `worktrees` (scrum worktrees of done/aborted jobs) and `transcripts` (Claude transcripts older than 10 days and than every scrum digest's read window), each as a dry-run whose list goes in the report, then the same command with `--apply`.
   `messages-media` is applied with no approval only when free disk is under 10 GB (after the sweeps above); list its files and count in the report. It is the sole exception to "Message CONTENT is never touched" (Trevor 2026-12-23).
   The one check kept: `transcripts --apply` always runs with the digest floor and, until the scrum board defines `E2E_BEFORE`, the e2e week floor the script computes, never a shorter cutoff, so no transcript is archived before a digest has read it. `build-caches` keeps a `.next`/`.turbo` dir a process has open (`[in use, kept]`) and the build caches of a scrum worktree whose job is not done or aborted (`[live job, kept]`). Name any branch the apply kept as unmerged so the user can `git branch -D` it by hand.
   Still asked first: `clean system-caches` (it removes ms-playwright browsers), app or app data removal, iCloud offload, snapshots (admin password) and audit removals.
2e. **Deeper dig (when he asks "what else is using space")** — `audit storage` in one go: space map, system data, leftovers of uninstalled apps, apps unopened 180+ days, large files. List what you find, Trash only what he approves (`mv` into `~/.Trash`; a root-owned `/Applications` app he approved goes to the Trash through Finder: `osascript -e 'tell application "Finder" to delete (POSIX file "<app path>" as alias)'` (macOS asks for his password when needed; worked for Zoom 2026-12-05). Never list an approved removal for him to do by hand). Found 2026-10-28: ~2.5 GB of uninstalled-app leftovers, Discord/Postman/Zoom unused, Claude desktop's 11 GB VM (he uses only the terminal and Chrome).
   **Never offer or remove an app, or its data, that the audit marks `USED BY` / `IN USE`.** Scrum jobs and skills launch apps headless (Docker for a project's DB, Blender, PhotoCraft), so Trevor not opening it proves nothing. Docker's `Docker.raw` holds container volumes, so trashing it deletes local dev databases (boisepartyco-pg). Before removing any other app, check its own logs or data folder for a launch in the last 30 days and find what started it. Never `rm` an app's root-owned helpers (`/Library/LaunchDaemons`, `/Library/PrivilegedHelperTools`, `/usr/local/bin` links): the Trash can't bring those back.
2f. **Always close finished tabs, and apply:** run `./trevskills-mac-cleanup.sh tabs`, print its CLOSE/KEEP list in the report, then run `./trevskills-mac-cleanup.sh tabs --apply` with no approval step (Trevor 2026-12-07: he is fine with closing all but one tab, and a tab still being worked in stays until it finishes).
   A Chrome tab on the scrum dashboard (localhost or 127.0.0.1, port 8765, any path) always stays, even when no chat names it (Trevor keeps it open to watch scrum).
   A Ghostty chat tab closes only when its Claude chat is idle, its last reply opened **Complete** or **Optional Follow-up** (or Trevor never sent a prompt), it is not this cleanup chat, it had no input for 10 minutes (a Ghostty focus event alone is not input), and it is not Ghostty's front terminal. Action Needed, Wait for, an open question, a cut-off reply or a usage limit keeps it. `--apply` re-checks each chat, ends Claude with SIGTERM, then closes only that terminal; it never quits Ghostty. If `trevskills-unfinished` is missing it prints `tabs: closing nothing —` and closes nothing.
   Every Chrome tab closes except the active tab of the front Chrome window (the one kept) and any tab used by this cleanup chat or by a chat that is not finished (busy, waiting, Action Needed, Wait for, an open question, a cut-off reply, a usage limit, or a headless run still going). Used means a `claude-in-chrome` call or result names the tab's id, or an https URL anywhere in the chat has the tab's host and path (query, fragment and trailing slash ignored), so a reopened tab or one opened with `open-link` stays. Both Chrome profiles are covered. A tab that will not close (a Leave site dialog) stays, and the run selects another tab in its window to cancel any Leave site dialog (a window's only tab is left for Trevor to check). It never activates, launches or quits Chrome. The bookmarks bar's saved tab group chips (the row of "✅Claude" chips) stay: they sync from every Mac on the account, closing tabs does not remove them, no script can unpin or delete them, and deleting one would close that group on the other Mac too.
3. **End with:** `./trevskills-mac-cleanup.sh report <baseline_kb>` — pass the baseline so it shows "Freed THIS session". If the session did no cleanup (just a checkup), run `report` with no argument.
4. **Present the whole report to Trevor**, including: GB freed, the Trash size line (that space is not free yet: files stay in the Trash only until the Trash is emptied, which the disk trigger does on its own), memory/uptime summary, the chat tabs closed in step 2f (each `CLOSED` title and account, or "no tabs closed"), the Chrome tabs closed (the count, and each kept tab with its reason), any "Finished video folders" lines (video folders over 1 GB whose jobs are all done; report only, delete nothing), and the maintenance plan (restart cadence + how often to run this skill).

The report persists free-space + timestamp to `~/.mac-cleanup/last-run`, so each run also shows change-since-last-run and derives the recommended cleanup frequency from the actual fill rate. Never skip the report — it is the point of running the skill for Trevor.

## Auto mode

`auto.py check` (LaunchAgent `com.trevskills.mac-cleanup-auto`, every 5 min, installed with `auto.py install`) starts this skill as `/trevskills-mac-cleanup auto <disk|ram|swap>` with the readings and `baseline_kb` in the prompt. Nobody is there: pick what to clear and apply it, with no approval step (the dry-run-first and approval gates above are for a person at the keyboard). Run only the skill script's `scan`, `clean`, `assets`, `transcripts`, `worktrees`, `processes` and `report`, `kill`, `osascript` and files under `~/.mac-cleanup/auto/`.

- **disk** trigger is run by `auto.py` itself with no Claude (it works when the Claude account is at its limit, and cool down does not block it): it runs, each step on its own so one failing never stops the next, `clean --apply`, `clean build-caches --apply`, `assets trash --apply`, `transcripts --apply` (the digest floor stays), `worktrees --apply` and `empty-trash --apply` (permanent, no waiting period, so what the earlier steps just trashed goes too; when it cannot read the Trash the other steps still run and the notification names Full Disk Access; its output opens that day's report), then `messages-media --apply` only if free disk (re-read) is still under 10 GB, then the report and notification below; when the run ends still under 10 GB, the notification and log line also name the report's biggest memory holder with its size and say that quitting it frees swap (it only names it: the disk trigger never quits or kills an app). A new dip under the scrum launch floor (the last check read at or above it, or there is no reading yet; kept in `~/.mac-cleanup/auto/last-disk`) runs on that check, however recent the last run. While free disk stays under the floor it repeats after 30 min, otherwise after 6 h, counted from the last disk run only (`~/.mac-cleanup/auto/last-disk-run`), so a ram or swap run (`last-run`) never delays it.
- **ram** or **swap** trigger may run `processes reset --apply`, and may `kill` a swap holder only when `processes` marks it `ORPHAN` and `STOP FIRST` and it is not live work and not `USED BY`.
- **Never**: `clean system-caches`, app or app data removal, iCloud offload, tabs, Messages, any `rm` outside the safe cache set (`empty-trash --apply`, the one exception, is a disk step).

End with `report <baseline_kb>` saved to `~/.mac-cleanup/auto/<date>.md`, then one `osascript` notification: GB freed, GB free, and a flag when under 10 GB free. Put what this run may not do (unused apps, big files, emptying the Trash: give its size) in that report under `For Trevor`.

## Safety model

- **Cache purge** never touches `~/Documents`, `~/Desktop`, `~/Downloads`, `~/Developer`, `~/Pictures`, `~/Movies`, `.ssh`, `.gnupg`, Keychains, `~/Library/Messages` content (the one exception is `messages-media`: Trevor 2026-12-23 allowed deleting Messages photos and videos older than 30 days when disk is short), or any `*.photoslibrary`.
- **Asset sweep** moves to `~/.Trash` (files stay there only until the Trash is emptied, which the disk trigger does on its own). Matches ONLY Illustrator default-export names (`Asset`, `Asset 3`, `Asset 15@300x`); excludes `*.photoslibrary`, `~/Library`, keys, `node_modules`, `.git`, `*FINAL*`.
- **Audit changes nothing.** It reports and raises questions; the user decides.
- **Offload** keeps the file in iCloud and only evicts the local copy (re-downloads on demand).
- **Worktrees sweep** touches only `<repo>/.claude/worktrees/scrum-<id>` dirs, and the `scrum-<id>-base` worktree scrum creates beside each one, whose job is `done` or `aborted` on that repo's `scrum/board.json`, for repos in the scrum registry. Other stages, `scrum-*` dirs not on the board, non-`scrum-` dirs and anything outside `.claude/worktrees/` are never touched. Branches go via `git branch -d` only (never `-D`), so an unmerged branch is kept and named; the `-base` worktree has no branch to delete. A matching dir that `git worktree list` does not know (only `test-results` left, or a `.git` pointing at a pre-move repo path) is moved to `~/.Trash` instead of `git worktree remove`, which fails on it with "is not a working tree", and its line says so. A missing or malformed registry or board is skipped with a note, never read as "all stale".
- **Transcripts sweep** archives, never deletes: each `*.jsonl` under `~/.claude/projects` older than 10 days and older than the earliest time any registered project's next scrum digest reads from (30 days when board.py or the registry can't be read) is gzipped to `~/.claude/transcript-archive/<project>/<path>.gz`, verified byte for byte against the original, and only then is the original removed. Any error keeps the original. `memory/` folders are never touched. `transcripts restore <session id>` gunzips a chat back so `claude --resume` finds it. After archiving, `transcripts --apply` runs `transcripts ship`, which sends the archive to the shop Mac (`TRANSCRIPT_SHIP_SSH`, default `ssh shopmac`; `off` skips) as AES-256 encrypted bundles, records each file in `~/.claude/transcript-archive/shipped.tsv` (which records the KDF flags per bundle) and removes the local .gz only after the shop copy's sha256 matches; restore pulls a shipped session back first. Back up the key `~/.config/secrets/transcript-archive.env`: without it the shipped bundles cannot be read.

## Quick reference

| Command | What it does |
|---|---|
| `./trevskills-mac-cleanup.sh scan` | Report reclaimable cache space per category. No changes. |
| `./trevskills-mac-cleanup.sh clean [--apply]` | Dry-run (or apply) the safe cache set. |
| `./trevskills-mac-cleanup.sh clean system-caches --apply` | Aggressive: sweep remaining `~/Library/Caches`. |
| `./trevskills-mac-cleanup.sh assets scan` | List scoped `Asset` export files + size. |
| `./trevskills-mac-cleanup.sh assets trash --apply` | Move those to Trash. |
| `./trevskills-mac-cleanup.sh clean build-caches --apply` | Delete Next.js/Turbo `.next`/`.next-*` (e2e worker caches)/`.turbo` build caches under `~/Developer` (auto-rebuild). |
| `./trevskills-mac-cleanup.sh snapshots` | Thin Time Machine local snapshots (prompts for admin password — never stored). |
| `./trevskills-mac-cleanup.sh audit [security\|malware\|extensions\|systemdata\|space\|orphans\|unusedapps\|largefiles\|storage\|all]` | Read-only deep audit. `storage` = every disk-space check. |
| `./trevskills-mac-cleanup.sh audit space` | Biggest folders in home, Library, Application Support, Containers, /Applications, Homebrew, plus the temp folder's Jest and Node compile caches. |
| `./trevskills-mac-cleanup.sh audit orphans` | Data folders (≥100 MB) whose app is no longer installed, plus Chrome native-messaging hosts pointing at a missing app. Name-matching heuristic: verify before trashing. |
| `./trevskills-mac-cleanup.sh audit unusedapps` | Non-Apple apps not opened in 180+ days (`UNUSED_DAYS=` to change); `?` = macOS has no date, so check yourself (background apps like Karabiner show `?`). |
| `./trevskills-mac-cleanup.sh audit extensions` | Every Chrome extension per profile, with flags: free VPN/proxy, coupon/cashback, crypto wallet, AI/SEO page reader, access to every site. |
| Connected accounts (OAuth) audit | Chrome-driven walk of Spotify, Google, Facebook, Instagram and GitHub app grants. Run it with any security/malware check; see the section below. |
| `./trevskills-mac-cleanup.sh audit malware` | Deep sweep: crypto-verify persistence, hosts/cron/login-items/DYLD, network listeners, recent drops. |
| `./trevskills-mac-cleanup.sh report [baseline_kb]` | Full run report: GB freed, memory/uptime, and a personalized maintenance + restart + frequency plan. |
| `./trevskills-mac-cleanup.sh processes` | Read-only: uptime/swap, top CPU + memory, per-app aggregates, and a signature-based malware flag. |
| `./trevskills-mac-cleanup.sh processes quit [--apply]` | Quit ONLY safe background helpers (Adobe CC services); suggests user apps to close manually. |
| `./trevskills-mac-cleanup.sh processes reset [--apply]` | Reset stuck **Apple** helpers over threshold (BlastDoor, transcoder, media analysis…). They auto-relaunch. |
| `./trevskills-mac-cleanup.sh processes reset --self-check` | Verify the never-kill denylist still fires. Run after ANY edit to that list. |
| `./trevskills-mac-cleanup.sh offload evict "<path>"` | Free local copy of an iCloud-Drive file (stays in cloud). |
| `./trevskills-mac-cleanup.sh offload move "<path>" [--apply]` | Move a local file into iCloud Drive, then evict. |
| `./trevskills-mac-cleanup.sh worktrees [--apply]` | List (or remove) scrum worktrees of `done`/`aborted` board jobs (a dir git no longer lists goes to `~/.Trash`); deletes the `scrum/<id>` branch only if merged (`branch -d`). |
| `./trevskills-mac-cleanup.sh messages-media [--apply]` | List (or really delete, no Trash) photos/videos (heic heif jpg jpeg png gif webp tif tiff bmp mov mp4 m4v 3gp avi) in `~/Library/Messages/Attachments` older than `MESSAGES_MEDIA_DAYS` (default 30); prints file count and GB. Never other extensions or `chat.db*`; symlinks not followed. |
| `./trevskills-mac-cleanup.sh empty-trash [--apply]` | List (or permanently delete) everything in `~/.Trash`, the iCloud Drive Trash and your Trash on each external drive (`/Volumes/*/.Trashes/<uid>`), any age, with sizes, GB and the startup disk's free space; appends each removal to `~/.mac-cleanup/emptied.log`. |
| `./trevskills-mac-cleanup.sh transcripts [--apply]` | List (or gzip-archive to `~/.claude/transcript-archive`) Claude transcripts older than 10 days and than the earliest time any registered project's next digest reads from (30 days if board.py or the registry can't be read); verified before the original is removed. |
| `./trevskills-mac-cleanup.sh transcripts ship` / `transcripts fetch <YYYY-MM>` | Send archived transcripts to the shop Mac encrypted (key in `~/.config/secrets/transcript-archive.env`, index `shipped.tsv`), or bring that month's shipped sessions back into the archive folder. |
| `./trevskills-mac-cleanup.sh transcripts restore <session id>` | Gunzip that archived chat (main file and subagents) back under `~/.claude/projects` so `claude --resume` opens it; refuses to overwrite an existing file. |
| `./trevskills-mac-cleanup.sh tabs [--apply]` | List (or close) the Ghostty tabs of finished Claude chats in both accounts, and every Chrome tab but the front one and those an unfinished chat uses; keeps busy, open, recent, front and this chat's tabs. Never quits Ghostty or Chrome. |
| `./trevskills-mac-cleanup.sh archive "<src>" "<archive>" [months] [--apply]` | Move files in `<src>` not modified in `<months>` (default 6) into `<archive>` (a sibling folder), for offloading. |

`dev-caches` also clears the temp folder's Jest cache (`$TMPDIR/jest_dx`, one ~150 MB transform cache per scrum worktree, 14 GB on 2026-12-07) and Node/V8 compile caches (`node-compile-cache`, `v8-compile-cache-*`): regenerable, safe while jobs run.

Cache categories: `app-caches` `dev-caches` `adobe-caches` `messages-cache` `logs` `system-caches` `build-caches`. Default `clean` = the safe set (not `system-caches`/`build-caches`).

**NEVER store passwords.** The `snapshots` step uses `sudo` and must let macOS prompt for the password interactively every run. Do not hardcode a password anywhere in this skill — a plaintext admin password in a file is a full-system credential leak.

**Always** dry-run and show the list before any `--apply` — with one deliberate exception: **`assets` no longer needs approval** (Trevor's call, 2026-08-24). Still print the scanned list in the report so there's a record, but apply without waiting. So do the safe cache set, `build-caches`, `worktrees` and `transcripts` (Trevor 2026-12-14, step 2d): print each list in the report, then apply. Only `system-caches`, offload, archive, snapshots, app or app data removal and audit removals keep the dry-run-then-approve gate. `tabs` (step 2f) also applies without approval, and so does `empty-trash` when he asks (no dry run).

Note Desktop/Documents are usually iCloud-synced, and some folders (e.g. `~/Desktop/Mockups`) are **shared with clients** — trashing there propagates to collaborators as well as his other devices. He was shown this and opted in anyway; files land in `~/.Trash` and stay there only until the Trash is emptied, which the disk trigger does on its own. Say what was removed in the report; don't stop to ask.

## Deep audit (read-only)

`./trevskills-mac-cleanup.sh audit all` surfaces three things; act on nothing without the user:

1. **Security / malware** — SIP, Gatekeeper, XProtect version; LaunchAgents/Daemons (flags non-standard vendors); config profiles; third-party kernel/system extensions; known adware paths; browser extensions. `audit malware` goes deeper: it **cryptographically verifies** (`codesign --verify --strict`) every persistence binary — catching tampered/orphaned/missing targets a presence check misses — plus `/etc/hosts`, cron, login items, DYLD injection, non-loopback network listeners, and recently-dropped executables. **Known-benign noise to NOT alarm the user about:** Homebrew binaries and open-source DBs (Firebird, Postgres) are legitimately unsigned; Adobe bundles fail `--strict` on symlinks; Karabiner trips on xattr detritus; a plist pointing to a *missing* binary is almost always an uninstalled app's leftover, not malware. It's still a *persistence + integrity* review, not a threat-DB scan — for definitive certainty point the user to Objective-See KnockKnock or Malwarebytes.
2. **Questionable system data** — iOS backups, Xcode DerivedData/DeviceSupport/Archives, simulators, Docker, Containers/Group Containers, local snapshots split into Time Machine (thin with `sudo tmutil thinlocalsnapshots / 999999999999 4`) and `com.apple.os.update` ones (macOS manages them; thinning won't remove them), leftover installers. Sizes only; user chooses.
3. **Large files > 500 MB** (`LARGE_MB=1000 ... audit largefiles` to raise the bar) — real local files (already-evicted iCloud files are skipped), flagged as offload candidates.

Note: `code_sign_clone` folders of com.apple.* apps and Chrome under `/private/var/folders` show huge `du` sizes (373 GB on a 245 GB disk, 2026-11-22) but they are APFS clones sharing blocks with the apps, so they are not a space finding. Never report or remove them.

Note: `com.apple.MobileSMS` container + `~/Library/Messages` are Messages storage — they shrink via the Messages app's own "Keep Messages" setting, not this tool.

## Connected accounts (OAuth) audit

The Mac scans can't see this. Apps a user once signed into with Spotify, Google or Facebook keep their permissions on the provider's servers until removed, and they can act without anything running on the Mac. Example: a follow-to-download music tool keeps "manage who you follow" forever, so podcasts or artists show up followed without the user doing it. Whenever the user reports an account acting on its own, or asks for a security/malware check, run `audit extensions` and walk this list with the claude-in-chrome tools:

1. **Spotify** `https://www.spotify.com/account/apps/`: remove follow-gate, promo and contest tools, and anything the user doesn't recognise. Then offer **Sign out everywhere** (account overview).
2. **Google** `https://myaccount.google.com/connections?authuser=N` for every signed-in account (N = 0, 1, 2 …). Filter by **Access to**: apps with data access (Gmail, Drive, Calendar) matter. "Sign in with Google" only is low risk. Remove via the app → **Delete all** → **Confirm**.
3. **Facebook** `https://www.facebook.com/settings/?tab=applications`: only **Active** entries can still act; Expired ones can't. Remove → confirm in the dialog. Clicking the dialog's Remove by element ref can fail silently: click by coordinates from a screenshot, then reload and check the app is gone.
4. **Instagram** `https://www.instagram.com/accounts/manage_access/`.
5. **GitHub** `https://github.com/settings/applications` (Authorized OAuth Apps and GitHub Apps).
6. **Meta Accounts Center** → Password and security → **Where you're logged in**: look for locations or devices the user doesn't know, and for logins Meta flags as unrecognised.

Rules: list what you find first, then remove only what the user approves. Never sign in or enter a password; if a page wants one, hand it to the user. Extension removal stays manual, because automation can't open `chrome://extensions`: give the user the extension and profile names from `audit extensions`.

## Processes & slowness (running slow, high CPU/memory)

`./trevskills-mac-cleanup.sh processes` is read-only — it reports uptime, swap used, compressed RAM, top CPU + memory processes, per-app aggregate memory (Adobe/Chrome/etc.), and flags any running binary that lacks a valid Apple/Developer-ID signature (the malware check).

**Diagnose the cause before quitting anything — quitting apps is usually NOT the real fix:**
- **Uptime + swap is the #1 lever.** Many days of uptime with GBs of swap used and a full memory compressor means RAM has been churning to disk for weeks. **A restart clears all swap and the compressor instantly** — a far bigger win than quitting any single app. The report prints a RESTART RECOMMENDED banner when uptime ≥ 7 days, or swap ≥ 2 GB after at least 1 day up. Heavy swap within a day of a restart comes from what is running now, so the report says a restart will not help: close heavy apps or let running jobs finish.
- **Name the swap holder before advising a restart.** At 2 GB+ swap the report names the biggest memory holder from `top -o mem` (ps RSS hides compressed memory: on 2026-11-22 an orphaned next-server showed RSS 49 MB with a 23 GB footprint and held nearly all 20 GB of swap at 1 day uptime). It says whether the holder is an ORPHAN (its parent chain reaches launchd with no app or terminal above it) and puts STOP FIRST ahead of the restart advice: stop that process, then restart only if swap stays high. Live work is never a stop target: when the holder's cwd is in a `.claude/worktrees/scrum-*` worktree, a `claude` process is in its parent chain, or it started under 10 minutes ago, the report says it is live work (let it finish) and gives no ORPHAN label or STOP FIRST line (on 2026-11-24 it told Trevor to kill a 7-second-old scrum `tsc`). When the holder is the `com.apple.Virtualization.VirtualMachine` process, the report reads its open files (`lsof -p`) to name the app (Docker Desktop, UTM, Claude desktop); if `deep-audit.sh usedby` marks that app `USED BY` scrum or a skill, the report gives no STOP FIRST line and says to restart that app when idle (on 2026-12-04 it told Trevor to kill Docker's VM, which held the scrum dev databases).
- **Dual heavy apps.** Illustrator + Photoshop open at once (plus Adobe's login-launched background services) is a legitimate multi-GB load. That's expected, not a leak.

**Resetting stuck Apple helpers (`processes reset`) — run this every cleanup:**

Different from `quit`. These are launchd/XPC services that **relaunch themselves within seconds**, so killing one is a *reset*, not a quit — no user data, nothing stays dead. They're the usual cause of "one process pegged at 100% CPU for hours": they retry a bad input (a huge attachment, an undecodable message, a stuck photo analysis) forever, and the retry loop survives everything except a fresh process. A reboot fixes it — but so does this, without closing your work.

Covered: `MessagesBlastDoorService`, `IMTranscoderAgent`, `identityservicesd`, `mediaanalysisd`, `photoanalysisd`, `cloudd`, `contactsd`, `suggestd`, `spotlightknowledged`.

Only processes **over threshold** are reset (default CPU ≥ 20% or RSS ≥ 500 MB; override with `RESET_CPU_PCT=` / `RESET_RSS_MB=`). Healthy idle daemons are left alone — killing those just churns and re-warms caches for nothing.

> **⚠️ The never-kill denylist is the critical part of this feature.** `WindowServer` normally sits at 20–35% CPU (window compositing, external displays) and **will** trip any CPU threshold. Killing it force-logs the user out and loses every unsaved document. `launchd` panics the kernel; `loginwindow`/`securityd`/`opendirectoryd` end the session. The denylist is tested **before** the threshold check, never after. After editing `NEVER_RESET_RE` or `RESET_PROCS`, run `processes reset --self-check` — if it fails, do NOT run `--apply`.

**Quitting — safe by default:**
- `processes quit` (dry-run) → `--apply` quits ONLY background helpers that hold no user data (Creative Cloud UI/CCX/CCLibrary/Adobe Desktop Service) and relaunch automatically. Frees a few hundred MB.
- It **never** auto-quits Illustrator, Photoshop, editors, terminals, or browsers — unsaved work / open tabs (step 2f closes finished chat tabs, never the apps; it closes spare Chrome tabs too). Those are printed as manual `osascript ... to quit` suggestions the user runs if they choose.
- **Malware flag:** investigate any `>>> UNSIGNED/UNKNOWN` line after ruling out the legitimately unsigned tools named under Deep audit (Homebrew binaries, open-source databases); for a true scan, point to Objective-See KnockKnock or Malwarebytes.
- Implementation note: the signature check captures `codesign` output to a variable and matches with `case` — piping into `grep -q` races under `set -o pipefail` (grep's early exit SIGPIPEs codesign → false "unsigned" flags).

## iCloud offload (free local space, keep the file)

- File already in Desktop/Documents/iCloud Drive → `offload evict "<path>"` tries to release the local copy; iCloud keeps it.
- Local file elsewhere → `offload move "<path>"` (dry-run) → `--apply` moves it into `iCloud Drive/Offloaded/`.
- Stale-folder archiving → `archive "<src>" "<archive>" 6 --apply` moves files not touched in 6 months into a sibling archive folder.

**Limitation: on modern macOS, offload is a two-step operation that Finder finishes:**
Files with a "Keep Downloaded" pin carry the protected xattr `com.apple.fileprovider.pinned#PX`. Under the FileProvider system (Sonoma+), that pin can ONLY be cleared in Finder — `brctl evict` is a legacy no-op, `fileproviderctl` has no evict verb, and `xattr -d` can't remove a `#PX` attribute. So the CLI reliably **moves** files but cannot **offload** pinned ones. After `archive --apply` (or `offload`), tell the user to finish in Finder:

> **Right-click the archive/target folder → "Remove Download."**

That clears the pin, offloads everything in one shot, frees the local space, and keeps the files in iCloud (they re-download on open). Verify with `stat -f%b <file>` → `0` blocks means offloaded. Note: a pin is folder-recursive, so an archive folder must be a SIBLING of the pinned source, never a child.

## Messages (not automated — pointer only)

Trimming old messages is done by the user in **Messages → Settings → General → Keep Messages** (30 Days / 1 Year / Forever). With Messages-in-iCloud ON, that deletion syncs to all devices. This tool deliberately does **not** touch Messages content, with one exception: `messages-media` deletes photos and videos older than 30 days from `~/Library/Messages/Attachments` when free disk is under 10 GB (Trevor, 2026-12-23: old Messages media may go when disk is short). Texts and `chat.db` stay. Otherwise only the regenerable `messages-cache` category clears the local cache.

## Contacts: new iPhone contacts not showing on the Mac (hard-won lessons)

**Root cause is usually disk pressure.** When the startup disk fills up, CloudKit (which syncs Contacts + Messages) wedges — and it STAYS wedged after you free space. Symptom: new contacts exist on iCloud.com/iPhone but never reach the Mac, and Messages shows raw numbers instead of names for those people (Messages reads the Mac's local Contacts — if the contact isn't there, no name).

**Diagnose before touching anything:**
1. Search the Mac's contact DB for the number:
   `sqlite3 -readonly ~/Library/Application\ Support/AddressBook/Sources/*/AddressBook-v22.abcddb "SELECT ZFULLNUMBER FROM ZABCDPHONENUMBER WHERE REPLACE(REPLACE(REPLACE(REPLACE(ZFULLNUMBER,' ',''),'(',''),')',''),'-','') LIKE '%<digits>%';"`
2. Check **iCloud.com/contacts** for the same person. If it's there but not on the Mac → Mac sync is wedged.

**Escalation ladder — try cheap fixes, STOP before the expensive ones:**
1. Toggle Contacts OFF (Keep on My Mac) → wait 15s → ON, in System Settings → iCloud → See All.
2. Daemon kick: `killall contactsd cloudd` (restarts sync — safe).

**Stop here unless the user agrees to go further.** Each step below cost about an hour without fixing a genuinely wedged sync:
- **Removing `~/Library/Application Support/AddressBook`** to "force re-download" — the re-download STALLS partway (e.g. 203 of 1800) when CloudKit is wedged, leaving contacts missing. If you ever do this, **back up first** (`cp -R` the dir) and **export a vCard** (below).
- **Full iCloud sign-out/in** — also stalls partway AND, if Desktop & Documents Folders sync is on, **empties the local Desktop** (files stay safe in iCloud; a new empty Desktop is created — reassure, don't panic; sign back in to restore). Not worth it.

**When the sync stalls partway even after the above, it's a server-side CloudKit fault — only Apple can fix it.** Tell the user to call Apple Support: *"iCloud Contacts sync stalls at a partial download on my Mac, persists after sign-out/in; please reset my CloudKit Contacts zone."* Meanwhile, the reliable per-contact workaround is **AirDrop the contact card from phone → Mac** (bypasses sync entirely).

**Always make a safety copy before any destructive contacts step** — export all contacts to a portable vCard from the backup DB (names + phones + emails), so nothing is ever truly lost.

## Common mistakes

- `--apply` without printing the dry-run list in the report first. Don't (`empty-trash` on his ask is the exception). Asking Trevor to approve the safe set, build caches, worktrees or transcripts is also a mistake: apply them (step 2d); ask only for `system-caches`, apps, offload, snapshots and audit removals.
- Blanket `*asset*` matching — catches Photos internals and `*FINAL*` files. Use the scoped `assets` command.
- Treating the audit as a malware *scanner* — it reviews persistence points; recommend a real scanner for certainty.
- Deleting Messages expecting local-only effect while Messages-in-iCloud is ON. It syncs everywhere.
