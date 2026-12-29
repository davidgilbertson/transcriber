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

The launcher stops the previous copy and asks Windows to start the new copy independently, so closing Codex does not stop Transcriber. Startup and normal shutdown records, with timestamps and process IDs, are written to `.private/lifecycle.log`. A forced stop does not write a shutdown record.

`transcriber.py` is the application: it records first, then sends the completed audio to a speech-to-text model. Once running, press the defined shortcut to start recording. Press it again to stop recording. The transcribed text will be inserted at the cursor position.

Each transcription is copied to the clipboard and pasted with Ctrl+V into the active window. This replaces the clipboard contents.

`.private/log.jsonl` keeps the last 500 transcriptions. New entries include `window_title`, the foreground window title when Ctrl+V is sent. The existing `timestamp` is unchanged. Older entries may lack a window title. Cancelled transcriptions are not logged.

`.private/warning_counts.json` keeps cumulative counts of words with visible ⚠️ markers after replacements, most frequent first. Each marked word counts once, regardless of case or how many markers it contains. Hyphenated words and contractions stay together.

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

- The top level is the running application: `transcriber.py` plus the modules it imports (`kb.py`, `recorder.py`, `border.py`, `volume.py`, `utils.py`, `text_output.py`, `spelling.py`) and `config.toml`.
- `tools/` holds scripts run by hand, such as comparing speech-to-text providers or inspecting per-token confidence. They import from the repository root, so run them as a module from the root: `uv run python -m tools.eval_transcription_models`.
- `archive/` holds unmaintained code kept for reference, including the macOS port and the realtime streaming experiments. These are not runnable in place.

## Spelling

In `config.toml`, `spelling = "uk"` converts common US spellings after text replacements. Set it to `"original"` to keep the spelling unchanged. Edits apply from the next transcription. Both settings suppress confidence warnings for known US and UK variants from [Breame](https://pypi.org/project/breame/). Conversion uses a conservative subset of those pairs, so `traveling` becomes `travelling` while context-dependent words like `meter` and `program` stay unchanged.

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

Voxtral Small Transcribe 3 needs `MISTRAL_API_KEY` in `.env`, available from [Mistral Studio](https://console.mistral.ai/). It uses the file transcription API with English selected. No additional SDK is needed.

Run `just evals` to add the last recording, fill missing transcriptions and score the results with NIST SCTK. Running it again skips recordings already added and reuses cached transcriptions. In an interactive Python session, `start()` records a fresh sample. Press Enter to add it and run the evals.

Open [the eval viewer](http://localhost:22222/dev/transcriber/tools/evals.html) through the existing Cockpit static server, which allows dot-files under `/dev`. The static HTML, CSS, JavaScript, browser libraries and `eval_prices.json` are in `tools/`. Recordings and results stay in `.private/`, excluded from Git.

Results are cached per recording and model in `.private/eval_results.toml`. Each recording has a `correct_text` field, initially copied from the first successful model in `MODELS`. Later runs preserve it, including an intentionally empty answer. All cached models are displayed, even if removed from `MODELS` later.

To revise a reference, use the WAV filename shown beside its number to find its `correct_text` in `.private/eval_results.toml`. Save the edit, run `uv run python -m tools.score_evals`, and refresh the viewer. Rescoring uses cached text and makes no API calls. Normal quotes, apostrophes, backslashes and newlines need no escaping inside the triple-single-quote delimiters.

```toml
["2026-09-23_07-54-05.wav"]
correct_text = '''
Remove the { try / Try } { sounds / Sounds } button from the UI.'''
```

Use `electricity[,]` for an optional comma, `{ six / 6 }` for two word forms, and `{ it, then / it. Then }` when punctuation and capitalization change together. Keep the expected punctuation at the end of a sentence. SCTK compares whitespace-separated words, including attached punctuation, with case sensitivity. Yellow highlights show inserted or substituted words, and red strikethrough shows missing or replaced words. A substitution counts once. The summary pools errors and reference words across each model's scored recordings. Compare model averages over the same recordings. Edit `tools/eval_prices.json` to update the displayed prices.

## SCTK setup

Use `sclite` on `PATH` or extract Ubuntu's SCTK package into `.private/sctk/` under the project. In the Ubuntu WSL distribution, run these commands from the repo root.

```sh
mkdir -p .private/sctk
cd .private/sctk
apt-get download sctk
dpkg-deb -x sctk_*.deb .
```

# Project checks

Run `just check` from the repository root. It lints, checks Python formatting and types, and runs the Python and JavaScript tests. The checks make no live transcription requests.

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
