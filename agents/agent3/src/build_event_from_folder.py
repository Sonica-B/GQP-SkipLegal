import json
import sys
from pathlib import Path
from typing import Dict, Any

from agent3.deterministic import evaluate_case  # from src/agent3/deterministic.py


"""
This script loads individual JSON files exactly how Agent 1 would output them,
then automatically builds the Agent 3 event dictionary:

{
  "case_id": "...",
  "i129_form": {...},
  "supplementary_docs": {...},
  "supplementary_meta": {...}
}

Usage:

# Build + SAVE event + compare + SAVE comparison
python src/build_event_from_folder.py <input_folder> <output_event.json>
"""


# ---------- 1. Identify document type by filename ----------

def detect_doc_type(file_name: str) -> str:
    f = file_name.lower()

    # ignore previously generated event / comparison files
    if f.endswith("_event.json") or f.endswith("_event_comparison.json"):
        return "skip"

    if "i129" in f or "petition" in f:
        return "i129_form"

    if "passport" in f:
        return "passport"

    # handle i-94, i94, i_94
    if "i-94" in f or "i94" in f or "i_94" in f:
        return "i_94"

    if "visa" in f:
        return "us_visa"

    if "employment" in f or "offer_letter" in f:
        return "employment_letter"

    if "tax" in f or "corporate" in f:
        return "corporate_tax_returns"

    if "transcript" in f:
        return "school_transcripts"

    if "diploma" in f:
        return "diplomas"

    if "in_country" in f or "status" in f or "i20" in f:
        return "proof_of_in_country_status"

    if "resume" in f or "cv" in f:
        return "resume"

    return "unknown"


# ---------- 2. Read JSON files in the folder and categorize them ----------

def load_json_files(folder: Path) -> Dict[str, Any]:
    i129_form = None
    supplementary_docs: Dict[str, Any] = {}
    supplementary_meta: Dict[str, Dict[str, Any]] = {}

    for file_path in folder.glob("*.json"):
        doc_type = detect_doc_type(file_path.name)

        # Explicitly skip generated event/comparison files
        if doc_type == "skip":
            continue

        print(f"🔎 Loading JSON file: {file_path}")

        # Try to load JSON safely with debug information
        try:
            with file_path.open("r", encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            print("\n❌ JSON parsing failed!")
            print(f"   File          : {file_path}")
            print(f"   Error message : {e.msg}")
            print(f"   Error at line : {e.lineno}, column: {e.colno}")
            print("   ➤ Fix the JSON structure in this file and re-run.\n")
            raise  # Re-throw so the script stops cleanly

        # Detect the document type from filename (already done above)
        if doc_type == "i129_form":
            i129_form = data
        else:
            supplementary_docs[doc_type] = data
            supplementary_meta[doc_type] = {"structured": True}

    if i129_form is None:
        raise ValueError("❌ ERROR: No I-129 form JSON found in folder!")

    return {
        "i129_form": i129_form,
        "supplementary_docs": supplementary_docs,
        "supplementary_meta": supplementary_meta,
    }


# ---------- 3. Build final event dictionary for Agent 3 ----------

def build_event(case_id: str, folder: Path) -> Dict[str, Any]:
    loaded = load_json_files(folder)

    event = {
        "case_id": case_id,
        "i129_form": loaded["i129_form"],
        "supplementary_docs": loaded["supplementary_docs"],
        "supplementary_meta": loaded["supplementary_meta"],
    }

    return event


# ---------- COLOR CONSTANTS ----------

RESET = "\033[0m"
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
BOLD = "\033[1m"


# ---------- 4. Pretty / colored printing helpers ----------

def print_colored_summary(decision_dict: Dict[str, Any]) -> None:
    """
    Pretty, user-friendly summary for the terminal.

    1) Tries to read precomputed user_summary from deterministic.py
    2) If that is missing or zeroed, falls back to computing counts
       directly from field_comparisons.
    """

    user_summary = decision_dict.get("user_summary") or {}

    status = user_summary.get("status", decision_dict.get("status", ""))

    total_fields = user_summary.get("total_fields_compared", 0)
    count_match = user_summary.get("matched_fields", 0)
    count_mismatch = user_summary.get("mismatched_fields", 0)
    count_missing = user_summary.get("missing_in_doc", 0)

    fields_for_rag_user = user_summary.get("fields_sent_to_rag", [])
    reasons_user = user_summary.get("reasons", [])

    field_comparisons = decision_dict.get("field_comparisons", []) or []

    # Fallback: compute counts from field_comparisons if user_summary is empty or zero
    if (total_fields == 0) and field_comparisons:
        total_fields = len(field_comparisons)
        count_match = sum(1 for fc in field_comparisons if fc.get("status") == "match")
        count_mismatch = sum(1 for fc in field_comparisons if fc.get("status") == "mismatch")
        count_missing = sum(1 for fc in field_comparisons if fc.get("status") == "missing_in_doc")

    # Fallback for fields_for_rag if user_summary didn't give any
    if not fields_for_rag_user and field_comparisons:
        fields_for_rag_user = [
            {
                "field_path": fc.get("field_path"),
                "field_label": fc.get("field_path"),
                "status": fc.get("status"),
            }
            for fc in field_comparisons
            if fc.get("status") in ("mismatch", "missing_in_doc")
        ]

    print()
    print(f"{BOLD}=== Agent 3 Heuristic Result ==={RESET}")
    print(f"Status: {CYAN}{status}{RESET}")

    print(f"Total fields compared : {total_fields}")
    print(f"{GREEN}Matched fields       : {count_match}{RESET}")
    print(f"{RED}Mismatched fields    : {count_mismatch}{RESET}")
    print(f"{YELLOW}Missing in doc       : {count_missing}{RESET}")

    # ---------- Fields sent to RAG ----------
    if fields_for_rag_user:
        print()
        print(f"{BOLD}{YELLOW}Fields sent to RAG ({len(fields_for_rag_user)}):{RESET}")
        for f in fields_for_rag_user:
            label = f.get("field_label") or f.get("field_path")
            status_short = f.get("status", "")
            print(f" - {label} [{status_short}]")
    else:
        print()
        print(f"{GREEN}No fields need RAG fallback.{RESET}")

    # ---------- Reasons ----------
    if not reasons_user:
        # Fallback: use top-level reasons if user_summary.reasons is missing
        reasons_user = decision_dict.get("reasons", [])

    if reasons_user:
        print()
        print(f"{BOLD}Reasons:{RESET}")
        for r in reasons_user:
            print(f" - {r}")


# ---------- 5. CLI wrapper ----------

def main() -> None:
    """
    Supported mode (current):

    Build + SAVE event + Compare + SAVE comparison:
       python src/build_event_from_folder.py <input_folder> <output_event.json>
    """

    if len(sys.argv) != 3:
        print("Usage: python src/build_event_from_folder.py <input_folder> <output_event.json>")
        sys.exit(1)

    input_folder = Path(sys.argv[1])
    output_file = Path(sys.argv[2])

    # 1) Build event from raw JSONs
    event = build_event(case_id="manual_test_case", folder=input_folder)

    # 2) Save the event JSON
    with output_file.open("w", encoding="utf-8") as f:
        json.dump(event, f, indent=2)
    print(f"📁 Saved event JSON to: {output_file}")

    # 3) Run heuristic comparison
    _, decision_dict = evaluate_case(event)

    # 4) Save comparison JSON next to the event file
    comparison_path = output_file.with_name(output_file.stem + "_comparison.json")
    with comparison_path.open("w", encoding="utf-8") as f:
        json.dump(decision_dict, f, indent=2)
    print(f"📁 Saved comparison output to: {comparison_path}")

    # 5) Print ONLY the compact summary (no big JSON)
    print_colored_summary(decision_dict)


if __name__ == "__main__":
    main()
