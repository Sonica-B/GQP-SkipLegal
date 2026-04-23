#!/usr/bin/env bash
set -euo pipefail
source .venv/bin/activate
python -m mypy agents/agent1/src
