"""Tests for the whole-page references (settings, pricing): the file, its rules and its Index row."""
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent


class PageReferenceTest(unittest.TestCase):
    def check(self, name, heading, phrases):
        rows = [ln for ln in (SKILL / "SKILL.md").read_text(encoding="utf-8").splitlines()
                if ln.startswith("| `references/" + name + "` |")]
        self.assertEqual(len(rows), 1)
        self.assertIn("`" + heading + "`", rows[0])
        text = (SKILL / "references" / name).read_text(encoding="utf-8")
        self.assertIn("\n" + heading + "\n", text)
        for p in phrases:
            self.assertIn(p, text)

    def test_settings(self):
        self.check("settings.md", "## Settings Areas", [
            "about 12 groups", "8 groups at most",
            "Shop, Prices, Getting paid, Production, Website, Messages, Connections, Team and plan",
            "left rail", "pushes to its own screen", "control labels", "its own URL", "1 to fix",
            "saved tick", "Advanced", "guided setup", "2026-12-22"])

    def test_pricing(self):
        self.check("pricing.md", "## Plan Pricing Pages", [
            "3 plans side by side at most", "biggest text on each card", "who the plan is for",
            "outline or position", "Most popular", "yearly toggle", "said once", "only what it adds",
            "card fees", "No sticky header", "one row per feature", "`<details>`", "One primary button per card",
            "suggested plan first", "tables.md", "2026-12-22"])


if __name__ == "__main__":
    unittest.main()
