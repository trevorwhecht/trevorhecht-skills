"""SKILL.md description triggers. Run: python3 -m unittest discover -s macos/skills/trevskills-mac-cleanup -p 'test_*.py'"""
import re
import unittest
from pathlib import Path

SKILL = Path(__file__).with_name("SKILL.md")


def description():
    match = re.search(r"^description: (.+)$", SKILL.read_text(), re.M)
    return match.group(1)


class Description(unittest.TestCase):
    def test_names_oauth_extension_audit_and_account_acting_alone(self):
        desc = description()
        for phrase in ("connected accounts (OAuth)", "Chrome extensions", "account acting on its own"):
            self.assertIn(phrase, desc)

    def test_stays_under_skill_description_cap(self):
        self.assertLessEqual(len(description()), 1024)


if __name__ == "__main__":
    unittest.main()
