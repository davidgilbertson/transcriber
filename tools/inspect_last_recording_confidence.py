import math
import tomllib
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
from utils import load_transcription_prompt


load_dotenv(override=True)

project_dir = Path(__file__).parent.parent
config = tomllib.loads((project_dir / "config.toml").read_text())

with (project_dir / ".private" / "last_recording.wav").open("rb") as audio_file:
    transcription_request = dict(
        model=config["batch_model"],
        file=("audio.wav", audio_file),
        response_format="json",
        include=["logprobs"],
    )
    # Mirror transcriber.py: GPT Transcribe ignores the singular `language` and wants a list.
    if config["batch_model"] == "gpt-transcribe":
        transcription_request["languages"] = ["en"]
    else:
        transcription_request["language"] = "en"
    transcription_prompt = load_transcription_prompt()
    if transcription_prompt is not None:
        transcription_request["prompt"] = transcription_prompt
    transcription = OpenAI().audio.transcriptions.create(**transcription_request)

for item in transcription.logprobs:
    confidence = 100 * math.exp(item.logprob)
    token = (
        item.token.replace("\r", "\\r")
        .replace("\n", "\\n")
        .replace("\t", "\\t")
        .lstrip(" ")
    )
    print(f"{confidence:3.0f}  {token}")
