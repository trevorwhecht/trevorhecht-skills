# Run: python3 test_setup_token.py. Feeds setup_token.py a fake pty; no ssh is started.
import os, runpy, shutil, sys, unittest
from pathlib import Path
from unittest import mock

SCRIPT = str(Path(__file__).with_name("setup_token.py"))


def url_from(screen):
    work = Path(f"/tmp/link-mac-test{os.getpid()}-main")
    ready = iter([([1], [], []), ([], [], []), ([1], [], [])])  # output, pause, end of output
    with mock.patch("sys.argv", [SCRIPT, f"test{os.getpid()}", "main"]), mock.patch("pty.fork", return_value=(1, 1)), \
         mock.patch("fcntl.ioctl"), mock.patch("select.select", lambda *a: next(ready)), \
         mock.patch("os.read", side_effect=[screen.encode(), b""]), mock.patch("builtins.print"):
        try:
            runpy.run_path(SCRIPT)
            return (work / "url.txt").read_text() if (work / "url.txt").exists() else None
        finally:
            shutil.rmtree(work, ignore_errors=True)


class LoginLink(unittest.TestCase):
    def test_short_osc8_link(self):
        url = "https://claude.com/cai/oauth/authorize?abc123"
        for end in ("\x07", "\x1b\\"):
            self.assertEqual(url_from(f"\x1b]8;;{url}{end}Sign in\x1b]8;;{end}"), url)

    def test_long_state_link(self):
        url = "https://claude.ai/oauth/authorize?code=true&state=" + "a" * 43
        self.assertEqual(url_from(f"{url}\r\n"), url)


if __name__ == "__main__":
    unittest.main()
