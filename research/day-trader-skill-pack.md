# "day-trader" Claude skill pack from a video

Date: 2026-12-01. Question: what does the free 11-skill "day-trader" pack pitched in a short video actually contain,
and is any of it worth adopting or copying into this repo, which has no investing skills today?

## Sources

- **The video.** An Instagram reel (`https://www.instagram.com/reel/DffbVTVvU02/`), read as the saved transcript
  `2026-12-01-DffbVTVvU02` (on-screen text plus speech). It is a promo. Every claim in the next section is the
  transcript's claim, unverified.
- **The repo.** The transcript's on-screen link is garbled, and `feature.md` spells the owner one way
  (a `github.com/<owner>/day-trader-skill` link). That exact spelling does **not** resolve: `github.com` returned 404
  on 2026-12-01. A repository search for the name `day-trader-skill` found one repo whose name matches and whose
  description matches the video, under an owner spelled with extra letters. It resolves, is public and is MIT
  licensed. It was read only through the public GitHub API and raw file URLs (README, file tree, the broker
  `SKILL.md`), on 2026-12-01. Nothing was cloned, installed or run. That the repo is the one in the video is an
  inference from the matching name, skill list and TSLA example, not confirmed by the reel.

## What the video claims

All from transcript `2026-12-01-DffbVTVvU02`, unverified:

1. "It's 11" skills, "completely free", MIT licence.
2. One skill "scans thousands of charts for setups"; another "tracks breaking news".
3. One "finds the perfect time to get in"; exit, risk and budget planners say when to get out and how much to risk.
4. An order executor, price alerts, an earnings analyst and a congress-trades tracker are on the on-screen list.
5. A "time machine" skill replays "every possible outcome of the trade" before you risk a dollar and gives "the most
   accurate statistics".
6. "It's the same type of software Bloomberg charges thousands for." The on-screen text itself marks the comparison
   "not verified".
7. Install: paste the link into Claude and say "install skill".
8. Opening line: "You can now make winning trades automatically." The on-screen examples are labelled paper, README
   examples, "not a guarantee", and the reel's own replay statistics show a near coin flip.

## What the repo actually contains

Read on 2026-12-01 (created 2026-10-20, one commit, about 414 KB, MIT):

- **Eleven skill folders**, each with a `SKILL.md` and mostly one Python script: scanner, news, entry, exit,
  timemachine, risk, budget, broker, alerts, analyst, congress-trades. This matches the video's count.
- **Plugin manifests** (`.claude-plugin/plugin.json`, `marketplace.json`), so it also installs with `/plugin install`.
- **Tests**: 12 test files under `tests/` with fixtures cut from real market data, run offline with `unittest`.
- **Data**: standard-library Python reading free public sources (Yahoo Finance chart endpoint, Nasdaq Trader symbol
  lists, SEC EDGAR, the House Clerk). README says no API key. The README itself calls the Yahoo endpoint unofficial.
- **Pipeline**: scanner, news, entry, exit, timemachine, budget, risk, broker, with alerts while a trade is open.
- **Orders**: README says nothing places an order on its own, paper is the default, and an order needs a risk PASS, a
  typed yes and the broker connector's own approval card. The broker script (`ticket.py`) is described as never
  talking to a broker; it renders tickets and keeps a log. Real orders go through a separate broker connector.
- **Claims versus README**: "no signup, no API key" and "paper by default" are in the README. The README's time
  machine is a Monte Carlo replay of the stock's own last 60 days of bars, not a prediction, and its own verdict
  on the example trade is "close to a coin flip". "Winning trades automatically" and the Bloomberg comparison are
  not in the README.
- **Not checked**: that the Python runs, that the tests pass, the correctness of any number, the 10,000-star count's
  authenticity, and any code beyond the files named above.

## Fit with this repo

- This repo has no investing, trading or finance skills (`ls global/skills`: backlog, leads-finder, mine, owa-*,
  prospect, reddit-thread, screenprint, skill-scan, todo-report, transcript-mining).
- A trading pack would be a new family of skills, not a change to an existing one. The skills it would touch: none
  exist. A new one would sit beside the others as `global/skills/trevskills-<name>/`.
- The pack is plain markdown plus stdlib Python, the same stack as this repo, so the format fits. The pack is
  already installable by its own link, so a copy here gains little.
- Ideas worth copying if a trading skill is ever wanted: a staged pipeline where each skill reads the last one's
  file; position size computed from a max loss; a hard gate between a plan and any order; a replay that reports odds
  with its own "not a prediction" caveat; offline fixture tests.

## Verdict

**Copy ideas, do not adopt, build nothing now.** The repo resolves and its README matches the video's skill list,
so the verdict is not "unverified". But the code was only read, not run, and nothing here asks for trading
tooling. If an investing skill is wanted later, start from the gating design above and write a small skill of our own;
do not vendor the pack.

## Risks

- **It can lead to orders.** The order executor is built to place trades through a brokerage connector. This
  note adds no order-placing code, no broker or API integration and no installation of the pack.
- **Paper versus live.** The README defaults to paper, but a user can point it at a live account. Any adoption
  would need paper-only enforced and a human yes for every order.
- **Secrets.** A broker connector needs API keys. Keys belong in environment variables, never in a skill file, a
  chat or this public repo.
- **Unofficial data.** Yahoo's endpoint can lag, change or rate-limit.
- **Hype.** The reel says "winning trades automatically" while its own numbers show roughly even odds. Treat the
  star count and marketing as unverified. The pack says it is not financial advice.
- **Third-party code.** Pasting a link and saying "install skill" runs someone else's scripts with your file access.
  Read before installing.

## Follow-up

Build an investing skill here only if the verdict changes to adopt.
