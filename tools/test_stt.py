import io
import unittest
from unittest.mock import patch

from openai import omit

from tools.stt import gemini_transcribe_stt, openai_stt


class SpeechToTextTests(unittest.TestCase):
    def test_openai_sends_language_field_for_selected_model(self):
        with (
            patch("tools.stt.OpenAI") as client,
            patch("tools.stt.load_transcription_prompt", return_value=None),
        ):
            create = client.return_value.audio.transcriptions.create
            audio = io.BytesIO(b"audio")
            openai_stt(audio, "gpt-transcribe")
            create.assert_called_once_with(
                model="gpt-transcribe",
                file=("audio.wav", audio),
                response_format="text",
                language=omit,
                languages=["en"],
                prompt=omit,
            )

            create.reset_mock()
            openai_stt(audio, "gpt-4o-transcribe")
            create.assert_called_once_with(
                model="gpt-4o-transcribe",
                file=("audio.wav", audio),
                response_format="text",
                language="en",
                languages=omit,
                prompt=omit,
            )

    def test_gemini_transcribe_reports_missing_text(self):
        with patch("tools.stt.genai.Client") as client:
            create = client.return_value.interactions.create
            create.return_value.output_text = None
            with self.assertRaisesRegex(ValueError, "no transcription text"):
                gemini_transcribe_stt(io.BytesIO(b"audio"), "gemini-3.5-transcribe")
            self.assertIs(create.call_args.kwargs["stream"], False)
