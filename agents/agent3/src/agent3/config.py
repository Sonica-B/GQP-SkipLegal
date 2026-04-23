"""
Configuration for Agent 3 heuristic engine.

Maps I-129 fields to supplementary documents/fields.

IMPORTANT:
- Keys must match flattened JSON paths inside event["i129_form"].
- Doc types must match keys in event["supplementary_docs"] (passport,
  us_visa, i_94, corporate_tax_returns, employment_letter, diplomas,
  school_transcripts, proof_of_in_country_status, ead_card, etc.).
"""

from typing import Dict

FIELD_TO_DOC_MAP: Dict[str, Dict[str, str]] = {

    # ======================================================================
    # 1) PETITIONER / EMPLOYER INFORMATION  (i129_h1b_petition.petitioner_information)
    # ======================================================================

    # --- Company core info (corporate tax returns) ---

    # Legal business name
    "i129_h1b_petition.petitioner_information.company_information.company_name": {
        "corporate_tax_returns": "legal_business_name",
    },

    # FEIN
    "i129_h1b_petition.petitioner_information.company_information.fein": {
        "corporate_tax_returns": "federal_employer_identification_number",
    },

    # Year established:
    # We will compare logically against corporate_tax_returns.tax_year
    # (custom logic in heuristic, not just string equality).
    "i129_h1b_petition.petitioner_information.company_information.year_established": {
        "corporate_tax_returns": "tax_year",
    },

    # Type of business – semantic check vs NAICS code (custom logic)
    "i129_h1b_petition.petitioner_information.company_information.type_of_business": {
        "corporate_tax_returns": "naics_code",
    },

    # Gross annual income – expect Agent 1 to extract from tax return
    "i129_h1b_petition.petitioner_information.company_information.gross_annual_income": {
        "corporate_tax_returns": "gross_annual_income",
    },

    # Net annual income – optional if Agent 1 extracts it
    "i129_h1b_petition.petitioner_information.company_information.net_annual_income": {
        "corporate_tax_returns": "net_annual_income",
    },

    # --- Employer mailing address vs corporate tax address ---

    # Street
    "i129_h1b_petition.petitioner_information.mailing_address.street": {
        "corporate_tax_returns": "business_address.street",
    },

    # Apt / Suite / Floor
    "i129_h1b_petition.petitioner_information.mailing_address.apt_ste_flr": {
        "corporate_tax_returns": "business_address.apt_ste_flr",
    },

    # City
    "i129_h1b_petition.petitioner_information.mailing_address.city": {
        "corporate_tax_returns": "business_address.city",
    },

    # State
    "i129_h1b_petition.petitioner_information.mailing_address.state": {
        "corporate_tax_returns": "business_address.state",
    },

    # Zip / Postal – treat as equivalent
    "i129_h1b_petition.petitioner_information.mailing_address.zip_code": {
        "corporate_tax_returns": "business_address.zip_code",
    },
    "i129_h1b_petition.petitioner_information.mailing_address.postal_code": {
        "corporate_tax_returns": "business_address.zip_code",
    },

    # --- Employer contact information (petitioner_information.contact_information) ---

    # Daytime phone – compare with employer's main phone
    "i129_h1b_petition.petitioner_information.contact_information.daytime_phone": {
        "employment_letter": "employment_letter.employer_information.telephone_number",
        "corporate_tax_returns": "telephone_number",
    },

    # Contact email – compare with employer HR / generic email
    "i129_h1b_petition.petitioner_information.contact_information.email": {
        "employment_letter": "employment_letter.employer_information.email",
    },

    # (We skip contact_information / yes-no flags here; no stable supporting docs.)

    # ======================================================================
    # 2) PETITION INFORMATION  (SKIPPED – per requirement)
    # ======================================================================

    # All petition_information fields (classification, requested action, etc.)
    # are intentionally NOT in FIELD_TO_DOC_MAP, so Agent 3 does not validate
    # them heuristically.

    # ======================================================================
    # 3) BENEFICIARY INFORMATION  (i129_h1b_petition.beneficiary_information)
    # ======================================================================

    # --- Name + birth (passport + visa cross-check) ---

    # Family name → passport.surname
    "i129_h1b_petition.beneficiary_information.full_name.family_name": {
        "passport": "passport.surname",
    },

    # Given name in I-129:
    # we will compare (given + middle) vs passport.given_name in custom logic
    "i129_h1b_petition.beneficiary_information.full_name.given_name": {
        "passport": "passport.given_name",
    },

    # Date of birth → passport.date_of_birth (MM/DD/YY)
    "i129_h1b_petition.beneficiary_information.date_of_birth": {
        "passport": "passport.date_of_birth (MM/DD/YY)",
    },

    # Sex → passport.sex (Fullform)
    "i129_h1b_petition.beneficiary_information.sex": {
        "passport": "passport.sex (Fullform)",
    },

    # Country of birth:
    # special logic to allow "Pune, Maharashtra, India" vs "India" etc.
    "i129_h1b_petition.beneficiary_information.country_of_birth": {
        "passport": "passport.country_of_birth",
    },

    # Province of birth – optional extra check vs passport.place_of_birth
    "i129_h1b_petition.beneficiary_information.province_of_birth": {
        "passport": "passport.province_of_birth",
    },

    # Country of citizenship – allow "India" vs "Indian"
    "i129_h1b_petition.beneficiary_information.country_of_citizenship": {
        "passport": "passport.citizenship_country_name",
    },

    # --- Passport details from beneficiary section (vs passport doc) ---

    "i129_h1b_petition.beneficiary_information.passport.number": {
        "passport": "passport.number",
    },
    "i129_h1b_petition.beneficiary_information.passport.date_issued": {
        "passport": "passport.issue_date (MM/DD/YY)",
    },
    "i129_h1b_petition.beneficiary_information.passport.date_expires": {
        "passport": "passport.expiration_date (MM/DD/YY)",
    },
    "i129_h1b_petition.beneficiary_information.passport.country_of_issuance": {
        "passport": "passport.issuing_country_name",
    },

    # --- Status + travel: I-94 copy ---

    "i129_h1b_petition.beneficiary_information.i94_number": {
        "i_94": "I-94.Record_number",
    },
    "i129_h1b_petition.beneficiary_information.date_of_last_arrival": {
        "i_94": "I-94.Recent_date_of_entry (MM/DD/YY)",
    },

    # --- Current status & expiry – NOW via visa, not I-20/I-94 ---

    # 4) current status from VISA (class) instead of I-20
    "i129_h1b_petition.beneficiary_information.current_nonimmigrant_status": {
        "us_visa": "us_visa.class",
    },

    # 5) status expiration date from VISA expiration_date (MM/DD/YY)
    "i129_h1b_petition.beneficiary_information.status_expiration_date": {
        "us_visa": "us_visa.expiration_date (MM/DD/YY)",
    },

    # SEVIS number – still from I-20 if available
    "i129_h1b_petition.beneficiary_information.sevis_number": {
        "proof_of_in_country_status": "I-20.sevis_id",
    },

    # 13) EAD number (commented out – not everyone has EAD card)
    # "i129_h1b_petition.beneficiary_information.ead_number": {
    #     "ead_card": "ead_card.card_number",
    # },

    # We intentionally skip `foreign_address` per requirement.

    # ======================================================================
    # 4) PROCESSING INFORMATION (consulate / POE)
    # ======================================================================

    # 6) Closest embassy/consulate – city
    # Compare I-129 city vs visa issuing_post (normalize "Mumbai" vs "Mumbai Consulate")
    "i129_h1b_petition.processing_information.consulate_or_poe_to_notify.city": {
        "us_visa": "us_visa.issuing_post",
    },

    # 6) Closest embassy/consulate – country
    # Compare I-129 state_or_country vs passport issuing_country/nationality
    "i129_h1b_petition.processing_information.consulate_or_poe_to_notify.state_or_country": {
        "passport": "passport.issuing_country_name",
    },

    # Other yes/no processing flags are skipped.

    # ======================================================================
    # 5) EMPLOYMENT INFORMATION (job, location, wages)
    # ======================================================================

    # 16) Other compensation (bonus/incentives)
    "i129_h1b_petition.employment_information.other_compensation": {
        "employment_letter": "employment_letter.employment_details.bonus_or_variable_pay",
    },

    # Job title
    "i129_h1b_petition.employment_information.job_title": {
        "employment_letter": "employment_letter.employee_information.job_title",
    },

    # Wages salary per year (also ties to h1b_fee.rate_of_pay_per_year)
    "i129_h1b_petition.employment_information.wages.amount": {
        "employment_letter": "employment_letter.employment_details.salary",
    },

    # Salary frequency
    "i129_h1b_petition.employment_information.wages.frequency": {
        "employment_letter": "employment_letter.employment_details.salary_frequency (year/month/etc.)",
    },

    # Employment dates
    "i129_h1b_petition.employment_information.employment_dates.from": {
        "employment_letter": "employment_letter.employment_details.employment_start_date (MM/DD/YY)",
    },
    "i129_h1b_petition.employment_information.employment_dates.to": {
        "employment_letter": "employment_letter.employment_details.employment_end_date (MM/DD/YY)",
    },

    # 17) Full time vs part time – cross-check with employment_status
    "i129_h1b_petition.employment_information.full_time_position": {
        "employment_letter": "employment_letter.employment_details.employment_status",
    },

    # 17) Hours per week
    "i129_h1b_petition.employment_information.hours_per_week": {
        "employment_letter": "employment_letter.employment_details.hours_per_week",
    },

    # --- Job location (worksite_addresses[0]) vs employment letter work_location[0] ---

    # Street
    "i129_h1b_petition.employment_information.worksite_addresses[0].street": {
        "employment_letter": "employment_letter.work_location[0].street",
    },

    # Apt / Suite / Floor (15)
    "i129_h1b_petition.employment_information.worksite_addresses[0].apt_ste_flr": {
        "employment_letter": "employment_letter.work_location[0].apt_ste_flr",
    },

    # City
    "i129_h1b_petition.employment_information.worksite_addresses[0].city": {
        "employment_letter": "employment_letter.work_location[0].city",
    },

    # 10) State – we will also consider country in the heuristic
    "i129_h1b_petition.employment_information.worksite_addresses[0].state": {
        "employment_letter": "employment_letter.work_location[0].state",
    },

    # Zip / Postal (12)
    "i129_h1b_petition.employment_information.worksite_addresses[0].zip_code": {
        "employment_letter": "employment_letter.work_location[0].zip_code",
    },

    # ======================================================================
    # 6) EXPORT CONTROL CERTIFICATION (SKIPPED)
    # ======================================================================

    # Per requirement, we do not validate export_control_certification.

    # ======================================================================
    # 7) H-1B CLASSIFICATION DETAILS
    # ======================================================================

    # 19) Cross-check passport used for registration
    "i129_h1b_petition.h1b_classification_details.passport_used_for_registration.number": {
        "passport": "passport.number",
    },
    "i129_h1b_petition.h1b_classification_details.passport_used_for_registration.country_of_issuance": {
        "passport": "passport.issuing_country_name",
    },
    "i129_h1b_petition.h1b_classification_details.passport_used_for_registration.expiration_date": {
        "passport": "passport.expiration_date (MM/DD/YY)",
    },

    # Proposed H-1B job duties – compare with job duties summary in offer letter
    "i129_h1b_petition.h1b_classification_details.proposed_duties_description": {
        "employment_letter": "employment_letter.employment_details.job_duties_summary",
    },

    # Beneficiary's present occupation and experience
    # Prefer resume; fall back to job description if resume not available.
    "i129_h1b_petition.h1b_classification_details.beneficiary_present_occupation_and_experience": {
        "resume": "resume.summary",
        "employment_letter": "employment_letter.employment_details.job_duties_summary",
    },

    # You could also add duties/experience vs job description docs later.

    # ======================================================================
    # 8) H-1B FEE & DEPENDENCY INFORMATION
    # ======================================================================

    # 20) Beneficiary highest education level – check against diploma degree_type
    "i129_h1b_petition.h1b_fee_and_dependency_information.beneficiary_highest_education_level": {
        "diplomas": "diploma.diploma_details.degree_type",
    },

    # 20) Field of study – compare against diploma + transcripts (was already there)
    "i129_h1b_petition.h1b_fee_and_dependency_information.field_of_study": {
        "diplomas": "diploma.diploma_details.major",
        "school_transcripts": "school_transcripts.student_information.major",
    },

    # 20) Rate of pay per year – should be consistent with employment_letter salary_amount
    "i129_h1b_petition.h1b_fee_and_dependency_information.rate_of_pay_per_year": {
        "employment_letter": "employment_letter.employment_details.salary",
    },

    # 20) NAICS code – direct equality check plus type_of_business semantic check elsewhere
    "i129_h1b_petition.h1b_fee_and_dependency_information.naics_code": {
        "corporate_tax_returns": "naics_code",
    },

    # (We skip all yes/no flags in this section.)

    # ======================================================================
    # 9) NUMERICAL CAP INFORMATION
    # ======================================================================

    # 21) Cap type (e.g., "Masters Cap") – check against diploma degree_type
    "i129_h1b_petition.numerical_cap_information.cap_type": {
        "diplomas": "diploma.diploma_details.degree_type",
    },

    # 21) Masters cap – institution name
    "i129_h1b_petition.numerical_cap_information.masters_cap_degree_details.us_institution_name": {
        "diplomas": "diploma.institution_information.institution_name",
    },

    # Degree type
    "i129_h1b_petition.numerical_cap_information.masters_cap_degree_details.degree_type": {
        "diplomas": "diploma.diploma_details.degree_type",
    },

    # Date awarded – approximate with diploma issue_date
    "i129_h1b_petition.numerical_cap_information.masters_cap_degree_details.date_awarded": {
        "diplomas": "diploma.diploma_details.issue_date (MM/DD/YY)",
    },

    # Institution address
    # (no direct scalar in diploma template; not included in deterministic map)

    # Reason for cap exemption – optional; no stable field in current diploma template

    # ======================================================================
    # 10) OFFSITE ASSIGNMENT INFORMATION (mostly yes/no) – SKIPPED
    # ======================================================================

    # ======================================================================
    # 11) SIGNATORY INFORMATION – SKIPPED
    # ======================================================================

    # ======================================================================
    # 12) PREPARER INFORMATION – SKIPPED (no stable supporting doc now)
    # ======================================================================
}
