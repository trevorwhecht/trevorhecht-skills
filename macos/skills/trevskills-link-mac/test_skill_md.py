import re
import unittest
from pathlib import Path

SKILL = Path(__file__).with_name("SKILL.md")


def chrome_guard_step():
    text = SKILL.read_text()
    steps = text.split("## Steps", 1)[1].split("\n## ", 1)[0]
    m = re.search(r"^7\. \*\*Chrome guard\.?\*\*.*?(?=^\d+\. |\Z)", steps, re.S | re.M)
    if not m:
        raise AssertionError("no step 7 headed **Chrome guard** in ## Steps")
    return steps, m.group(0)


class ChromeGuardStep(unittest.TestCase):
    def test_names_files(self):
        steps, step = chrome_guard_step()
        self.assertLess(steps.index("shop.py setup <alias>"), steps.index(step))
        for path in ("~/.claude/hooks/chrome-guard.py", "~/.claude/hooks/chrome-guard.test.sh",
                     "~/.claude/scripts/chrome-here.sh", "everyone/chrome-devices", "~/.local/bin/chrome-devices"):
            self.assertIn(path, step)
        self.assertIn("scp", step)
        self.assertIn("chmod +x", step)

    def test_names_hooks(self):
        _, step = chrome_guard_step()
        for word in ("PreToolUse", "PostToolUse", "mcp__claude-in-chrome__.*", "~/.claude/settings.json"):
            self.assertIn(word, step)
        self.assertIn("already names `chrome-guard`", step)
        self.assertIn("every other key and hook", step)
        self.assertIn("no second hook entry", step)
        self.assertIn("overwrites the copied files", step)

    def test_runs_guard_test(self):
        _, step = chrome_guard_step()
        self.assertIn("ssh <alias> ~/.claude/hooks/chrome-guard.test.sh", step)
        self.assertIn("all passed", step)
        self.assertIn("do not count the Mac as linked", step)

    def test_missing_source_stops(self):
        _, step = chrome_guard_step()
        self.assertIn("source file is missing on this Mac", step)
        self.assertIn("stop and tell Trevor", step)


if __name__ == "__main__":
    unittest.main()
