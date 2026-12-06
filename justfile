set windows-shell := ["cmd.exe", "/C"]

restart:
    .\run_transcriber.bat

check:
    uv run --locked ruff check
    uv run --locked ruff format --check
    uv run --locked ty check --exclude archive
    uv run --locked python -m unittest discover
    uv run --locked python -m unittest discover -s tools
    node --test tools/test_scatter_labels.js
