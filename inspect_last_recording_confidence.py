import math
import tomllib
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI


load_dotenv()

project_dir = Path(__file__).parent
config = tomllib.loads((project_dir / "config.toml").read_text())

transcription_prompt = """\
Use unicode characters where appropriate, like 'CO₂' and '45°'.
User is an AI Engineer who uses Python and JavaScript, among other languages. 
I use Claude Code.
Keywords: uv (Python tool), Trovono, Codex (AI agent)
For *emphasised* words you can use Markdown formatting.
Use UK spelling, not US spelling."""

with (project_dir / ".private" / "last_recording.wav").open("rb") as audio_file:
    transcription = OpenAI().audio.transcriptions.create(
        model=config["batch_model"],
        file=("audio.wav", audio_file),
        language="en",
        response_format="json",
        prompt=transcription_prompt,
        include=["logprobs"],
    )

confidences = []
for item in transcription.logprobs:
    confidence = 100 * math.exp(item.logprob)
    confidences.append(confidence)
    token = (
        item.token.replace("\r", "\\r")
        .replace("\n", "\\n")
        .replace("\t", "\\t")
        .lstrip(" ")
    )
    print(f"{confidence:6.2f}  {token}")

print()
print(f"Mean  {sum(confidences) / len(confidences):6.2f}")
print(f"Max   {max(confidences):6.2f}")
print(f"Min   {min(confidences):6.2f}")
