# Agent 3 – Heuristic Field Comparison with RAG Fallback

Agent 3 is a deterministic heuristic agent. It compares field values in the I-129
form JSON against field values in supplementary document JSONs (passport, visa,
latest I-94, offer letter, etc.).

For each I-129 field that we care about, Agent 3 knows which supplementary
document(s) should contain the same field via a configuration mapping
(`FIELD_TO_DOC_MAP`). Using that mapping, Agent 3:

1. Looks up the I-129 field value.
2. Looks in the expected supplementary document JSON(s) for the same field path.
3. Decides if the field:
   - matches,
   - mismatches,
   - is missing in the document,
   - or cannot be verified.

If any mapped field cannot be safely verified, Agent 3 falls back to RAG. If all
mapped fields are present and match their expected supplementary documents,
Agent 3 resolves the case heuristically.

Agent 3 does **not** use confidence scores or embeddings. It is purely
rule-based.

---

## Responsibilities

Agent 3:

- Takes:
  - `i129_form`: the full I-129 form JSON.
  - `supplementary_docs`: a dictionary of supplementary document JSONs, keyed by
    document type (e.g., `passport`, `visa`, `i94_recent`, `offer_letter`).
  - optionally, `supplementary_meta`: to indicate if a document is structured
    JSON or not.

- Uses a mapping (`FIELD_TO_DOC_MAP`) that defines, for each I-129 field path,
  which supplementary doc(s) should be used for comparison.
  - Example: name, passport number, DOB → passport JSON
  - I-94 number → latest I-94 JSON
  - work location, job title → offer letter JSON
  - SEVIS number → current visa JSON

- Compares the I-129 field value with the field in the mapped supplementary
  document(s).

- Returns a decision:
  - `heuristic_resolved` if everything is present and matches.
  - `fallback_to_rag` if any required comparison fails or is impossible.

---

## Input / Output (High-Level API Contract)

### Input event 

```json
{
  "case_id": "pkg_123",
  "i129_form": {
    /* full I-129 JSON here, using your existing template structure */
  },
  "supplementary_docs": {
    "passport": { /* passport JSON */ },
    "visa": { /* visa JSON */ },
    "i94_recent": { /* latest I-94 JSON */ },
    "offer_letter": { /* offer letter JSON */ }
  },
  "supplementary_meta": {
    "passport": { "structured": true },
    "offer_letter": { "structured": true }
  }
}

###Output decision (from Agent 3)

{
  "case_id": "pkg_123",
  "status": "heuristic_resolved",
  "reasons": [
    "Field 'employment.work_location' present in I-129 but missing in offer_letter JSON",
    "passport JSON not available as structured input"
  ],
  "field_comparisons": [
    {
      "field_path": "beneficiary.family_name",
      "i129_value": "DOE",
      "per_doc_values": {
        "passport": "DOE"
      },
      "status": "match",
      "reasons": []
    },
    {
      "field_path": "employment.work_location",
      "i129_value": "Mumbai",
      "per_doc_values": {
        "offer_letter": null
      },
      "status": "missing_in_doc",
      "reasons": [
        "Field 'employment.work_location' present in I-129 but missing in offer_letter JSON"
      ]
    },
    {
      "field_path": "beneficiary.passport_number",
      "i129_value": "X1234567",
      "per_doc_values": {
        "passport": "Y7654321"
      },
      "status": "mismatch",
      "reasons": [
        "passport_number differs between I-129 and passport JSON"
      ]
    }
  ]
}

status:

"heuristic_resolved" → all mapped fields are present and match.

"fallback_to_rag" → at least one mapped field is mismatched, missing, or
cannot be verified.

reasons:

High-level summary of why fallback happened (if it did).

field_comparisons:

Per-field explanation of what happened during comparison.

Field-level status values

Each field_comparisons[i].status is one of:

"match"

I-129 value matches the value in the expected supplementary doc(s).

Can be shown in green in UI.

"mismatch"

Field present in supplementary doc, but value differs from I-129.

Should be flagged.

"missing_in_doc"

I-129 has the field, the expected supplementary doc JSON is present, but
the field is missing in that document.

Should be flagged as missing.