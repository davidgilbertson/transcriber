import io
import shutil
import threading
import tomllib
import wave
from datetime import datetime
from pathlib import Path
from timeit import default_timer

from openai import OpenAI

from recorder import Recorder
from tools.eval_results import save_results, seed_correct_text
from tools.score_evals import score_results
from tools.stt import Model, speech_to_text

ADD_LAST_RECORDING_ON_START = False

MODELS: list[Model] = [
    "gpt-transcribe",
    "gpt-4o-transcribe",
    "gpt-4o-mini-transcribe-2025-12-15",
    # "gemini-3-flash-preview",
    "gemini-3.5-transcribe",
    # "mai-transcribe-1",
    "mai-transcribe-1.5",
    "mai-transcribe-2",
    "muse-voice-transcribe-1.0",
    "grok-voice-transcribe-2.0",
    "voxtral-small-transcribe-3-0",
    # "universal-3-5-pro",
    "assemblyai-stt-3-7",
    # "scribe_v2",
    # "stt-async-v4",
    # "chirp_3",
]

PRIVATE_DIR = Path(__file__).parent.parent / ".private"
LAST_RECORDING_PATH = PRIVATE_DIR / "last_recording.wav"
EVALS_DIR = PRIVATE_DIR / "evals"
RESULTS_PATH = PRIVATE_DIR / "eval_results.toml"
VIEWER_URL = "http://localhost:22222/dev/transcriber/tools/evals.html"

recorder = Recorder()


def start():
    recorder.start()
    print("Recording. Press Enter to stop.")

    def wait_for_enter():
        input()
        stop()

    threading.Thread(target=wait_for_enter, daemon=True).start()


def stop():
    wav_bytes = recorder.stop()
    PRIVATE_DIR.mkdir(exist_ok=True)
    LAST_RECORDING_PATH.write_bytes(wav_bytes.getbuffer())
    add_last_recording()
    run_evals()


def add_last_recording():
    """Copy the last recording (from the live transcriber, or start()/stop() here) into the eval set."""
    # Named by when it was recorded, so adding the same recording twice is a no-op.
    recorded_at = datetime.fromtimestamp(LAST_RECORDING_PATH.stat().st_mtime)
    eval_path = EVALS_DIR / f"{recorded_at:%Y-%m-%d_%H-%M-%S}.wav"
    if eval_path.exists():
        print(f"{eval_path.name} is already in the eval set")
        return
    EVALS_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(LAST_RECORDING_PATH, eval_path)
    print(f"Added {eval_path.name} to the eval set")


def run_evals():
    """Run each model in MODELS on each eval recording it hasn't been run on yet."""
    results = (
        tomllib.loads(RESULTS_PATH.read_text(encoding="utf-8"))
        if RESULTS_PATH.exists()
        else {}
    )
    # The wav files are the source of truth: delete one to drop it from the eval set.
    # Newest first, so the file and the HTML both read top-down from the latest eval.
    eval_paths = sorted(EVALS_DIR.glob("*.wav"), reverse=True)
    results = {
        path.name: results.get(path.name, dict(models={})) for path in eval_paths
    }

    # Without this the first OpenAI model wears ~0.5s of DNS and TLS handshake that the
    # others don't, which is not a cost the long-running transcriber pays. Listing models
    # is free and hits the same host, so it primes the connection without billed audio.
    OpenAI().models.list()

    for eval_path in eval_paths:
        with wave.open(str(eval_path)) as audio:
            results[eval_path.name]["duration_s"] = (
                audio.getnframes() / audio.getframerate()
            )
        audio_bytes = eval_path.read_bytes()
        for model in MODELS:
            if model in results[eval_path.name]["models"]:
                continue
            print(f"> {eval_path.name}: calling {model}...")
            started_at = default_timer()
            try:
                text = speech_to_text(io.BytesIO(audio_bytes), model=model)
            except Exception as exc:  # noqa: BLE001
                # Not recorded, so it gets another go next run.
                print(f"Skipping {model}. ERROR: {exc}")
                continue
            print(text)
            print()
            results[eval_path.name]["models"][model] = dict(
                text=text,
                response_time_s=round(default_timer() - started_at, 2),
            )
            # Each call costs money, so save as we go rather than risk losing them all.
            seed_correct_text(results[eval_path.name], MODELS)
            save_results(RESULTS_PATH, results)

    for run in results.values():
        seed_correct_text(run, MODELS)
    save_results(RESULTS_PATH, results)
    print(f"Saved to {RESULTS_PATH}")
    score_results(RESULTS_PATH)
    print(VIEWER_URL)


if __name__ == "__main__":
    if ADD_LAST_RECORDING_ON_START:
        add_last_recording()
    run_evals()
    print("To record a new eval here instead, run start(), then press Enter.")
