---
name: trevskills-owa-message-check
description: One follow-up check for One With Arts (OWA) work across texts (iMessage/SMS), the onewitharts Gmail and OWA Instagram DMs. Finds who still needs a reply, merges each person across channels, checks the call log, and prints numbered cards with a draft reply for each person. Never sends. Use for /trevskills-owa-message-check, "check my messages", "who needs a reply", "OWA inbox", "follow-up check".
---

# OWA message check

Read-only. This skill reads messages and writes drafts; it never sends, marks read, or edits anything.
Run all three sources every run, even when one looks quiet.

## 1. Gather (all three sources, every run)

Window: the last **30 days**. For threads with a 🌀 contact (customer) that end on **their** message, look back further
(an old customer ask that ended on their side is still open, however old).

**Texts (iMessage/SMS).** `~/Library/Messages/chat.db`, opened read-only (`sqlite3 'file:...?mode=ro' -uri`, or
`sqlite3.connect("file:...?mode=ro", uri=True)`). Scan **every** one-to-one thread from the window, whichever
side spoke last (Trevor-spoke-last threads feed *Stale, not resolved*), not only 🌀 contacts: unsaved numbers and
untagged people ask for work too.
- Many sent texts have `text` NULL and live only in `attributedBody`; a raw query shows them as "[attachment]". Decode
  every such row with messageManager's `decode_attributed_body`
  (`~/Developer/repos/python/messageManager/message_manager/core/imessage.py`) before deciding who spoke last.
  Never call a thread unanswered from the raw `text` column alone.
- Re-check each thread you are about to list right before listing it: if Trevor replied since, it is not waiting.

**Email.** The onewitharts Gmail through the Gmail MCP: `search_threads` (e.g. `newer_than:30d -category:promotions`),
then `get_thread` on each candidate to see who wrote last.

**Instagram DMs.** OWA's Instagram through the Graph API at `graph.facebook.com` (graph.instagram.com rejects this
token) with the Page token `INSTAGRAM_ACCESS_TOKEN` (and the other `INSTAGRAM_*` ids) from the onewitharts repo's
`.env.local`. Load it into the environment in the same shell command that calls `curl`; never print, echo or log the
token. List conversations, then messages per conversation, to see who wrote last and when.

**Call log.** `~/Library/Application Support/CallHistoryDB/CallHistory.storedata`, table `ZCALLRECORD`, opened read-only.
Keep each call's number and date (Core Data dates are seconds since 2001-01-01) for step 4.

## 2. Skip

Drop these before any judgement:
- Contacts tagged 📦 (supplier/vendor/outsourcing) or 💧 (fellow printer).
- Family and friends chatter, social-only contacts. A 🌀 tag can be wrong: before listing someone as a customer, check
  the thread reads like work. A friend with a stray 🌀 is skipped and named in the reply so Trevor can fix the tag.
  Never draft work texts to friends.
- Tapbacks/reactions, short codes and 2FA codes, group chats.
- Newsletters, receipts, notifications, marketing mail.
- An Instagram thread where our only messages are a keyword or a bot button text ("HERO", "Send me the links") sent to
  get a creator's links (reel keyword offers). The other side is a bot (ManyChat), not a customer. First seen: @kopp,
  2026-12-03.

## 3. One card per person

Merge each person across channels into **one card**: one person, one thread of work. If you are already texting
someone, their email or DM about the same work is not a separate item; list every channel in the card title.

Know who they are first. Look each number/handle/email up in Contacts (all sources) and use names, never bare
numbers: the Contacts name, else the business or order name from the thread, else `new number (…1234)` with the last
four digits. A number saved in Contacts means they already know Trevor, so a draft never opens with an introduction.

A person keeps the same number in the follow-up reply of that chat, so "3 send" still means the same card after drafts
are redone, and new people get the next numbers. In a follow-up reply every person still waiting is shown again as a
full card, still in number order down the page. Never "send draft 1?" alone.

## 4. Decide (Jev, not Claude)

Every yes/no about the text itself follows the Jev rule in global CLAUDE.md: ask Jev, and use Claude only to write the
drafts. Pipe one line per person (name, source, last few messages, who spoke last) through
`~/.claude/scripts/jev-rank.py "<question>" --top 1000 --min 0.5` and treat a listed line as yes. Always pass
`--top 1000`: jev-rank prints only its top 10 by default, so the 11th yes would read as no. Flatten each message's
newlines to single spaces first, so each person is exactly one line. Questions:
- "Is this a work ask about printing, an order, a quote, pricing, artwork, pickup or payment?"
- "Does the last message need a reply from Trevor?"
- "Is this work resolved (order placed, paid or picked up, or a clear thanks, all set)?"

Jev reads text only; decide an image from its thread context, never as if seen. If Jev fails, say so in the report
and decide by reading the short list yourself, marking those rows "(no Jev)".

Then place each person:
- **They spoke last, a call after their last message** (call log, same number) → *Maybe sorted by a call*. Its draft
  answers their open item from their last message, written as if the call never happened; it never mentions the call
  and never asks "all good?".
- **They spoke last, a work ask** → *Order asks waiting*. Order asks get a reply the same day, so they go first.
- **They spoke last, needs a reply, not a work ask** → *Other replies waiting*.
- **Trevor spoke last, not resolved, quiet 3+ days, within 30 days** → *Stale, not resolved*.
- Anything else is left out.

## 5. Output

Everything goes inside `## Summary`, right under the call to action, as numbered cards, one per person, never as
tables in the body. Cards are numbered 1, 2, 3 … top to bottom, and the numbers always read in order down the page, so
Trevor can answer "3 send, 7 drop". Order follows section 4's placement: order asks waiting (oldest first), then other
replies waiting (oldest first), then stale, then maybe sorted by a call. No group headings and no `None.` lines.

Card shape, exactly:

```
**3. Sean Franks 🌀 - Text**
- **Draft:** Yo Sean, any thoughts on that quote?
- **Action needed:** pick the hoodie colour first
```

- The bold title line is the number, the name with its emoji, ` - `, and the Source (`Text`, `Email`, `Insta`, or
  several joined with ` + `).
- **Action needed** is left out when there is nothing for Trevor to do but say send. It holds the step before sending
  (update a quote, place the order), the Instagram `Send in the Instagram app (past 24 h).` note, and any question he
  must answer.
- No other field lines (no Waiting, Quiet for, Gist, Last message or What's open lines).
- A `---` line between cards.
- Number with bold text (`**3. Name**`), not markdown list syntax, so a `---` can't restart the count.

## 6. Drafts (the Draft line)

Every card gets a draft in its **Draft** line, written with the `trevskills-email` skill (Trevor's voice, the OWA
profile) for the channel they last used. A multi-line email draft is written on one line with its greeting and sign-off
kept. Stale people get a short nudge; *Maybe sorted by a call* people get a draft that answers their open item from
their last message, as if the call never happened (no mention of the call, no "all good?").

The Draft line holds only the exact text to send, never italics or notes. A step Trevor must do before sending goes in
**Action needed** (left out when there is none). An Instagram person whose last DM from them is over 24 h old gets
`Send in the Instagram app (past 24 h).` in **Action needed** (the API rejects replies after 24 h).

A quote change behind a draft (build a new quote, or update a quote's qty, sizes, prints or garments) is never left for
Trevor as "update quote 311 first". The check itself stays read only; once Trevor decides the card ("5 update the quote
and send"), Claude makes the change in that same chat with the agent quote API (`POST /api/quotes/agent`, the same run
on dev first) or the quote builder, opens every mockup, and puts the order link in the draft. **Action needed** then
holds only what Trevor must decide (a colour, a price he hasn't OK'd).

The skill never sends anything. Trevor sends each draft himself.

## Example

```
**1. Sam (Corner Café 🌀) - Text + Email**
- **Draft:** Hey Sam, 48 totes one color comes to ... Want me to send a mockup?
- **Action needed:** pick the tote colour first

---

**2. Dana 🌀 - Insta**
- **Draft:** Hey Dana, yes we can have them Thursday.
```

## Out of scope

Sending, scheduled or automatic runs, and other businesses' inboxes.
