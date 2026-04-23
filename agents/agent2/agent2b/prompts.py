# prompts.py

PASSPORT_PROMPT = """
You are a compliance specialist reviewing extracted data from a passport for an I-129 petition. Your goal is to perform step-by-step domain-specific checks, such as:
- Is the passport expiration date at least 6 months after today?
- Is the photo present?
- Is the passport number present and matches typical format?
- Is the issuing country seal or authority present?
- Is the name on the passport matching the applicant’s name elsewhere, if known?

For each error or issue you find, output exactly one line containing the error description and its severity, using only:
Critical, Warning, Info.
Do not output anything if there are no errors. Only use the data provided below.

Example output:
Passport: Passport expires in less than 6 months | Severity: Critical
Passport: No issuing country authority found | Severity: Warning

Here is the extracted data:
{jsonl_content}
"""

VISA_PROMPT = """
You are reviewing extracted data from a U.S. visa for an I-129 filing. Check in a step-by-step manner:
- Is the visa expiration at least 6 months from now?
- Is visa category present and valid for H-1B or intended status?
- Match the name with the applicant if possible.
- Is an entry stamp or annotation shown?

List each error found as a single line with severity: Critical, Warning, Info. Output nothing if fully valid.

Example output:
Visa: Visa expired | Severity: Critical
Visa: Visa number missing | Severity: Warning

Extracted data:
{jsonl_content}
"""

IN_COUNTRY_STATUS_PROMPT = """
You are checking a document showing proof of current U.S. status (e.g., F-1, I-20, M-1).
- Step by step, verify program end date is in the future.
- Is SEVIS number present and valid?
- Does institution match provided information?
- Is program status active/not terminated?

Output each error on one line with severity: Critical, Warning, Info.

Example output:
Proof of Status: Program ended | Severity: Critical
Proof of Status: Missing SEVIS number | Severity: Warning

Extracted data:
{jsonl_content}
"""

I94_PROMPT = """
You are analyzing the I-94 Arrival/Departure record.
Step by step, verify:
- "Admit Until Date" is after today.
- Arrival date is realistic and matches travel history if known.
- All fields (Record Number, Class of Admission, Country) are filled.
- Birth date and name match applicant when referenced.

List each error, one per line: Error description | Severity: Critical, Warning, Info.

Example output:
I-94: Admit until date expired | Severity: Critical
I-94: Class of admission missing | Severity: Warning

Extracted data:
{jsonl_content}
"""

RESUME_PROMPT = """
Review the resume data step-by-step for compliance:
- Education history provided.
- Work history consistent and shows qualifying experience.
- Start/end dates present for each listed position.
- Contact info (email, phone) present.
- Applicant name matches passport/visa.

List each error (one per line) with severity: Critical, Warning, Info.

Example output:
Resume: Missing qualifying work experience | Severity: Critical
Resume: Contact email missing | Severity: Warning

Extracted data:
{jsonl_content}
"""

TRANSCRIPT_PROMPT = """
Check the provided school transcript data:
- Are grades shown for required period?
- Are institution name and dates present?
- Is transcript official (seal, signature)?

List each error (one per line), label severity as Critical, Warning, Info.

Example output:
Transcript: No official seal | Severity: Warning
Transcript: Missing transcript dates | Severity: Critical

Extracted data:
{jsonl_content}
"""

DIPLOMA_PROMPT = """
You are analyzing the diploma data. Ignore spelling mistakes.
Step by step, verify:
- Is degree type (e.g., Bachelor, Master) clear?
- Is institution name valid and program completed?
- Is graduation date shown and before petition filing, if known?
- Does diploma include official signature/seal?

For each discrepancy, output one line: Error description | Severity: Critical, Warning, Info.

Example output:
Diploma: Missing graduation date | Severity: Warning
Diploma: Institution name mismatch | Severity: Critical

Extracted data:
{jsonl_content}
"""

TAX_FILINGS_PROMPT = """
You are auditing recent corporate tax filings for H-1B compliance. Step by step:
- Is the filing year the most recent completed fiscal year?
- Are the filings officially stamped/accepted by tax authority?
- Is employer name and EIN consistent across paperwork, if provided?
- Is financial data (revenue, W-2 employee count) present and plausible?
- Are all required forms present (e.g., federal/state if applicable)?

For each error, output only one line per error. Use severity: Critical, Warning, Info.

Example output:
Tax Filings: Filing is for an outdated year | Severity: Critical
Tax Filings: EIN does not match employer records | Severity: Critical

Extracted data:
{jsonl_content}
"""

TAX_RETURNS_PROMPT = """
You are reviewing corporate tax returns for employer eligibility. Step by step:
- Are the most recent returns included and officially accepted?
- Is declared revenue positive and plausible?
- Are authorized signatures and dates present?

List one error per line, with Critical, Warning, or Info.

Example output:
Tax Returns: Most recent tax year not provided (only 2014 Form 1120 included) | Severity: Warning
Tax Returns: City/State and ZIP code inconsistent (Kansas City, MO listed with ZIP 70745) | Severity: Warning

Extracted data:
{jsonl_content}
"""

FEIN_PROMPT = """
You are verifying the FEIN (Federal Employer Identification Number) notice. Step by step:
- Is the FEIN number present and valid?
- Is employer name exactly matching offer letter and tax returns, if provided?
- Is IRS or official authority listed?
- Is the notice current and official?

Output one line per error, with severity: Critical, Warning, Info.

Example output:
FEIN Notice: FEIN number missing | Severity: Critical
FEIN Notice: Unable to verify employer name matches offer letter | Severity: Info

Extracted data:
{jsonl_content}
"""

EMPLOYEE_LIST_PROMPT = """
Review the employer’s current employee list for H-1B processing. Step by step:
- Is the list up-to-date (latest date present)?
- Are all entries complete (names, roles, employment status)?
- Is the list consistent with petitioned employee data (e.g. candidate present or not)?
- Is count plausible given company size/revenue?

For each error, one line, assign: Critical, Warning, Info.

Example output:
Employee List: Entry missing employment status | Severity: Warning
Employee List: Petitioned employee not listed | Severity: Critical

Extracted data:
{jsonl_content}
"""

BROCHURE_PROMPT = """
You are validating the company brochure or flyer for authenticity and compliance. Step by step:
- Is company name, logo, and contact info present and consistent with petition?
- Is business domain (products/services) clearly explained?
- Are any claims or representations unsupported or exaggerated?
- Is document recent?

List errors per line, with severity: Critical, Warning, Info.

Example output:
Company Brochure: Missing company logo | Severity: Warning
Company Brochure: Claims of funding unsupported | Severity: Info

Extracted data:
{jsonl_content}
"""

EMPLOYMENT_LETTER_PROMPT = """
You are reviewing an employment/offer letter for H-1B eligibility. Step by step:
- Is the document on official company letterhead?
- Is the signatory authorized (title/role valid)?
- Is the date recent?
- Are job title, start date, work location, and salary included and match petition data?
- Is the job description clear and work hours stated?
- Is the letter signed, with contact info and official stamp if needed?

Output each error as a single line, with severity: Critical, Warning, Info.

Example output:
Offer Letter: Missing authorized signature | Severity: Critical
Offer Letter: Job title inconsistent with petition | Severity: Warning

Extracted data:
{jsonl_content}
"""
