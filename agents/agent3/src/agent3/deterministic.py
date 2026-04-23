""" 
Agent 3 heuristic engine.

Compares I-129 form fields against configured supplementary document fields,
using FIELD_TO_DOC_MAP to decide which document and which field path to use.
"""

from typing import Any, Dict, Tuple, List

from .config import FIELD_TO_DOC_MAP
from .models import Agent3Decision, FieldComparison


# ---------- Helpers ----------

def _flatten(prefix: str, obj: Any, out: Dict[str, Any]) -> None:
    """
    Recursively flatten a nested dict into dot-separated paths.

    Example:
      {"beneficiary": {"family_name": "DOE"}}
    becomes:
      {"beneficiary.family_name": "DOE"}
    """
    if isinstance(obj, dict):
        for key, value in obj.items():
            new_prefix = f"{prefix}.{key}" if prefix else key
            _flatten(new_prefix, value, out)
    elif isinstance(obj, list):
        # Handle lists with explicit indices: field[0].subfield
        for idx, value in enumerate(obj):
            new_prefix = f"{prefix}[{idx}]"
            _flatten(new_prefix, value, out)
    else:
        out[prefix] = obj

def _normalize(value: Any) -> str:
    """
    Normalize values to strings for robust comparison.
    """
    if value is None:
        return ""
    return str(value).strip().lower()

def _is_blank(value: Any) -> bool:
    """
    Treat None or empty/whitespace-only strings as blank.
    """
    if value is None:
        return True
    if isinstance(value, str) and value.strip() == "":
        return True
    return False

def _normalize_name(value: Any) -> str:
    """
    Name-specific normalization: lowercase, strip, collapse extra spaces.
    """
    base = _normalize(value)
    if not base:
        return ""
    return " ".join(base.split())


# Fields where we want special "year"/"annual"/etc. equivalence.
FREQUENCY_FIELDS = {
    "i129_h1b_petition.employment_information.wages.frequency",
}


def _normalize_frequency(value: Any) -> str:
    """
    Normalize pay-frequency like values so that:
      "year", "per year", "annual", "annually" etc. become "per_year"
      "month", "per month", "monthly"            become "per_month"
    """
    text = _normalize(value)
    if not text:
        return ""

    # yearly / annual variants
    if any(tok in text for tok in ["annual", "annually", "per year", "per-year", "yearly", "per annum"]):
        return "per_year"
    if "year" in text:
        # covers plain "year"
        return "per_year"

    # monthly variants
    if any(tok in text for tok in ["monthly", "per month", "per-month"]):
        return "per_month"
    if "month" in text:
        return "per_month"

    return text


# Helpful constants for name-handling
GIVEN_NAME_PATH = "i129_h1b_petition.beneficiary_information.full_name.given_name"
MIDDLE_NAME_PATH = "i129_h1b_petition.beneficiary_information.full_name.middle_name"


def _is_blank(value: Any) -> bool:
    """
    True if the I-129 value is effectively empty (None or empty/whitespace string).
    """
    if value is None:
        return True
    if isinstance(value, str) and value.strip() == "":
        return True
    return False


# Friendly labels for fields (for user-facing messages)
FIELD_LABELS: Dict[str, str] = {
    # Employer / company info
    "i129_h1b_petition.petitioner_information.company_information.company_name": "Employer name",
    "i129_h1b_petition.petitioner_information.company_information.fein": "FEIN",
    "i129_h1b_petition.petitioner_information.company_information.year_established": "Year Established",
    "i129_h1b_petition.petitioner_information.company_information.type_of_business": "Employer business type",
    "i129_h1b_petition.petitioner_information.company_information.gross_annual_income": "Gross Annual Income",
    "i129_h1b_petition.petitioner_information.company_information.net_annual_income": "Net Annual Income",

    "i129_h1b_petition.petitioner_information.mailing_address.street": "Employer mailing street",
    "i129_h1b_petition.petitioner_information.mailing_address.apt_ste_flr": "Employer mailing suite / floor",
    "i129_h1b_petition.petitioner_information.mailing_address.city": "Employer mailing city",
    "i129_h1b_petition.petitioner_information.mailing_address.state": "Employer mailing state",
    "i129_h1b_petition.petitioner_information.mailing_address.zip_code": "Employer mailing ZIP code",
    "i129_h1b_petition.petitioner_information.mailing_address.postal_code": "Postal Code",

    "i129_h1b_petition.petitioner_information.contact_information.daytime_phone": "Daytime Phone",
    "i129_h1b_petition.petitioner_information.contact_information.email": "Employer email",

    # Beneficiary identity
    "i129_h1b_petition.beneficiary_information.full_name.family_name": "Beneficiary last name",
    "i129_h1b_petition.beneficiary_information.full_name.given_name": "Beneficiary first name",
    "i129_h1b_petition.beneficiary_information.date_of_birth": "Date of birth",
    "i129_h1b_petition.beneficiary_information.sex": "Sex",
    "i129_h1b_petition.beneficiary_information.country_of_birth": "Beneficiary country of birth",
    "i129_h1b_petition.beneficiary_information.province_of_birth": "Province Of Birth",
    "i129_h1b_petition.beneficiary_information.country_of_citizenship": "Beneficiary country of citizenship",

    # Beneficiary passport
    "i129_h1b_petition.beneficiary_information.passport.number": "Passport number",
    "i129_h1b_petition.beneficiary_information.passport.date_issued": "Passport issue date",
    "i129_h1b_petition.beneficiary_information.passport.date_expires": "Passport expiration date",
    "i129_h1b_petition.beneficiary_information.passport.country_of_issuance": "Passport country of issuance",

    # Status / travel
    "i129_h1b_petition.beneficiary_information.i94_number": "I-94 number",
    "i129_h1b_petition.beneficiary_information.date_of_last_arrival": "Date of last arrival",
    "i129_h1b_petition.beneficiary_information.current_nonimmigrant_status": "Current immigration status",
    "i129_h1b_petition.beneficiary_information.status_expiration_date": "Status Expiration Date",
    "i129_h1b_petition.beneficiary_information.sevis_number": "SEVIS number",

    # Consulate / processing
    "i129_h1b_petition.processing_information.consulate_or_poe_to_notify.city": "City",
    "i129_h1b_petition.processing_information.consulate_or_poe_to_notify.state_or_country": "Consulate country",

    # Employment info
    "i129_h1b_petition.employment_information.job_title": "Job title",
    "i129_h1b_petition.employment_information.wages.amount": "Wage amount",
    "i129_h1b_petition.employment_information.wages.frequency": "Wage frequency",
    "i129_h1b_petition.employment_information.employment_dates.from": "Employment start date",
    "i129_h1b_petition.employment_information.employment_dates.to": "Employment end date",
    "i129_h1b_petition.employment_information.other_compensation": "Other Compensation",
    "i129_h1b_petition.employment_information.full_time_position": "Full Time Position",
    "i129_h1b_petition.employment_information.hours_per_week": "Hours per week",

    "i129_h1b_petition.employment_information.worksite_addresses[0].street": "Worksite street",
    "i129_h1b_petition.employment_information.worksite_addresses[0].apt_ste_flr": "Worksite suite / floor",
    "i129_h1b_petition.employment_information.worksite_addresses[0].city": "Worksite city",
    "i129_h1b_petition.employment_information.worksite_addresses[0].state": "Worksite state",
    "i129_h1b_petition.employment_information.worksite_addresses[0].zip_code": "Worksite ZIP code",

    # H1B classification details
    "i129_h1b_petition.h1b_classification_details.passport_used_for_registration.number": "Registration passport number",
    "i129_h1b_petition.h1b_classification_details.passport_used_for_registration.country_of_issuance": "Registration passport country of issuance",
    "i129_h1b_petition.h1b_classification_details.passport_used_for_registration.expiration_date": "Registration passport expiration date",
    "i129_h1b_petition.h1b_classification_details.proposed_duties_description": "Proposed Duties Description",
    "i129_h1b_petition.h1b_classification_details.beneficiary_present_occupation_and_experience": "Beneficiary Present Occupation And Experience",

    # H1B fee & dependency / education / pay
    "i129_h1b_petition.h1b_fee_and_dependency_information.beneficiary_highest_education_level": "Beneficiary Highest Education Level",
    "i129_h1b_petition.h1b_fee_and_dependency_information.field_of_study": "Field of study",
    "i129_h1b_petition.h1b_fee_and_dependency_information.rate_of_pay_per_year": "Rate of pay per year",
    "i129_h1b_petition.h1b_fee_and_dependency_information.naics_code": "NAICS code",

    # Numerical cap
    "i129_h1b_petition.numerical_cap_information.cap_type": "Cap Type",
    "i129_h1b_petition.numerical_cap_information.masters_cap_degree_details.us_institution_name": "Us Institution Name",
    "i129_h1b_petition.numerical_cap_information.masters_cap_degree_details.degree_type": "Degree Type",
    "i129_h1b_petition.numerical_cap_information.masters_cap_degree_details.date_awarded": "Date Awarded",
    "i129_h1b_petition.numerical_cap_information.masters_cap_degree_details.institution_address": "Institution Address",
    "i129_h1b_petition.numerical_cap_information.reason_for_cap_exemption": "Reason For Cap Exemption",
}

# Labels for supporting documents
DOC_LABELS: Dict[str, str] = {
    "passport": "passport",
    "us_visa": "U.S. visa",
    "i_94": "I-94 record",
    "employment_letter": "employment offer letter",
    "corporate_tax_returns": "corporate tax returns",
    "proof_of_in_country_status": "I-20 / in-country status document",
    "diplomas": "degree / diploma document",
    "school_transcripts": "school transcripts",
    "resume": "resume",
}


#Main entrypoint

def evaluate_case(event: Dict[str, Any]) -> Tuple[Agent3Decision, Dict[str, Any]]:
    """
    Main entrypoint for Agent 3 heuristic logic.

    Expected event structure:

    {
      "case_id": "pkg_123",
      "i129_form": { ... },
      "supplementary_docs": {
        "passport": { ... },
        "us_visa": { ... },
        "i_94": { ... },
        "employment_letter": { ... },
        "corporate_tax_returns": { ... },
        "proof_of_in_country_status": { ... },
        "diplomas": { ... },
        "school_transcripts": { ... },
        ...
      },
      "supplementary_meta": {
        "passport": { "structured": true },
        "employment_letter": { "structured": true },
        ...
      }
    }
    """
    case_id = str(event.get("case_id", "unknown"))

    i129_form = event.get("i129_form", {}) or {}
    supplementary_docs: Dict[str, Dict[str, Any]] = event.get("supplementary_docs", {}) or {}
    supplementary_meta: Dict[str, Dict[str, Any]] = event.get("supplementary_meta", {}) or {}

    # 1) Flatten I-129
    flat_i129: Dict[str, Any] = {}
    _flatten("", i129_form, flat_i129)

    # 2) Flatten each supplementary document
    flat_docs: Dict[str, Dict[str, Any]] = {}
    for doc_type, doc_json in supplementary_docs.items():
        flat: Dict[str, Any] = {}
        _flatten("", doc_json or {}, flat)
        flat_docs[doc_type] = flat

    field_comparisons: List[FieldComparison] = []
    technical_reasons: List[str] = []
    fallback_needed = False

    # 3) For each mapped I-129 field in FIELD_TO_DOC_MAP, run comparison
    for i129_path, doc_map in FIELD_TO_DOC_MAP.items():
        # If the I-129 field itself is missing, skip (no comparison)
        if i129_path not in flat_i129:
            continue

        i129_raw = flat_i129.get(i129_path)

        i129_raw = flat_i129.get(i129_path)

        # If I-129 has no value, completely skip this field
        # - no comparison
        # - not added to field_comparisons
        # - not sent to RAG
        if _is_blank(i129_raw):
            continue

        per_doc_values: Dict[str, Any] = {}
        field_reasons: List[str] = []
        field_status: str = "match"  # assume OK until we find a problem

        # Check each configured supplementary doc for this field
        for doc_type, doc_field_path in doc_map.items():
            meta = supplementary_meta.get(doc_type, {})
            structured_flag = meta.get("structured", True)

            doc_json = supplementary_docs.get(doc_type)
            doc_flat = flat_docs.get(doc_type, {})

            # 3.a) Check if doc exists and is structured JSON
            if (doc_json is None) or (not isinstance(doc_json, dict)) or (not structured_flag):
                per_doc_values[doc_type] = None
                field_status = "missing_in_doc"
                msg = (
                    f"Document '{doc_type}' not available as structured JSON "
                    f"for field '{i129_path}' (expected '{doc_field_path}')."
                )
                field_reasons.append(msg)
                fallback_needed = True
                continue

            # 3.b) Check if target field path exists in that doc
            if doc_field_path not in doc_flat:
                per_doc_values[doc_type] = None
                if field_status != "missing_in_doc":
                    field_status = "missing_in_doc"
                msg = (
                    f"Field '{i129_path}' present in I-129 but mapped path "
                    f"'{doc_field_path}' missing in '{doc_type}' JSON."
                )
                field_reasons.append(msg)
                fallback_needed = True
                continue

            # 3.c) Compare values
            doc_val = doc_flat[doc_field_path]
            per_doc_values[doc_type] = doc_val

            # Context-aware normalization / comparison
            if i129_path == GIVEN_NAME_PATH and doc_type == "passport":
                # Compare passport.given_name with (given + middle) from I-129
                first = flat_i129.get(GIVEN_NAME_PATH, "")
                middle = flat_i129.get(MIDDLE_NAME_PATH, "")
                combined_i129 = f"{first} {middle}".strip()
                i129_cmp = _normalize_name(combined_i129)
                doc_cmp = _normalize_name(doc_val)
            elif i129_path in FREQUENCY_FIELDS:
                # "year"/"annual"/"per year" etc. treated as the same
                i129_cmp = _normalize_frequency(i129_raw)
                doc_cmp = _normalize_frequency(doc_val)
            else:
                i129_cmp = _normalize(i129_raw)
                doc_cmp = _normalize(doc_val)

            if i129_cmp != doc_cmp:
                if field_status == "match":
                    field_status = "mismatch"
                msg = (
                    f"Mismatch for '{i129_path}': I-129='{i129_raw}' vs "
                    f"{doc_type}('{doc_field_path}')='{doc_val}'"
                )
                field_reasons.append(msg)
                fallback_needed = True

        # Build comparison record for this field
        fc = FieldComparison(
            field_path=i129_path,
            i129_value=i129_raw,
            per_doc_values=per_doc_values,
            status=field_status,  # type: ignore[arg-type]
            reasons=field_reasons,
        )
        field_comparisons.append(fc)
        technical_reasons.extend(field_reasons)

    # 4) Decide final status
    if fallback_needed:
        decision_status = "fallback_to_rag"
    else:
        decision_status = "heuristic_resolved"

    decision = Agent3Decision(
        case_id=case_id,
        status=decision_status,  # type: ignore[arg-type]
        reasons=technical_reasons,
        field_comparisons=field_comparisons,
    )

    # 5) Build a convenience list of fields that need RAG review (technical)
    fields_for_rag = [
        {
            "field_path": fc.field_path,
            "i129_value": fc.i129_value,
            "per_doc_values": fc.per_doc_values,
            "status": fc.status,
            "reasons": fc.reasons,
        }
        for fc in decision.field_comparisons
        if fc.status in ("mismatch", "missing_in_doc")
    ]

    # ---------- 6) Build user-friendly summary for attorneys ----------

    total_fields = len(field_comparisons)
    matched_fields = sum(1 for fc in field_comparisons if fc.status == "match")
    mismatched_fields = sum(1 for fc in field_comparisons if fc.status == "mismatch")
    missing_in_doc = sum(1 for fc in field_comparisons if fc.status == "missing_in_doc")

    # User-friendly list of fields sent to RAG (only the ones we actually
    # compared and found mismatch/missing_in_doc; blank I-129 fields are
    # handled technically but not surfaced as mismatches).
    user_fields_for_rag: List[Dict[str, Any]] = []
    user_reasons: List[str] = []

    for fc in field_comparisons:
        if fc.status not in ("mismatch", "missing_in_doc"):
            continue

        field_label = FIELD_LABELS.get(fc.field_path, fc.field_path)

        user_fields_for_rag.append(
            {
                "field_path": fc.field_path,
                "field_label": field_label,
                "status": fc.status,
            }
        )

        # Pick a reference doc to mention in message:
        # choose the first doc_type that has a non-None value
        doc_type_for_msg = None
        for doc_type, val in fc.per_doc_values.items():
            if val is not None:
                doc_type_for_msg = doc_type
                break

        doc_label = None
        if doc_type_for_msg:
            doc_label = DOC_LABELS.get(doc_type_for_msg, doc_type_for_msg)

        # Build human-readable reason
        if fc.status == "mismatch":
            # Different values between form and reference doc
            if doc_label:
                user_reasons.append(
                    f"The value for {field_label} is different between the I-129 form and the {doc_label}."
                )
            else:
                user_reasons.append(
                    f"The value for {field_label} is different between the I-129 form and the supporting documents."
                )
        else:  # missing_in_doc
            i129_val_str = (_normalize(fc.i129_value) or "").strip()
            if not i129_val_str:
                # Nothing on the form and nothing found in docs
                if doc_label:
                    user_reasons.append(
                        f"{field_label} is not filled in the I-129 form and we could not find it in the {doc_label}."
                    )
                else:
                    user_reasons.append(
                        f"{field_label} is not filled in the I-129 form and we could not find it in the supporting documents."
                    )
            else:
                # Form has a value but supporting doc is missing that field
                if doc_label:
                    user_reasons.append(
                        f"We could not find {field_label} in the {doc_label}."
                    )
                else:
                    user_reasons.append(
                        f"We could not find {field_label} in the supporting documents."
                    )

    user_summary: Dict[str, Any] = {
        "status": decision_status,
        "total_fields_compared": total_fields,
        "matched_fields": matched_fields,
        "mismatched_fields": mismatched_fields,
        "missing_in_doc": missing_in_doc,
        "fields_sent_to_rag": user_fields_for_rag,
        "reasons": user_reasons,
    }

    # ---------- 7) Build dict output for JSON serialization ----------
    decision_dict: Dict[str, Any] = {
        "case_id": decision.case_id,
        "status": decision.status,
        "reasons": decision.reasons,  # technical messages
        "field_comparisons": [
            {
                "field_path": fc.field_path,
                "i129_value": fc.i129_value,
                "per_doc_values": fc.per_doc_values,
                "status": fc.status,
                "reasons": fc.reasons,
            }
            for fc in decision.field_comparisons
        ],
        "fields_for_rag": fields_for_rag,      # technical
        "user_summary": user_summary,          # human-friendly
    }

    return decision, decision_dict
