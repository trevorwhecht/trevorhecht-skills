"""Checks on onboarding.md, the guide a new person is walked through."""
import re
import unittest
from pathlib import Path

GUIDE = (Path(__file__).resolve().parent / "onboarding.md").read_text(encoding="utf-8")

STAGES = [
    "Before the first shift",
    "Day one: safety",
    "Day one: one job start to finish",
    "Day one: cleanup",
    "Week one",
    "Later: multi-color and discharge",
    "Ink mixing day",
]


def flat(text):
    return " ".join(text.split()).lower()


def headings():
    return [m.group(1).strip() for m in re.finditer(r"^#{1,6} (.+)$", GUIDE, re.M)]


def stage(name):
    match = re.search(r"^## %s\n(.*?)(?=^## |\Z)" % re.escape(name), GUIDE, re.M | re.S)
    if match is None:
        raise AssertionError("missing stage: %s" % name)
    return match.group(1)


def open_lines(text):
    return [line for line in text.splitlines() if line.startswith("OPEN:")]


class OnboardingTest(unittest.TestCase):
    def assert_phrases(self, text, phrases):
        body = flat(text)
        for phrase in phrases:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase.lower(), body)

    def test_stage_order(self):
        self.assertTrue(GUIDE.startswith("# New employee onboarding\n"))
        self.assertEqual(re.findall(r"^## (.+)$", GUIDE, re.M), STAGES)
        intro = GUIDE.split("\n## ")[0]
        self.assert_phrases(intro, ["constantly learning", "Dark room", "Print room"])
        self.assertRegex(intro, r"(?m)^OPEN: .*third room")
        self.assertNotIn("teaching order", GUIDE.lower())
        steps = re.findall(r"^### (.+)$", stage("Day one: one job start to finish"), re.M)
        wanted = ["Count in", "Load", "Tape", "Print", "Dryer", "Fold"]
        self.assertEqual([s for s in steps if s in wanted], wanted)

    def test_every_stage_has_checklist(self):
        for name in STAGES:
            with self.subTest(stage=name):
                body = stage(name)
                subheads = re.findall(r"^### (.+)$", body, re.M)
                self.assertEqual(subheads[-1:], ["Checklist: %s" % name])
                block = body[body.index("### Checklist: %s" % name):].rstrip()
                self.assertLessEqual(len(block.splitlines()), 40)
                boxes = [l for l in block.splitlines() if l.startswith("- [ ] ")]
                self.assertTrue(boxes)
                self.assertIn("only after you've done it with Trevor watching", block)
                for box in boxes:
                    if "OPEN" in box:
                        self.assertTrue(box.endswith("(OPEN)"), box)

    def test_checklists_cover_tasks(self):
        tasks = {
            "Day one: safety": [
                "drop the dryer setting and lift the gates",
                "bin back in its spot", "biggest sizes first"],
            "Day one: one job start to finish": [
                "pick a squeegee", "flood and passes", "onto pellon",
                "write down the run", "fix placement mid run",
                "front pocket", "fix a ruined shirt"],
            "Week one": [
                "same stroke on both layers", "restick"],
            "Later: multi-color and discharge": [
                "stopper screen", "board temperature"],
            "Ink mixing day": ["RV additive"],
        }
        for name, phrases in tasks.items():
            with self.subTest(stage=name):
                body = stage(name)
                block = body[body.index("### Checklist: "):]
                boxes = [l for l in block.splitlines() if l.startswith("- [ ] ")]
                self.assert_phrases("\n".join(boxes), phrases)

    def test_see_pointers_name_headings(self):
        names = headings()
        for pointer in re.findall(r"\(see ([^)]+)\)", GUIDE, re.I):
            with self.subTest(pointer=pointer):
                self.assertTrue(
                    any(h == pointer or h.startswith((pointer + ":", pointer + " ("))
                        for h in names))

    def test_folded_lessons_present(self):
        self.assert_phrases(GUIDE, [
            # tape
            "LSA always gets blue tape",
            "on the press, in reach",
            "put it over a leak",
            "pull it off slowly",
            "little bit of space between the tape and the design",
            "normal PMI tape underneath",
            "Never tape on top if it's close to the print area",
            "no air bubbles",
            "tips are fully covered",
            # printing and fixes
            "steep angle, a really fast stroke and lowish pressure",
            "French terry) go on the gel boards",
            "water first, then white marker",
            "turn the dryer on before the first shirt",
            # setup and placement
            "check the off contact before you register",
            "long line registration mark",
            "bottom center mark",
            "look at all the corners",
            "never go higher than the XL placement",
            # job lessons
            "we tape every single screen",
            "points of light",
            "on the dehumidifier",
            "three switches",
            "It's not a strict rule",
            "Never while the ink is wet",
            "blue side of the scrubber",
            "Don't stop mid stroke",
            "the ink station is kept apart from the shirt station",
            "palms, backs, between your fingers",
            # day one
            "LSA: light garments",
            "HSA: light ink on dark garments",
            "Discharge: dark shirts",
            "Print fast and the ink won't clog",
        ])
        self.assertNotIn("always blue tape", GUIDE.lower())
        self.assertNotIn("It can't really be fixed", GUIDE)

    def test_answered_gaps(self):
        self.assert_phrases(stage("Day one: safety"), [
            "fire extinguisher is in the hallway",
            "Always wear the respirator when printing polyester",
            "Always print with the shop door open",
            "Never run the conveyor dryer or the flash with the door closed",
        ])
        self.assert_phrases(stage("Day one: cleanup"), [
            "Opening the shop needs nothing special",
            "lights, the heat and the power washer",
            "dip tank",
            "chemical gloves and splash goggles on before you touch",
            "after about 2 minutes",
            "with the glove on",
            "spray it with water",
        ])
        self.assert_phrases(stage("Before the first shift"), [
            "wash and clean screens on your own",
            "with Trevor there",
        ])
        self.assertTrue(open_lines(stage("Before the first shift")))
        for word in ("911", "shout"):
            self.assertNotRegex(GUIDE.lower(), r"\b%s\b" % word)
        for heading in headings():
            self.assertNotRegex(heading, r"(?i)\b(pay|wage)")

    def test_open_gaps_marked(self):
        gaps = {
            "Before the first shift": [
                "hours", "breaks", "paperwork", "accountant or employment lawyer",
                "fit test"],
            "Day one: safety": [
                "shirt on fire", "type and inspection", "burns", "breaker",
                "who to call"],
            "Day one: one job start to finish": [
                "loading the press", "box labels", "final fold",
                "needed only one round"],
            "Day one: cleanup": [
                "dip tank", "safety sheet", "other chemicals", "pressure washer",
                "after \"give\""],
            "Week one": [
                "dryer settings by garment and ink", "flash settings",
                "exposure times", "coating screens", "temp gun", "hot platens",
                "V-necks", "dye migration"],
            "Later: multi-color and discharge": [
                "full quick multi-color setup"],
            "Ink mixing day": ["Matsui for LSA and Magna for HSA"],
        }
        for name, phrases in gaps.items():
            with self.subTest(stage=name):
                self.assert_phrases("\n".join(open_lines(stage(name))), phrases)
        for kept, name in (
                ("on a 160, plan on two prints and more time",
                 "Day one: one job start to finish"),
                ("Magna for white and HSA inks, Matsui for discharge and LSA",
                 "Ink mixing day")):
            with self.subTest(kept=kept):
                lines = [l for l in stage(name).splitlines() if l.strip()]
                at = next((i for i, l in enumerate(lines) if kept in l), None)
                self.assertIsNotNone(at)
                self.assertTrue(any(l.startswith("OPEN:")
                                    for l in lines[at + 1:at + 3]))


if __name__ == "__main__":
    unittest.main()
