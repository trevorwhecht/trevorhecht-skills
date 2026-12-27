"""SKILL.md quote building rules. Run: python3 -m unittest discover -s global/skills/trevskills-owa-message-check -p 'test_*.py'"""
import re
import unittest
from pathlib import Path

SKILL = Path(__file__).with_name("SKILL.md")


def drafts_section():
    text = SKILL.read_text()
    return text[text.index("## 6. Drafts"):text.index("## Example")]


def flat(text):
    return re.sub(r"\s+", " ", text)


class NewQuotes(unittest.TestCase):
    def test_create_sends_a_stable_idempotency_key_on_dev_and_live(self):
        section = flat(drafts_section())
        for phrase in (
            "identical body and `Idempotency-Key` on live",
            "values that stay the same on every run",
            "`replayed: true` is the quote an earlier run built",
            "a 409 means that key already built a quote",
        ):
            self.assertIn(phrase, section)

    def test_key_uses_pacific_date_and_fixed_contact_order(self):
        section = flat(drafts_section())
        for phrase in (
            "`msgcheck:<contact>:<date>:<design number>`",
            "the phone, else the handle, else the email",
            "Pacific (America/Los_Angeles) calendar date of the message that made the ask, never the date of the run",
            "never from the run date or time, a counter or a random value",
        ):
            self.assertIn(phrase, section)

    def test_existing_quote_is_found_from_an_order_link_in_the_thread(self):
        section = flat(drafts_section())
        self.assertIn("No agent route lists a customer's orders or quotes", section)
        self.assertIn("`GET /api/quotes/agent/lines?orderId=<id>`", section)
        self.assertNotIn("check the customer's orders on the agent API `/lines`", section)

    def test_screen_on_file_is_not_built_by_the_create_api(self):
        section = flat(drafts_section())
        cant_make = section[section.index("What the create API can't make"):]
        cant_make = cant_make[:cant_make.index("is not built either")]
        self.assertIn("a design whose screen is already on file", cant_make)

    def test_quotes_are_built_only_for_listed_people(self):
        self.assertIn("for a listed person (section 4)", flat(drafts_section()))


class UrgentMode(unittest.TestCase):
    def test_urgent_mode_lists_only_what_cannot_wait(self):
        text = SKILL.read_text()
        self.assertIn('argument-hint: "[urgent]"', text)
        section = flat(text[text.index("## Urgent mode"):text.index("## 1. Gather")])
        for phrase in (
            "last **7 days**",
            "Does this need Trevor's reply today: they are ready to pay or have approved a quote, a pickup, "
            "deadline or event is within 3 days, something is wrong with their order, they just moved a quote or "
            "new order forward (picked a blank or colour, sent sizes or quantities, asked to fit a run in, "
            "approved a mockup), or it is a new order of about 100 pieces or more?",
            "List only *Plans to confirm* and the people that question says yes to, at most about 6 cards. "
            "Never *Stale, not resolved* or *Maybe sorted by a call*.",
            "Cards print within about 5 minutes",
            "No side research first",
            "No quote is built in an urgent run",
            "Those people go in one line of names under the cards",
            "Never list a customer who is slow to pay or still owes when their ask is small",
        ):
            self.assertIn(phrase, section)


    def test_a_customer_moving_an_order_forward_is_listed_with_no_date(self):
        text = SKILL.read_text()
        section = flat(text[text.index("## Urgent mode"):text.index("## 1. Gather")])
        for phrase in (
            "A customer whose last message moves a quote or new order forward is listed, dated or not",
            "Only a quote still being worked out with no such step (art not settled, a general question about "
            "options) stays under \"Can wait\"",
        ):
            self.assertIn(phrase, section)
        self.assertNotIn("a new ask, with no due date", section)

    def test_a_message_that_only_confirms_something_done_is_never_urgent(self):
        text = SKILL.read_text()
        section = flat(text[text.index("## Urgent mode"):text.index("## 1. Gather")])
        for phrase in (
            "Answer no when their last message only confirms something already done or asks nothing of Trevor today",
            "Never list a person whose last message only confirms something already done or asks nothing of Trevor "
            "today",
            "They wait for the full check.",
        ):
            self.assertIn(phrase, section)

    def test_urgent_cards_rank_new_orders_before_placed_orders_and_difficult_customers(self):
        text = SKILL.read_text()
        section = flat(text[text.index("## Urgent mode"):text.index("## 1. Gather")])
        self.assertIn(
            "Urgent cards rank: vendor blockers (section 0), then customers moving a new order forward, then "
            "replies about an order already placed", section)
        self.assertIn("then a customer the private customer difficulty memory note says wastes Trevor's time", section)


def art_paragraph():
    text = SKILL.read_text()
    return flat(text[text.index("When a customer's art comes up"):text.index("**Instagram DMs.**")])


class VectorAsk(unittest.TestCase):
    def test_new_inquiry_with_no_vector_cannot_wait_and_is_asked_once(self):
        section = art_paragraph()
        for phrase in (
            "say whether a vector (.ai .pdf .eps .svg) is among them",
            "we only use png's if customer CANT provide vector",
            "A new inquiry with no vector is a reply that can't wait",
            "a print ask with no order placed yet, with no vector on any channel and none on file from a past order",
            "Until someone has asked that person for a vector, they are listed whoever spoke last (under "
            "*Order asks waiting*) and the draft asks for the vector",
            "Once asked and not yet answered, this rule no longer lists them, so a re-run does not ask twice",
            "A 1 piece name embroidery ask is left to its section 4 rule",
        ):
            self.assertIn(phrase, section)

    def test_no_vector_or_wont_send_gets_the_ten_dollar_offer(self):
        section = art_paragraph()
        for phrase in (
            "says they have no vector, or won't send one (they send only a PNG or JPG again after being asked, or "
            "decline)",
            "that reply also can't wait",
            "the draft offers to vectorize their art for $10 a design",
            "Once that offer has been made and not yet answered, this rule no longer lists them",
        ):
            self.assertIn(phrase, section)

    def test_urgent_mode_always_lists_a_missing_vector(self):
        text = SKILL.read_text()
        section = flat(text[text.index("## Urgent mode"):text.index("## 0. Vendor")])
        for phrase in (
            "- A missing vector (both cases in section 1's art paragraph) is always listed",
            "even when the urgent Jev question says no",
            "when Trevor spoke last",
            "when art is not settled (never left under \"Can wait\")",
            "when the card cap is already full",
            "Checking file types for this is not the side research the Speed bullet bans",
            "It does not override the two never-list bullets above: a confirm-only last message, or a slow "
            "payer's small ask",
        ):
            self.assertIn(phrase, section)

    def test_section_4_places_a_missing_vector_whoever_spoke_last(self):
        text = SKILL.read_text()
        section = flat(text[text.index("## 4. Decide"):text.index("## 5. Output")])
        line = (
            "- **A missing vector to ask for or offer on** (either case in section 1's art paragraph), whoever spoke "
            "last → *Order asks waiting*."
        )
        self.assertIn(line, section)
        self.assertLess(section.index(line), section.index("Anything else is left out"))

    def test_vectorizing_goes_on_the_quote_once_per_design(self):
        section = art_paragraph()
        for phrase in (
            "Once the customer has no vector or won't send one, the $10 per design goes on the quote",
            "That means they said so, or sent only a PNG or JPG again after being asked: a customer not yet asked, or "
            "who has not answered the ask, gets no line, on the quote or in **Action needed**",
            'a custom setup line "Vectorize art" in the quote builder, rate $10, qty = the number of designs that '
            "need it",
            "A design is counted once however many spots or garments it prints on",
            "a design with a vector is not counted",
        ):
            self.assertIn(phrase, section)

    def test_vectorize_line_is_never_doubled_and_a_sent_quote_waits(self):
        section = art_paragraph()
        for phrase in (
            "On a quote the check builds, Claude adds that line in the quote builder before the link goes in the draft",
            'after checking the quote has no "Vectorize art" line (a `replayed: true` quote may already hold it)',
            "On a quote Trevor already sent, and in an urgent run where no quote exists yet, **Action needed** names "
            "the $10 per design line instead",
        ):
            self.assertIn(phrase, section)


class VendorBlockers(unittest.TestCase):
    def test_vendor_blockers_come_first_and_cards_lead_the_list(self):
        text = SKILL.read_text()
        section = flat(text[text.index("## 0. Vendor blockers"):text.index("## 1. Gather")])
        for phrase in (
            "Is this a vendor message that blocks blanks or supplies for a customer order: an unpaid invoice or "
            "payment due, an order ready to pick up, a vendor question with no reply from Trevor, or blanks not yet "
            "shipped or with no tracking?",
            "before *Plans to confirm*",
        ):
            self.assertIn(phrase, section)
        self.assertIn("group the vendor's messages by order number", section)
        self.assertIn("no later message in the 3 day window resolves it", section)
        self.assertIn("sections 0 and 4 to 6", flat(text[text.index("## Urgent mode"):text.index("## 0. Vendor")]))

    def test_each_blocker_has_its_own_resolver(self):
        text = SKILL.read_text()
        section = flat(text[text.index("## 0. Vendor blockers"):text.index("## 1. Gather")])
        for phrase in (
            "an unpaid invoice or payment due only by a payment receipt or paid confirmation from the vendor",
            "an order ready to pick up only by a pickup confirmation",
            "a vendor question only by a Trevor reply that answers it",
            "blanks not yet shipped or with no tracking only by a shipped notice with tracking",
            "A later message that does not match leaves the blocker open",
            "a Trevor question or reply after an unpaid invoice does not resolve it",
            "a payment receipt does not resolve blanks that have not shipped",
        ):
            self.assertIn(phrase, section)
        self.assertNotIn("a payment receipt, shipped with tracking, a pickup confirmation, or a Trevor reply", section)

    def test_one_order_can_hold_several_blockers(self):
        text = SKILL.read_text()
        section = flat(text[text.index("## 0. Vendor blockers"):text.index("## 1. Gather")])
        for phrase in (
            "One order can hold several blockers at once",
            "each is checked against its own resolver",
            "the card stays while any of them is open",
            "**Action needed** lists only the open steps",
        ):
            self.assertIn(phrase, section)

    def test_an_unpaid_invoice_is_asked_paid_or_texted_never_left_as_a_bare_pay_line(self):
        text = SKILL.read_text()
        section = flat(text[text.index("## 0. Vendor blockers"):text.index("## 1. Gather")])
        for phrase in (
            'never left as a bare "pay" line',
            '"Pay $<amount> <what> on <vendor> #<order> with the card on file?"',
            "read back the receipt and tracking",
            "Never type a card number",
            "Claude texts Trevor at once with the vendor, amount and link",
        ):
            self.assertIn(phrase, section)

    def test_vendor_and_printer_contacts_are_no_longer_dropped_outright(self):
        text = SKILL.read_text()
        skip = flat(text[text.index("## 2. Skip"):text.index("## 3. One card")])
        self.assertIn("are not dropped outright", skip)
        self.assertIn("never as *Stale, not resolved*", skip)

    def test_ready_drafts_check_the_blanks_are_in_hand(self):
        self.assertIn("only after checking the blanks are in hand", flat(drafts_section()))


class InstagramPastWindow(unittest.TestCase):
    def test_an_okd_draft_past_24h_is_sent_from_the_web_inbox(self):
        text = SKILL.read_text()
        drafts = flat(drafts_section())
        for phrase in (
            "Once Trevor OKs that draft in chat, Claude sends it from the web inbox in the onewitharts Chrome profile",
            "`~/.claude/scripts/chrome-here.sh`",
            "`instagram.com/direct/inbox`",
            "read the thread back to see it sent, close the tab",
            "The skill sends nothing before Trevor's OK",
        ):
            self.assertIn(phrase, drafts)
        self.assertNotIn("Send in the Instagram app", text)


class ProductAvailability(unittest.TestCase):
    def test_availability_asks_are_checked_before_drafting_with_a_cheapest_and_a_second_option(self):
        drafts = flat(drafts_section())
        for source in ("BlankMaster", "/v2/styles", "/v2/products", "pullSanMarStyleList", "fetchSanMarStyleVariants"):
            self.assertIn(source, drafts)
        self.assertIn("the closest match when the asked colour isn't carried", drafts)
        self.assertIn("leads with the cheapest style that fits", drafts)
        self.assertIn("never offers only one style", drafts)
        self.assertIn('never says "let me check" and never asks Trevor to look', drafts)
        self.assertIn("the blank, cost and stock go on the card's **Action needed** line", drafts)


class ProfitRanking(unittest.TestCase):
    def test_cards_rank_by_profit_and_one_piece_name_asks_are_handled_without_a_card(self):
        text = SKILL.read_text()
        decide = flat(text[text.index("## 4. Decide"):text.index("## 5. Output")])
        output = flat(text[text.index("## 5. Output"):text.index("## 6. Drafts")])
        self.assertIn("How much profit rides on a reply from Trevor right now?", decide)
        self.assertIn("blanks with no prints and 1 piece asks rank lowest", decide)
        self.assertIn("GET /api/quotes/agent/lines", decide)
        self.assertIn("gets no card", decide)
        self.assertIn("Never invite them in or set a drop off before they approve the mockup", decide)
        self.assertIn("Vendor blocker cards (section 0) come first", output)
        self.assertIn("a *Plans to confirm* card for today breaks a tie only", output)
        self.assertNotIn("*Plans to confirm* cards always come first", output)


if __name__ == "__main__":
    unittest.main()
