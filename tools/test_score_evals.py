import unittest

from tools.score_evals import alignments, score_transcript, trn_text


class ScoreEvalsTests(unittest.TestCase):
    def test_encoding_preserves_only_reference_alternation_syntax(self):
        text = '{ six / 6 } "é":'
        self.assertEqual(trn_text(text, reference=True), "{ 736978 / 36 } 22c3a9223a")
        self.assertEqual(trn_text(text), "7b 736978 2f 36 7d 22c3a9223a")

    def test_optional_comma_is_reference_shorthand(self):
        self.assertEqual(
            trn_text("it[,] then", reference=True), "{ 6974 / 69742c } 7468656e"
        )
        self.assertEqual(trn_text("it[,] then"), "69745b2c5d 7468656e")

    def test_alignment_drives_score_and_highlights(self):
        report = (
            '<PATH id="(eval_0)" word_cnt="4" sequence="0">\n'
            'C,"36","36":S,"7468656e","5468656e":I,,"21":D,"656e642e",\n'
            "</PATH>\n"
        )
        score = score_transcript("6  Then !", alignments(report)["eval_0"])
        self.assertEqual((score["errors"], score["words"]), (3, 3))
        self.assertEqual(
            [part for part in score["parts"] if part[0] != "C"],
            [
                ["D", "then"],
                ["S", "Then"],
                ["I", "!"],
                ["D", "end."],
            ],
        )

    def test_empty_hypothesis_shows_deletions(self):
        score = score_transcript("", [("D", "Missing", "")])
        self.assertEqual((score["errors"], score["words"]), (1, 1))
        self.assertEqual(score["parts"][0], ["D", "Missing"])
