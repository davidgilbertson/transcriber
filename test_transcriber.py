import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from transcriber import CONFIDENCE_WARNING, log_warning_counts, process_transcription


class WarningCountTests(unittest.TestCase):
    def test_counts_whole_words_across_transcriptions(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "counts.json"
            with patch("transcriber.WARNING_COUNTS_PATH", path):
                log_warning_counts("Fine. [unclear]⚠️")
                self.assertFalse(path.exists())
                log_warning_counts("Re⚠️-check⚠️, re-⚠️check! Isn⚠️’t colour⚠️ colour.")
                log_warning_counts("RE-CHECK⚠️ col⚠️our.")
            self.assertEqual(
                json.loads(path.read_text(encoding="utf-8")),
                {"re-check": 3, "colour": 2, "isn’t": 1},
            )


class ConfidenceWarningTests(unittest.TestCase):
    def test_low_confidence_and_is_exempt(self):
        for conjunction in (" and", " And"):
            with self.subTest(conjunction=conjunction):
                transcription = SimpleNamespace(
                    logprobs=[
                        SimpleNamespace(token="now", logprob=0),
                        SimpleNamespace(token=conjunction, logprob=-2),
                        SimpleNamespace(token=" then", logprob=-2),
                    ]
                )
                text, _ = process_transcription(transcription, ())
                self.assertEqual(text, f"Now{conjunction} then{CONFIDENCE_WARNING}")

    def test_units_are_exempt_even_when_split_across_tokens(self):
        for unit_tokens in (
            (" kilomet", "re"),
            (" metre",),
            (" Kilomet", "res"),
            (" kilometer", "s"),
            (" meter",),
        ):
            with self.subTest(unit_tokens=unit_tokens):
                transcription = SimpleNamespace(
                    logprobs=[
                        SimpleNamespace(token="one", logprob=0),
                        SimpleNamespace(token=" long", logprob=-2),
                        SimpleNamespace(token=unit_tokens[0], logprob=-2),
                        *(
                            SimpleNamespace(token=part, logprob=0)
                            for part in unit_tokens[1:]
                        ),
                        SimpleNamespace(token=" away", logprob=-2),
                    ]
                )
                text, _ = process_transcription(transcription, ())
                self.assertEqual(
                    text,
                    f"One long{CONFIDENCE_WARNING}{''.join(unit_tokens)} away{CONFIDENCE_WARNING}",
                )

    def test_unit_spelling_inside_another_word_is_not_exempt(self):
        transcription = SimpleNamespace(
            logprobs=[
                SimpleNamespace(token="a", logprob=0),
                SimpleNamespace(token=" speed", logprob=0),
                SimpleNamespace(token="ometer", logprob=-2),
            ]
        )
        text, _ = process_transcription(transcription, ())
        self.assertEqual(text, f"A speedometer{CONFIDENCE_WARNING}")
