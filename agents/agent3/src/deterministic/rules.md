Agent 3 – Heuristic Field Comparison Rules

Agent 3 performs strict deterministic comparison between the I-129 form JSON and the supplementary document JSONs (passport, visa, I-94, offer letter, etc.). It does not use confidence scores, embeddings, or probabilistic scoring — it is purely rule-based.

Agent 3 evaluates every mapped field defined in the configuration (FIELD_TO_DOC_MAP).
For each I-129 field, Agent 3 knows exactly which supplementary document(s) should provide the same value.

Example mapping (conceptual):

beneficiary.family_name → ["passport"]

beneficiary.date_of_birth → ["passport", "visa"]

status.i94_number → ["i94_recent"]

employment.work_location → ["offer_letter"]

status.sevis_number → ["visa"]

Agent 3 then compares I-129 values against the corresponding supplementary JSON values and classifies each field into one of four outcomes.

1. Field Comparison Workflow

For each field in the I-129 JSON:

Agent 3 flattens the I-129 JSON to obtain a path/value pair, e.g.
beneficiary.date_of_birth → "1998-07-20"

Agent 3 checks FIELD_TO_DOC_MAP to determine which supplementary document(s) should contain this field.

For each mapped supplementary document:

Ensure the JSON for that document exists.

Ensure the field path exists in that document.

Compare the I-129 value to the document value.

Based on comparison results, Agent 3 assigns one of the statuses defined below.

2. Field-Level Status Codes
🟩 match

The I-129 value exactly matches the value in the expected supplementary document(s).

Example:

I-129: beneficiary.family_name = "DOE"

passport JSON: "DOE"

This field is correctly supported and can be displayed in green in UI.

❌ mismatch

The field exists in the supplementary JSON, but the value is different from the I-129 form.

Example:

I-129: beneficiary.passport_number = "A1234567"

passport JSON: "B9988776"

This is a contradiction → flagged field.

⚠️ missing_in_doc

The I-129 field exists, but the expected supplementary document JSON does not contain that field.

Example:

I-129: employment.work_location = "Mumbai"

offer_letter JSON: field employment.work_location not found

This field cannot be validated → fallback should be triggered.

3. Rules for Document Availability
Rule A — Expected supplementary document JSON must exist

If FIELD_TO_DOC_MAP says that:

beneficiary.date_of_birth → [passport, visa]

Then both must be JSON objects in supplementary_docs.

If a required doc is:

missing

empty

unstructured

→ field becomes unverifiable → fallback.

Rule B — Expected field path must exist in the doc

If I-129 has:

beneficiary.family_name = "DOE"


But passport JSON does not contain:

beneficiary.family_name


→ status = missing_in_doc → fallback.

4. Rules for Value Comparison

Once field path is found in supplementary doc JSON:

If values match → match

If values differ → mismatch → fallback

Comparison is case-insensitive and whitespace-normalized.

5. Heuristic Resolution Decision

Agent 3 returns:

✅ heuristic_resolved

Only if every mapped field results in:

match

❌ fallback_to_rag

If any mapped field results in:

mismatch

missing_in_doc

unverifiable

The entire decision is immediately escalated to RAG.