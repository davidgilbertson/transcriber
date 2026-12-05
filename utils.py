from pathlib import Path


def load_transcription_prompt() -> str | None:
    path = Path(__file__).parent / ".private" / "transcription_prompt.txt"
    if not path.exists():
        return None
    return path.read_text(encoding="utf-8")
