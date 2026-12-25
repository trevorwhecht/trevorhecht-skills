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

    def test_skill_empty_trash_rule(self):
        text = SKILL.read_text()
        self.assertIn("emptying the Trash", description())
        rule = text.split("## Emptying the Trash")[1].split("\n## ")[0]
        for phrase in ("On the main Mac, when Trevor asks to empty the Trash", "empty-trash --apply` right then",
                       "no dry run first and no second approval", "what was removed and the GB freed",
                       "Full Disk Access", "an allow rule for exactly that command",
                       "Never delete the Trash another way"):
            self.assertIn(phrase, rule)
        # An allow rule matches the command string, so the command to run and the rule are the same text.
        command = "~/.claude/skills/trevskills-mac-cleanup/trevskills-mac-cleanup.sh empty-trash --apply"
        self.assertIn(f"run `{command}` right then", rule)
        self.assertIn(f"`Bash({command})`", rule)
        self.assertIn("as its own Bash call", rule)
        script = SKILL.with_name("trevskills-mac-cleanup.sh").read_text()
        stays = "only until the Trash is emptied, which the disk trigger does on its own"
        for doc in (text, script):
            self.assertIn(stays, doc)
            for gone in ("~30 days", "until you empty it", "until he empties it", "Finder → Empty Trash"):
                self.assertNotIn(gone, doc)
        self.assertEqual(text.count("recoverable"), 0)

    def test_stays_under_skill_description_cap(self):
        self.assertLessEqual(len(description()), 1024)


if __name__ == "__main__":
    unittest.main()
