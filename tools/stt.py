import base64
import io
import json
import os
import time
import uuid
from typing import Literal
from urllib import request

from dotenv import load_dotenv
from google import genai
from google.api_core.client_options import ClientOptions
from google.cloud.speech_v2 import SpeechClient
from google.cloud.speech_v2.types import cloud_speech
from google.genai import types
from openai import OpenAI, omit

from utils import load_transcription_prompt

load_dotenv(override=True)

Model = Literal[
    "gpt-transcribe",
    "gpt-4o-mini-transcribe-2025-12-15",
    "gpt-4o-transcribe",
    "mai-transcribe-1",
    "mai-transcribe-1.5",
    "mai-transcribe-2",
    "universal-3-5-pro",
    "assemblyai-stt-3-7",
    "scribe_v2",
    "stt-async-v4",
    "chirp_3",
    "gemini-3-flash-preview",
    "gemini-3.5-transcribe",
    "muse-voice-transcribe-1.0",
    "grok-voice-transcribe-2.0",
    "voxtral-small-transcribe-3-0",
]


def openai_stt(
    wav_bytes: io.BytesIO,
    model: Literal[
        "gpt-transcribe",
        "gpt-4o-mini-transcribe-2025-12-15",
        "gpt-4o-transcribe",
    ],
) -> str:
    wav_bytes.seek(0)
    oai = OpenAI()
    transcription_prompt = load_transcription_prompt()
    # GPT Transcribe takes a list instead of the singular `language`.
    return oai.audio.transcriptions.create(
        model=model,
        file=("audio.wav", wav_bytes),
        response_format="text",
        language=omit if model == "gpt-transcribe" else "en",
        languages=["en"] if model == "gpt-transcribe" else omit,
        prompt=omit if transcription_prompt is None else transcription_prompt,
    )


def microsoft_stt(
    wav_bytes: io.BytesIO,
    model: Literal["mai-transcribe-1", "mai-transcribe-1.5", "mai-transcribe-2"],
) -> str:
    api_key = os.environ["AZURE_SPEECH_API_KEY"]
    endpoint = os.environ["AZURE_SPEECH_ENDPOINT"].rstrip("/")

    boundary = f"----transcriber-{uuid.uuid4().hex}"
    definition = json.dumps(
        dict(
            enhancedMode=dict(
                enabled=True,
                task="transcribe",
                model="MAI-Transcribe-2" if model == "mai-transcribe-2" else model,
            ),
        )
    )
    audio_bytes = wav_bytes.getvalue()
    parts = [
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="audio"; filename="audio.wav"\r\n',
        b"Content-Type: audio/wav\r\n\r\n",
        audio_bytes,
        b"\r\n",
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="definition"\r\n\r\n',
        definition.encode(),
        b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    body = b"".join(parts)

    req = request.Request(
        url=f"{endpoint}/speechtotext/transcriptions:transcribe?api-version=2025-10-15",
        data=body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Ocp-Apim-Subscription-Key": api_key,
        },
        method="POST",
    )

    with request.urlopen(req) as response:
        payload = json.loads(response.read())

    return payload["combinedPhrases"][0]["text"]


def elevenlabs_stt(wav_bytes: io.BytesIO, model: Literal["scribe_v2"]) -> str:
    api_key = os.environ["ELEVENLABS_API_KEY"]

    boundary = f"----transcriber-{uuid.uuid4().hex}"
    audio_bytes = wav_bytes.getvalue()
    parts = [
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="file"; filename="audio.wav"\r\n',
        b"Content-Type: audio/wav\r\n\r\n",
        audio_bytes,
        b"\r\n",
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="model_id"\r\n\r\n',
        model.encode(),
        b"\r\n",
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="language_code"\r\n\r\n',
        b"en",
        b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    body = b"".join(parts)

    req = request.Request(
        url="https://api.elevenlabs.io/v1/speech-to-text",
        data=body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "xi-api-key": api_key,
        },
        method="POST",
    )

    with request.urlopen(req) as response:
        payload = json.loads(response.read())

    return payload["text"]


def assemblyai_stt(
    wav_bytes: io.BytesIO, model: Literal["universal-3-5-pro", "assemblyai-stt-3-7"]
) -> str:
    api_key = os.environ["ASSEMBLYAI_API_KEY"]
    headers = {"Authorization": api_key}

    upload_req = request.Request(
        url="https://api.assemblyai.com/v2/upload",
        data=wav_bytes.getvalue(),
        headers={**headers, "Content-Type": "application/octet-stream"},
        method="POST",
    )
    with request.urlopen(upload_req) as response:
        audio_url = json.loads(response.read())["upload_url"]

    transcription_req = request.Request(
        url="https://api.assemblyai.com/v2/transcript",
        data=json.dumps(
            dict(
                audio_url=audio_url,
                speech_models=[model],
                language_code="en",
            )
        ).encode(),
        headers={**headers, "Content-Type": "application/json"},
        method="POST",
    )
    with request.urlopen(transcription_req) as response:
        transcription_id = json.loads(response.read())["id"]

    while True:
        status_req = request.Request(
            url=f"https://api.assemblyai.com/v2/transcript/{transcription_id}",
            headers=headers,
        )
        with request.urlopen(status_req) as response:
            payload = json.loads(response.read())

        if payload["status"] == "completed":
            return payload["text"]
        if payload["status"] == "error":
            raise RuntimeError(payload["error"])
        time.sleep(1)


def soniox_stt(wav_bytes: io.BytesIO, model: Literal["stt-async-v4"]) -> str:
    api_key = os.environ["SONIOX_API_KEY"]
    boundary = f"----transcriber-{uuid.uuid4().hex}"
    audio_bytes = wav_bytes.getvalue()
    upload_body = b"".join(
        [
            f"--{boundary}\r\n".encode(),
            b'Content-Disposition: form-data; name="file"; filename="audio.wav"\r\n',
            b"Content-Type: audio/wav\r\n\r\n",
            audio_bytes,
            b"\r\n",
            f"--{boundary}--\r\n".encode(),
        ]
    )

    upload_req = request.Request(
        url="https://api.soniox.com/v1/files",
        data=upload_body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
    )
    with request.urlopen(upload_req) as response:
        file_id = json.loads(response.read())["id"]

    transcription_req = request.Request(
        url="https://api.soniox.com/v1/transcriptions",
        data=json.dumps(
            dict(
                model=model,
                file_id=file_id,
                language_hints=["en"],
            )
        ).encode(),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with request.urlopen(transcription_req) as response:
        transcription_id = json.loads(response.read())["id"]

    while True:
        status_req = request.Request(
            url=f"https://api.soniox.com/v1/transcriptions/{transcription_id}",
            headers={"Authorization": f"Bearer {api_key}"},
        )
        with request.urlopen(status_req) as response:
            payload = json.loads(response.read())

        if payload["status"] == "completed":
            break
        if payload["status"] == "error":
            raise RuntimeError(payload["error_message"])
        time.sleep(1)

    transcript_req = request.Request(
        url=f"https://api.soniox.com/v1/transcriptions/{transcription_id}/transcript",
        headers={"Authorization": f"Bearer {api_key}"},
    )
    with request.urlopen(transcript_req) as response:
        return json.loads(response.read())["text"]


def google_stt(wav_bytes: io.BytesIO, model: Literal["chirp_3"]) -> str:
    client = SpeechClient(
        client_options=ClientOptions(
            api_endpoint="asia-northeast1-speech.googleapis.com"
        ),
    )
    resp = client.recognize(
        cloud_speech.RecognizeRequest(
            recognizer="projects/transcriber-707/locations/asia-northeast1/recognizers/_",
            config=cloud_speech.RecognitionConfig(
                model=model,
                language_codes=["en-US"],
                auto_decoding_config=cloud_speech.AutoDetectDecodingConfig(),
            ),
            content=wav_bytes.getvalue(),
        )
    )

    return resp.results[0].alternatives[0].transcript


def gemini_stt(wav_bytes: io.BytesIO, model: Literal["gemini-3-flash-preview"]) -> str:
    client = genai.Client()
    response = client.models.generate_content(
        model=model,
        contents=[
            "Generate a transcript of the speech. Use UK spelling, not US spelling.",
            types.Part.from_bytes(
                data=wav_bytes.getvalue(),
                mime_type="audio/wav",
            ),
        ],
    )
    text = response.text
    if text is None:
        raise ValueError("Gemini returned no transcription text")
    return text


def gemini_transcribe_stt(
    wav_bytes: io.BytesIO, model: Literal["gemini-3.5-transcribe"]
) -> str:
    # A dedicated speech-to-text model, so it goes through the Interactions API rather
    # than generate_content, and takes no prompt.
    client = genai.Client()
    interaction = client.interactions.create(
        model=model,
        stream=False,
        input=[
            {
                # Sent inline rather than via client.files.upload() as the docs show.
                # These clips are a few seconds long, and an upload round trip would
                # land in the response time this comparison is measuring.
                "type": "audio",
                "data": base64.b64encode(wav_bytes.getvalue()).decode(),
                "mime_type": "audio/wav",
            }
        ],
        generation_config={
            "transcription_config": {
                "language_codes": ["en-GB"],
                # Smart mode drops filler words and formats numbers the way someone
                # dictating expects; verbatim keeps every "um".
                "mode": {"type": "verbatim"},
            }
        },
    )
    # The SDK's fallback overload includes streams even with stream=False.
    text = interaction.output_text  # ty: ignore[missing-union-attribute]
    if text is None:
        raise ValueError("Gemini returned no transcription text")
    return text


def meta_stt(wav_bytes: io.BytesIO, model: Literal["muse-voice-transcribe-1.0"]) -> str:
    api_key = os.environ["META_API_KEY"]

    boundary = f"----transcriber-{uuid.uuid4().hex}"
    # PUSH_TO_TALK is single-turn dictation: the whole clip comes back as one transcript
    # with an empty turns list. The other modes split it by endpoint or speaker.
    definition = json.dumps(
        dict(
            model=model,
            mode="PUSH_TO_TALK",
            audioEncoding="WAV",
            languageBias=["English"],
        )
    )
    parts = [
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="request"\r\n',
        b"Content-Type: application/json\r\n\r\n",
        definition.encode(),
        b"\r\n",
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="audio"; filename="audio.wav"\r\n',
        b"Content-Type: audio/wav\r\n\r\n",
        wav_bytes.getvalue(),
        b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    body = b"".join(parts)

    req = request.Request(
        url="https://api.meta.ai/v1/asr/transcribe",
        data=body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    with request.urlopen(req) as response:
        payload = json.loads(response.read())

    return payload["transcript"]


def xai_stt(wav_bytes: io.BytesIO, model: Literal["grok-voice-transcribe-2.0"]) -> str:
    api_key = os.environ["XAI_API_KEY"]

    boundary = f"----transcriber-{uuid.uuid4().hex}"
    # `format` writes numbers, dates, etc. in written form (e.g. "$5", not "five dollars")
    # and requires `language`. The API requires the file to be the last field.
    fields = [
        ("model", model),
        ("language", "en"),
        ("format", "true"),
    ]
    parts = []
    for name, value in fields:
        parts += [
            f"--{boundary}\r\n".encode(),
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode(),
            value.encode(),
            b"\r\n",
        ]
    parts += [
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="file"; filename="audio.wav"\r\n',
        b"Content-Type: audio/wav\r\n\r\n",
        wav_bytes.getvalue(),
        b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    body = b"".join(parts)

    req = request.Request(
        url="https://api.x.ai/v1/stt",
        data=body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    with request.urlopen(req) as response:
        payload = json.loads(response.read())

    return payload["text"]


def mistral_stt(
    wav_bytes: io.BytesIO, model: Literal["voxtral-small-transcribe-3-0"]
) -> str:
    api_key = os.environ["MISTRAL_API_KEY"]
    boundary = f"----transcriber-{uuid.uuid4().hex}"
    parts = []
    for name, value in [("model", model), ("language", "en")]:
        parts += [
            f"--{boundary}\r\n".encode(),
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode(),
            value.encode(),
            b"\r\n",
        ]
    parts += [
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="file"; filename="audio.wav"\r\n',
        b"Content-Type: audio/wav\r\n\r\n",
        wav_bytes.getvalue(),
        b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    req = request.Request(
        url="https://api.mistral.ai/v1/audio/transcriptions",
        data=b"".join(parts),
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with request.urlopen(req) as response:
        return json.loads(response.read())["text"]


def speech_to_text(
    wav_bytes: io.BytesIO,
    model: Model = "gpt-4o-mini-transcribe-2025-12-15",
) -> str:
    if model in (
        "gpt-transcribe",
        "gpt-4o-mini-transcribe-2025-12-15",
        "gpt-4o-transcribe",
    ):
        text = openai_stt(wav_bytes, model)
    elif model in ("mai-transcribe-1", "mai-transcribe-1.5", "mai-transcribe-2"):
        text = microsoft_stt(wav_bytes, model)
    elif model in ("universal-3-5-pro", "assemblyai-stt-3-7"):
        text = assemblyai_stt(wav_bytes, model)
    elif model == "scribe_v2":
        text = elevenlabs_stt(wav_bytes, model)
    elif model == "stt-async-v4":
        text = soniox_stt(wav_bytes, model)
    elif model == "gemini-3.5-transcribe":
        text = gemini_transcribe_stt(wav_bytes, model)
    elif model == "gemini-3-flash-preview":
        text = gemini_stt(wav_bytes, model)
    elif model == "muse-voice-transcribe-1.0":
        text = meta_stt(wav_bytes, model)
    elif model == "grok-voice-transcribe-2.0":
        text = xai_stt(wav_bytes, model)
    elif model == "voxtral-small-transcribe-3-0":
        text = mistral_stt(wav_bytes, model)
    else:
        text = google_stt(wav_bytes, model)

    return text.strip().replace("\n", "⏎")
