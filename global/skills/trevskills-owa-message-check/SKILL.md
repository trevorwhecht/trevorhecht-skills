---
name: trevskills-owa-message-check
argument-hint: "[urgent]"
description: One follow-up check for One With Arts (OWA) work across texts (iMessage/SMS), the onewitharts Gmail and OWA Instagram DMs. Finds who still needs a reply, merges each person across channels, checks the call log, and prints numbered cards with a draft reply for each person. Sends nothing before Trevor's OK. Use for /trevskills-owa-message-check, "check my messages", "who needs a reply", "OWA inbox", "follow-up check". Add "urgent" for only the replies that can't wait.
---

# OWA message check

This skill reads messages and writes drafts; it never sends or marks read before Trevor's OK (section 6). Its writes are the new quotes of section 6
(dev first, then live), closing a 📬 hand-off Trevor resolved (section 5), and a vendor payment he ticked, or the text
to him when it can't be paid (section 0).
Run all four sources (texts, email, Instagram, WhatsApp) every run, even when one looks quiet.

## Urgent mode (/trevskills-owa-message-check urgent)

When the arguments hold `urgent` (Trevor 2026-12-16, after a 20 minute run that listed ten people: "Urgent respinses
shouldnt be taking you 20 minutes"):
- **Speed.** Cards print within about 5 minutes. Read all sources in parallel in one pass, with one re-check of the
  listed threads right before the reply. No side research first (art images, live stock, past orders, invoice PDFs):
  look up only a fact the draft itself states as true. Anything else not checked is one line in **Action needed**.
- Gather the same four sources and the call log, but only the last **7 days** (no older 🌀 look back).
- Run section 4 as usual, then ask Jev one more question about each person who spoke last (`--top 1000 --min 0.5`, a
  listed line is yes): "Does this need Trevor's reply today: they are ready to pay or have approved a quote, a pickup,
  deadline or event is within 3 days, something is wrong with their order, they just moved a quote or new order forward
  (picked a blank or colour, sent sizes or quantities, asked to fit a run in, approved a mockup), or it is a new order
  of about 100 pieces or more? Answer no when their last message only confirms something already done or asks nothing
  of Trevor today (a deposit sent, a thanks, a "don't tell anyone"), even when the order is open."
- Never list a person whose last message only confirms something already done or asks nothing of Trevor today (Trevor
  2026-12-10, on a customer who had texted only that her deposit was sent: "no NEED THIS IS NOT URGENT!"). They wait
  for the full check.
- List only *Plans to confirm* and the people that question says yes to, at most about 6 cards. Never *Stale, not
  resolved* or *Maybe sorted by a call*.
- Never list a customer who is slow to pay or still owes when their ask is small (the private customer difficulty
  memory note says who).
- A customer whose last message moves a quote or new order forward is listed, dated or not: they picked a blank or
  colour, sent sizes or quantities, asked to fit a run in, or approved a mockup. Only a quote still being worked out
  with no such step (art not settled, a general question about options) stays under "Can wait". Those people go in
  one line of names under the cards ("Can wait: ...").
- A missing vector (both cases in section 1's art paragraph) is always listed: even when the urgent Jev question says
  no, when Trevor spoke last, when art is not settled (never left under "Can wait"), and when the card cap is already
  full. Checking file types for this is not the side research the Speed bullet bans. It does not override the two
  never-list bullets above: a confirm-only last message, or a slow payer's small ask.
- Urgent cards rank: vendor blockers (section 0), then customers moving a new order forward, then replies about an
  order already placed (a pickup time, an add on, a "done today" update, someone who already said when their part
  happens), then a customer the private customer difficulty memory note says wastes Trevor's time. (Why, Trevor
  2026-12-16: he named two new orders as urgent, ahead of replies about placed orders and a customer who wasted his
  time. Backlog #gvx6, rank by profit at stake, changes the full run later.)
- No quote is built in an urgent run (section 6 "New quotes are built during the check" is for the full run).
  **Action needed** names the quote to build after the reply.
- Section 0 runs first, as in every run. Everything else (cards, ranking, numbering, drafts, the no-Jev fallback)
  follows sections 0 and 4 to 6 unchanged, for the listed people only, except the quote building above.

## 0. Vendor blockers (first, every run, urgent too)

Read vendor mail and texts from the last 3 days: 📦 contacts, and vendor or carrier senders (invoices, "payment due",
"ready to pick up", "shipped", tracking, a vendor question to Trevor). Ask Jev of each (`--top 1000 --min 0.5`): "Is
this a vendor message that blocks blanks or supplies for a customer order: an unpaid invoice or payment due, an order
ready to pick up, a vendor question with no reply from Trevor, or blanks not yet shipped or with no tracking?"

Each yes becomes a card at the very top, before *Plans to confirm*, numbered like every card. Its title is the vendor
and its order number, its **Action needed** holds the step (pay, pick up, answer) and the bare pay or order link from
the message, and its **Draft** is the reply to the vendor when one is needed (left out when the step is only a
payment). Name the customer orders waiting on that shipment when the vendor's line items match an open OWA order's
blanks.

Before making a card, group the vendor's messages by order number. A yes makes a card only when no later message in
the 3 day window resolves it, and each blocker is resolved by its own kind of message: an unpaid invoice or payment
due only by a payment receipt or paid confirmation from the vendor (Trevor saying he paid is not proof), an order ready
to pick up only by a pickup confirmation, a vendor question only by a Trevor reply that answers it (a question back
does not count), and blanks not yet shipped or with no tracking only by a shipped notice with tracking. A later
message that does not match leaves the blocker open: a Trevor question or reply after an unpaid invoice does not
resolve it, and a payment receipt does not resolve blanks that have not shipped. One order can hold several blockers
at once (unpaid and unshipped): each is checked against its own resolver, the card stays while any of them is open,
and its **Action needed** lists only the open steps. Resolved ones are left out. Only the cards that survive this
check are open blockers.

**An unpaid invoice that blocks blanks is paid in the run, never left as a bare "pay" line** (Trevor 2026-12-10: "next
time i would have liked you to handle the pay and if you couldnt i would have like to been notified"). Before the reply,
the first question of the run is a tick box (AskUserQuestion, multiSelect), one per invoice: "Pay $<amount> <what> on
<vendor> #<order> with the card on file?" On his tick, check the vendor's own page in the OWA Chrome profile still shows
that amount unpaid, pay it there in this same chat, then read back the receipt and tracking onto the card. Never type a
card number, and never press pay a second time when no receipt shows. When Claude can't pay (no saved card, a sign in
only Trevor can do, a page error), the card's **Action needed** says why, and Claude texts Trevor at once with the
vendor, amount and link: `~/.claude/scripts/imsg-send.sh` to his own number (the one that script lets hold a link), the
text starting with 🌀. An unticked invoice stays on its card, marked not ticked.

## 1. Gather (all four sources, every run)

Window: the last **30 days**. For threads with a 🌀 contact (customer) that end on **their** message, look back further
(an old customer ask that ended on their side is still open, however old).

**Texts (iMessage/SMS).** `~/Library/Messages/chat.db`, opened read-only (`sqlite3 'file:...?mode=ro' -uri`, or
`sqlite3.connect("file:...?mode=ro", uri=True)`). Scan **every** one-to-one thread from the window, whichever
side spoke last (Trevor-spoke-last threads feed *Stale, not resolved*), not only 🌀 contacts: unsaved numbers and
untagged people ask for work too. Also read the window's group chats (chat guid with `;+;`) when one member is a 🌀
contact or a person who already has a card. Merge each such group's messages into that person's card, and decide who
spoke last across the one-to-one thread and the group together (Hayden 2026-12-14: the meeting time was asked in the
group).
- Many sent texts have `text` NULL and live only in `attributedBody`; a raw query shows them as "[attachment]". Decode
  every such row with messageManager's `decode_attributed_body`
  (`~/Developer/repos/python/messageManager/message_manager/core/imessage.py`) before deciding who spoke last.
  Never call a thread unanswered from the raw `text` column alone.
- Re-check each thread you are about to list right before listing it: if Trevor replied since, it is not waiting.

**Email.** The onewitharts Gmail through the Gmail MCP: `search_threads` (e.g. `newer_than:30d -category:promotions`),
then `get_thread` on each candidate to see who wrote last.
When a customer's art comes up, list every file they sent on every channel, share emails included, and say whether a
vector (.ai .pdf .eps .svg) is among them. A PNG or JPG is used only when the customer can't give a vector, so with
none found the draft asks them for one (Trevor 2026-12-10: "we only use png's if customer CANT provide vector").
A new inquiry with no vector is a reply that can't wait: a print ask with no order placed yet, with no vector on any
channel and none on file from a past order. Until someone has asked that person for a vector, they are listed whoever
spoke last (under *Order asks waiting*) and the draft asks for the vector. Once asked and not yet answered, this rule no
longer lists them, so a re-run does not ask twice. A 1 piece name embroidery ask is left to its section 4 rule.
When the customer says they have no vector, or won't send one (they send only a PNG or JPG again after being asked, or
decline), that reply also can't wait: they are listed whoever spoke last and the draft offers to vectorize their art
for $10 a design. Once that offer has been made and not yet answered, this rule no longer lists them.
Once the customer has no vector or won't send one, the $10 per design goes on the quote: a custom setup line
"Vectorize art" in the quote builder, rate $10, qty = the number of designs that need it. That means they said so, or
sent only a PNG or JPG again after being asked: a customer not yet asked, or who has not answered the ask, gets no
line, on the quote or in **Action needed**. A design is counted once however many spots or garments it prints on, and
a design with a vector is not counted. On a quote the check builds, Claude adds that line in the quote builder before
the link goes in the draft, after checking the quote has no "Vectorize art" line (a `replayed: true` quote may already
hold it). On a quote Trevor already sent, and in an urgent run where no quote exists yet, **Action needed** names the
$10 per design line instead.

**Instagram DMs.** OWA's Instagram through the Graph API at `graph.facebook.com` (graph.instagram.com rejects this
token) with the Page token `INSTAGRAM_ACCESS_TOKEN` (and the other `INSTAGRAM_*` ids) from the onewitharts repo's
`.env.local`. Load it into the environment in the same shell command that calls `curl`; never print, echo or log the
token. List conversations, then messages per conversation, to see who wrote last and when.

**WhatsApp.** `~/Library/Group Containers/group.net.whatsapp.WhatsApp.shared/ChatStorage.sqlite`, opened read-only
like chat.db (`sqlite3 'file:...?mode=ro' -uri`). Tables `ZWAMESSAGE`, `ZWACHATSESSION`, `ZWAGROUPMEMBER`; a group's
session id ends `@g.us`; skip `status@broadcast`. Merge each person into their one card as usual (Luis at Cotton
Collective texts and is in a WhatsApp team group with Trevor since 2026-12-09). A card whose newest talk is on WhatsApp
says `Send on WhatsApp on your phone.` in **Action needed**: nothing sends on WhatsApp (messageManager job 336 hard
rule, ban risk).

**Call log.** `~/Library/Application Support/CallHistoryDB/CallHistory.storedata`, table `ZCALLRECORD`, opened read-only.
Keep each call's number and date (Core Data dates are seconds since 2001-01-01) for step 4.

## 2. Skip

Drop these before any judgement:
- Contacts tagged 📦 (supplier/vendor/outsourcing) or 💧 (fellow printer) are not dropped outright. List one when they
  spoke last and Jev says their last message needs a reply from Trevor (*Other replies waiting*, or *Order asks
  waiting* for work they send in), never as *Stale, not resolved*. Their drafts use the trevskills-email vendors or
  outsourcing notes.
- Family and friends chatter, social-only contacts. A 🌀 tag can be wrong: before listing someone as a customer, check
  the thread reads like work. A friend with a stray 🌀 is skipped and named in the reply so Trevor can fix the tag.
  Never draft work texts to friends.
- Tapbacks/reactions, short codes and 2FA codes, group chats with no 🌀 member and no carded person.
- Newsletters, receipts, notifications, marketing mail, except as section 0 reads them. A file share email (Google Drive
  "Item shared with you" from drive-shares-dm-noreply@google.com, shown as "<Name> (via Google Drive)", Dropbox,
  WeTransfer, Box) is the customer's own message, never a notification: merge it into that person by name (it often
  carries a second email of theirs) and list the shared file on their card.
- An Instagram thread where our only messages are a keyword or a bot button text ("HERO", "Send me the links") sent to
  get a creator's links (reel keyword offers). The other side is a bot (ManyChat), not a customer. First seen:
  @somecreator, 2026-12-03.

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
- "Is this conversation ready for a quote: the garment, its colour, a quantity (or sizes) and the print spot are all
  known, and the art is on file or was sent?"
- "Does this thread set up a meeting, shop visit, pickup, drop off or call for a named day or date?"

Jev reads text only; decide an image from its thread context, never as if seen. If Jev fails, say so in the report
and decide by reading the short list yourself, marking those rows "(no Jev)".

For each yes on that last question, read the day out of the thread and turn it into a date, counting from the date of the
message that named it ("Monday" texted on a Saturday is two days later).

Then place each person, taking the first line that fits:
- **A plan dated today or tomorrow, and no message since locks a time on that day** → *Plans to confirm*, whoever spoke
  last, even when Jev says no reply is needed or the work is resolved. An open window ("anytime after 12") is not a
  locked time, and their "I will text you first" is never a reason to wait.
- **They spoke last, a call after their last message** (call log, same number) → *Maybe sorted by a call*. Its draft
  answers their open item from their last message, written as if the call never happened; it never mentions the call
  and never asks "all good?".
- **A missing vector to ask for or offer on** (either case in section 1's art paragraph), whoever spoke last →
  *Order asks waiting*.
- **They spoke last, a work ask** → *Order asks waiting*. Order asks get a reply the same day.
- **They spoke last, needs a reply, not a work ask** → *Other replies waiting*.
- **Trevor spoke last, not resolved, quiet 3+ days, within 30 days** → *Stale, not resolved*.
- Anything else is left out.

Then rank every person still listed, with `--top 1000 --min 0` so every line gets a score: "How much profit rides on a
reply from Trevor right now? More pieces, more prints and a bigger order total rank higher; blanks with no prints and
1 piece asks rank lowest." Each person's line carries their order facts (pieces, print count, total from
`GET /api/quotes/agent/lines` for an order link in the thread). That score orders the cards (section 5), nothing else.

**A 1 piece name embroidery ask** (a name on a stocking or hat) gets no card: Claude texts them for the exact name and a
font (a name they already gave is not asked again), queues a simple text digitize job on the edit board, and texts back
the mockup. Never invite them in or set a drop off before they approve the mockup. The card list names it in one
handled line.

## 5. Output

Everything goes inside `## Summary`, right under the call to action, as numbered cards, one per person, never as
tables in the body. Cards are numbered 1, 2, 3 … top to bottom, and the numbers always read in order down the page, so
Trevor can answer "3 send, 7 drop". Vendor blocker cards (section 0) come first. Every other card, *Plans to confirm*
included, is one list ranked by the section 4 profit score, highest first; a *Plans to confirm* card for today breaks a
tie only. A tie, or
every card when Jev fails (marked "(no Jev)"), goes most recent last message first. Section 4's placement decides who is
listed, not the order. A follow-up reply keeps the first reply's order (section 3) and adds new people at the end. No
group headings and no `None.` lines.

Card shape, exactly:

```
**3. Alex 🌀 - Text**
- **Draft:** Yo Alex, any thoughts on that quote?
- **Action needed:** pick the hoodie colour first
```

- The bold title line is the number, the name with its emoji, ` - `, and the Source (`Text`, `Group text`, `Email`,
  `Insta`, `WhatsApp`, or several joined with ` + `). A card whose newest work talk is in a group chat gets its draft for the group
  (the title names the other members), never a 1:1 text.
- **Action needed** is left out when there is nothing for Trevor to do but say send. It holds the step before sending
  (update a quote, place the order) and any question he must answer.
- No other field lines (no Waiting, Quiet for, Gist, Last message or What's open lines).
- A `---` line between cards.
- Number with bold text (`**3. Name**`), not markdown list syntax, so a `---` can't restart the count.

**Close the hand-off in the same turn.** When a card is marked resolved, or Trevor answers a card with drop, skip,
nothing (or says he answered it himself), close that person's open 📬 sendwatch hand-off before the reply ends:
`.venv/bin/python scripts/close_handoff.py <thread id or label>` from `~/Developer/repos/python/messageManager`, with
`--sent` when he answered it. Never ask about that draft again (Trevor 2026-12-09: "I TOLD YOU To drop this! you
shouldnt ask me again about a draft if i already told you what to do").

## 6. Drafts (the Draft line)

Every card gets a draft in its **Draft** line, written with the `trevskills-email` skill (Trevor's voice, the OWA
profile) for the channel they last used. A multi-line email draft is written on one line with its greeting and sign-off
kept. *Plans to confirm* people get a draft that checks the plan is still on and asks for a
time ("still on for today? what time works?", or "tomorrow"). Stale people get a short nudge; *Maybe sorted by a call* people get a draft that answers their open item from
their last message, as if the call never happened (no mention of the call, no "all good?").

A draft that tells a customer their order is ready, printed or done is written only after checking the blanks are in
hand: no open section 0 blocker for that order (one that survived the resolved check), and no unshipped or unpaid vendor order holding its blanks. When they
are not, the draft gives an honest delay instead, and the card's **Action needed** points to the section 0 card.

A person who asks whether we can get a product or colour ("could you make 50 to 100 headbands, neon green?") gets the
answer checked before the draft is written: active OWA blanks (BlankMaster and its variant colours), then the S&S API
(`/v2/styles`, `/v2/products` by styleid, creds in onewitharts `.env.local`) and SanMar (`pullSanMarStyleList`, then
`fetchSanMarStyleVariants`). The draft gives the answer: the style, the colours it really comes in, and the closest match
when the asked colour isn't carried. For a giveaway, a promo or any ask that names no brand, it leads with the cheapest
style that fits (candidates sorted by cost, SanMar and S&S together; Trevor 2026-12-10: "could we really not find a
cheaper option???", a $4.60 S&S headband was offered while SanMar STA35 cost $1.78). A draft never offers only one style:
a pricier one (a brand, a better fabric) may be offered, but the cheapest style that fits always goes next to it, so the
price never scares the customer off (Trevor 2026-12-10: "NEVER give someone only one option like that again"). The draft
never says "let me check" and never asks Trevor to look; the blank, cost and stock go on the card's **Action needed**
line for his OK.

The Draft line holds only the exact text to send, never italics or notes. A step Trevor must do before sending goes in
**Action needed** (left out when there is none).

**Instagram past 24 h.** The API rejects replies to a person whose last DM from them is over 24 h old; OWA's Instagram
web inbox has no such limit. Their card says nothing about it in **Action needed**. Once Trevor OKs that draft in chat,
Claude sends it from the web inbox in the onewitharts Chrome profile: the chrome-here check first
(`~/.claude/scripts/chrome-here.sh`), open `instagram.com/direct/inbox`, open the thread, type the draft, press Enter,
read the thread back to see it sent, close the tab.

**New quotes are built during the check**, without waiting for Trevor, for a listed person (section 4) whose thread Jev
calls ready for a quote and holds no quote yet that covers that ask. No agent route lists a customer's orders or quotes:
an order link in the thread (`/order/<id>`) is a quote already made, so read its lines with
`GET /api/quotes/agent/lines?orderId=<id>` to see whether it covers the ask. `POST /api/quotes/agent` on dev first, then
the identical body and `Idempotency-Key` on live, then open every mockup and put the order link in that card's draft.
The key is built only from values that stay the same on every run, with designs numbered in the order the thread first
names them: `msgcheck:<contact>:<date>:<design number>`. `<contact>` is the phone, else the handle, else the email (the
first one that exists, always in that order). `<date>` is the Pacific (America/Los_Angeles) calendar date of the message
that made the ask, never the date of the run. The body is fixed too: the order name is built from fixed parts (the
customer name and design number from the thread), never from the run date or time, a counter or a random value.
A 200 with
`replayed: true` is the quote an earlier run built, so use its link; a 409 means that key already built a quote from a
different body, so none is built and **Action needed** says that quote exists. OWA quote rules:
- One quote per design, every line reusing that design, with a real order name.
- Art already on file is reused from the customer's past order.
- A screen already on file is priced at the combined tier, with no new screen or film.

Never guess: a colour, style or size the thread does not settle (a colour the style does not come in, "teal" with no past
order naming it) is asked in **Action needed**, and that quote is not built. Use the colour and style the customer bought
before when the thread points to it ("more teal" and a past order of 5001 Atlantic). What the create API can't make
(customer provided garments, different prints on different garments of one quote, a design whose screen is already on
file, since the API always bills new screens and film, edits to a quote the customer already has) is not built either:
**Action needed** names it for Trevor.

A change to a quote he already sent (qty, sizes, prints or garments) still waits for his decision on the card, and is
never left for him as "update quote 311 first". Once he decides ("5 update the quote
and send"), Claude makes the change in that same chat with the agent quote API (`POST /api/quotes/agent/update`, the same run
on dev first) or the quote builder, opens every mockup, and puts the order link in the draft. **Action needed** then
holds only what Trevor must decide (a colour, a price he hasn't OK'd).

The skill sends nothing before Trevor's OK. Trevor sends each draft himself. The exceptions are an Instagram draft past
24 h that he OKs (above), the 1 piece name embroidery ask in section 4, which Claude handles itself, and section 0's text
to Trevor about an invoice Claude could not pay.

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

Sending without Trevor's OK, scheduled or automatic runs, and other businesses' inboxes.
