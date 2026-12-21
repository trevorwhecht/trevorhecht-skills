"""Tests for references/transition-library: catalog, demo pages, gallery and the wiring lines."""
import re
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent
LIB = SKILL / "references" / "transition-library"
ROOT = SKILL.parent.parent.parent
IDS = [
    "toggle-squash", "hold-to-confirm", "magnetic-button", "tab-pill-glide", "skeleton-handoff",
    "button-to-progress", "origin-aware-menu", "search-expand", "velocity-tilt", "liquid-heart",
    "dark-mode-wipe", "number-odometer", "text-decode", "drag-lift", "avatar-fan-out",
    "toast-stack", "swipe-actions", "checkmark-draw", "carousel-depth", "delete-collapse",
]
REELS = ["Dg_YniKNg2k", "DhB18uut7Kn"]
LAYOUT = ("width|height|top|left|right|bottom|inset|margin|padding|grid-template-[a-z]+|flex-basis|"
          "font-size|line-height|letter-spacing")
BANNED = ["http://", "https://", "<script src", "<link", "@import", "@font-face", "fetch(",
          "XMLHttpRequest", "WebSocket", "sendBeacon"]


def read(path):
    return Path(path).read_text(encoding="utf-8")


def demo(i):
    return read(LIB / (i + ".html"))


def all_pages():
    return [(i, demo(i)) for i in IDS] + [("gallery", read(LIB / "gallery.html"))]


def patterns():
    text = read(LIB / "catalog.md")
    section = text.split("## Patterns", 1)[1]
    return [ln for ln in section.splitlines() if ln.startswith("- ")]


def call_args(text, start):
    """Text of the parenthesised call whose '(' sits just before index start."""
    depth, i = 1, start
    while i < len(text) and depth:
        depth += {"(": 1, ")": -1}.get(text[i], 0)
        i += 1
    return text[start:i]


class TransitionLibraryTest(unittest.TestCase):
    def test_catalog_ids_match_files_and_gallery(self):
        text = read(LIB / "catalog.md")
        self.assertIn("## How to add one", text)
        lines = patterns()
        self.assertEqual(len(lines), 20)
        for line, i in zip(lines, IDS):
            self.assertTrue(line.startswith("- `" + i + "` | "), line)
            fields = line.split(" | ")
            self.assertEqual(len(fields), 8, line)
            self.assertTrue(all(f.strip() for f in fields), line)
            self.assertEqual(fields[-1].strip(), "source: own build from the reel")
        self.assertEqual(sorted(p.name for p in LIB.glob("*.html")),
                         sorted([i + ".html" for i in IDS] + ["gallery.html"]))
        gallery = read(LIB / "gallery.html")
        pairs = re.findall(r"\['([a-z-]+)','([^']+)'\]", gallery)
        self.assertEqual([p[0] for p in pairs], IDS)
        self.assertIn("var demos=", gallery)

    def test_no_creator_name_in_public_files(self):
        files = list(LIB.glob("*")) + [SKILL / "references" / "inspiration.md",
                                       ROOT / "research" / "ui-inspiration-library.md"]
        for f in files:
            self.assertNotIn("theecommguy", read(f).lower(), str(f))

    def test_demos_make_no_network_request(self):
        for name, text in all_pages():
            for bad in BANNED:
                self.assertNotIn(bad, text, name + " has " + bad)

    def test_demos_read_only_hex_colour_params(self):
        for i in IDS:
            text = demo(i)
            self.assertIn("[0-9a-f]{3,8}", text, i)
            for k in ("brand", "ink", "bg"):
                self.assertIn("var(--" + k + ")", text, i + " " + k)
                self.assertIn("'" + k + "'", text, i + " param " + k)

    def test_demos_animate_no_layout_property(self):
        layout = re.compile(r"(?<![\w-])(" + LAYOUT + r")(?![\w-])")
        for i in IDS:
            text = demo(i)
            self.assertNotRegex(text, r"transition\s*:\s*all", i)
            for m in re.finditer(r"transition(?:-property)?\s*:([^;}]*)", text):
                self.assertIsNone(layout.search(m.group(1)), i + ": " + m.group(0))
            paren = text.replace("{", "(").replace("}", ")")
            for m in re.finditer(r"@keyframes[^{]*\{", text):
                block = call_args(paren, m.end())
                self.assertIsNone(re.search(r"(?:^|[(;\s])(" + LAYOUT + r")\s*:", block),
                                  i + ": " + block[:80])
            for m in re.finditer(r"\.animate\(", text):
                self.assertIsNone(re.search(r"(?:^|[{,\s])(" + LAYOUT + r")\s*:", call_args(text, m.end())), i)
            self.assertNotRegex(text, r"\.style\.(" + LAYOUT + r")\b", i)
            self.assertNotRegex(text, r"style\.setProperty\(\s*['\"](" + LAYOUT + r")['\"]", i)

    def test_demos_honour_reduced_motion(self):
        for i in IDS:
            text = demo(i)
            self.assertIn("@media (prefers-reduced-motion: reduce)", text, i)
            if ".animate(" in text or "requestAnimationFrame" in text:
                self.assertIn("matchMedia('(prefers-reduced-motion: reduce)')", text, i)

    def test_controls_expose_state(self):
        state = {"toggle-squash": ['role="switch"', "aria-checked"], "liquid-heart": ["aria-pressed"],
                 "tab-pill-glide": ["aria-selected"], "origin-aware-menu": ["aria-expanded"],
                 "search-expand": ["aria-expanded"]}
        for i, tokens in state.items():
            for t in tokens:
                self.assertIn(t, demo(i), i + " " + t)
        for i in IDS:
            text = demo(i)
            for t in ("cursor:pointer", "touch-action:manipulation", ":focus-visible", "min-height:44px"):
                self.assertIn(t, text, i + " " + t)
        for i in ("velocity-tilt", "drag-lift", "swipe-actions", "carousel-depth"):
            self.assertIn("touch-action:none", demo(i), i)
        for i in ("text-decode", "number-odometer"):
            self.assertIn('aria-hidden="true"', demo(i), i)
            self.assertIn('class="sr"', demo(i), i)
        self.assertIn("tabular-nums", demo("number-odometer"))
        self.assertIn("toLocaleString('en-US')", demo("number-odometer"))

    def test_outside_close_uses_click(self):
        for i in ("origin-aware-menu", "search-expand"):
            self.assertIn("document.addEventListener('click'", demo(i), i)
        for name, text in all_pages():
            self.assertNotRegex(
                text, r"(document|window)\.addEventListener\(\s*['\"](pointerdown|mousedown|touchstart)", name)

    def test_catalog_lines_name_their_rules(self):
        need = {
            "hold-to-confirm": ["UB-19", "Destructive action", "never replaces the project's confirm modal"],
            "button-to-progress": ["UB-47", "percentage"],
            "toast-stack": ["UB-30", "Success / error feedback"],
            "skeleton-handoff": ["Skeleton Loaders"],
            "origin-aware-menu": ["Origin-aware"],
            "dark-mode-wipe": ["UB-24", "UB-39"],
            "swipe-actions": ["UB-16", "UB-19"],
            "delete-collapse": ["Optimistic update"],
            "number-odometer": ["tabular-nums", "UB-25"],
        }
        by_id = dict(zip(IDS, patterns()))
        for i, phrases in need.items():
            rules = by_id[i].split(" | ")[4]
            for p in phrases:
                self.assertIn(p, rules, i)
        text = read(LIB / "catalog.md")
        for p in ("Kit-first", "UB-30", "UB-9", "dvh", "hero-library/catalog.md", "340x260"):
            self.assertIn(p, text)

    def test_skill_index_has_one_transition_row(self):
        lines = read(SKILL / "SKILL.md").splitlines()
        rows = [n for n, ln in enumerate(lines) if "references/transition-library/catalog.md" in ln]
        self.assertEqual(len(rows), 1)
        self.assertIn("references/hero-library/catalog.md", lines[rows[0] - 1])
        self.assertIn("`## How to add one`, `## Patterns`", lines[rows[0]])
        self.assertEqual(sum(ln.count("transition-library") for ln in lines), 1)

    def test_inspiration_lists_both_reels(self):
        text = read(SKILL / "references" / "inspiration.md")
        for r in REELS:
            lines = [ln for ln in text.splitlines() if r in ln]
            self.assertEqual(len(lines), 1, r)
            self.assertIn("used in: transition-library/catalog.md Patterns", lines[0])
            self.assertIn("https://www.instagram.com/reel/" + r + "/ |", lines[0])
        research = read(ROOT / "research" / "ui-inspiration-library.md")
        for r in REELS:
            self.assertEqual(research.count(r), 1, r)


if __name__ == "__main__":
    unittest.main()
