# %%
import gc
import json
import threading
import time
import tkinter as tk
import tomllib
import traceback
from datetime import datetime
from pathlib import Path

import kb
from recorder import Recorder
from border import Border
import keyboard
from openai import OpenAI
from utils import stopwatch

from dotenv import load_dotenv

load_dotenv()


def load_config():
    return tomllib.loads(Path(__file__).with_name("config.toml").read_text())


TRANSCRIPTION_PROMPT = """\
Use unicode characters where appropriate, like 'CO₂' and '45°'.
User is an AI Engineer who uses Python and JavaScript, among other languages. 
I use Claude Code.
Keywords: uv (Python tool), Trovono, Codex (AI agent)
For *emphasised* words you can use Markdown formatting.
Use UK spelling, not US spelling."""

PRIVATE_DIR = Path(".private")
LAST_RECORDING_PATH = PRIVATE_DIR / "last_recording.wav"
LOG_PATH = PRIVATE_DIR / "log.jsonl"
ERROR_LOG_PATH = PRIVATE_DIR / "errors.log"
TAP_MAX_SECONDS = 0.3


def log_error(error: BaseException):
    PRIVATE_DIR.mkdir(exist_ok=True)
    with ERROR_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')}\n")
        f.write("".join(traceback.format_exception(error)))
        f.write("\n")


class Transcriber:
    def __init__(self, root: tk.Tk):
        self.border = Border(root)
        self.rec = Recorder()
        self.recording_lock = threading.Lock()
        self.delayed_input_lock = threading.Lock()
        self.hotkey_pressed_at = 0
        self.hotkey_started_recording = False
        self.enter_delay_registered = False
        self.escape_cancel_registered = False
        self.pending_enter = False
        self.cancel_transcription = False
        self.last_wav_bytes = None
        self.transcribing = False

        kb.add_hotkey(hotkey, self.on_hotkey_down, release_callback=self.on_hotkey_up)
        # Register a hotkey to retry transcription using the in-memory audio bytes from the last recording
        kb.add_hotkey(retry_hotkey, self.retry_transcription)

    def start_enter_delay(self):
        with self.delayed_input_lock:
            if self.enter_delay_registered:
                return

            self.pending_enter = False
            self.cancel_transcription = False
            self.enter_delay_registered = True
            kb.add_hotkey("enter", self.queue_enter, suppress_callback=self.queue_enter)

    def start_escape_cancel(self):
        with self.delayed_input_lock:
            if self.escape_cancel_registered:
                return

            self.escape_cancel_registered = True
            kb.add_hotkey(
                "esc",
                self.cancel_current_transcription,
                suppress_callback=self.cancel_current_transcription,
            )

    def stop_delayed_input(self, clear_cancel_state=True):
        with self.delayed_input_lock:
            if not self.enter_delay_registered and not self.escape_cancel_registered:
                if clear_cancel_state:
                    self.cancel_transcription = False
                return False

            send_pending_enter = self.pending_enter and not self.cancel_transcription
            self.pending_enter = False
            if clear_cancel_state:
                self.cancel_transcription = False
            if self.enter_delay_registered:
                self.enter_delay_registered = False
                kb.remove_hotkey("enter")
            if self.escape_cancel_registered:
                self.escape_cancel_registered = False
                kb.remove_hotkey("esc")
            return send_pending_enter

    def queue_enter(self):
        with self.delayed_input_lock:
            if self.enter_delay_registered and not self.cancel_transcription:
                self.pending_enter = True
        return True

    def cancel_current_transcription(self):
        with self.delayed_input_lock:
            if not self.escape_cancel_registered:
                return True

            self.cancel_transcription = True
            self.pending_enter = False

        if self.rec.recording:
            self.stop()
            self.stop_delayed_input()
        else:
            self.stop_delayed_input(clear_cancel_state=False)
            self.border.hide()
        return True

    def should_write_transcription(self):
        with self.delayed_input_lock:
            return not self.cancel_transcription

    def on_hotkey_down(self):
        self.hotkey_pressed_at = time.monotonic()
        self.hotkey_started_recording = not self.rec.recording

        if self.hotkey_started_recording:
            self.start()

    def on_hotkey_up(self):
        held_seconds = time.monotonic() - self.hotkey_pressed_at

        if self.hotkey_started_recording and held_seconds < TAP_MAX_SECONDS:
            return

        if held_seconds >= TAP_MAX_SECONDS:
            self.stop_and_transcribe()
        else:
            threading.Timer(
                TAP_MAX_SECONDS - held_seconds, self.stop_and_transcribe
            ).start()

    def start(self):
        with self.recording_lock:
            if self.rec.recording:
                return

            self.border.show("#F8312F")

            try:
                self.rec.start()
                self.start_enter_delay()
                self.start_escape_cancel()
            except Exception as error:
                log_error(error)
                self.border.hide()

    def stop(self):
        with self.recording_lock:
            try:
                if not self.rec.recording:
                    return None

                wav_bytes = self.rec.stop()
                gc.collect()  # If GC happens during keyboard() methods, it errors, so we force one now (~15ms)
                return wav_bytes
            finally:
                self.border.hide()

    def stop_and_transcribe(self):
        try:
            wav_bytes = self.stop()
        except Exception as error:
            log_error(error)
            self.stop_delayed_input()
            return

        if wav_bytes is not None:
            self.last_wav_bytes = wav_bytes
            self.transcribing = True
            self.transcribe(wav_bytes)
        else:
            self.stop_delayed_input()

    def retry_transcription(self):
        if self.rec.recording or self.transcribing or self.last_wav_bytes is None:
            return

        self.transcribing = True

        # Reset cancel states and allow enter/esc controls during retry
        self.start_enter_delay()
        self.start_escape_cancel()

        # Run transcription in a background thread to avoid blocking the keyboard hook thread
        threading.Thread(
            target=self.transcribe, args=(self.last_wav_bytes,), daemon=True
        ).start()

    def transcribe(self, wav_bytes):
        PRIVATE_DIR.mkdir(exist_ok=True)
        self.border.show("#FFB02E")
        send_pending_enter = False

        try:
            # Load fresh configuration parameters for model and text replacements
            config = load_config()
            model = config["batch_model"]
            replacements = config["replacements"].items()

            with stopwatch("Transcription", log=False) as sw:
                wav_bytes.seek(0)
                text = (
                    OpenAI()
                    .audio.transcriptions.create(
                        model=model,
                        file=("audio.wav", wav_bytes),
                        language="en",
                        response_format="text",
                        prompt=TRANSCRIPTION_PROMPT,
                    )
                    .strip()
                    .replace("\n", "⏎")
                )
                if text:
                    text = text[0].upper() + text[1:]
                for old, new in replacements:
                    text = text.replace(old, new)
                if self.should_write_transcription():
                    keyboard.write(text)
                send_pending_enter = self.stop_delayed_input()

            if send_pending_enter:
                keyboard.send("enter")

            n_frames = sum(len(x) for x in self.rec.frames)
            log_line = json.dumps(
                dict(
                    audio_length_s=n_frames / self.rec.stream.samplerate,
                    transcribe_time_ms=int(sw.get_time_ms()),
                    text=text,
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
        except Exception as error:
            log_error(error)
        finally:
            self.transcribing = False
            self.border.hide()
            if self.enter_delay_registered or self.escape_cancel_registered:
                self.stop_delayed_input()


try:
    config = load_config()
    hotkey = config["hotkey"]
    retry_hotkey = config["retry_hotkey"]
    root = tk.Tk()
    transcriber = Transcriber(root)
    root.mainloop()
except Exception as error:
    log_error(error)
finally:
    kb.remove_all_hotkeys()
