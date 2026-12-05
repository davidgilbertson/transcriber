"""Editable eval data, separate from recording and paid transcription calls."""

import json
import re
import tomllib
from collections.abc import Sequence
from pathlib import Path


def seed_correct_text(run: dict, models: Sequence[str]):
    if "correct_text" in run:
        return
    for model in [*models, *run["models"]]:
        if model in run["models"]:
            run["correct_text"] = run["models"][model]["text"]
            return


def text_literal(text: str) -> str:
    # Triple literal strings allow quotes, apostrophes, backslashes and newlines
    # without escaping. Fall back to a basic string for the rare delimiter/control case.
    if "'''" in text or re.search(r"[\x00-\x08\x0b-\x1f\x7f]", text):
        return json.dumps(text, ensure_ascii=False)
    return "'''\n" + text + "'''"


def save_results(path: Path, results: dict):
    lines = [
        "# After editing correct_text, run uv run python -m tools.score_evals, then refresh the viewer.",
        "",
    ]
    for name, run in results.items():
        key = json.dumps(name)
        lines.append(f"[{key}]")
        if "duration_s" in run:
            lines.append(f"duration_s = {run['duration_s']}")
        if "correct_text" in run:
            lines.append(f"correct_text = {text_literal(run['correct_text'])}")
        for model, entry in run["models"].items():
            lines.extend(
                [
                    "",
                    f"[{key}.models.{json.dumps(model)}]",
                    f"text = {text_literal(entry['text'])}",
                    f"response_time_s = {entry['response_time_s']}",
                ]
            )
        lines.append("")
    content = "\n".join(lines)
    # Validate before replacing the cache of paid results.
    assert tomllib.loads(content) == results
    path.write_text(content, encoding="utf-8")
