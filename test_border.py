import unittest
from typing import cast
from unittest.mock import MagicMock, patch

from border import Border


class BorderTests(unittest.TestCase):
    def setUp(self):
        self.monitors = [(0, 0, 3840, 2160)]
        self.root = MagicMock()
        self.windows = patch("border.tk.Toplevel", side_effect=lambda root: MagicMock())
        self.canvases = patch(
            "border.tk.Canvas", side_effect=lambda *args, **kwargs: MagicMock()
        )
        self.enumeration = patch.object(
            Border, "_enumerate_windows_monitors", side_effect=lambda: self.monitors
        )
        for patcher in (self.windows, self.canvases, self.enumeration):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.border = Border(self.root)

    def test_show_replaces_old_landscape_bounds_with_portrait(self):
        old_window = cast(MagicMock, self.border._overlays[0]["win"])
        self.monitors = [(0, 0, 2160, 3840)]
        with patch.object(self.border, "get_active_monitor_index", return_value=0):
            self.border._show("red")
        old_window.destroy.assert_called_once()
        overlay = self.border._overlays[0]
        self.assertEqual(overlay["bounds"], self.monitors[0])
        window = cast(MagicMock, overlay["win"])
        window.geometry.assert_called_once_with("2160x3840+0+0")
        window.deiconify.assert_called_once()
        cast(MagicMock, overlay["canvas"]).create_rectangle.assert_called_once_with(
            16, 16, 2144, 3824, width=32, outline="black"
        )

    def test_reconnected_monitor_left_of_new_primary_is_selected(self):
        self.monitors = [(0, 0, 2160, 3840), (-3840, -200, 3840, 2160)]
        with patch.object(self.border, "get_active_monitor_index", return_value=1):
            self.border._show("red")
        primary, secondary = self.border._overlays
        cast(MagicMock, primary["win"]).deiconify.assert_not_called()
        window = cast(MagicMock, secondary["win"])
        window.geometry.assert_called_once_with("3840x2160+-3840+-200")
        window.deiconify.assert_called_once()

    def test_visible_border_refreshes_after_display_change(self):
        with patch.object(self.border, "get_active_monitor_index", return_value=0):
            self.border._show("orange")
            self.monitors = [(0, 0, 2160, 3840)]
            self.border._poll_monitors()
        overlay = self.border._overlays[0]
        self.assertEqual(overlay["bounds"], self.monitors[0])
        cast(MagicMock, overlay["canvas"]).itemconfig.assert_called_once_with(
            overlay["rect"], outline="orange"
        )
        self.root.after.assert_called_with(1000, self.border._poll_monitors)

    def test_unchanged_layout_reuses_windows_and_hidden_border_stays_hidden(self):
        original = cast(MagicMock, self.border._overlays[0]["win"])
        self.assertFalse(self.border._refresh_monitors())
        original.destroy.assert_not_called()
        self.border._hide()
        self.monitors = [(0, 0, 2160, 3840)]
        self.border._poll_monitors()
        original.deiconify.assert_not_called()


if __name__ == "__main__":
    unittest.main()
