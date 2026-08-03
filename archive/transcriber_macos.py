# %%
from openai import OpenAI
from pynput.keyboard import GlobalHotKeys
from pynput import keyboard as kb
from recorder import Recorder
from utils import load_transcription_prompt


# Similar logic to transcriber.py, but pynput is less buggy on macOS.
class Transcriber:
    def __init__(self):
        self.rec = Recorder()
        self.oai = OpenAI()
        self.controller = kb.Controller()

    def run(self):
        print("Press Ctrl+Shift+Q to start/stop recording.")
        with GlobalHotKeys(
            {
                "<ctrl>+<shift>+q": self.toggle_recording,
                "<esc>": self.stop,
            }
        ) as hk:
            hk.join()

    def start(self):
        self.controller.type("●")

        self.rec.start()

    def stop(self):
        self.controller.tap(kb.Key.backspace)

        wav_bytes = self.rec.stop()
        return wav_bytes

    def transcribe(self, wav_bytes):
        self.controller.type("⌛")
        transcription_request = dict(
            model="gpt-4o-transcribe",
            file=("audio.wav", wav_bytes),
            language="en",
            response_format="text",
        )
        transcription_prompt = load_transcription_prompt()
        if transcription_prompt is not None:
            transcription_request["prompt"] = transcription_prompt
        text = self.oai.audio.transcriptions.create(**transcription_request).strip()
        if text:
            text = text[0].upper() + text[1:]

        self.controller.tap(kb.Key.backspace)
        self.controller.type(text)

    def toggle_recording(self):
        if not self.rec.recording:
            self.start()
        else:
            wav_bytes = self.stop()
            self.transcribe(wav_bytes)

transcriber = Transcriber()
transcriber.run()
