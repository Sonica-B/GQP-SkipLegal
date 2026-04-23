$ErrorActionPreference = "Stop"
. .\.venv\Scripts\Activate.ps1
python -m ruff check agents/agent1
python -m ruff format --check agents/agent1
