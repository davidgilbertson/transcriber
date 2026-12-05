import tempfile
import tomllib
import unittest
from pathlib import Path

from tools.eval_results import save_results, seed_correct_text, text_literal


class EvalResultsTests(unittest.TestCase):
    def test_literal_round_trip(self):
        for text in [
            "",
            'He said "it\'s fine".',
            "'''",
            "ends in ''",
            "\nnew paragraph\n",
            "C:\\path\\file",
            "你好 café 🙂",
            "\x00\r\t",
        ]:
            with self.subTest(text=text):
                self.assertEqual(
                    tomllib.loads("text = " + text_literal(text))["text"], text
                )

    def test_seed_preserves_corrections_and_empty_reference(self):
        run: dict[str, object] = dict(
            models=dict(second=dict(text="second"), first=dict(text="first"))
        )
        seed_correct_text(run, ["first", "second"])
        self.assertEqual(run["correct_text"], "first")
        for correction in ["My correction", ""]:
            run["correct_text"] = correction
            seed_correct_text(run, ["second", "first"])
            self.assertEqual(run["correct_text"], correction)
        run = dict(models=dict(second=dict(text="fallback")))
        seed_correct_text(run, ["first", "second"])
        self.assertEqual(run["correct_text"], "fallback")
        run = dict(models={})
        seed_correct_text(run, ["first"])
        self.assertNotIn("correct_text", run)

    def test_save_retains_cached_outputs_and_corrections(self):
        results = {
            "sample.wav": dict(
                correct_text='Edited "answer"',
                duration_s=12.5,
                models={"model-1": dict(text="original", response_time_s=1.2)},
            )
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "results.toml"
            save_results(path, results)
            loaded = tomllib.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(loaded, results)
            seed_correct_text(loaded["sample.wav"], ["model-1"])
            save_results(path, loaded)
            self.assertEqual(tomllib.loads(path.read_text(encoding="utf-8")), results)


if __name__ == "__main__":
    unittest.main()
