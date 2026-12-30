"""Global single-key hotkeys via a Windows low-level keyboard hook.

A hotkey fires once per physical press, on the key going down. Nothing reports a
release, so a caller that wants a start and a stop presses the key twice.

Callbacks run on a worker thread. Windows passes an event through untouched if a
hook is slow to return (see LowLevelHooksTimeout), so nothing slow can happen on
the hook thread.
"""

import ctypes
import ctypes.wintypes
import queue
import threading
import traceback
from collections.abc import Callable
from typing import Final

WH_KEYBOARD_LL: Final = 13
WM_KEYDOWN: Final = 0x0100
WM_KEYUP: Final = 0x0101
WM_SYSKEYDOWN: Final = 0x0104
WM_SYSKEYUP: Final = 0x0105
WM_QUIT: Final = 0x0012

VK_NAMES: dict[str, int] = {
    "apps": 0x5D,  # Context menu key
    "esc": 0x1B,
    "enter": 0x0D,
    "scrolllock": 0x91,
    # F1 is 0x70, and the rest follow on from it up to F24.
    **{f"f{number}": 0x6F + number for number in range(1, 25)},
}

user32 = ctypes.windll.user32  # type: ignore[attr-defined]
_kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]


def _key_name_to_vk(name: str) -> int:
    """Translate a key name to a virtual-key code.

    Parameters
    ----------
    name : str
        A name from VK_NAMES ('esc', 'scrolllock', 'f13'), or a single character.

    Raises
    ------
    ValueError
        If the name is neither.
    """
    name = name.lower()
    if name in VK_NAMES:
        return VK_NAMES[name]
    vk = user32.VkKeyScanW(ord(name))
    if vk == -1:
        raise ValueError(f"Unrecognised key: {name}")
    return vk & 0xFF


# ---------------------------------------------------------------------------
# Callbacks, run on their own thread
# ---------------------------------------------------------------------------

_callback_queue: queue.Queue = queue.Queue()
_callback_worker_started = False


def _run_callbacks():
    while True:
        callback = _callback_queue.get()
        try:
            callback()
        except Exception:  # noqa: BLE001
            # Letting this escape would kill the worker, and every later hotkey
            # would then silently stop firing.
            traceback.print_exc()
        finally:
            _callback_queue.task_done()


def _ensure_callback_worker():
    """Start the one and only callback thread.

    One, not a pool: callbacks then run one at a time in the order their key
    events arrived, and state a callback writes is written by a single thread.
    """
    global _callback_worker_started
    if not _callback_worker_started:
        _callback_worker_started = True
        threading.Thread(target=_run_callbacks, daemon=True).start()


def wait_for_callbacks():
    """Block until every queued callback has run."""
    _callback_queue.join()


# ---------------------------------------------------------------------------
# Hotkeys
# ---------------------------------------------------------------------------

# Keys that are down and belong to a hotkey. This answers both questions the
# module has to answer: a further key-down for one of these is an auto-repeat, and
# every event for one of these is suppressed, including after the hotkey itself
# has been unregistered. Keys with no hotkey are never recorded.
_held_keys: set[int] = set()

_hotkeys: list[Hotkey] = []


class Hotkey:
    def __init__(self, key: str, callback: Callable[[], None]):
        self.key = key
        self.vk = _key_name_to_vk(key)
        self.callback = callback


def handle_event(vk: int, down: bool) -> bool:
    """Handle one key event, firing any hotkey on that key.

    This is the whole of the behaviour; the OS hook is only a way to call it.

    Parameters
    ----------
    vk : int
        Virtual-key code.
    down : bool
        True for a key-down, False for a key-up.

    Returns
    -------
    bool
        True if the event should be suppressed instead of passed on to Windows.
    """
    if not down:
        if vk not in _held_keys:
            return False
        _held_keys.discard(vk)
        return True

    # Holding a key repeats the key-down with no key-up between, and a repeat is
    # identical to a fresh press, so one physical press fires a hotkey once
    # however long it is held.
    if vk in _held_keys:
        return True

    # Snapshot, because a callback may add or remove hotkeys on the worker thread.
    for hotkey in tuple(_hotkeys):
        if hotkey.vk == vk:
            _held_keys.add(vk)
            _callback_queue.put(hotkey.callback)
    return vk in _held_keys


def add_hotkey(key: str, callback: Callable[[], None]) -> Hotkey:
    """Register a hotkey.

    Parameters
    ----------
    key : str
        A single key name, such as "esc" or "scrolllock".
    callback : callable
        Called once each time the key goes down.
    """
    _ensure_callback_worker()
    hotkey = Hotkey(key, callback)
    _hotkeys.append(hotkey)
    return hotkey


def remove_hotkey(key: str):
    """Unregister every hotkey on this key."""
    _hotkeys[:] = [hotkey for hotkey in _hotkeys if hotkey.key != key]


def remove_all_hotkeys():
    """Unregister everything and forget which keys are held."""
    _hotkeys.clear()
    _held_keys.clear()


# ---------------------------------------------------------------------------
# The Windows hook
# ---------------------------------------------------------------------------


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", ctypes.c_uint32),
        ("scanCode", ctypes.c_uint32),
        ("flags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("dwExtraInfo", ctypes.c_ulonglong),
    ]


LowLevelProc = ctypes.WINFUNCTYPE(
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.POINTER(KBDLLHOOKSTRUCT)
)


class _HookThread(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self._hook = None

    def run(self):
        proc = LowLevelProc(self._callback)
        self._proc_ref = proc  # keep it alive for as long as the hook is installed
        self._hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, proc, 0, 0)
        if not self._hook:
            raise OSError(_kernel32.GetLastError())

        msg = ctypes.wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), 0, 0, 0):
            user32.DispatchMessageW(ctypes.byref(msg))

        user32.UnhookWindowsHookEx(self._hook)

    def _callback(self, n_code, w_param, l_param):
        """Win32 hook procedure. Returning 1 stops the event reaching anything else."""
        if n_code == 0 and w_param in (
            WM_KEYDOWN,
            WM_SYSKEYDOWN,
            WM_KEYUP,
            WM_SYSKEYUP,
        ):
            event = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            down = w_param in (WM_KEYDOWN, WM_SYSKEYDOWN)
            if handle_event(event.vkCode, down):
                return 1
        return user32.CallNextHookEx(self._hook, n_code, w_param, l_param)


_hook_thread: _HookThread | None = None


def start():
    """Install the keyboard hook, so that real key presses reach handle_event.

    Separate from add_hotkey because the hook is process-wide while hotkeys come
    and go at runtime; registering one shouldn't decide whether it is installed.
    """
    global _hook_thread
    _ensure_callback_worker()
    _hook_thread = _HookThread()
    _hook_thread.start()


def stop():
    """Uninstall the keyboard hook."""
    global _hook_thread
    if _hook_thread is not None:
        user32.PostThreadMessageW(_hook_thread.ident, WM_QUIT, 0, 0)
        _hook_thread = None


if __name__ == "__main__":
    add_hotkey("f13", lambda: print("F13"))
    start()

    print("Listening on F13. Ctrl+C quits.")
    try:
        while True:
            threading.Event().wait(1)
    except KeyboardInterrupt:
        remove_all_hotkeys()
        stop()
