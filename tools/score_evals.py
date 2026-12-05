"""Score cached transcripts with SCTK, without calling any transcription APIs."""

import json
import os
import re
import shutil
import subprocess
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory


RESULTS_PATH = Path(__file__).resolve().parents[1] / ".private" / "eval_results.toml"


def trn_text(text: str, *, reference: bool = False) -> str:
    # SCTK writes literal quotes into SGML fields. Encode words reversibly so any
    # punctuation and Unicode survive the round trip, leaving reference syntax intact.
    if not reference:
        return " ".join(word.encode().hex() for word in text.split())

    tokens = []
    for word in re.findall(r"[{}]|[^{}\s]+", text):
        if word in {"{", "/", "}"}:
            tokens.append(word)
        elif word.endswith("[,]") and word != "[,]":
            plain = word.removesuffix("[,]")
            tokens.extend(
                ["{", plain.encode().hex(), "/", (plain + ",").encode().hex(), "}"]
            )
        else:
            tokens.append(word.encode().hex())
    return " ".join(tokens)


def alignments(report: str) -> dict:
    paths = {}
    for utterance_id, count, body in re.findall(
        r'<PATH id="\((eval_\d+)\)" word_cnt="(\d+)"[^>]*>\s*(.*?)\s*</PATH>',
        report,
        re.DOTALL,
    ):
        rows = []
        for field in body.split(":") if body else []:
            match = re.fullmatch(
                r'([CSID]),(?:"([0-9a-f]+)")?,(?:"([0-9a-f]+)")?', field
            )
            if match is None:
                raise ValueError(f"Unexpected sclite alignment field: {field!r}")
            op, expected, actual = match.groups()
            rows.append(
                (
                    op,
                    bytes.fromhex(expected).decode() if expected else "",
                    bytes.fromhex(actual).decode() if actual else "",
                )
            )
        if len(rows) != int(count):
            raise ValueError(f"Incomplete sclite alignment for {utterance_id}")
        paths[utterance_id] = rows
    return paths


def score_transcript(text: str, alignment: list) -> dict:
    words = iter(re.finditer(r"\S+", text))
    parts = []
    removed = []
    cursor = 0
    for op, expected, actual in alignment:
        if op == "D":
            removed.append(expected)
            continue
        word = next(words)
        if word.group() != actual:
            raise ValueError(f"Unexpected sclite word: {actual!r}")
        parts.append(["C", text[cursor : word.start()]])
        if op == "S":
            removed.append(expected)
        if removed:
            parts.extend([["D", " ".join(removed)], ["C", " "]])
            removed.clear()
        parts.append([op, actual])
        cursor = word.end()
    if next(words, None) is not None:
        raise ValueError("Incomplete sclite hypothesis")
    if removed:
        if cursor:
            parts.append(["C", " "])
        parts.append(["D", " ".join(removed)])
    parts.append(["C", text[cursor:]])
    return dict(
        text=text,
        errors=sum(op != "C" for op, _, _ in alignment),
        words=sum(op != "I" for op, _, _ in alignment),
        parts=parts,
    )


def score_results(results_path: Path = RESULTS_PATH):
    results = tomllib.loads(results_path.read_text(encoding="utf-8"))
    scores = {
        name: dict(reference=run["correct_text"], models={})
        for name, run in results.items()
        if "correct_text" in run
    }
    pairs = {}
    references = []
    hypotheses = []
    for name, score in scores.items():
        reference = trn_text(score["reference"], reference=True)
        for model, entry in results[name]["models"].items():
            utterance_id = f"eval_{len(pairs)}"
            text = entry["text"]
            pairs[utterance_id] = (name, model, text)
            references.append(f"{reference} ({utterance_id})\n")
            hypotheses.append(f"{trn_text(text)} ({utterance_id})\n")

    directory = results_path.resolve().parent
    with TemporaryDirectory(dir=directory) as temporary:
        work = Path(temporary)
        if pairs:
            ref_path = work / "ref.trn"
            hyp_path = work / "hyp.trn"
            ref_path.write_text("".join(references), encoding="ascii", newline="\n")
            hyp_path.write_text("".join(hypotheses), encoding="ascii", newline="\n")
            executable = shutil.which("sclite")
            wsl_executable = next(directory.glob("sctk/usr/lib*/sctk/bin/sclite"), None)
            if executable:
                command = [executable]
            elif os.name == "nt" and wsl_executable:
                command = [
                    "wsl",
                    "-d",
                    "Ubuntu",
                    "--",
                    f"./{wsl_executable.relative_to(directory).as_posix()}",
                ]
            else:
                raise FileNotFoundError(
                    "Set up SCTK as described in the README's Evals section."
                )
            result = subprocess.run(
                [
                    *command,
                    "-r",
                    f"{work.name}/{ref_path.name}",
                    "trn",
                    "-h",
                    f"{work.name}/{hyp_path.name}",
                    "trn",
                    "-i",
                    "wsj",
                    "-s",
                    "-f",
                    "0",
                    "-o",
                    "sgml",
                    "stdout",
                ],
                cwd=directory,
                stdout=subprocess.PIPE,
                check=True,
                encoding="utf-8",
            )
            aligned = alignments(result.stdout)
            if aligned.keys() != pairs.keys():
                raise ValueError(
                    "sclite did not return an alignment for every transcript"
                )
            for utterance_id, (name, model, text) in pairs.items():
                scores[name]["models"][model] = score_transcript(
                    text, aligned[utterance_id]
                )
        output = work / "eval_scores.json"
        output.write_text(json.dumps(scores, ensure_ascii=False), encoding="utf-8")
        output.replace(directory / output.name)
    print(f"Scored {len(pairs)} cached transcripts with sclite.")


if __name__ == "__main__":
    score_results()
