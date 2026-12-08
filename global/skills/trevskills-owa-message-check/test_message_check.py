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


if __name__ == "__main__":
    unittest.main()
