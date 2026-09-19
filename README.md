# Transcriber

A dictation tool that records your voice and types the transcription wherever your cursor is.

This is a personal experiment, not a polished product. Expect a few rough edges, especially if you're not on Windows.

# Getting started

## Prerequisites

- Git
- Python 3.14 or higher
- uv
- An OpenAI API key set as an environment variable, `OPENAI_API_KEY=...`

## Installation

This works well on Windows, not so much on macOS. If you're using a Mac some extra work will be required. There's an alternate `archive/transcriber_macos.py` file that shows using a different package, which is more reliable on macOS, but it is no longer maintained.


Clone the repository:
```
git clone https://github.com/davidgilbertson/transcriber.git
cd transcriber
```

Install Python dependencies:
```
uv sync
```

## Running the application

On Windows, run `run_transcriber.bat`. Re-running it acts like a restart.

`transcriber.py` is the application: it records first, then sends the completed audio to a speech-to-text model. Once running, press the defined shortcut to start recording. Press it again to stop recording. The transcribed text will be inserted at the cursor position.

## Behaviour

"Press" below means the key going down. The key coming up again does nothing, and is assumed before the next press. The border colour is the only feedback; the microphone being on is exactly when your music is ducked.

**Happy path**

| Action | Border | Recording | Note |
|---|---|---|---|
| Press | red | yes | |
| Press | orange | no | request sent |
| Response arrives | none | no | text typed at the cursor |

If you say nothing, the transcription comes back empty and nothing is typed.

**Escape while recording**

| Action | Border | Recording | Note |
|---|---|---|---|
| Press | red | yes | |
| Escape | none | no | audio discarded, nothing sent |
| Press | red | yes | starts straight away, nothing is holding it up |

**Escape while transcribing**

| Action | Border | Recording | Note |
|---|---|---|---|
| Press | red | yes | |
| Press | orange | no | request sent |
| Escape | none | no | gives up its claim on the app immediately |
| Press | red | yes | new recording, old request still in flight |
| Old response arrives | red | yes | text not typed |
| Press | orange | no | second request sent |
| Response arrives | none | no | text typed |

**A second recording during a transcription**

| Action | Border | Recording | Note |
|---|---|---|---|
| Press | red | yes | |
| Press | orange | no | request sent |
| Press | orange | no | does nothing: a transcription that has not been cancelled holds the app until its text lands |
| Response arrives | none | no | text typed |

**Holding the key down**

| Action | Border | Recording | Note |
|---|---|---|---|
| Press and hold | red | yes | |
| Auto-repeats | red | yes | discarded, so a long press is still one press |
| Release | red | yes | the key coming up does nothing |
| Press | orange | no | request sent |

**Escape outside that window**

Escape is only taken over from the moment a recording starts until its text is typed. At every other time it reaches the application as normal: with nothing in progress, after the text has been typed, and on a second press once the first has already cancelled.

**Other keys**

Any other key pressed while recording is ignored by the transcriber but not suppressed, so it reaches the application as usual and you can keep typing while you dictate.

**A known limit**

Escape landing in the moment between the response arriving and the text being typed will not stop it. The window is a fraction of a millisecond.

## Repository layout

- The top level is the running application: `transcriber.py` plus the modules it imports (`kb.py`, `recorder.py`, `border.py`, `volume.py`, `utils.py`) and `config.toml`.
- `tools/` holds scripts run by hand, such as comparing speech-to-text providers or inspecting per-token confidence. They import from the repository root, so run them as a module from the root: `uv run python -m tools.eval_transcription_models`.
- `archive/` holds unmaintained code kept for reference, including the macOS port and the realtime streaming experiments. These are not runnable in place.

## Text replacements

You can define replacement terms for things the transcriber consistently gets wrong.
To do this, create `.private/replacements.toml`, with content in the form:

```toml
codex = "Codex"
"example mishearing" = "desired text"
```

This file is optional and ignored by Git. It is reloaded for every transcription, so changes apply without restarting the application.

To provide a custom transcription prompt, add it as plain text in `.private/transcription_prompt.txt`. The file is optional, and its text is used directly as the transcription prompt.

# Evals

Run `uv run python -m tools.eval_transcription_models` to add the latest dictation to `.private/evals/` and run each model in `MODELS` against any recordings it hasn't transcribed yet. In an interactive Python session, `start()` records a fresh sample; pressing Enter adds it and runs the evals.

Open [the eval viewer](http://localhost:22222/dev/transcriber/tools/evals.html) through the existing Cockpit static server, which allows dot-files under `/dev`. The static HTML, CSS, JavaScript, browser libraries and `eval_prices.json` are in `tools/`. Recordings and results stay in `.private/`, excluded from Git.

Results are cached per recording and model in `.private/eval_results.toml`. Each recording has a `correct_text` field, initially copied from the first successful model in `MODELS`. Later runs preserve it, including an intentionally empty answer. All cached models are displayed, even if removed from `MODELS` later.

If that reference is wrong, edit only its `correct_text`, save, and refresh the viewer. No Python run or API calls are needed. Normal quotes, apostrophes, backslashes and newlines need no escaping inside the triple-single-quote delimiters:

```toml
["2026-09-18_15-30-19.wav"]
correct_text = '''
He said "it's fine".'''
```

Keep the closing delimiter immediately after the sentence to avoid adding a trailing newline. The unusual case of three consecutive apostrophes requires a TOML basic string instead. Yellow highlights show added/changed text, and red strikethrough shows words missing from the model output, when those differences contribute to WER. Blue highlights and blue strikethrough show differences ignored by the scorer, including acceptable sentence-boundary capitalization variants and most punctuation. Colors follow the scorer's minimum-error word alignment; a word replacement counts once even though both the removed and replacement text are highlighted. Prices are descriptive estimates carried over from the previous viewer; edit `tools/eval_prices.json` to update them.

Scores count the minimum word insertions, deletions and substitutions against `correct_text`, counting capitalization differences but ignoring most punctuation (apostrophes within words are retained). The one case exception is an initial-letter capitalization change when the preceding comma/semicolon becomes a period/question mark, or vice versa; the rest of the word must match exactly. The first word remains case-sensitive. Each recording shows its word-error count. The summary pools errors and reference words across that model's available recordings, showing errors per 100 words; lower is better, zero is perfect, and extra invented words can push it above 100. No curve is applied, so a score stays comparable as other models are added. Models with no reference words show a dash. Compare aggregates over the same recordings; any uncorrected reference still favours the model that supplied it. Scores are recalculated on refresh.

# Building an executable

To build so it runs with a terminal window (showing the shortcut and feedback):
```
pyinstaller --onefile transcriber.py
```

To build so it runs in the background:
```
pyinstaller --onefile --noconsole transcriber.py
```

# License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details. This is a permissive license that allows you to use, modify, and distribute the code freely, including for commercial purposes.
