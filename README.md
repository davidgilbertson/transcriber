# Transcriber

A push-to-talk tool that records your voice and types the transcription wherever your cursor is.

This is a personal experiment, not a polished product. Expect a few rough edges, especially if you're not on Windows.

# Getting started

## Prerequisites

- Git
- Python 3.14 or higher
- uv
- An OpenAI API key set as an environment variable, `OPENAI_API_KEY=...`

## Installation

This works well on Windows, not so much on macOS. If you're using a Mac some extra work will be required. There's an alternate `transcriber_macos.py` file that shows using a different package, which is more reliable on macOS, but still not perfect.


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

On macOS/Linux, run `run_transcriber.sh`

There are two Windows entrypoints:

- `transcriber.py` records first, then sends the completed audio to a normal speech-to-text model. This is the best path for comparing batch-style providers in `stt.py`.
- `transcriber_realtime.py` streams microphone audio to OpenAI realtime transcription and writes text while you speak.

Once running, press the defined shortcut to start recording. Press it again to stop recording. The transcribed text will be inserted at the cursor position.

## Text replacements

You can define replacement terms for things the transcriber consistently gets wrong.
To do this, create `.private/replacements.toml`, with content in the form:

```toml
codex = "Codex"
"example mishearing" = "desired text"
```

This file is optional and ignored by Git. It is reloaded for every transcription, so changes apply without restarting the application.

To provide a custom transcription prompt, add it as plain text in `.private/transcription_prompt.txt`. The file is optional, and its text is used directly as the transcription prompt.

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
