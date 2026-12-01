# Elephant-Goldfish Model (EGM) plugin from a video

Date: 2026-12-01. Question: the "elephant skill" in a reel listing free Claude Code plugins: what is it, and do we need it
in this repo or in the scrum, which already spawns fresh-context reviewers?

## Sources

- **The video.** An Instagram reel (`https://www.instagram.com/reel/DgP6f32vdxA/`), read as the saved transcript
  `2026-12-01-DgP6f32vdxA` (on-screen text plus speech). It is a promo for 25 "free" Claude Code plugins and names five.
  Only the third is in scope: "Google's Elephant Goldfish Model ... stops your AI from writing buggy, sloppy code, and
  Google's own engineers already use it every day." The other four (Ponytail, Unslop, Agent Reach, Claude Code Setup) are
  not assessed here.
- **The repo.** `github.com/google/elephant-goldfish-model`, read on 2026-12-01 through the public GitHub API only: repo
  metadata, the README and the top-level file list. Nothing was cloned, installed or run. The API reports Apache-2.0,
  created 2026-09-13, pushed 2026-12-01, about 24,000 stars (a number the API gave, not checked further). The on-screen
  README text in the reel matches the repo README.

## What the video claims

All from the transcript, unverified:

1. It "stops your AI from writing buggy, sloppy code."
2. "Google's own engineers already use it" daily; the on-screen text says "thousands of Google engineers".
3. The pattern is "design with an elephant, review with a goldfish": deep-context agents draft specs, zero-context
   subagents stress-test them before code is written.

## What the repo actually contains

- **An open-source plugin named `egm`**, installed in Claude Code with `claude plugin marketplace add
  google/elephant-goldfish-model` then `claude plugin install egm@egm`. It also targets Codex, Antigravity, Cursor and
  others.
- **Roles.** Elephant holds project context and drafts the spec. Goldfish reviewers see only the document and the source
  it references, never the earlier conversation, and look for missing assumptions, unclear requirements and
  implementation risks. The human resolves trade-offs and approves the design before any implementation.
- **Skills:** brainstorm (concept brief), draft (design doc, section by section), resolve (work through findings), review
  (five fresh-agent stages), review-loop (custom reviewers for other documents), bootstrap (docs for an existing
  codebase), lite (small changes and bug fixes), drift-report (compare docs with current code).
- **Scope.** It reviews **specifications and design documents**. The README says a review "does not replace tests or
  human judgment", and that without fresh subagent contexts it stops the review.
- **Claims versus README.** "Stops buggy code" is not in the README: it targets spec quality before code, not code
  output. "Thousands of Google engineers" is not in the README text read; the repo is under the `google` org, but the
  usage figure is the reel's.
- **Not checked:** that the plugin installs or runs, its prompts, its tests, the architecture doc, and any code beyond
  the README and file list.

## Fit with this repo and the scrum

- **The scrum already is this pattern.** `scrum-spec-writer` drafts `spec.md` from `feature.md` (the elephant step).
  `scrum-review-code`, `-security`, `-ux`, `-ui` and `-e2e` each run as a fresh agent that reads the diff and spec from
  files, never the builder's reasoning (the goldfish step). `scrum-approver` then makes the call, with a human only on a
  hard stop (the "you decide" step). The orchestrator passes context through files, which is the same isolation EGM
  enforces with fresh subagents.
- **Where it differs.** EGM adds a goldfish review of the **spec** before any build, with a human gate. The scrum reviews
  the spec only through the spec writer's own checks and reviews the **built code** afterwards. A spec-stage goldfish is
  the one real gap.
- **Where it does not fit.** EGM's human-approves-every-design flow works against unattended runs (`Auto continue`,
  run-all). Its brainstorm, draft and bootstrap skills duplicate what `/trevskills-scrum`, the spec writer and
  `/init` already do.
- **This repo's own skills** are markdown for personal workflows (no software specs to review), so EGM has nothing to
  review here beyond the scrum's own `spec.md` files.

## Verdict

**We do not need it. Copy one idea, adopt nothing.** The scrum already uses fresh-context reviewers and file-only
handoffs. Installing `egm` would add a second, human-gated spec workflow beside the scrum's, and it targets spec quality,
not the buggy code the reel promises.

The one idea worth copying, if spec defects ever show up in rework data: a fresh-context spec reviewer that reads only
`spec.md` and the files it names, run before the builder on `standard` and `bigboy` jobs. That is a change to the scrum
(`scrum-spec-writer` stage), not to this repo, and is not made here.

## Risks

- **Third-party code.** A plugin runs someone else's prompts and scripts with your file access. Read before installing.
- **Hype.** "Stops buggy code" and "thousands of engineers" are the reel's words, not the README's.
- **Cost.** Every goldfish review is a fresh subagent: more tokens per spec, which matters on a metered plan.
- **Double workflow.** Running EGM and the scrum on one repo splits the source of truth for specs between
  `design_draft.md` and `spec.md`.

## Follow-up

Optional, only if spec defects repeat in rework data: a spec-stage fresh reviewer in the scrum. No job is filed.
