#!/usr/bin/env bash
set -euo pipefail
source .venv/bin/activate
python -m ruff check agents/agent1
python -m ruff format --check agents/agent1
