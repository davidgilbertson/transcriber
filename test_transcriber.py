import unittest
from types import SimpleNamespace

from transcriber import CONFIDENCE_WARNING, process_transcription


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
