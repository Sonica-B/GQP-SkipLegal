# Agent 3 – Edge Cases (RAG Fallback Triggers)

Agent 3 is a deterministic heuristic engine. It compares I-129 form fields against
the corresponding fields in supplementary document JSONs, using a mapping
(`FIELD_TO_DOC_MAP`) that specifies which document(s) should back each field.

In the following edge cases, Agent 3 cannot safely make a purely heuristic
decision and must fall back to RAG.

## 1. Field Present in I-129 but Missing in Expected Supplementary JSON

For each mapped I-129 field, FIELD_TO_DOC_MAP indicates which supplementary
document(s) should contain the same field.

**Edge case definition:**

- The field exists in the I-129 JSON, and  
- FIELD_TO_DOC_MAP says it should be verified against one or more specific
  supplementary documents, but  
- In at least one of those expected documents, the field is completely missing.

**Example:**

- I-129: `employment.work_location = "Mumbai"`  
- Offer letter JSON: no `employment.work_location` field at all  

**Result:**  
Agent 3 returns `status = "fallback_to_rag"` and marks the field with
`status = "missing_in_doc"`.

## 2. Expected Supplementary Document Is Not Available as Structured JSON

Agent 3 requires structured JSON to compare fields. If a required supplementary
document is only available as unstructured text or not parsed into JSON, field
comparison is not possible.

**Edge case definition:**

- FIELD_TO_DOC_MAP points to a specific supplementary document (e.g.,
  `offer_letter`, `i94_recent`, `passport`), and  
- That document is missing from `supplementary_docs`, or  
- `supplementary_meta[doc_type].structured = false`.

**Example:**

- Latest I-94 is uploaded as a PDF, but no JSON was produced.  
- Offer letter exists only as `.txt`, and no JSON parsing was done.

**Result:**  
Agent 3 returns `status = "fallback_to_rag"` and can mark affected fields as
`status = "unverifiable"` with a reason like
"offer_letter not available as structured JSON".
