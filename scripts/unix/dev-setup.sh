#!/usr/bin/env bash
set -euo pipefail
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[core,dev]"
echo "Dev env ready. Next time: source scripts/unix/activate.sh"
