import math
import tomllib
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI, omit

from utils import load_transcription_prompt

load_dotenv(override=True)

project_dir = Path(__file__).parent.parent
config = tomllib.loads((project_dir / "config.toml").read_text())

with (project_dir / ".private" / "last_recording.wav").open("rb") as audio_file:
    model = config["batch_model"]
    transcription_prompt = load_transcription_prompt()
    transcription = OpenAI().audio.transcriptions.create(
        model=model,
        file=("audio.wav", audio_file),
        response_format="json",
        include=["logprobs"],
        language=omit if model == "gpt-transcribe" else "en",
        languages=["en"] if model == "gpt-transcribe" else omit,
        prompt=omit if transcription_prompt is None else transcription_prompt,
    )

for item in transcription.logprobs or ():
    if item.logprob is None or item.token is None:
        continue
    confidence = 100 * math.exp(item.logprob)
    token = (
        item.token.replace("\r", "\\r")
        .replace("\n", "\\n")
        .replace("\t", "\\t")
        .lstrip(" ")
    )
    print(f"{confidence:3.0f}  {token}")
