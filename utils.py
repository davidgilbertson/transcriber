import ctypes
from pathlib import Path


def load_transcription_prompt() -> str | None:
    path = Path(__file__).parent / ".private" / "transcription_prompt.txt"
    if not path.exists():
        return None
    return path.read_text(encoding="utf-8")


def get_foreground_window_title() -> str:
    try:
        user32 = ctypes.windll.user32  # type: ignore[attr-defined]
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        return buffer.value
    except Exception:
        return ""
