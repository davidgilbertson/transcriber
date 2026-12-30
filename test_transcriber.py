import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import kb
from transcriber import (
    CONFIDENCE_WARNING,
    Transcriber,
    log_warning_counts,
    process_transcription,
)


class HotkeyTests(unittest.TestCase):
    def test_menu_and_scroll_lock_both_toggle_and_are_suppressed(self):
        self.addCleanup(kb.remove_all_hotkeys)
        with (
            patch("transcriber.Border"),
            patch("transcriber.Recorder"),
            patch(
                "transcriber.load_config",
                return_value=dict(hotkeys=["apps", "scrolllock"]),
            ),
            patch.object(Transcriber, "toggle") as toggle,
        ):
            Transcriber(Mock())
            for count, vk in enumerate((0x5D, 0x91), start=1):
                self.assertTrue(kb.handle_event(vk, down=True))
                self.assertTrue(kb.handle_event(vk, down=False))
                kb.wait_for_callbacks()
                self.assertEqual(toggle.call_count, count)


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
    def test_reviewed_exceptions_as_whole_and_split_words(self):
        for word in (
            "because",
            "it",
            "it's",
            "It’s",
            "so",
            "that",
            "Markdown",
            "Git",
            "aircon",
            "traveling",
            "travelling",
            "traveler's",
            "practice",
            "practise",
            "centre",
            "center",
            "behaviour",
            "behavior",
            "colour",
            "color",
            "colours",
            "colors",
            "labeled",
            "labelled",
            "modeling",
            "modelling",
            "recognisable",
            "recognizable",
            "multicoloured",
            "multicolored",
            "centimetre",
            "centimeters",
            "millimetre",
            "millimeter",
            "millimetres",
            "millimeters",
            "optimising",
            "optimizing",
        ):
            for parts in ((word,), (word[:2], word[2:])):
                with self.subTest(parts=parts):
                    transcription = SimpleNamespace(
                        logprobs=[
                            SimpleNamespace(token="try ", logprob=0),
                            *(
                                SimpleNamespace(token=part, logprob=-2)
                                for part in parts
                                if part
                            ),
                            SimpleNamespace(token=" again", logprob=-2),
                        ]
                    )
                    text, _ = process_transcription(transcription, (), "original")
                    self.assertEqual(text, f"Try {word} again{CONFIDENCE_WARNING}")

    def test_exempt_prefix_does_not_hide_a_warning_in_a_longer_word(self):
        transcription = SimpleNamespace(
            logprobs=[
                SimpleNamespace(token="a", logprob=0),
                SimpleNamespace(token=" git", logprob=-2),
                SimpleNamespace(token="hub", logprob=0),
            ]
        )
        text, _ = process_transcription(transcription, (), "original")
        self.assertEqual(text, f"A git{CONFIDENCE_WARNING}hub")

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
                text, _ = process_transcription(transcription, (), "original")
                self.assertEqual(text, f"Now{conjunction} then{CONFIDENCE_WARNING}")

    def test_split_exceptions_preserve_neighbouring_warnings(self):
        for parts in (
            (" kilomet", "re"),
            (" metre",),
            (" Kilomet", "res"),
            (" kilometer", "s"),
            (" meter",),
            (" centimet", "re"),
            (" millimet", "res"),
            (" milli", "meters"),
            (" optim", "ising"),
            (" air", "con"),
        ):
            with self.subTest(parts=parts):
                transcription = SimpleNamespace(
                    logprobs=[
                        SimpleNamespace(token="one", logprob=0),
                        SimpleNamespace(token=" long", logprob=-2),
                        SimpleNamespace(token=parts[0], logprob=-2),
                        *(SimpleNamespace(token=part, logprob=0) for part in parts[1:]),
                        SimpleNamespace(token=" away", logprob=-2),
                    ]
                )
                text, _ = process_transcription(transcription, (), "original")
                self.assertEqual(
                    text,
                    f"One long{CONFIDENCE_WARNING}{''.join(parts)} away{CONFIDENCE_WARNING}",
                )

    def test_unit_spelling_inside_another_word_is_not_exempt(self):
        transcription = SimpleNamespace(
            logprobs=[
                SimpleNamespace(token="a", logprob=0),
                SimpleNamespace(token=" speed", logprob=0),
                SimpleNamespace(token="ometer", logprob=-2),
            ]
        )
        text, _ = process_transcription(transcription, (), "original")
        self.assertEqual(text, f"A speedometer{CONFIDENCE_WARNING}")


class SpellingTests(unittest.TestCase):
    def test_split_variant_and_adjacent_warning(self):
        transcription = SimpleNamespace(
            logprobs=[
                SimpleNamespace(token="try", logprob=0),
                SimpleNamespace(token=" travel", logprob=-2),
                SimpleNamespace(token="ing", logprob=-2),
                SimpleNamespace(token=" tomorrow", logprob=-2),
            ]
        )
        text, log = process_transcription(transcription, (), "uk")
        self.assertEqual(text, f"Try travelling tomorrow{CONFIDENCE_WARNING}")
        self.assertIn(" travel", log)

    def test_uk_spelling_after_replacements_without_logprobs(self):
        transcription = SimpleNamespace(
            logprobs=None,
            text="traveling to HQ with a traveler's FAVORITE color-coded analyzer.",
        )
        text, _ = process_transcription(transcription, [("HQ", "the center")], "uk")
        self.assertEqual(
            text,
            "Travelling to the centre with a traveller's FAVOURITE colour-coded analyser.",
        )

    def test_leave_ambiguous_words_and_identifiers_alone(self):
        sentence = "Check the meter, filter, connection, program, disk, license, practice, tire and draft. ColorPicker my_color https://example.com/color color@example.com"
        transcription = SimpleNamespace(logprobs=None, text=sentence)
        text, _ = process_transcription(transcription, (), "uk")
        self.assertEqual(text, sentence)
