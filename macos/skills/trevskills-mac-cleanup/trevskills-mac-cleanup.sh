#!/usr/bin/env bash
#
# trevskills-mac-cleanup.sh — safe, dry-run-first disk reclamation for macOS
#
# Design rules:
#   * DRY-RUN BY DEFAULT. Nothing is deleted unless --apply is passed.
#   * Only regenerable caches/logs are ever removed. Never user documents,
#     never message CONTENT (sole exception: the messages-media sweep), never keys/credentials.
#     empty-trash also removes user files: whatever is already in the Trash.
#   * PROTECTED_ROOTS are refused even if a category path resolves into them.
#   * Destructive user-file operations (ASSET files) go to the Trash, never rm. They stay
#     there only until the Trash is emptied, which the disk trigger does on its own
#     (empty-trash, the one command that deletes what is in the Trash).
#
# Usage:
#   trevskills-mac-cleanup.sh scan                 # report reclaimable space by category (no changes)
#   trevskills-mac-cleanup.sh clean [cats...]      # dry-run of a clean (default cats = safe set)
#   trevskills-mac-cleanup.sh clean [cats...] --apply
#   trevskills-mac-cleanup.sh assets scan [dirs...]        # list scoped "Asset" export files
#   trevskills-mac-cleanup.sh assets trash [dirs...] --apply  # move them to Trash
#   trevskills-mac-cleanup.sh junk scan|trash [dirs...] [--apply]  # installers, partial downloads,
#                                       # unzipped zips, same-folder duplicates
#   trevskills-mac-cleanup.sh processes            # read-only: uptime/swap, top CPU+mem, malware flag
#   trevskills-mac-cleanup.sh processes quit [--apply]  # quit safe background helpers only
#   trevskills-mac-cleanup.sh processes reset [--apply] # reset stuck Apple helpers (auto-relaunch)
#   trevskills-mac-cleanup.sh report [baseline_free_kb] # GB freed + memory + maintenance plan
#   trevskills-mac-cleanup.sh worktrees [--apply]  # remove scrum worktrees of done/aborted jobs
#   trevskills-mac-cleanup.sh messages-media [--apply] # delete photos/videos in ~/Library/Messages/Attachments older than MESSAGES_MEDIA_DAYS (default 30); real delete, no Trash
#   trevskills-mac-cleanup.sh empty-trash [--apply] # PERMANENTLY delete everything in ~/.Trash, the iCloud Drive Trash and external drives' Trash, any age
#   trevskills-mac-cleanup.sh transcripts [--apply] # gzip-archive Claude transcripts older than 10 days and every digest's window; transcripts restore <session id> puts one back
#   trevskills-mac-cleanup.sh transcripts ship     # send archived transcripts to the shop Mac (encrypted) and index them; --apply runs it after archiving
#   trevskills-mac-cleanup.sh transcripts fetch <YYYY-MM> # bring that month's shipped sessions back into the archive
#   trevskills-mac-cleanup.sh tabs [--apply]       # close finished Ghostty chat tabs and spare Chrome tabs (tabs.py)
#
# Categories: app-caches dev-caches adobe-caches messages-cache logs system-caches
# "safe set" (default) = app-caches dev-caches adobe-caches messages-cache logs

set -uo pipefail

APPLY=0
HOME_DIR="${HOME}"
TRASH="${HOME_DIR}/.Trash"

# --- Paths that must NEVER be deleted from, no matter what ------------------
PROTECTED_ROOTS=(
  "${HOME_DIR}/Documents"
  "${HOME_DIR}/Desktop"
  "${HOME_DIR}/Downloads"
  "${HOME_DIR}/Developer"
  "${HOME_DIR}/Pictures"
  "${HOME_DIR}/Movies"
  "${HOME_DIR}/.ssh"
  "${HOME_DIR}/.gnupg"
  "${HOME_DIR}/Library/Keychains"
  "${HOME_DIR}/Library/Messages/Attachments"   # message CONTENT — never auto-touch
  "${HOME_DIR}/Library/Messages/chat.db"
)

human() { du -sh "$1" 2>/dev/null | awk '{print $1}'; }

is_protected() {
  local target; target="$(cd "$(dirname "$1")" 2>/dev/null && pwd)/$(basename "$1")" || target="$1"
  case "$target" in
    *.photoslibrary|*.photoslibrary/*) return 0 ;;
  esac
  local p
  for p in "${PROTECTED_ROOTS[@]}"; do
    [[ "$target" == "$p" || "$target" == "$p"/* ]] && return 0
  done
  return 1
}

# Narrower guard for the ASSET flow: it INTENTIONALLY works in Desktop/Downloads,
# so it only refuses genuinely dangerous locations (libraries, keys, app internals).
is_protected_asset() {
  local target; target="$(cd "$(dirname "$1")" 2>/dev/null && pwd)/$(basename "$1")" || target="$1"
  case "$target" in
    *.photoslibrary/*|*/Library/*|"${HOME_DIR}/.ssh/"*|"${HOME_DIR}/.gnupg/"*|*/node_modules/*|*/.git/*|*FINAL*) return 0 ;;
  esac
  return 1
}

# Delete the CONTENTS of a directory (not the dir itself), with all guards.
purge_dir() {
  local dir="$1"
  [[ -e "$dir" ]] || return 0
  if is_protected "$dir"; then
    printf '   [SKIP protected] %s\n' "$dir"; return 0
  fi
  local sz; sz="$(human "$dir")"
  if [[ "$APPLY" == "1" ]]; then
    ( shopt -s dotglob nullglob; rm -rf -- "$dir"/* ) 2>/dev/null
    printf '   [freed ~%s] %s\n' "${sz:-0}" "$dir"
  else
    printf '   [would free ~%s] %s\n' "${sz:-0}" "$dir"
  fi
}

run_cmd() { # for tool-native cleaners (npm/brew/pnpm)
  local desc="$1"; shift
  if [[ "$APPLY" == "1" ]]; then
    printf '   [running] %s\n' "$desc"; "$@" >/dev/null 2>&1
  else
    printf '   [would run] %s\n' "$desc"
  fi
}

cat_app_caches() {
  echo "== app-caches =="
  purge_dir "${HOME_DIR}/Library/Caches/com.spotify.client"
  purge_dir "${HOME_DIR}/Library/Caches/Google"
  purge_dir "${HOME_DIR}/Library/Application Support/Spotify/PersistentCache"
  for app in Code Cursor "Google/Chrome" Slack discord "com.microsoft.teams2"; do
    for sub in Cache CachedData CachedExtensionVSIXs "Code Cache" GPUCache "Service Worker/CacheStorage"; do
      purge_dir "${HOME_DIR}/Library/Application Support/${app}/${sub}"
    done
  done
  purge_dir "${HOME_DIR}/Library/Application Support/zoom.us/AutoUpdater"
}

cat_dev_caches() {
  echo "== dev-caches =="
  purge_dir "${HOME_DIR}/Library/Caches/node-gyp"
  purge_dir "${HOME_DIR}/Library/Caches/next-swc"
  purge_dir "${HOME_DIR}/Library/Caches/typescript"
  purge_dir "${HOME_DIR}/Library/Caches/Homebrew"
  purge_dir "${HOME_DIR}/Library/Developer/Xcode/DerivedData"
  purge_dir "${HOME_DIR}/.npm/_logs"
  purge_dir "${HOME_DIR}/.npm/_npx"
  # Test/compile caches in the per-user temp folder: Jest (one transform cache per scrum worktree, so it
  # grows with every job) and Node/V8 compile caches. Regenerable; a running job may rewrite a file
  # mid-delete ("Directory not empty"), which purge_dir ignores.
  local tmp="${TMPDIR:-/tmp}" d
  tmp="${tmp%/}"
  purge_dir "${tmp}/jest_dx"
  purge_dir "${tmp}/node-compile-cache"
  for d in "${tmp}"/v8-compile-cache-*; do purge_dir "$d"; done
  command -v npm  >/dev/null && run_cmd "npm cache clean --force" npm cache clean --force
  command -v brew >/dev/null && run_cmd "brew cleanup --prune=all" brew cleanup --prune=all
  command -v pnpm >/dev/null && run_cmd "pnpm store prune" pnpm store prune
  command -v pip3 >/dev/null && run_cmd "pip3 cache purge" pip3 cache purge
  command -v uv >/dev/null && run_cmd "uv cache prune" uv cache prune
}

cat_adobe_caches() {
  echo "== adobe-caches (user-level, no sudo) =="
  purge_dir "${HOME_DIR}/Library/Caches/Adobe"
  purge_dir "${HOME_DIR}/Library/Caches/com.adobe.illustrator"
  purge_dir "${HOME_DIR}/Library/Caches/com.adobe.Photoshop"
  purge_dir "${HOME_DIR}/Library/Application Support/Adobe/Common/Media Cache"
  purge_dir "${HOME_DIR}/Library/Application Support/Adobe/Common/Media Cache Files"
  purge_dir "${HOME_DIR}/Library/Application Support/Adobe/Common/Peak Files"
}

cat_messages_cache() {
  echo "== messages-cache (regenerable caches only — NOT attachments/chat.db) =="
  purge_dir "${HOME_DIR}/Library/Messages/Caches"
}

cat_logs() {
  echo "== logs =="
  purge_dir "${HOME_DIR}/Library/Logs"
}

cat_system_caches() {
  echo "== system-caches (aggressive: sweeps remaining ~/Library/Caches) =="
  local d
  for d in "${HOME_DIR}"/Library/Caches/*; do
    [[ -d "$d" ]] || continue
    case "$(basename "$d")" in
      CloudKit|com.apple.containermanagerd) printf '   [SKIP sensitive] %s\n' "$d"; continue ;;
    esac
    purge_dir "$d"
  done
}

# Succeeds when $1 sits inside <repo>/.claude/worktrees/scrum-<id>[-base] and that repo's scrum/board.json
# does not show job <id> as done or aborted (a missing or unreadable board counts as live: never read as stale).
live_job_worktree() {
  python3 - "$1" <<'PY'
import json, re, sys
m = re.match(r"(.*)/\.claude/worktrees/scrum-([^/]+?)(-base)?(?:/|$)", sys.argv[1])
if not m:
    sys.exit(1)
repo, jid = m.group(1), m.group(2)
try:
    with open(repo + "/scrum/board.json") as f:
        jobs = json.load(f)["jobs"]
    stage = next((j.get("stage") for j in jobs if isinstance(j, dict) and j.get("id") == jid), None)
except (OSError, ValueError, KeyError, TypeError):
    sys.exit(0)
sys.exit(1 if stage in ("done", "aborted") else 0)
PY
}

cat_build_caches() {
  echo "== build-caches (Next.js/Turbo .next, .next-* & .turbo — auto-rebuild, break nothing) =="
  # These live under ~/Developer (a protected root), so purge_dir would skip them.
  # They are known-safe regenerable build output, so delete the dir directly.
  local d sz
  while IFS= read -r d; do
    sz="$(human "$d")"
    # A live scrum e2e or dev server writes here: keep a dir a process has open, and the dirs of a
    # scrum worktree whose job is not done or aborted (an e2e between file writes holds nothing open).
    if [[ -n "$(lsof -t +D "$d" 2>/dev/null)" ]]; then printf '   [in use, kept] %s\n' "$d"; continue; fi
    if live_job_worktree "$d"; then printf '   [live job, kept] %s\n' "$d"; continue; fi
    if [[ "$APPLY" == "1" ]]; then rm -rf "$d" && printf '   [freed ~%s] %s\n' "${sz:-0}" "$d"
    else printf '   [would free ~%s] %s\n' "${sz:-0}" "$d"; fi
  done < <(find "${HOME_DIR}/Developer" -type d \( -name ".next" -o -name ".next-*" -o -name ".turbo" \) -prune 2>/dev/null)
}

do_scan() {
  echo "===== DISK BEFORE ====="; df -h / /System/Volumes/Data 2>/dev/null | sed 's/^/   /'
  echo; echo "===== RECLAIMABLE BY CATEGORY (nothing deleted) ====="
  APPLY=0
  cat_app_caches; cat_dev_caches; cat_adobe_caches; cat_messages_cache; cat_logs; cat_system_caches
  echo; echo "Run:  trevskills-mac-cleanup.sh clean            (dry-run of safe set)"
  echo "Then: trevskills-mac-cleanup.sh clean --apply   (actually clean)"
}

do_clean() {
  local cats=()
  for a in "$@"; do [[ "$a" == "--apply" ]] && APPLY=1 || cats+=("$a"); done
  [[ ${#cats[@]} -eq 0 ]] && cats=(app-caches dev-caches adobe-caches messages-cache logs)
  [[ "$APPLY" == "1" ]] && echo ">>> APPLY MODE — deleting" || echo ">>> DRY RUN — nothing will be deleted (add --apply)"
  echo "Categories: ${cats[*]}"; echo
  for c in "${cats[@]}"; do
    case "$c" in
      app-caches) cat_app_caches ;;
      dev-caches) cat_dev_caches ;;
      adobe-caches) cat_adobe_caches ;;
      messages-cache) cat_messages_cache ;;
      logs) cat_logs ;;
      system-caches) cat_system_caches ;;
      build-caches) cat_build_caches ;;
      *) echo "   [unknown category] $c" ;;
    esac
  done
  [[ "$APPLY" == "1" ]] && { echo; echo "===== DISK AFTER ====="; df -h /System/Volumes/Data 2>/dev/null | sed 's/^/   /'; }
}

# --- ASSET file handling (scoped Illustrator artboard exports) --------------
# Match ONLY basenames like: Asset, Asset 3, Asset 15@300x, Asset 5@4x
# (case-insensitive "asset"), with design/image extensions. This deliberately
# EXCLUDES files like "brand assets_FINAL_DIGITAL.ai" (basename isn't "Asset N")
# and .plist/.plj Photos-library internals.
asset_find() {
  local dirs=("$@")
  [[ ${#dirs[@]} -eq 0 ]] && dirs=("${HOME_DIR}/Desktop" "${HOME_DIR}/Downloads")
  # macOS/BSD find: -E enables extended regex (must precede the paths).
  # Basename must be "Asset" plus, in order, any of:
  #   " N"      artboard number          Asset 3.svg
  #   "-NNN"    Export-for-Screens scale/quality suffix   Asset 4-100.jpg
  #   "@Nx"     retina scale             Asset 15@300x.png
  #   " (N)"    duplicate-download marker  Asset 2 (1).svg
  # Anchoring to "Asset" at the START of the basename is what keeps this from
  # eating real work like "brand assets_FINAL_DIGITAL.ai".
  find -E "${dirs[@]}" \
    -type d \( -name '*.photoslibrary' -o -name node_modules -o -name .git \) -prune -o \
    -type f -iregex '.*/[Aa]sset( [0-9]+)?(-[0-9]+)?(@[0-9]+[a-z]?)?( \([0-9]+\))?\.(ai|eps|psd|pdf|svg|png|jpg|jpeg|tif|tiff)' -print 2>/dev/null
}

# --- JUNK: re-downloadable / redundant user files -------------------------
# Skips app data (dot-dirs), ~/Library, ~/Developer (repos), app bundles, Photos.
JUNK_PRUNE=( \( -name '.*' -o -path "${HOME_DIR}/Library" -o -path "${HOME_DIR}/Developer" -o -name '*.photoslibrary' -o -name '*.app' -o -name node_modules \) -prune -o )

# Exact duplicates ≥1 MB as "same|cross<TAB>keeper<TAB>dupe". Keeper = shortest
# path, so "x.pdf" beats "x (1).pdf" / "x-1.pdf". Cloud-only files are skipped:
# hashing one would download it. Sizes first, so only size-collisions get hashed.
dupe_pairs() {
  local dirs=("$@"); [[ ${#dirs[@]} -eq 0 ]] && dirs=("${HOME_DIR}")
  find "${dirs[@]}" "${JUNK_PRUNE[@]}" -type f -size +1M -print0 2>/dev/null \
    | xargs -0 stat -f '%z%t%b%t%N' 2>/dev/null \
    | awk -F'\t' '$2>0 {n[$1]++; z[NR]=$1; f[NR]=$3} END{for(i=1;i<=NR;i++) if(n[z[i]]>1) printf "%s%c", f[i], 0}' \
    | xargs -0 shasum 2>/dev/null \
    | awk '{h=substr($0,1,40); f=substr($0,43); print h "\t" length(f) "\t" f}' | sort -t$'\t' -k1,1 -k2,2n \
    | awk -F'\t' 'h!=$1{h=$1; keep=$3; kd=keep; sub(/\/[^\/]*$/,"",kd); next}
                  {d=$3; sub(/\/[^\/]*$/,"",d); print (d==kd?"same":"cross") "\t" keep "\t" $3}'
}

# Auto-trash set: installers, partial downloads, a .zip whose unzipped folder
# sits beside it, and duplicates that share a folder with their keeper.
# Cross-folder dupes are NOT here — an .ai can link a placed image by path.
junk_find() {
  find "${@:-$HOME_DIR}" "${JUNK_PRUNE[@]}" -type f \( -iname '*.dmg' -o -iname '*.pkg' -o -iname '*.mpkg' \
    -o -iname '*.iso' -o -iname '*.xip' -o -iname '*.crdownload' -o -iname '*.part' -o -iname '*.zip' \) -print 2>/dev/null \
    | while IFS= read -r f; do
        is_dataless "$f" && continue  # cloud-only: trashing frees nothing, just syncs a removal
        case "$f" in *.[zZ][iI][pP]) [[ -d "${f%.*}" ]] && echo "$f" ;; *) echo "$f" ;; esac
      done
  dupe_pairs "$@" | awk -F'\t' '$1=="same"{print $3}'
}

# Report-only: same file in two different folders. User decides.
dupes_cross() {
  echo; echo "===== CROSS-FOLDER DUPLICATES (listed only — never auto-trashed) ====="
  dupe_pairs "$@" | awk -F'\t' '$1=="cross"{n++; print "   keep: " $2 "\n   dupe: " $3 "\n"} END{if(!n) print "   none"}'
}

# assets_scan/assets_trash run against $FIND_FN (asset_find or junk_find).
FIND_FN=asset_find; LABEL="SCOPED 'Asset' EXPORT"

# Format bytes. Used for BOTH per-file and total so they can never disagree.
human_bytes() { awk -v s="${1:-0}" 'BEGIN{u="B"; if(s>1073741824){s/=1073741824;u="G"}else if(s>1048576){s/=1048576;u="M"}else if(s>1024){s/=1024;u="K"}; printf "%.1f%s", s, u}'; }

# Dataless (evicted) iCloud file? `du` reports 0 blocks for these because the
# bytes live in the cloud, not on disk — st_size is still the true size.
is_dataless() { [[ "$(stat -f%b "$1" 2>/dev/null || echo 1)" -eq 0 ]]; }

assets_scan() {
  echo "===== ${LABEL} FILES (no changes) ====="
  local total=0 cloud=0 n=0 f sz tag
  while IFS= read -r f; do
    is_protected_asset "$f" && { printf '   [SKIP protected] %s\n' "$f"; continue; }
    # ALWAYS size with stat (logical bytes), never `du` (allocated blocks):
    # every evicted iCloud file reports 0B under du, which made whole folders
    # of real exports look like they were worth nothing to reclaim.
    sz=$(stat -f%z "$f" 2>/dev/null || echo 0); total=$((total+sz)); n=$((n+1))
    tag=""; if is_dataless "$f"; then tag="  [cloud-only]"; cloud=$((cloud+1)); fi
    printf '   %8s  %s%s\n' "$(human_bytes "$sz")" "$f" "$tag"
  done < <("$FIND_FN" "$@")
  echo; printf '   %d files, ~%s total\n' "$n" "$(human_bytes "$total")"
  if [[ "$cloud" -gt 0 ]]; then
    printf '   %d of them are [cloud-only] — trashing frees NO local disk space,\n' "$cloud"
    echo   '   it only removes the files (and syncs that removal to your other devices).'
  fi
}

assets_trash() {
  local apply=0 dirs=()
  for a in "$@"; do [[ "$a" == "--apply" ]] && apply=1 || dirs+=("$a"); done
  mkdir -p "$TRASH"
  echo "===== MOVE ${LABEL} FILES TO TRASH ====="
  [[ "$apply" == "1" ]] && echo ">>> APPLY — moving to $TRASH" || echo ">>> DRY RUN — add --apply to move"
  local f base dest
  while IFS= read -r f; do
    is_protected_asset "$f" && continue
    base="$(basename "$f")"; dest="${TRASH}/${base}"
    while [[ -e "$dest" ]]; do dest="${TRASH}/$(basename "${base%.*}")-dup.${base##*.}"; base="$(basename "$dest")"; done
    if [[ "$apply" == "1" ]]; then mv -- "$f" "$dest" && printf '   [trashed] %s\n' "$f"
    else printf '   [would trash] %s\n' "$f"; fi
  done < <("$FIND_FN" ${dirs[@]+"${dirs[@]}"})
}

# --- iCloud offload: free local space, keep file in the cloud --------------
ICLOUD_ROOT="${HOME_DIR}/Library/Mobile Documents/com~apple~CloudDocs"
in_icloud() { case "$1" in "${ICLOUD_ROOT}"/*|"${HOME_DIR}/Desktop/"*|"${HOME_DIR}/Documents/"*) return 0;; *) return 1;; esac; }

offload_evict() { # remove local copy of an already-in-iCloud file (non-destructive: stays in cloud)
  local p="$1"
  [[ -e "$p" ]] || { echo "not found: $p"; return 1; }
  if ! in_icloud "$p"; then
    echo "NOT in an iCloud-synced folder (Desktop/Documents/iCloud Drive): $p"
    echo "  -> use 'offload move' to relocate it into iCloud Drive first."; return 1
  fi
  echo "Evicting local copy (file remains in iCloud, re-downloads on demand):"
  echo "  $p  ($(du -h "$p" 2>/dev/null | awk '{print $1}') local)"
  brctl evict "$p" 2>/dev/null
  if [[ "$(stat -f%b "$p" 2>/dev/null || echo 1)" == "0" ]]; then
    echo "  done — local copy freed (still in iCloud)."
  else
    echo "  CLI evict didn't take — this file is pinned 'Keep Downloaded'."
    echo "  FINISH IN FINDER: right-click the file -> \"Remove Download\" (no CLI equivalent under FileProvider)."
  fi
}

offload_move() { # move a LOCAL file into iCloud Drive, then evict local copy
  local apply=0 p="" dest_sub="Offloaded"
  for a in "$@"; do case "$a" in --apply) apply=1;; *) [[ -z "$p" ]] && p="$a" || dest_sub="$a";; esac; done
  [[ -e "$p" ]] || { echo "not found: $p"; return 1; }
  local dest_dir="${ICLOUD_ROOT}/${dest_sub}" dest="${ICLOUD_ROOT}/${dest_sub}/$(basename "$p")"
  echo "Plan: move into iCloud Drive, then free local copy"
  echo "  from: $p  ($(du -h "$p" 2>/dev/null | awk '{print $1}'))"
  echo "  to:   $dest"
  if [[ "$apply" != "1" ]]; then echo ">>> DRY RUN — add --apply to do it"; return 0; fi
  if mkdir -p "$dest_dir" && mv -- "$p" "$dest"; then
    echo "  moved into iCloud Drive."
    brctl evict "$dest" 2>/dev/null
    if [[ "$(stat -f%b "$dest" 2>/dev/null || echo 1)" == "0" ]]; then echo "  local copy freed (kept in iCloud)."
    else echo "  FINISH IN FINDER: right-click the file -> \"Remove Download\" to free the local copy."; fi
  else echo "  move failed."; fi
}

# --- archive-offload: move stale files to an archive folder, then evict ----
# Files in SRC not modified in the last <months> are moved (preserving subpaths)
# into ARCHIVE, then their local copies are evicted (they stay in iCloud).
# ARCHIVE must be a SIBLING of SRC (not inside it) and not "Keep Downloaded".
archive_offload() {
  local src="" arch="" months=6 apply=0 a
  for a in "$@"; do
    case "$a" in
      --apply) apply=1 ;;
      [0-9]*)  months="$a" ;;
      *) if [[ -z "$src" ]]; then src="$a"; elif [[ -z "$arch" ]]; then arch="$a"; fi ;;
    esac
  done
  [[ -d "$src" ]]  || { echo "source folder not found: $src"; return 1; }
  [[ -n "$arch" ]] || { echo "need an archive folder path"; return 1; }
  case "$arch" in "$src"|"$src"/*) echo "archive must be a SIBLING, not inside the source"; return 1;; esac

  local ref cutoff; cutoff="$(date -v-"${months}"m +%Y%m%d0000 2>/dev/null)"
  [[ -n "$cutoff" ]] || { echo "bad months value"; return 1; }
  ref="$(mktemp)"; touch -t "$cutoff" "$ref"

  echo ">>> archive-offload: files in '$src' older than ${months} months (before $(date -v-"${months}"m +%Y-%m-%d))"
  [[ "$apply" == "1" ]] && echo ">>> APPLY — moving to '$arch' + evicting" || echo ">>> DRY RUN — add --apply to do it"
  local n=0 offloadable=0 f rel dest blocks
  while IFS= read -r f; do
    rel="${f#"$src"/}"; dest="${arch}/${rel}"
    blocks="$(stat -f%b "$f" 2>/dev/null || echo 0)"; offloadable=$((offloadable + blocks*512)); n=$((n+1))
    if [[ "$apply" == "1" ]]; then
      mkdir -p "$(dirname "$dest")" && mv -- "$f" "$dest"
      printf '   moved  %6s  %s\n' "$(du -h "$dest" 2>/dev/null | awk '{print $1}')" "$rel"
    else
      printf '   would move  %6s  %s\n' "$(du -h "$f" 2>/dev/null | awk '{print $1}')" "$rel"
    fi
  done < <(find "$src" -type f ! -newer "$ref" ! -name '.DS_Store' 2>/dev/null)
  rm -f "$ref"
  echo "   $n file(s), ~$(echo "$offloadable" | awk '{printf "%.2f GB", $1/1073741824}') of local space to reclaim."
  if [[ "$apply" == "1" ]]; then
    echo
    echo "   NOTE: files are moved but still local. macOS only offloads iCloud files"
    echo "   that carry a 'Keep Downloaded' pin via Finder (no CLI equivalent exists)."
    echo "   FINISH IN FINDER:  right-click '$arch'  ->  \"Remove Download\""
    echo "   That clears the pin, offloads all $n files, frees the space, keeps them in iCloud."
  fi
}

# --- processes: analyze what's running, flag anything unsigned, quit bloat ----
# Read-only report by default. `processes quit --apply` quits ONLY background
# helpers that never hold user data (Adobe CC services, updaters). It NEVER
# quits apps that may have unsaved work or open state (Illustrator, Photoshop,
# editors, terminals, browsers) — those are listed as manual suggestions only.

# Background helpers safe to quit — no user data, relaunch at login / next use.
SAFE_QUIT_PROCS=(
  "Creative Cloud UI Helper"
  "Creative Cloud Content Manager.node"
  "Creative Cloud Libraries Synchronizer"
  "Adobe Desktop Service"
  "AdobeIPCBroker"
  "CCLibrary"
  "CCXProcess"
)
# User-facing apps we only SUGGEST quitting (may hold tabs/music/state).
SUGGEST_QUIT_APPS=("Spotify" "App Store" "Google Chrome" "Microsoft Teams" "zoom.us" "Slack")

# --- reset: Apple system helpers that RELAUNCH themselves ---------------------
# Distinct from SAFE_QUIT_PROCS (third-party helpers that stay dead until login).
# These are launchd/XPC services: killing one is a RESET, not a quit — macOS
# restarts it within seconds, on demand. They hold no user data. They are the
# usual suspects for "spinning at 100% CPU forever" because they retry a bad
# input (a huge attachment, an undecodable message, a stuck photo analysis)
# indefinitely, and such a retry loop survives everything except a fresh process.
RESET_PROCS=(
  "MessagesBlastDoorService"   # sandboxed message parser — top offender
  "IMTranscoderAgent"          # attachment/video transcode for Messages
  "identityservicesd"          # IDS (iMessage/FaceTime); reconnects on its own
  "mediaanalysisd"             # Photos/Visual Look Up analysis; resumes
  "photoanalysisd"             # Photos face/scene analysis; resumes
  "cloudd"                     # CloudKit transport — same processes already
  "contactsd"                  #   killed by the Contacts fix; same rationale
  "suggestd"                   # Siri/Spotlight suggestion indexing
  "spotlightknowledged"        # Spotlight knowledge indexing
)

# NEVER kill these, no matter how much CPU or RAM they use.
# THIS GUARD IS THE POINT OF THE WHOLE FUNCTION. WindowServer routinely sits at
# 20-35% CPU during ordinary use (window compositing, external displays) and so
# WILL trip any CPU threshold — killing it force-logs the user out and loses
# every unsaved document in every open app. The others are equally fatal:
# killing launchd panics the kernel; loginwindow/securityd/opendirectoryd end
# the session. Tested BEFORE the threshold check, never after.
NEVER_RESET_RE='WindowServer|kernel_task|launchd|loginwindow|logind|opendirectoryd|securityd|trustd|coreaudiod|SystemUIServer|Dock|Finder'

# Only reset a helper that is ACTUALLY hogging — a healthy idle daemon is left
# alone (killing it just churns and re-warms its caches for no gain).
RESET_CPU_PCT=${RESET_CPU_PCT:-20}
RESET_RSS_MB=${RESET_RSS_MB:-500}

# True (0) if this command name is unsafe to kill. Split out so the self-check
# can exercise it with synthetic names — see `processes reset --self-check`.
reset_is_forbidden() { [[ "$1" =~ $NEVER_RESET_RE ]]; }

# True (0) if over either threshold. %cpu is a float, so compare via awk.
reset_is_hogging() {
  local cpu="$1" rss_kb="$2"
  [[ "$(awk -v c="$cpu" -v t="$RESET_CPU_PCT" 'BEGIN{print (c>=t)?1:0}')" == "1" ]] && return 0
  [[ $(( rss_kb / 1024 )) -ge "$RESET_RSS_MB" ]] && return 0
  return 1
}

# Asserts the denylist actually fires. If this ever fails, DO NOT run --apply:
# a broken guard means the next run logs the user out.
reset_self_check() {
  local bad=0 n
  for n in /System/Library/PrivateFrameworks/SkyLight.framework/Resources/WindowServer \
           WindowServer kernel_task launchd loginwindow securityd; do
    reset_is_forbidden "$n" || { echo "FAIL: '$n' NOT blocked by denylist"; bad=1; }
  done
  for n in MessagesBlastDoorService IMTranscoderAgent mediaanalysisd; do
    reset_is_forbidden "$n" && { echo "FAIL: '$n' wrongly blocked"; bad=1; }
  done
  reset_is_hogging 99 1000     || { echo "FAIL: 99% CPU not flagged"; bad=1; }
  reset_is_hogging 0.1 2000000 || { echo "FAIL: 1.9GB RSS not flagged"; bad=1; }
  reset_is_hogging 0.1 1000    && { echo "FAIL: idle proc wrongly flagged"; bad=1; }
  [[ "$bad" == "0" ]] && echo "self-check OK — denylist and thresholds behave"
  return "$bad"
}

proc_reset() {
  [[ "${1:-}" == "--self-check" ]] && { reset_self_check; return $?; }
  local apply=0; [[ "${1:-}" == "--apply" ]] && apply=1
  echo "== Stuck Apple helpers over threshold (CPU >= ${RESET_CPU_PCT}% or RSS >= ${RESET_RSS_MB} MB) =="
  echo "   These relaunch on their own — killing them is a reset, not a quit."
  local pid cpu rss comm base r match total=0
  while read -r pid cpu rss comm; do
    [[ -z "${pid:-}" ]] || [[ "$pid" == "PID" ]] && continue
    # Denylist FIRST — before any threshold logic can select a fatal process.
    reset_is_forbidden "$comm" && continue
    base="${comm##*/}"; match=0
    for r in "${RESET_PROCS[@]}"; do [[ "$base" == "$r" ]] && { match=1; break; }; done
    [[ "$match" == "1" ]] || continue
    reset_is_hogging "$cpu" "$rss" || continue
    total=$((total+1))
    if [[ "$apply" == "1" ]]; then
      kill "$pid" 2>/dev/null && printf '   reset: %-28s (pid %s, %s%% cpu, %s MB)\n' "$base" "$pid" "$cpu" "$((rss/1024))"
    else
      printf '   would reset: %-28s (pid %s, %s%% cpu, %s MB)\n' "$base" "$pid" "$cpu" "$((rss/1024))"
    fi
  done < <(ps -Axo pid,%cpu,rss,comm)
  if [[ "$total" -eq 0 ]]; then
    echo "   (none over threshold — system helpers are behaving)"
  elif [[ "$apply" == "0" ]]; then
    echo "   Re-run with --apply to reset these. They restart within seconds."
  else
    echo "   Done. Reopen Messages/Photos if you had them in front."
  fi
}

# vm_app <pid>: the app behind a com.apple.Virtualization.VirtualMachine process, read from its open files.
# Prints "<display name>|<used_by term>" or nothing. Claude desktop's term is "Claude desktop", never "Claude",
# which nearly every SKILL.md names.
vm_app() {
  local f
  while IFS= read -r f; do
    case "$f" in
      *com.docker.docker*|*/Docker.raw) echo "Docker Desktop|Docker"; return 0 ;;
      *com.utmapp.UTM*|*.utm/*) echo "UTM|UTM"; return 0 ;;
      */Application\ Support/Claude/*) echo "Claude desktop|Claude desktop"; return 0 ;;
    esac
  done < <(lsof -p "$1" -Fn 2>/dev/null | sed -n 's/^n//p')
  return 0
}

# Biggest memory holder, called by mem_summary when swap is 2 GB or more.
# `top -o mem` counts compressed + swapped pages; ps RSS hides them (2026-11-22:
# an orphaned next-server showed RSS 49 MB while holding a 23 GB footprint).
# Walks the parent chain up to launchd: an orphan is a process whose topmost
# ancestor is no app bundle and no system binary, so nothing on screen owns it.
# Sets MEM_HOG to "<name> (pid N, <mem>, orphan|started under <app>|VM of <app>)".
# A Virtualization VM whose app (vm_app) is USED BY scrum or a skill (deep-audit.sh used_by) is no stop
# target: MEM_HOG stays empty and MEM_VM_NOTE holds the plan line to restart that app when idle.
MEM_HOG=""; MEM_VM_NOTE=""
mem_hog() {
  local pid mem name ppid comm cur top_comm="" depth=0 owner live="" cwd etime secs app="" app_name used
  read -r pid mem < <(top -l 1 -o mem -n 1 -stats pid,mem 2>/dev/null | \
    awk 'f && NF {print $1, $NF; exit} $1=="PID" {f=1}')
  [[ "${pid:-}" =~ ^[0-9]+$ ]] || return 0
  mem="${mem%[+-]}"
  read -r ppid name < <(ps -o ppid=,comm= -p "$pid" 2>/dev/null)
  [[ -n "${name:-}" ]] || return 0
  name="${name##*/}"; cur="$pid"
  while [[ "$depth" -lt 30 ]]; do
    read -r ppid comm < <(ps -o ppid=,comm= -p "$cur" 2>/dev/null)
    [[ -n "${comm:-}" ]] || break
    top_comm="$comm"
    [[ "${comm##*/}" == "claude" ]] && live="under claude"
    [[ "${ppid:-1}" =~ ^[0-9]+$ ]] && [[ "$ppid" -gt 1 ]] || break
    cur="$ppid"; depth=$((depth + 1))
  done
  # Live work is never a stop target: a scrum worktree cwd, claude in the chain, or under 10 minutes old.
  cwd=$(lsof -a -d cwd -p "$pid" -Fn 2>/dev/null | sed -n 's/^n//p' | head -1)
  [[ "$cwd" == */.claude/worktrees/scrum-* ]] && live="scrum worktree"
  etime=$(ps -o etime= -p "$pid" 2>/dev/null | tr -d ' ')
  if [[ -z "$live" && "$etime" =~ ^(([0-9]+)-)?(([0-9]+):)?([0-9]+):([0-9]+)$ ]]; then
    secs=$(( 10#${BASH_REMATCH[2]:-0} * 86400 + 10#${BASH_REMATCH[4]:-0} * 3600 \
      + 10#${BASH_REMATCH[5]} * 60 + 10#${BASH_REMATCH[6]} ))
    [[ "$secs" -lt 600 ]] && live="started ${secs}s ago"
  fi
  printf '  Biggest memory holder: %s (pid %s) at %s (top MEM; ps RSS hides compressed memory).\n' "$name" "$pid" "$mem"
  if [[ -n "$live" ]]; then
    printf '  It is live work (%s): let it finish; not a stop target.\n' "$live"
    return 0
  fi
  [[ "$name" == "com.apple.Virtualization.VirtualMachine" ]] && app="$(vm_app "$pid")"
  if [[ -n "$app" ]]; then
    app_name="${app%%|*}"
    used="$("$(dirname "$0")/deep-audit.sh" usedby "${app#*|}" 2>/dev/null)"
    if [[ -n "$used" ]]; then
      printf "  It is %s's VM, %s: not a stop target.\n" "$app_name" "$used"
      MEM_VM_NOTE="RESTART $app_name when idle: its VM (pid $pid, $mem) likely holds the swap."
      return 0
    fi
    printf "  It is %s's VM; no scrum project or skill uses %s.\n" "$app_name" "$app_name"
  fi
  if [[ "$top_comm" == *.app/* ]] || [[ "$top_comm" =~ ^/(System|usr|sbin|Library/Apple)/ ]]; then
    owner="${top_comm##*/}"
    printf '  Started under %s: quit it there, or kill %s.\n' "$owner" "$pid"
    MEM_HOG="$name (pid $pid, $mem, started under $owner)"
  else
    echo "  It is an ORPHAN: its parent chain ends at launchd with no app or terminal above it,"
    echo "  so nothing will ever stop it."
    MEM_HOG="$name (pid $pid, $mem, orphan)"
  fi
  [[ -n "$app" ]] && MEM_HOG="$name (pid $pid, $mem, VM of $app_name)"
  printf '  >>> STOP IT FIRST: kill %s, then check swap again before restarting.\n' "$pid"
}

# Shared memory/uptime summary — used by `processes` and the run `report`.
# Sets globals MEM_UP_DAYS / MEM_SWAP_MB / MEM_RESTART / MEM_HOG / MEM_VM_NOTE so callers can reuse the numbers.
MEM_UP_DAYS=0; MEM_SWAP_MB=0
mem_summary() {
  local comp_mb wired_mb swap_int
  MEM_UP_DAYS=$(uptime | grep -oE 'up [0-9]+ day' | grep -oE '[0-9]+' | head -1); MEM_UP_DAYS=${MEM_UP_DAYS:-0}
  MEM_SWAP_MB=$(sysctl -n vm.swapusage 2>/dev/null | grep -oE 'used = [0-9.]+M' | grep -oE '[0-9.]+' | head -1)
  MEM_SWAP_MB=${MEM_SWAP_MB:-0}
  comp_mb=$(vm_stat | awk '/occupied by compressor/{gsub(/[^0-9]/,"",$NF); printf "%d", $NF*16384/1048576}')
  wired_mb=$(vm_stat | awk '/Pages wired down/{gsub(/[^0-9]/,"",$NF); printf "%d", $NF*16384/1048576}')
  printf '  Uptime: %s day(s)   Swap used: %s MB   Compressed RAM: %s MB   Wired: %s MB\n' \
    "$MEM_UP_DAYS" "${MEM_SWAP_MB:-?}" "${comp_mb:-?}" "${wired_mb:-?}"
  swap_int=$(printf '%.0f' "${MEM_SWAP_MB:-0}"); MEM_RESTART=0; MEM_HOG=""; MEM_VM_NOTE=""
  [[ "$swap_int" -ge 2048 ]] && mem_hog
  if [[ "$MEM_UP_DAYS" -ge 7 ]] || { [[ "$swap_int" -ge 2048 ]] && [[ "$MEM_UP_DAYS" -ge 1 ]]; }; then
    MEM_RESTART=1
    echo "  >>> RESTART RECOMMENDED — high uptime and/or heavy swap. A reboot clears"
    echo "      all swap and compressed memory instantly: the single biggest speed win."
    echo "      (Save open work first.)"
  elif [[ "$swap_int" -ge 2048 ]]; then
    echo "  Heavy swap, but you restarted within the last day: it comes from what is running"
    echo "  now, so a restart will not help. Close heavy apps or let running jobs finish."
  fi
}

proc_report() {
  echo "== Uptime / load =="; uptime
  echo
  echo "== Memory pressure =="; mem_summary
  echo
  echo "== Top 12 by CPU =="
  ps -Ao pid,%cpu,%mem,rss,comm -r | head -13
  echo
  echo "== Top 12 by memory (RSS) =="
  ps -Ao pid,%cpu,%mem,rss,comm -m | head -13
  echo
  echo "== Heavy multi-process apps (aggregate RSS) =="
  local a
  for a in "Adobe" "Google Chrome" "Spotify" "Microsoft"; do
    ps -Axo rss,comm | grep -i "$a" | grep -v grep | \
      awk -v n="$a" '{s+=$1;c++} END{if(c) printf "  %-16s %3d procs  ~%d MB\n", n, c, s/1024}'
  done
  echo
  ollama_unload
  echo
  echo "== Malicious check: running binaries with NO valid Developer ID / Apple signature =="
  echo "   (Apple system paths are trusted; everything else must be signed. Flags = investigate.)"
  local flagged=0 p sig
  while IFS= read -r p; do
    [[ -x "$p" ]] || continue
    # Capture to a var first — piping into `grep -q` races with pipefail:
    # grep -q exits on match and SIGPIPEs codesign, making the pipeline report
    # failure even on a VALID signature. `case` on the captured text avoids that.
    sig="$(codesign -dv --verbose=2 "$p" 2>&1 </dev/null)"
    case "$sig" in
      *"Authority=Apple"*|*"Authority=Developer ID"*|*"Authority=Software Signing"*) : ;;
      *) printf '   >>> UNSIGNED/UNKNOWN: %s\n' "$p"; flagged=1 ;;
    esac
  done < <(ps -Axo comm | grep '^/' | grep -vE '^/System|^/usr|^/sbin|^/Library/Apple' | sort -u)
  [[ "$flagged" == "0" ]] && echo "   (clean — every non-Apple running binary is validly signed)"
  echo
  echo "Next: './trevskills-mac-cleanup.sh processes quit'   (dry-run of safe background quits)"
  echo "      './trevskills-mac-cleanup.sh processes reset'  (dry-run of stuck Apple helper resets)"
}

# Ollama models sit in GPU-wired memory, so they never show in RSS above —
# `ps` reports ~150 MB for a runner holding a 7 GB model. Unloading is a reset,
# not a quit: the model reloads (a few seconds) on the next request. Any
# in-flight generation is cut off, hence dry-run by default.
ollama_unload() {
  command -v ollama >/dev/null 2>&1 || return 0
  local apply=0; [[ "${1:-}" == "--apply" ]] && apply=1
  local models; models="$(ollama ps 2>/dev/null | awk 'NR>1 && $1!=""{print $1" "$3" "$4}')"
  echo "== Ollama models loaded in RAM (GPU-wired, not in RSS) =="
  [[ -z "$models" ]] && { echo "   (none loaded)"; return 0; }
  local name size unit
  while read -r name size unit; do
    if [[ "$apply" == "1" ]]; then
      ollama stop "$name" >/dev/null 2>&1 && echo "   unloaded: $name ($size $unit)"
    else
      echo "   would unload: $name ($size $unit)"
    fi
  done <<< "$models"
  [[ "$apply" == "0" ]] && echo "   './trevskills-mac-cleanup.sh processes ollama --apply' to free it (reloads on next use)."
}

proc_quit() {
  local apply=0; [[ "${1:-}" == "--apply" ]] && apply=1
  echo "== Safe-to-quit background helpers (no user data; relaunch automatically) =="
  local proc n total=0
  for proc in "${SAFE_QUIT_PROCS[@]}"; do
    n=$(pgrep -if "$proc" 2>/dev/null | wc -l | tr -d ' ')
    [[ "$n" -eq 0 ]] && continue
    total=$((total+n))
    if [[ "$apply" == "1" ]]; then
      pkill -if "$proc" 2>/dev/null && printf '   quit (%s): %s\n' "$n" "$proc"
    else
      printf '   would quit (%s): %s\n' "$n" "$proc"
    fi
  done
  [[ "$total" -eq 0 ]] && echo "   (none running)"
  echo
  echo "== User apps you may also want to quit MANUALLY (hold tabs/music/state) =="
  echo "   Not auto-quit — close them yourself to avoid losing anything:"
  local app
  for app in "${SUGGEST_QUIT_APPS[@]}"; do
    pgrep -if "$app" >/dev/null 2>&1 && printf '     osascript -e '\''tell application \"%s\" to quit'\''\n' "$app"
  done
  echo
  echo "   NEVER auto-quit: Illustrator/Photoshop/editors (may have unsaved work)."
  [[ "$apply" == "0" ]] && echo "   Re-run with --apply to quit the background helpers above."
}

# --- run report: GB freed, memory summary, personalized maintenance plan -----
# Persists free-space + timestamp between runs (STATE_FILE) so each report can
# show change since last run and recommend how often to clean & restart.
STATE_DIR="${HOME_DIR}/.mac-cleanup"
STATE_FILE="${STATE_DIR}/last-run"        # format: <epoch>|<free_kb>

free_kb() { df -k /System/Volumes/Data 2>/dev/null | tail -1 | awk '{print $4}' | grep -qE '^[0-9]+$' && \
            df -k /System/Volumes/Data 2>/dev/null | tail -1 | awk '{print $4}' || \
            df -k / 2>/dev/null | tail -1 | awk '{print $4}'; }
gb() { awk -v k="${1:-0}" 'BEGIN{printf "%.1f", k/1048576}'; }

# do_report [baseline_free_kb]
# Pass the free-space (KB) captured BEFORE a cleanup to show "freed this session".
do_report() {
  local baseline="${1:-}"
  local cur now; cur="$(free_kb)"; now="$(date +%s)"
  echo "============================================================"
  echo "   MAC-CLEANUP REPORT"
  echo "============================================================"
  echo
  echo "== Disk space =="
  printf '  Free now: %s GB\n' "$(gb "$cur")"
  if [[ -n "$baseline" ]] && [[ "$baseline" =~ ^[0-9]+$ ]]; then
    printf '  Freed THIS session: %s GB  (before: %s GB)\n' "$(gb $((cur-baseline)))" "$(gb "$baseline")"
  fi
  local trash_kb; trash_kb="$(du -sk "$TRASH" 2>/dev/null | awk '{print $1}')"
  [[ "${trash_kb:-0}" -gt 102400 ]] && \
    printf '  Trash holds %s GB — NOT free yet: it stays only until the Trash is emptied, which the disk trigger does on its own.\n' "$(gb "$trash_kb")"

  local rec_freq rec_note days=0
  if [[ -f "$STATE_FILE" ]]; then
    local prev_epoch prev_kb; IFS='|' read -r prev_epoch prev_kb < "$STATE_FILE"
    days=$(( (now - prev_epoch) / 86400 ))
    local delta=$(( cur - prev_kb )); local sign=""; [[ "$delta" -ge 0 ]] && sign="+"
    printf '  Since last run (%s day(s) ago): %s%s GB free\n' "$days" "$sign" "$(gb "$delta")"
    # Recommend frequency from the fill rate (space LOST per day) and headroom.
    IFS='|' read -r rec_freq rec_note < <(awk -v cur="$cur" -v prev="$prev_kb" -v days="$days" 'BEGIN{
      freeGB=cur/1048576; d=(days<1?1:days); rate=(prev-cur)/1048576/d;
      if(freeGB<20)      printf "WEEKLY|Low headroom (<20 GB). Clean weekly + restart often — under ~25 GB free, iCloud/Contacts sync can wedge.";
      else if(rate>1)    printf "WEEKLY|Filling ~%.1f GB/day. A weekly run keeps you ahead.", rate;
      else if(rate>0.3)  printf "EVERY 2 WEEKS|Filling ~%.1f GB/day. Every couple weeks is plenty.", rate;
      else               printf "MONTHLY|Filling only ~%.1f GB/day. Once a month is fine.", (rate<0?0:rate);
    }')
  else
    echo "  (first tracked run — saved a baseline; next run will show GB/day fill rate)"
    rec_freq="MONTHLY"; rec_note="No history yet — start with monthly and adjust once trends show."
  fi
  # Finished video work still on disk (report only, deletes nothing).
  local video="${HOME_DIR}/Developer/vid-img-editing/motion/video/free_disk.py" video_lines=""
  [[ -f "$video" ]] && video_lines="$(python3 "$video" report 2>/dev/null)"
  if [[ -n "$video_lines" && "$video_lines" != "nothing to do" ]]; then
    echo; echo "== Finished video folders =="; printf '%s\n' "$video_lines" | sed 's/^/  /'
  fi
  echo
  echo "== Memory & uptime =="; mem_summary
  echo
  echo "== Your maintenance plan =="
  printf '  • Run this cleanup: %s\n' "$rec_freq"
  printf '    %s\n' "$rec_note"
  [[ -n "$MEM_HOG" ]] && printf '  • STOP FIRST: %s. It likely holds the swap; restart only if swap stays high after.\n' "$MEM_HOG"
  [[ -n "$MEM_VM_NOTE" ]] && printf '  • %s\n' "$MEM_VM_NOTE"
  if [[ "$MEM_RESTART" -eq 1 ]]; then
    printf '  • RESTART NOW-ISH: %s days uptime, %s MB swap. Reboot weekly — it clears swap + the memory compressor, the biggest speed win.\n' "$MEM_UP_DAYS" "$MEM_SWAP_MB"
  else
    echo "  • Restart weekly (you are fine right now). It clears swap + compressed memory before they pile up."
  fi
  echo "  • Keep >25 GB free at all times — the recurring iCloud Contacts/Messages sync wedge is triggered by disk pressure."
  echo "  • Big art archives: offload to iCloud ('archive' cmd) or an external SSD instead of letting them sit local."
  echo "  • Run 'audit malware' monthly and after installing anything new."
  echo
  # Persist current state for next run.
  mkdir -p "$STATE_DIR"; printf '%s|%s\n' "$now" "$cur" > "$STATE_FILE"
  echo "(Baseline saved. Re-run 'report' anytime for an updated picture.)"
}

# --- messages-media: old Messages photo/video sweep -------------------------
# Trevor's call (2026-12-23): old Messages attachments of these media types may be deleted
# when disk is short. Only regular files under ~/Library/Messages/Attachments with a media
# extension and an mtime older than MESSAGES_MEDIA_DAYS (default 30). find -P never follows
# symlinks out of the folder; chat.db* and other extensions are never matched. Real delete.
messages_media() {
  local apply=0; [[ "${1:-}" == "--apply" ]] && apply=1
  local days="${MESSAGES_MEDIA_DAYS:-30}"
  [[ "$days" =~ ^[0-9]+$ ]] || { echo "MESSAGES_MEDIA_DAYS must be a whole number, got '$days'"; return 1; }
  local dir="${HOME_DIR}/Library/Messages/Attachments"
  if (( apply )); then echo ">>> APPLY — deleting Messages photos/videos older than ${days} days"
  else echo ">>> DRY RUN — nothing will be removed (add --apply)"; fi
  if [[ -L "$dir" || ! -d "$dir" ]]; then echo "   note: $dir not found; skipped"; echo "0 Messages media file(s), 0.00 GB"; return 0; fi
  local n=0 bytes=0 f sz
  while IFS= read -r -d '' f; do
    sz=$(stat -f%z "$f" 2>/dev/null || echo 0)
    n=$((n+1)); bytes=$((bytes+sz))
    if (( apply )); then rm -f -- "$f" && echo "   removed $f"; else echo "   would remove $f"; fi
  done < <(find -P "$dir" -type f -mtime +"$days" \( -iname '*.heic' -o -iname '*.heif' -o -iname '*.jpg' -o -iname '*.jpeg' \
    -o -iname '*.png' -o -iname '*.gif' -o -iname '*.webp' -o -iname '*.tif' -o -iname '*.tiff' -o -iname '*.bmp' \
    -o -iname '*.mov' -o -iname '*.mp4' -o -iname '*.m4v' -o -iname '*.3gp' -o -iname '*.avi' \) -print0 2>/dev/null)
  echo "$n Messages media file(s), $(awk -v b="$bytes" 'BEGIN{printf "%.2f", b/1073741824}') GB"
}

# --- empty-trash: empty the Trash for good ----------------------------------
# Removes what is inside ~/.Trash, the iCloud Drive Trash and /Volumes/*/.Trashes/<uid>, any age,
# and nothing else. The folders stay. PERMANENT: no prompt, no sudo, no chflags.
# MAC_CLEANUP_VOLUMES replaces /Volumes in tests.
empty_trash() {
  local apply=0 a
  for a in "$@"; do
    [[ "$a" == "--apply" ]] || { echo "empty-trash: unknown argument '$a' (only --apply); nothing removed"; return 2; }
    apply=1
  done
  python3 - "$apply" "$HOME_DIR" "${MAC_CLEANUP_VOLUMES:-/Volumes}" <<'PY'
import os, shutil, stat, sys, time

apply, home, volumes = sys.argv[1] == "1", sys.argv[2], sys.argv[3]
sys.stdout.reconfigure(errors="replace")


def size(path):
    """Bytes on disk at and under path, never following a symlink."""
    try:
        st = os.lstat(path)
    except OSError:
        return 0
    total = st.st_blocks * 512
    if stat.S_ISDIR(st.st_mode):
        for root, dirs, files in os.walk(path):
            for name in dirs + files:
                try:
                    total += os.lstat(os.path.join(root, name)).st_blocks * 512
                except OSError:
                    pass
    return total


def human(b):
    for unit, step in (("G", 1 << 30), ("M", 1 << 20), ("K", 1 << 10)):
        if b >= step:
            return f"{b / step:.1f}{unit}"
    return f"{b}B"


def free_gb():
    return shutil.disk_usage(home).free / (1 << 30)


def remove(path):
    """Remove path as far as it goes; False when something of it is left."""
    try:
        if stat.S_ISDIR(os.lstat(path).st_mode):
            shutil.rmtree(path, ignore_errors=True)
        else:
            os.unlink(path)
    except OSError:
        pass
    return not os.path.lexists(path)


def log(line):
    """Append one line now, so a run that breaks midway still leaves what it removed."""
    global logged
    path = os.path.join(home, ".mac-cleanup", "emptied.log")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8", errors="replace") as f:
        if not logged:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"  {line}\n")
    logged = True


print(">>> APPLY — permanently deleting what is in the Trash" if apply else ">>> DRY RUN — nothing will be removed (add --apply)")
before, count, total, skipped, stuck, unreadable = free_gb(), 0, 0, 0, 0, 0
logged = False
folders = [os.path.join(home, ".Trash"), os.path.join(home, "Library", "Mobile Documents", ".Trash")]
try:
    drives = sorted(os.listdir(volumes))
except OSError:
    drives = []
for drive in drives:
    root = os.path.join(volumes, drive)
    trashes = os.path.join(root, ".Trashes")
    # The startup disk appears under /Volumes as a symlink to /; never follow one.
    if not (os.path.islink(root) or os.path.islink(trashes)):
        folders.append(os.path.join(trashes, str(os.getuid())))
for folder in folders:
    if os.path.islink(folder):
        print(f"   note: {folder} is a symlink; skipped")
        skipped += 1
        continue
    try:
        names = sorted(os.listdir(folder))
    except FileNotFoundError:
        continue
    except OSError as e:
        unreadable += 1
        print(f"   cannot read {folder} ({e.strerror}): nothing removed from it. It may not be empty.")
        print("   Open System Settings > Privacy & Security > Full Disk Access, "
              "turn on the app or program that ran this command.")
        continue
    for name in names:
        path = os.path.join(folder, name)
        bytes_ = size(path)
        if apply and not remove(path):
            stuck += 1
            if size(path) < bytes_:
                log(f"[partly removed]  {path}")
            print(f"   [not removed] {path}")
            continue
        total += bytes_
        if name == ".DS_Store":
            continue
        count += 1
        if apply:
            log(f"{human(bytes_)}  {path}")
        print(f"   {'removed' if apply else 'would remove'} {human(bytes_)}  {path}")
if logged:
    log(f"total: {count} item(s), {total / (1 << 30):.2f} GB")
if not (count or stuck or skipped or unreadable):
    print("Trash is empty, 0.00 GB")
elif apply:
    print(f"{count} item(s) removed, {total / (1 << 30):.2f} GB")
    print(f"Free: {before:.2f} GB before, {free_gb():.2f} GB after")
else:
    print(f"{count} item(s), {total / (1 << 30):.2f} GB would be removed")
    print(f"Free: {before:.2f} GB")
sys.exit(3 if unreadable else 1 if stuck else 0)
PY
}

# --- worktrees: stale scrum worktree sweep ----------------------------------
# Reads the scrum registry (same file board.projects() reads) and lists
# <repo>/.claude/worktrees/scrum-<id> and scrum-<id>-base for jobs whose
# board stage is done or aborted. --apply runs `git worktree remove --force` and `git branch -d`
# (never -D, so an unmerged branch is kept). A dir `git worktree list` does not
# know (leftover test-results, a .git pointing at a pre-move repo path) is moved
# to ~/.Trash instead, since git remove fails on it with "is not a working tree".
# Anything unreadable is skipped with a note, never treated as stale.
stale_worktrees() {
  local apply=0; [[ "${1:-}" == "--apply" ]] && apply=1
  python3 - "$apply" <<'PY'
import json, os, shutil, subprocess, sys, time
apply = sys.argv[1] == "1"
print(">>> APPLY — removing stale scrum worktrees" if apply else ">>> DRY RUN — nothing will be removed (add --apply)")
reg = os.environ.get("SCRUM_REGISTRY") or os.path.expanduser("~/.claude/trevskills-scrum/projects.json")
try:
    with open(reg) as f:
        repos = json.load(f)
    if not isinstance(repos, list):
        raise ValueError("not a JSON list")
except (OSError, ValueError) as e:
    print(f"   note: scrum registry {reg} unreadable ({e}); skipped")
    sys.exit(0)
total_kb = n = 0
for repo in repos:
    if not isinstance(repo, str) or not os.path.isdir(os.path.join(repo, "scrum")):
        continue
    wt_root = os.path.join(repo, ".claude", "worktrees")
    if not os.path.isdir(wt_root):
        print(f"   note: {repo} has no .claude/worktrees; skipped")
        continue
    board = os.path.join(repo, "scrum", "board.json")
    try:
        with open(board) as f:
            jobs = json.load(f)["jobs"]
        if not isinstance(jobs, list):
            raise ValueError("jobs is not a list")
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"   note: {board} unreadable or malformed ({e}); skipped")
        continue
    # Paths git knows as worktrees. When git cannot list them, known is None and
    # every dir keeps the git remove path, never the Trash.
    # -z ends each field with NUL, so a path holding a tab, quote or newline is
    # read whole instead of being split by the line-based output.
    wl = subprocess.run(["git", "-C", repo, "worktree", "list", "--porcelain", "-z"], capture_output=True)
    known = None
    if wl.returncode == 0:
        known = {os.path.realpath(os.fsdecode(f[len(b"worktree "):])) for f in wl.stdout.split(b"\0") if f.startswith(b"worktree ")}
    for job in jobs:
        if not isinstance(job, dict) or job.get("stage") not in ("done", "aborted"):
            continue
        jid = job.get("id")
        # The id becomes a path part and a branch name: refuse anything odd.
        if not isinstance(jid, str) or not jid or "/" in jid or jid.startswith((".", "-")):
            continue
        # Scrum also creates a scrum-<id>-base worktree beside the job one. Both
        # paths come from the id, never the row's worktree field (null on some
        # aborted jobs). Only the job worktree has a branch to delete.
        for name, branch in (("scrum-" + jid, "scrum/" + jid), ("scrum-" + jid + "-base", None)):
            path = os.path.join(wt_root, name)
            if os.path.islink(path) or not os.path.isdir(path):
                continue
            du = subprocess.run(["du", "-sk", path], capture_output=True, text=True).stdout.split()
            kb = int(du[0]) if du and du[0].isdigit() else 0
            size = subprocess.run(["du", "-sh", path], capture_output=True, text=True).stdout.split()
            size = size[0] if size else "?"
            total_kb += kb; n += 1
            line = f"   {size:>6}  {repo}  {name}  [{job['stage']}]"
            unknown = known is not None and os.path.realpath(path) not in known
            if not apply:
                if unknown:
                    print("   would move to ~/.Trash" + line[2:] + " (git does not list it as a worktree)")
                else:
                    print("   would remove" + line[2:])
                continue
            if unknown:
                trash = os.path.expanduser("~/.Trash")
                dest = os.path.join(trash, name)
                if os.path.lexists(dest):
                    dest = os.path.join(trash, f"{name} {time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}")
                try:
                    os.makedirs(trash, exist_ok=True)
                    shutil.move(path, dest)
                except OSError as e:
                    print(f"   FAILED move to ~/.Trash{line[2:]}: {e}")
                    continue
                done = f"   moved to ~/.Trash{line[2:]} (git does not list it as a worktree)"
            else:
                r = subprocess.run(["git", "-C", repo, "worktree", "remove", "--force", path], capture_output=True, text=True)
                if r.returncode != 0:
                    print(f"   FAILED remove{line[2:]}: {(r.stderr.strip() or 'git refused').splitlines()[0]}")
                    continue
                done = f"   removed{line[2:]}"
            if branch is None:
                print(done)
                continue
            b = subprocess.run(["git", "-C", repo, "branch", "-d", "--", branch], capture_output=True, text=True)
            if b.returncode == 0:
                print(f"{done}; branch {branch} deleted")
            elif "not found" in b.stderr:
                print(done)
            else:
                print(f"{done}; branch {branch} kept as unmerged ({(b.stderr.strip() or 'git refused').splitlines()[0]})")
print(f"\n   {n} stale worktree(s), ~{total_kb / 1024:.1f} MB total")
PY
}

# --- transcripts: gzip-archive old Claude transcripts -------------------------
# Lists *.jsonl under ~/.claude/projects/<project>/ (recursing, skipping any
# memory/ folder) older than the cutoff: the older of 10 days ago and the earliest
# time any registered project's next scrum digest reads from (board.py's window).
# Any board.py/registry read failure falls back to 30 days. --apply gzips each into
# ~/.claude/transcript-archive/<project>/<rel>.gz, verifies the archive
# decompresses byte for byte to the original, and only then removes the
# original. Never deletes a transcript without a verified archive.
archive_transcripts() {
  local apply=0; [[ "${1:-}" == "--apply" ]] && apply=1
  local restore="" ship_py; ship_py="$(dirname "$0")/transcript_ship.py"
  case "${1:-}" in
    ship) /usr/bin/python3 "$ship_py" ship; return $? ;;
    fetch) /usr/bin/python3 "$ship_py" fetch "${2:-}"; return $? ;;
  esac
  if [[ "${1:-}" == "restore" ]]; then
    restore="${2:-}"; [[ -n "$restore" ]] || { echo "transcripts restore: give a session id"; return 1; }
    /usr/bin/python3 "$ship_py" pull-session "$restore" || return 1
  fi
  python3 - "$apply" "$restore" <<'PY'
import gzip, os, shutil, sys, tempfile, time
apply = sys.argv[1] == "1"
restore = sys.argv[2]
src = os.path.expanduser("~/.claude/projects")
dst = os.path.expanduser("~/.claude/transcript-archive")
if restore:
    if "/" in restore or restore.startswith("-") or restore in (".", ".."):
        print(f"transcripts restore: bad session id {restore!r}"); sys.exit(1)
    plan = []
    for proj in sorted(os.listdir(dst)) if os.path.isdir(dst) else []:
        base = os.path.join(dst, proj)
        if os.path.isfile(os.path.join(base, restore + ".jsonl.gz")):
            plan.append((proj, restore + ".jsonl.gz"))
        for d, dirs, files in os.walk(os.path.join(base, restore)):
            for name in sorted(files):
                if name.endswith(".gz") and not name.startswith("."):
                    plan.append((proj, os.path.relpath(os.path.join(d, name), base)))
    if not plan:
        print(f"transcripts restore: no archived chat {restore}"); sys.exit(1)
    clash = [os.path.join(src, proj, rel[:-3]) for proj, rel in plan if os.path.lexists(os.path.join(src, proj, rel[:-3]))]
    if clash:
        for c in clash:
            print(f"   refusing to overwrite {c}")
        print("transcripts restore: nothing restored"); sys.exit(1)
    for proj, rel in plan:
        out = os.path.join(src, proj, rel[:-3])
        os.makedirs(os.path.dirname(out), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(out), prefix=".", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as o, gzip.open(os.path.join(dst, proj, rel), "rb") as g:
                shutil.copyfileobj(g, o)
            os.replace(tmp, out); tmp = None
        finally:
            if tmp and os.path.exists(tmp):
                os.remove(tmp)
        print(f"   restored {out}")
    print(f"\n   {len(plan)} file(s) restored")
    sys.exit(0)

def digest_cutoff():
    """(cutoff epoch, what set it): the oldest of 10 days ago, the earliest next-digest read time and the e2e before week start; 30 days on any failure."""
    now = time.time()
    best = (now - 86400 * 10, "10 days")
    try:
        import importlib.util, json
        board_py = os.path.expanduser("~/.claude/skills/trevskills-scrum/board.py")
        spec = importlib.util.spec_from_file_location("board_for_cleanup", board_py)
        board = importlib.util.module_from_spec(spec)
        sys.modules["board_for_cleanup"] = board
        spec.loader.exec_module(board)
        if not isinstance(json.loads(board.registry_path().read_text()), list):
            raise ValueError("registry is not a list")
        for name, repo in board.projects().items():
            root = repo / "scrum"
            prev = board._trevor_previous(root, 10 ** 9) if (root / "digests").is_dir() else None
            if prev:
                st = prev.stat()
                since, why = getattr(st, "st_birthtime", st.st_mtime), f"{name} digest {prev.name}"
            else:
                since, why = now - 7 * 86400, f"{name} digest, 7 days back"
            if since < best[0]:
                best = (since, why)
        if getattr(board, "E2E_BEFORE", None) is None:  # the fixed before week ends once the scrum freezes it with E2E_BEFORE
            e2e_floor = board.FAST_E2E_SINCE - board.E2E_WEEK_S  # cmd_e2e_weekly's fixed before week starts here
            if e2e_floor < best[0]:
                best = (e2e_floor, "e2e week")
        return best
    except Exception as e:
        print(f"   cannot read the digest windows ({type(e).__name__}: {e}); using 30 days")
        return (now - 86400 * 30, "30 days (fallback)")
cutoff, cutoff_why = digest_cutoff()
def human(b):
    for u in ("B", "K", "M", "G"):
        if b < 1024 or u == "G":
            return f"{b:.1f}{u}"
        b /= 1024
def same(gz_path, orig):
    with gzip.open(gz_path, "rb") as a, open(orig, "rb") as b:
        while True:
            x, y = a.read(1 << 20), b.read(1 << 20)
            if x != y:
                return False
            if not x:
                return True
print(">>> APPLY — archiving to " + dst if apply else ">>> DRY RUN — nothing will change (add --apply)")
print("   cutoff 10 days" if cutoff_why == "10 days" else f"   cutoff {time.strftime('%Y-%m-%d %H:%M', time.localtime(cutoff))} ({cutoff_why})")
found = []
projects = sorted(os.listdir(src)) if os.path.isdir(src) else []
for proj in projects:
    root = os.path.join(src, proj)
    if not os.path.isdir(root) or os.path.islink(root):
        continue
    for d, dirs, files in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x != "memory")
        for name in sorted(files):
            p = os.path.join(d, name)
            if not name.endswith(".jsonl") or os.path.islink(p) or not os.path.isfile(p):
                continue
            st = os.stat(p)
            if st.st_mtime <= cutoff:
                found.append((proj, os.path.relpath(p, root), p, st.st_size))
before = after = n = 0
for proj, rel, p, size in found:
    if not apply:
        print(f"   {human(size):>8}  {p}")
        before += size; n += 1
        continue
    final = os.path.join(dst, proj, rel + ".gz")
    tmp = None
    try:
        os.makedirs(os.path.dirname(final), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(final), prefix=".", suffix=".gz.tmp")
        with os.fdopen(fd, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb") as gz, open(p, "rb") as f:
            shutil.copyfileobj(f, gz)
        if not same(tmp, p):
            raise ValueError("verify mismatch")
        os.replace(tmp, final); tmp = None
        os.remove(p)
        gsize = os.path.getsize(final)
        before += size; after += gsize; n += 1
        print(f"   archived {human(size):>8} -> {human(gsize):>8}  {p}")
    except (OSError, ValueError, EOFError) as e:
        print(f"   KEPT (not archived: {e})  {p}")
    finally:
        if tmp and os.path.exists(tmp):
            os.remove(tmp)
if apply:
    print(f"\n   {n} archived, {before} bytes before, {after} bytes after")
else:
    print(f"\n   {n} file(s), ~{human(before)} total")
PY
  local rc=$?
  if (( apply && rc == 0 )); then /usr/bin/python3 "$ship_py" ship || true; fi
  return $rc
}

# --- dispatch --------------------------------------------------------------
cmd="${1:-scan}"; shift || true
case "$cmd" in
  scan)   do_scan ;;
  clean)  do_clean "$@" ;;
  assets|junk)
    [[ "$cmd" == junk ]] && { FIND_FN=junk_find; LABEL="JUNK (installers/partials/unzipped zips/dupes)"; }
    sub="${1:-scan}"; shift || true
    case "$sub" in
      scan)  assets_scan "$@"; [[ "$cmd" == junk ]] && dupes_cross "$@" ;;
      trash) assets_trash "$@" ;;
      *) echo "$cmd: use 'scan' or 'trash'"; exit 1 ;;
    esac ;;
  offload)
    sub="${1:-}"; shift || true
    case "$sub" in
      evict) offload_evict "$@" ;;
      move)  offload_move "$@" ;;
      *) echo "offload: use 'evict <path>' or 'move <path> [--apply]'"; exit 1 ;;
    esac ;;
  archive) archive_offload "$@" ;;
  snapshots)
    # Thin Time Machine local snapshots. Needs sudo — macOS prompts for the
    # password interactively. NEVER hardcode a password here.
    echo "Local snapshots before: $(tmutil listlocalsnapshots / 2>/dev/null | grep -c com.apple)"
    sudo tmutil thinlocalsnapshots / 999999999999 4
    echo "Local snapshots after:  $(tmutil listlocalsnapshots / 2>/dev/null | grep -c com.apple)" ;;
  audit) exec "$(dirname "$0")/deep-audit.sh" "$@" ;;
  report) do_report "$@" ;;
  worktrees)   stale_worktrees "$@" ;;
  messages-media) messages_media "$@" ;;
  empty-trash) empty_trash "$@" ;;
  transcripts) archive_transcripts "$@" ;;
  tabs)        /usr/bin/python3 "$(dirname "$0")/tabs.py" "$@" ;;
  processes|proc)
    sub="${1:-report}"; shift || true
    case "$sub" in
      report) proc_report ;;
      quit)   proc_quit "$@" ;;
      reset)  proc_reset "$@" ;;
      ollama) ollama_unload "$@" ;;
      *) echo "processes: use 'report' (read-only), 'quit [--apply]', 'reset [--apply|--self-check]', or 'ollama [--apply]'"; exit 1 ;;
    esac ;;
  *) echo "Unknown command: $cmd"; echo "Use: scan | clean | assets | junk | offload | archive | snapshots | audit | messages-media | empty-trash | processes | report | worktrees | transcripts | tabs"; exit 1 ;;
esac
