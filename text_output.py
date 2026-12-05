"""Clipboard output and the foreground window observed when sending Ctrl+V."""

import time

import keyboard
import win32clipboard
import win32gui


def paste_text(text: str, clipboard_window: int) -> str:
    win32clipboard.OpenClipboard(clipboard_window)
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardText(text, win32clipboard.CF_UNICODETEXT)
    finally:
        win32clipboard.CloseClipboard()
    if win32gui.GetWindowText(win32gui.GetForegroundWindow()).startswith("AVD Desktop"):
        # Give AVD clipboard redirection time to catch up before pasting.
        time.sleep(0.1)

    # Re-read after the delay: the user may have switched windows meanwhile.
    window_title = win32gui.GetWindowText(win32gui.GetForegroundWindow())
    keyboard.press_and_release("ctrl+v")
    return window_title
