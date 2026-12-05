---
cockpit:
  hidden: false
  primaryAction: tools/evals.html
  productionMode: true
  instantRelease: true
---

# Project instructions

- After changing application code or configuration, run `run_transcriber.bat` so the running transcriber uses the changes. Restarting is the default; skip it only when the change clearly cannot affect the running application or restarting would be unsafe, and say why it was skipped.
- Codex runs as a sandbox user, so it must run `run_transcriber.bat` with escalation.
- Before running live transcription evals, estimate the cost from the audio duration for uncached requests and the models' per-hour rates when available. If the total is about two cents or less, share the estimate in chat before running and include it in the approval request if one is needed.
- The top level is the running application: `transcriber.py` and the modules it imports. `tools/` is for scripts run by hand; they import from the repository root, so run them as `uv run python -m tools.<name>`. `archive/` is unmaintained reference code — don't update it to match changes elsewhere.
