$ErrorActionPreference = "Stop"
. .\.venv\Scripts\Activate.ps1
python -m mypy agents/agent1/src
