"""Checks on onboarding.md (the guide) and the notes/ topic files it links to."""
import posixpath
import re
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
GUIDE = (HERE / "onboarding.md").read_text(encoding="utf-8")
NOTES_DIR = HERE / "notes"
NOTES = {p.relative_to(NOTES_DIR).as_posix(): p.read_text(encoding="utf-8")
         for p in sorted(NOTES_DIR.rglob("*.md"))}
TOPICS = {k: v for k, v in NOTES.items() if posixpath.basename(k) != "index.md"}
ALL_NOTES = "\n".join(NOTES.values())

STAGES = [
    "Before the first shift",
    "Day one, stop 1: clock in",
    "Day one, stop 2: front space",
    "Day one, stop 3: squeegees",
    "Day one, stop 4: ink station and spatulas",
    "Day one, stop 5: print station",
    "Day one, stop 6: the dryer",
    "Day one, stop 7: the first order",
    "Day one, stop 8: check in",
    "Day one, stop 9: board stick and loading",
    "Day one, stop 10: tape",
    "Day one, stop 11: stroke",
    "Day one, stop 12: finish the job",
    "Week one",
    "Later: multi-color and discharge",
    "Ink mixing day",
]


def flat(text):
    return " ".join(text.split()).lower()


def stage(name):
    match = re.search(r"^## %s\n(.*?)(?=^## |\Z)" % re.escape(name), GUIDE, re.M | re.S)
    if match is None:
        raise AssertionError("missing stage: %s" % name)
    return match.group(1)


def long_lines(text, size=90):
    return {l.strip() for l in text.splitlines()
            if len(l.strip()) >= size and not l.lstrip().startswith("|")}


class GuideTest(unittest.TestCase):
    def test_stage_order(self):
        self.assertTrue(GUIDE.startswith("# New employee onboarding\n"))
        self.assertEqual(re.findall(r"^## (.+)$", GUIDE, re.M), STAGES)
        intro = GUIDE.split("\n## ")[0]
        for phrase in ("constantly learning", "Dark room", "Print room"):
            self.assertIn(phrase.lower(), flat(intro))
        self.assertRegex(intro, r"(?m)^OPEN: .*third room")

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
            "Day one, stop 1: clock in": ['text "time in"'],
            "Day one, stop 3: squeegees": ["pick a squeegee"],
            "Day one, stop 5: print station": [
                "open the shop door", "respirator for polyester", "formaldehyde",
                "kangaroo pocket"],
            "Day one, stop 6: the dryer": [
                "drop the dryer setting and lift the gates", "bin back in its spot",
                "keep it from overfilling", "fire extinguisher", "shirt on fire",
                "extinguisher type"],
            "Day one, stop 7: the first order": ["calendar", "biggest sizes first"],
            "Day one, stop 9: board stick and loading": [
                "restick", "front pocket", "loading the press"],
            "Day one, stop 11: stroke": [
                "flood and passes", "onto pellon", "fix placement mid run",
                "fix a ruined shirt"],
            "Day one, stop 12: finish the job": ["write down the run", 'text "time out"'],
            "Week one": ["same stroke on both layers"],
            "Later: multi-color and discharge": ["stopper screen", "board temperature"],
            "Ink mixing day": ["RV additive"],
        }
        for name, phrases in tasks.items():
            body = stage(name)
            block = body[body.index("### Checklist: "):]
            boxes = flat("\n".join(l for l in block.splitlines() if l.startswith("- [ ] ")))
            for phrase in phrases:
                with self.subTest(stage=name, phrase=phrase):
                    self.assertIn(phrase.lower(), boxes)

    def test_links_resolve_to_topic_files(self):
        linked = set()
        for target in re.findall(r"\]\((notes/[^)]+)\)", GUIDE):
            with self.subTest(link=target):
                self.assertTrue((HERE / target).is_file())
            linked.add(Path(target).name)
        self.assertGreaterEqual(len(linked), 12)

    def test_answered_topics_are_not_open(self):
        """Exposing and coating are answered in notes/screens.md, so the guide links them."""
        for line in GUIDE.splitlines():
            if "OPEN" in line:
                with self.subTest(line=line):
                    self.assertNotIn("exposure time", line.lower())
                    self.assertNotIn("coating", line.lower())
        self.assertIn("Coating and exposing screens: [screens](notes/screens.md)", stage("Week one"))

    def test_guide_repeats_no_note(self):
        copied = long_lines(GUIDE) & long_lines(ALL_NOTES)
        self.assertEqual(copied, set())


class NotesTest(unittest.TestCase):
    def test_index_lists_every_topic_file(self):
        folders = {posixpath.dirname(k) for k in NOTES}
        for folder in folders:
            index = NOTES.get(posixpath.join(folder, "index.md"))
            with self.subTest(folder=folder or "notes"):
                self.assertIsNotNone(index)
            if index is None:
                continue
            expected = set()
            for key in NOTES:
                parent = posixpath.dirname(key)
                if parent == folder and posixpath.basename(key) != "index.md":
                    expected.add(posixpath.relpath(key, folder or "."))
                elif posixpath.dirname(parent) == folder and parent != folder \
                        and posixpath.basename(key) == "index.md":
                    expected.add(posixpath.relpath(key, folder or "."))
            for name in sorted(expected):
                with self.subTest(folder=folder or "notes", file=name):
                    self.assertIn("](%s)" % name, index)
            for name in re.findall(r"\]\(([^):]+\.md)\)", index):
                with self.subTest(folder=folder or "notes", listed=name):
                    self.assertIn(name, expected)

    def test_topic_files_stay_short(self):
        for name, text in TOPICS.items():
            with self.subTest(file=name):
                self.assertLessEqual(len(text.splitlines()), 70)

    def test_relative_links_resolve(self):
        for name, text in NOTES.items():
            for target in re.findall(r"\]\(((?:\.\./|[a-z-]+/)*[a-z-]+\.md)\)", text):
                resolved = posixpath.normpath(posixpath.join(posixpath.dirname(name), target))
                with self.subTest(file=name, link=target):
                    self.assertIn(resolved, NOTES)

    def test_white_ink_technique_in_one_file(self):
        home = "ink/hsa/white-ink.md"
        for phrase in [
            "black Gildan crewnecks are not good",
            "Off-white Magna on black Gildan crewnecks",
            "gets very sticky as it dries",
            "print the hoodies first",
            "White HSA on a dark shirt: print, flash, print. One flash.",
            "White under another color on a dark shirt",
            "the same white screen does print-flash-print",
            "Off-white or white not covering in one spot",
            "for off-white and white on black fleece",
            "White UB: a low-mesh UB",
        ]:
            with self.subTest(phrase=phrase):
                holders = [k for k, v in TOPICS.items() if phrase.lower() in flat(v)]
                self.assertEqual(holders, [home])
        self.assertIn("](ink/index.md)", NOTES["index.md"])
        self.assertIn("](hsa/index.md)", NOTES.get("ink/index.md", ""))
        self.assertIn("](white-ink.md)", NOTES.get("ink/hsa/index.md", ""))

    def test_each_fact_in_one_file(self):
        seen = {}
        for name, text in TOPICS.items():
            for line in long_lines(text, 70):
                if line.startswith("OPEN:"):
                    continue
                seen.setdefault(line, []).append(name)
        dupes = {l[:60]: f for l, f in seen.items() if len(f) > 1}
        self.assertEqual(dupes, {})

    def test_dryer_numbers_saved_once(self):
        dryer = flat(TOPICS["dryer.md"])
        for phrase in ("once or twice a day", "hoodies: drop the dryer 20 degrees",
                       "polyester: drop it 10 degrees", "aim 130", "never over 140"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, dryer)
        for name, text in TOPICS.items():
            if name != "dryer.md":
                self.assertNotIn("20 degrees", text)
                self.assertNotIn("once or twice a day", flat(text))

    def test_folded_lessons_present(self):
        body = flat(ALL_NOTES)
        for phrase in [
            "LSA always gets blue tape", "on the press, in reach", "put it over a leak",
            "pull it off slowly", "little bit of space between the tape and the design",
            "normal PMI tape underneath", "Never tape on top if it's close to the print area",
            "no air bubbles", "tips are fully covered",
            "steep angle, a really fast stroke and lowish pressure",
            "French terry) go on the gel boards", "water first, then white marker",
            "turn the dryer on before the first shirt",
            "check the off contact before you register", "long line registration mark",
            "bottom center mark", "look at all the corners",
            "never go higher than the XL placement", "we tape every single screen",
            "points of light", "on the dehumidifier", "three switches",
            "It's not a strict rule", "Never while the ink is wet",
            "blue side of the scrubber", "Don't stop mid stroke",
            "the ink station is kept apart from the shirt station",
            "palms, backs, between your fingers", "LSA: light garments",
            "HSA: light ink on dark garments", "Discharge: dark shirts",
            "Print fast and the ink won't clog",
            "fire extinguisher is in the hallway",
            "Always wear the respirator when printing polyester",
            "Always print with the shop door open",
            "Never run the conveyor dryer or the flash with the door closed",
            "on a 160, plan on two prints and more time",
            "Magna for white and HSA, Matsui for discharge and LSA",
            "full quick multi-color setup",
        ]:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase.lower(), body)
        self.assertNotIn("always blue tape", body)

    def test_separation_facts_present(self):
        """Facts moved from the onewitharts screen-printing doc (job 448), each in its topic file."""
        facts = {
            "ink/ink.md": [
                "underbase choke starts at 0.016 in", "never a light garment",
                "thinner ink to thicker", "plastisol lighter ink to darker",
                "186 C ish", "its formula is one pigment"],
            "separations.md": [
                "overlap wherever two colors touch, at least 0.008 in",
                "never a butted exact knockout",
                "ends in the middle of the black line",
                "smallest dot that holds on film is about 0.005 in",
                "about 75 lpi", "outline every stroke before any resize",
                "one expanded vector", "0.016 in, or half the black width"],
            "dye-blocker-and-eco-discharge.md": [
                "choked about 0.055 in", "trapped about 0.003 in",
                "yellow 110 over the 160 blocker", "stays under every color"],
            "presses.md": [
                "up to 17 in wide", "16.7 in",
                "flood stroke goes out and the print stroke comes back in",
                "film plan's defaults, not his starting choke"],
            "flash.md": ["slowly gets brighter"],
            "ink/ink-mixing.md": ["10% of the batch"],
        }
        for name, phrases in facts.items():
            for phrase in phrases:
                with self.subTest(file=name, phrase=phrase):
                    self.assertIn(phrase.lower(), flat(TOPICS.get(name, "")))
        self.assertNotIn("choke starts at 0.008", flat(ALL_NOTES))


if __name__ == "__main__":
    unittest.main()
