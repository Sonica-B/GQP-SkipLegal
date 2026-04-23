$ErrorActionPreference = "Stop"

. .\.venv\Scripts\Activate.ps1
python agents/agent1/scripts/validate_schemas.py
