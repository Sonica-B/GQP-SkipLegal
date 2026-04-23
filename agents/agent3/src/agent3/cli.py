"""
CLI entrypoint for Agent 3.

Usage (from agents/agent3 directory):

    python -m agent3.cli path/to/test_event.json
"""

import json
import sys
from typing import Any, Dict

from .deterministic import evaluate_case


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python -m agent3.cli path/to/event.json")
        sys.exit(1)

    # Input file path
    event_path = sys.argv[1]

    # Load event file
    with open(event_path, "r", encoding="utf-8") as f:
        event: Dict[str, Any] = json.load(f)

    # Evaluate Agent 3 heuristic
    decision, decision_dict = evaluate_case(event)

    # 🔥 IMPORTANT: Print the full decision_dict (not just "decision")
    print(json.dumps(decision_dict, indent=2))


if __name__ == "__main__":
    main()

