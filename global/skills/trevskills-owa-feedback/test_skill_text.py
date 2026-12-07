"""Pins SKILL.md's save step to steps the skill states itself (audit 2026-12-07 finding 9).

run: python3 -m unittest discover -s global/skills/trevskills-owa-feedback -p 'test_*.py'
"""
import unittest
from pathlib import Path

SKILL = (Path(__file__).resolve().parent / "SKILL.md").read_text()


class SaveStepTest(unittest.TestCase):
    def test_no_pointer_to_global_claude_md_rule(self):
        self.assertNotIn("Save what I teach", SKILL)
        self.assertNotIn("global CLAUDE.md", SKILL)

    def test_save_step_names_the_queue_command(self):
        save = SKILL.split("## 4. Save", 1)[1].split("## 5.", 1)[0]
        self.assertIn("backlog-add --top --", save)
        self.assertIn("knowledge save: <answer>", save)


if __name__ == "__main__":
    unittest.main()
