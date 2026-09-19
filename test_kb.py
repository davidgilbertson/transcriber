"""Behaviour of the hotkey module, independent of the transcriber.

F13 and F16 are used throughout. They have real virtual key codes but aren't on
most keyboards and nothing binds them, so a bug that leaks an event into the OS
is harmless.

Each test is a sequence of physical key events. Repeats are written as a second
press with no intervening release, which is what the OS actually sends.
"""

import unittest

import kb

VK = dict(f13=0x7C, f16=0x7F)

# Events that were not suppressed, and so reached the rest of Windows.
delivered = []


def reset():
    kb.remove_all_hotkeys()
    delivered.clear()


def press(*keys):
    for key in keys:
        if not kb.handle_event(VK[key], down=True):
            delivered.append(f"{key} down")
        kb.wait_for_callbacks()


def release(*keys):
    for key in keys:
        if not kb.handle_event(VK[key], down=False):
            delivered.append(f"{key} up")
        kb.wait_for_callbacks()


class Firing(unittest.TestCase):
    def setUp(self):
        reset()
        self.fired = 0
        kb.add_hotkey("f13", self.count)

    def count(self):
        self.fired += 1

    def test_fires_when_its_key_goes_down(self):
        press("f13")
        self.assertEqual(self.fired, 1)

    def test_holding_the_key_fires_it_only_once(self):
        press("f13")
        press("f13")  # auto-repeat
        press("f13")
        release("f13")
        self.assertEqual(self.fired, 1)

    def test_fires_again_on_the_next_press(self):
        press("f13")
        release("f13")
        press("f13")
        self.assertEqual(self.fired, 2)

    def test_another_key_does_not_fire_it(self):
        press("f16")
        release("f16")
        self.assertEqual(self.fired, 0)


class Suppression(unittest.TestCase):
    """Which key events reach the rest of Windows and which the module keeps."""

    def setUp(self):
        reset()
        kb.add_hotkey("f13", lambda: None)

    def test_a_key_with_no_hotkey_reaches_windows(self):
        press("f16")
        release("f16")
        self.assertEqual(delivered, ["f16 down", "f16 up"])

    def test_a_hotkey_key_does_not_reach_windows(self):
        press("f13")
        press("f13")  # auto-repeat
        release("f13")
        self.assertEqual(delivered, [])

    def test_a_key_stays_suppressed_for_the_rest_of_a_hold_after_its_hotkey_goes(self):
        press("f13")
        kb.remove_hotkey("f13")
        press("f13")  # auto-repeat, with no hotkey left to own it
        release("f13")
        self.assertEqual(delivered, [])
