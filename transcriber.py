# %%
import gc
import json
import math
import os
import re
import threading
import time
import tkinter as tk
import tomllib
import traceback
import wave
from collections import Counter
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI, omit

import kb
from border import Border, configure_dpi_awareness
from recorder import Recorder
from text_output import paste_text
from utils import load_transcription_prompt


def load_config():
    return tomllib.loads(Path(__file__).with_name("config.toml").read_text())


PRIVATE_DIR = Path(__file__).parent / ".private"
REPLACEMENTS_PATH = PRIVATE_DIR / "replacements.toml"
LAST_RECORDING_PATH = PRIVATE_DIR / "last_recording.wav"
LAST_RECORDING_LOGPROBS_PATH = PRIVATE_DIR / "last_recording_logprobs.txt"
LOG_PATH = PRIVATE_DIR / "log.jsonl"
WARNING_COUNTS_PATH = PRIVATE_DIR / "warning_counts.json"
ERROR_LOG_PATH = PRIVATE_DIR / "errors.log"
LIFECYCLE_LOG_PATH = PRIVATE_DIR / "lifecycle.log"
CONFIDENCE_WARNING_THRESHOLD = 0.7
CONFIDENCE_WARNING = "⚠️"
CONFIDENCE_WARNING_IGNORED_WORDS = (
    "ok",  # The model often dithers between "ok" and "okay".
    "or",  # Often correct despite a low confidence score.
    "and",
    "because",
    "it",
    "it's",
    "so",
    "that",
    "markdown",
    "git",
    "aircon",
    "everett",  # A name the model is unsure of, but usually gets right.
    "dataset",
    "data",
    "set",
    "readme",  # isn't sure about case
    "read",  # as in 'readme'/'README'
    # Common standalone number words.
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "twenty",
    "thirty",
    "forty",
    "fifty",
    "sixty",
    "seventy",
    "eighty",
    "ninety",
)
# Always exempt both UK and US spellings.
CONFIDENCE_WARNING_SPELLING_PAIRS = (
    ("colour", "color"),
    ("colours", "colors"),
    ("centre", "center"),
    ("labelled", "labeled"),
    ("modelling", "modeling"),
    ("recognisable", "recognizable"),
    ("multicoloured", "multicolored"),
)
CONFIDENCE_WARNING_IGNORED_WORD_ENDINGS = (
    # -ise
    "ise",
    "ize",
    "ised",
    "ized",
    "ises",
    "izes",
    "ising",
    "izing",
    "isation",
    "ization",
    "isations",
    "izations",
    "yse",
    "yze",
    "ysed",
    "yzed",
    "yses",
    "yzes",
    "ysing",
    "yzing",
    # Includes behaviour/behavior.
    "ior",
    "iour",
    "iors",
    "iours",
)


def load_replacements():
    if not REPLACEMENTS_PATH.exists():
        return ()
    return tomllib.loads(REPLACEMENTS_PATH.read_text(encoding="utf-8")).items()


def is_confidence_warning_exempt(word: str) -> bool:
    word = word.lower().replace("’", "'")
    return (
        word in CONFIDENCE_WARNING_IGNORED_WORDS
        or word.endswith(CONFIDENCE_WARNING_IGNORED_WORD_ENDINGS)
        or any(word in pair for pair in CONFIDENCE_WARNING_SPELLING_PAIRS)
        or re.fullmatch(r"(?:kilo|centi|milli)?met(?:re|er)s?", word) is not None
    )


def apply_replacement(text: str, old: str, new: str) -> str:
    # A replacement confirms that its matched text is acceptable. Match through warning
    # markers within that text and consume a warning immediately after it, while leaving
    # warnings elsewhere untouched.
    optional_warning = f"(?:{re.escape(CONFIDENCE_WARNING)})?"
    pattern = optional_warning.join(re.escape(character) for character in old)
    return re.sub(pattern + optional_warning, lambda _: new, text)


def process_transcription(transcription, replacements) -> tuple[str, str]:
    text_parts = []
    confidence_log_lines = []
    low_confidence_run = False
    low_confidence_character_count = 0

    # A recording with no speech in it (e.g. a stray hotkey tap) comes back
    # with logprobs=None and text="", so there is nothing to iterate.
    tokens = transcription.logprobs or ()
    # Match complete words before checking tokens, e.g. " optim" + "ising".
    transcript = "".join(token.token for token in tokens)
    ignored_positions = {
        position
        for match in re.finditer(r"\w+(?:['’]\w+)*", transcript)
        if is_confidence_warning_exempt(match[0])
        for position in range(match.start(), match.end())
    }
    token_end = 0
    for token_index, token in enumerate(tokens):
        word_part_start = token_end + len(token.token) - len(token.token.lstrip())
        token_end += len(token.token)
        word_part_end = word_part_start + len(token.token.strip())
        is_ignored_word_part = (
            word_part_start < word_part_end
            and ignored_positions.issuperset(range(word_part_start, word_part_end))
        )
        confidence = math.exp(token.logprob)
        displayed_token = token.token.replace("\r", "\\r").replace("\n", "\\n")
        confidence_bar = "█" * round(20 * confidence)
        confidence_log_lines.append(
            f"{100 * confidence:3.0f} {confidence_bar:<20}{displayed_token}"
        )

        is_low_confidence = (
            # The first token is often low confidence but correct.
            token_index != 0
            and not is_ignored_word_part
            and not token.token.lstrip(" ").isdigit()
            and not token.token.lstrip(" ").startswith("-")
            # Hyphenation uncertainty can also affect the token before "-built".
            and not (
                token_index + 1 < len(tokens)
                and tokens[token_index + 1].token.lstrip(" ").startswith("-")
            )
            and confidence < CONFIDENCE_WARNING_THRESHOLD
        )
        if is_low_confidence:
            low_confidence_character_count += len(token.token.strip())
        elif low_confidence_run:
            if low_confidence_character_count > 1:
                text_parts.append(CONFIDENCE_WARNING)
            low_confidence_character_count = 0
        text_parts.append(token.token)
        low_confidence_run = is_low_confidence

    if low_confidence_run and low_confidence_character_count > 1:
        text_parts.append(CONFIDENCE_WARNING)

    text = ("".join(text_parts) or transcription.text).strip().replace("\n", "⏎")
    if text:
        text = text[0].upper() + text[1:]
    # The marker can span tokens, some of which may already have a warning.
    optional_warning = f"(?:{re.escape(CONFIDENCE_WARNING)})?"
    unclear_pattern = optional_warning.join(
        re.escape(character) for character in "[unclear]"
    )
    text = re.sub(
        unclear_pattern + optional_warning,
        lambda match: (
            match[0]
            if CONFIDENCE_WARNING in match[0]
            else match[0] + CONFIDENCE_WARNING
        ),
        text,
    )
    for old, new in replacements:
        text = apply_replacement(text, old, new)

    return text, "\n".join(confidence_log_lines)


def log_warning_counts(text: str):
    if CONFIDENCE_WARNING not in text:
        return

    # Keep markers inside the match so a split word counts once, even with several warnings.
    part = rf"(?:\w|{CONFIDENCE_WARNING})+"
    words = re.findall(rf"{part}(?:[-‑‐'’]{part})*", text)
    warnings = Counter(
        word.replace(CONFIDENCE_WARNING, "").casefold()
        for word in words
        if CONFIDENCE_WARNING in word
    )
    # A standalone marker, e.g. after [unclear], has no associated word.
    warnings.pop("", None)
    if not warnings:
        return

    if WARNING_COUNTS_PATH.exists():
        warnings.update(json.loads(WARNING_COUNTS_PATH.read_text(encoding="utf-8")))
    temporary = WARNING_COUNTS_PATH.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(dict(warnings.most_common()), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary.replace(WARNING_COUNTS_PATH)


def log_lifecycle(event: str):
    PRIVATE_DIR.mkdir(exist_ok=True)
    with LIFECYCLE_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(
            f"{datetime.now().astimezone().isoformat(timespec='seconds')} pid={os.getpid()} {event}\n"
        )


def log_error(error: BaseException):
    PRIVATE_DIR.mkdir(exist_ok=True)
    with ERROR_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')}\n")
        f.write("".join(traceback.format_exception(error)))
        f.write("\n")


class Recording:
    """One recording, from the key that starts it until its text is typed.

    `cancelled` lives here rather than on the Transcriber because a cancelled
    recording can still be waiting on the API while the next one is under way. A
    single flag on the Transcriber would be cleared by that next recording.
    """

    def __init__(self):
        self.cancelled = False


class Transcriber:
    def __init__(self, root: tk.Tk):
        self.border = Border(root)
        # Cache our clipboard owner handle on the Tk thread for transcription workers.
        self.clipboard_window = root.winfo_id()
        self.rec = Recorder()
        # register_escape and unregister_escape are called both from kb's worker
        # thread and from a transcription thread. Nothing else here is.
        self.escape_lock = threading.Lock()
        self.current: Recording | None = None
        self.escape_registered = False

        kb.add_hotkey(hotkey, self.toggle)

    def toggle(self):
        """Start a recording, or stop and transcribe the one in progress.

        This and cancel() are the only hotkey callbacks, and kb runs callbacks on
        one worker thread, so nothing below contends for the recorder.
        """
        if self.rec.recording:
            self.stop_and_transcribe()
        else:
            self.start()

    def register_escape(self):
        """Take over escape for as long as something is in flight."""
        with self.escape_lock:
            if self.escape_registered:
                return
            self.escape_registered = True
            kb.add_hotkey("esc", self.cancel)

    def unregister_escape(self):
        with self.escape_lock:
            if not self.escape_registered:
                return
            self.escape_registered = False
            kb.remove_hotkey("esc")

    def cancel(self):
        """Escape: throw away whatever is in flight and leave no trace of it."""
        recording = self.current
        if recording is None:
            return

        recording.cancelled = True
        # Give up the claim on the app straight away, so the next recording can
        # start while this one's API call is still in flight.
        self.current = None
        self.unregister_escape()

        if self.rec.recording:
            self.stop()  # the audio is discarded; stop() hides the border
        else:
            self.border.hide()

    def start(self):
        # A recording owns the app from the moment it starts until its text is
        # typed, so a second one can't begin mid-transcription. A cancelled one has
        # already given up its claim.
        if self.current is not None:
            return

        self.current = Recording()
        self.border.show("#F8312F")

        try:
            self.rec.start()
            self.register_escape()
        except Exception as error:  # noqa: BLE001
            log_error(error)
            self.current = None
            self.border.hide()

    def stop(self):
        """Stop recording and return the audio. Only call this while recording."""
        try:
            wav_bytes = self.rec.stop()
            gc.collect()  # If GC happens during keyboard() methods, it errors, so we force one now (~15ms)
            return wav_bytes
        finally:
            self.border.hide()

    def stop_and_transcribe(self):
        recording = self.current
        try:
            wav_bytes = self.stop()
        except Exception as error:  # noqa: BLE001
            log_error(error)
            self.current = None
            self.unregister_escape()
            return

        self.border.show("#FFB02E")
        # Its own thread: kb runs every callback on a single worker, and blocking
        # that would stop escape from ever arriving.
        threading.Thread(
            target=self.transcribe, args=(wav_bytes, recording), daemon=True
        ).start()

    def transcribe(self, wav_bytes, recording: Recording):
        PRIVATE_DIR.mkdir(exist_ok=True)
        started_at = time.perf_counter()

        try:
            # Load these for every transcription so edits apply without a restart.
            config = load_config()
            model = config["batch_model"]
            replacements = load_replacements()

            wav_bytes.seek(0)
            transcription_prompt = load_transcription_prompt()
            # GPT Transcribe takes a list instead of the singular `language`.
            transcription = OpenAI().audio.transcriptions.create(
                model=model,
                file=("audio.wav", wav_bytes),
                # The API rejects include=logprobs unless response_format is "json".
                response_format="json",
                include=["logprobs"],
                language=omit if model == "gpt-transcribe" else "en",
                languages=["en"] if model == "gpt-transcribe" else omit,
                prompt=omit if transcription_prompt is None else transcription_prompt,
            )

            text, confidence_log = process_transcription(transcription, replacements)

            # Nothing from a cancelled recording becomes visible or persistent.
            if recording.cancelled:
                return

            # Once we commit to the result, escape is too late to help.
            self.unregister_escape()
            window_title = paste_text(text, self.clipboard_window)
            LAST_RECORDING_LOGPROBS_PATH.write_text(confidence_log, encoding="utf-8")

            wav_bytes.seek(0)
            with wave.open(wav_bytes, "rb") as wave_file:
                audio_length_s = wave_file.getnframes() / wave_file.getframerate()
            log_line = json.dumps(
                dict(
                    timestamp=datetime.now().astimezone().isoformat(timespec="seconds"),
                    audio_length_s=audio_length_s,
                    transcribe_time_ms=int((time.perf_counter() - started_at) * 1000),
                    text=text,
                    window_title=window_title,
                )
            )

            # Log the text
            if not LOG_PATH.exists():
                LOG_PATH.write_text(log_line)
            else:
                log_lines = LOG_PATH.read_text().splitlines()[-499:]  # Truncate
                log_lines.append(log_line)
                LOG_PATH.write_text("\n".join(log_lines))

            # Log the last recording
            with open(LAST_RECORDING_PATH, "wb") as f:
                f.write(wav_bytes.getbuffer())
            log_warning_counts(text)
        except Exception as error:  # noqa: BLE001
            if not recording.cancelled:
                log_error(error)
        finally:
            # A cancelled recording gave up its claim in cancel(), and something
            # newer may hold it by now, so only tidy up if this one still owns it.
            if self.current is recording:
                self.current = None
                self.unregister_escape()
                self.border.hide()


if __name__ == "__main__":
    load_dotenv(override=True)
    try:
        log_lifecycle("startup")
        config = load_config()
        hotkey = config["hotkey"]
        configure_dpi_awareness()
        root = tk.Tk()
        transcriber = Transcriber(root)
        kb.start()
        root.mainloop()
    except Exception as error:  # noqa: BLE001
        log_error(error)
    finally:
        # A forced kill cannot run this; a startup without shutdown helps identify it.
        log_lifecycle("shutdown")
        kb.remove_all_hotkeys()
        kb.stop()
