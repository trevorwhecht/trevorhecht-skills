"""tabs.py: close finished Ghostty chat tabs. Run: python3 -m unittest discover -s macos/skills/trevskills-mac-cleanup -p 'test_*.py'"""
import importlib.util, io, json, os, signal, subprocess, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).parent
_spec = importlib.util.spec_from_file_location("tabs", HERE / "tabs.py")
tabs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tabs)

IDLE = {"status": "idle", "tty": "ttys003"}


class Decide(unittest.TestCase):
    def test_idle_complete_closes(self):
        verdict, _ = tabs.decide(IDLE, None, "ttys001", 3600, "ttys001")
        self.assertEqual(verdict, "CLOSE")

    def test_idle_no_prompt_closes(self):
        # no transcript yet: tail_result is None, so it closes like a complete chat
        verdict, _ = tabs.decide(dict(IDLE), None, None, 700, None)
        self.assertEqual(verdict, "CLOSE")

    def test_busy_keeps(self):
        self.assertEqual(tabs.decide({"status": "busy", "tty": "ttys003"}, None, "ttys001", 3600, None), ("KEEP", "busy"))

    def test_waiting_keeps(self):
        self.assertEqual(tabs.decide({"status": "waiting", "tty": "ttys003"}, None, "ttys001", 3600, None), ("KEEP", "waiting"))

    def test_unknown_status_keeps(self):
        self.assertEqual(tabs.decide({"status": "starting", "tty": "ttys003"}, None, None, 3600, None)[0], "KEEP")

    def test_idle_action_needed_keeps(self):
        self.assertEqual(tabs.decide(IDLE, {"status": "action needed"}, "ttys001", 3600, None), ("KEEP", "open: action needed"))

    def test_own_tty_keeps(self):
        self.assertEqual(tabs.decide(IDLE, None, "ttys003", 3600, None), ("KEEP", "this cleanup chat"))

    def test_recent_input_keeps(self):
        self.assertEqual(tabs.decide(IDLE, None, "ttys001", 120, None), ("KEEP", "input 2 min ago"))

    def test_front_terminal_keeps(self):
        self.assertEqual(tabs.decide(IDLE, None, "ttys001", 3600, "ttys003"), ("KEEP", "front terminal"))

    def test_first_failing_check_named(self):
        # busy and own tty both fail: the status check comes first
        self.assertEqual(tabs.decide({"status": "busy", "tty": "ttys003"}, None, "ttys003", 5, "ttys003"), ("KEEP", "busy"))


if __name__ == "__main__":
    unittest.main()
