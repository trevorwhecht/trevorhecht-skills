# trevorhecht-skills

## Git
- The main checkout stays on `main`; scrum jobs branch from `origin/main` and squash-merge their PRs into `main`.
- An edit made in this checkout from a chat is finished in that same chat: commit and push `main`
  (`/trevskills-commitpush`). Never end a chat with uncommitted edits here; every scrum Merge refuses to run while the
  checkout is dirty. Not finishing it now? Put it on the scrum backlog and leave the files alone.
- Never `git reset`, `git rebase` or force-push.

## Tests
- Test command: `/usr/bin/python3 run_tests.py` (from any directory). It runs each `*/skills/*/` folder's `test_*.py`
  suite in its own subprocess and exits 1 when any folder fails or no tests are found.
- Use `/usr/bin/python3`: the owa-usage tests need `time.tzset`, which the default `~/.local/bin/python3` lacks.
