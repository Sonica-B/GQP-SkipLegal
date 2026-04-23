#!/usr/bin/env python3
"""Run the Agent1 hybrid processor for a single PDF using env configuration."""

import os
import sys
from pathlib import Path


def write_output(name: str, value) -> None:
    """Append a GitHub Actions output value if the environment request exists."""
    output_path = os.environ.get("GITHUB_OUTPUT")
    if not output_path:
        return

    with open(output_path, "a", encoding="utf-8") as handle:
        handle.write(f"{name}={value}\n")


def main() -> int:
    pdf_path = Path(os.environ["PDF_FILE"])
    package_id = os.environ["PACKAGE_ID"]

    # Ensure Agent1 package is importable before importing
    repo_root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(repo_root / "agents/agent1/src"))

    from agent1.hybrid_processor import HybridProcessor  # type: ignore[import-not-found]

    processor = HybridProcessor()
    manifest = processor.process_document(pdf_path, package_id)

    if not manifest:
        print("Processing failed")
        return 1

    print("Processing successful!")
    print("Fields extracted:", len(manifest.get("fields", [])))

    metrics = manifest.get("enhancement_metrics") or {}
    write_output("fields_count", metrics.get("enhanced_field_count", 0))
    write_output("improvement", metrics.get("improvement_percentage", 0))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # pragma: no cover - best effort logging in CI
        print(f"Error: {exc}")
        import traceback

        traceback.print_exc()
        raise SystemExit(1) from exc
