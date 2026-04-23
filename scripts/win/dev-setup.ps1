$ErrorActionPreference = "Stop"

py -3.11 -m venv .venv
. .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[core,dev]"
Write-Host "[OK] Dev environment ready. Use 'scripts\win\activate.ps1' next time."
