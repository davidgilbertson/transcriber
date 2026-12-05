import unittest
from unittest.mock import patch

from text_output import paste_text


class TextOutputTests(unittest.TestCase):
    def setUp(self):
        self.clipboard = patch("text_output.win32clipboard").start()
        self.gui = patch("text_output.win32gui").start()
        self.keyboard = patch("text_output.keyboard").start()
        self.sleep = patch("text_output.time.sleep").start()
        self.addCleanup(patch.stopall)
        self.gui.GetForegroundWindow.return_value = 101
        self.gui.GetWindowText.return_value = "Project notes - Editor"

    def test_logs_destination_at_paste_and_keeps_exact_clipboard_text(self):
        result = paste_text("Unicode ⚠️ and a line\nbreak", 999)
        self.clipboard.OpenClipboard.assert_called_once_with(999)
        self.clipboard.SetClipboardText.assert_called_once_with(
            "Unicode ⚠️ and a line\nbreak", self.clipboard.CF_UNICODETEXT
        )
        self.clipboard.CloseClipboard.assert_called_once()
        self.keyboard.press_and_release.assert_called_once_with("ctrl+v")
        self.sleep.assert_not_called()
        self.assertEqual(result, "Project notes - Editor")

    def test_destination_is_captured_after_avd_delay(self):
        events = []
        windows = iter([101, 202])
        self.gui.GetForegroundWindow.side_effect = lambda: next(windows)

        def window_title(window):
            events.append(("capture", window))
            return "AVD Desktop - Remote" if window == 101 else "New destination"

        self.gui.GetWindowText.side_effect = window_title
        self.sleep.side_effect = lambda seconds: events.append("delay")
        self.keyboard.press_and_release.side_effect = lambda keys: events.append(
            "paste"
        )
        result = paste_text("Work done", 999)
        self.sleep.assert_called_once_with(0.1)
        self.assertEqual(events, [("capture", 101), "delay", ("capture", 202), "paste"])
        self.assertEqual(result, "New destination")

    def test_paste_failure_does_not_return_success_metadata(self):
        self.keyboard.press_and_release.side_effect = RuntimeError("injection failed")
        with self.assertRaisesRegex(RuntimeError, "injection failed"):
            paste_text("Work done", 999)
        self.clipboard.CloseClipboard.assert_called_once()


if __name__ == "__main__":
    unittest.main()
