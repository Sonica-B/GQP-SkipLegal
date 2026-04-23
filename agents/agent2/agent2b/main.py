import os
import boto3
from openai import OpenAI
from prompts import (
    BROCHURE_PROMPT,
    DIPLOMA_PROMPT,
    EMPLOYEE_LIST_PROMPT,
    EMPLOYMENT_LETTER_PROMPT,
    FEIN_PROMPT,
    I94_PROMPT,
    IN_COUNTRY_STATUS_PROMPT,
    PASSPORT_PROMPT,
    RESUME_PROMPT,
    TAX_FILINGS_PROMPT,
    TAX_RETURNS_PROMPT,
    TRANSCRIPT_PROMPT,
    VISA_PROMPT,
)

# Initialize client
client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

BUCKET = "agent1-staging"
PREFIX = ""  # ROOT (correct)
ERROR_LOG_FILE = "2boutput/agent2b_errors.txt"

# Map S3 filename substrings to prompt templates
DOC_PROMPTS = {
    "passport": PASSPORT_PROMPT,
    "visa": VISA_PROMPT,
    "f1": IN_COUNTRY_STATUS_PROMPT,
    "m1": IN_COUNTRY_STATUS_PROMPT,
    "i20": IN_COUNTRY_STATUS_PROMPT,
    "i94": I94_PROMPT,
    "resume": RESUME_PROMPT,
    "cv": RESUME_PROMPT,
    "transcript": TRANSCRIPT_PROMPT,
    "diploma": DIPLOMA_PROMPT,
    "tax_filings": TAX_FILINGS_PROMPT,
    "tax_returns": TAX_RETURNS_PROMPT,
    "fein": FEIN_PROMPT,
    "employee_list": EMPLOYEE_LIST_PROMPT,
    "brochure": BROCHURE_PROMPT,
    "flyer": BROCHURE_PROMPT,
    "employment_letter": EMPLOYMENT_LETTER_PROMPT,
    "letter": EMPLOYMENT_LETTER_PROMPT,
    "offer_letter": EMPLOYMENT_LETTER_PROMPT,
}


def find_prompt_for_filename(filename):
    fname = filename.lower()
    for key, tpl in DOC_PROMPTS.items():
        if key in fname:
            return tpl
    return None


def call_llm(prompt, model="gpt-4.1-mini-2025-04-14"):
    response = client.chat.completions.create(
        model=model,
        temperature=0,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a meticulous data validation expert. "
                    "Output strictly in the requested format."
                ),
            },
            {"role": "user", "content": prompt},
        ],
    )
    return response.choices[0].message.content.strip()


def append_errors_to_s3(s3, doc_title, errors, bucket, key, overwrite=False):
    if not errors:
        return

    block = doc_title + ":\n" + "\n".join(errors) + "\n\n"

    if overwrite:
        content = block
    else:
        try:
            resp = s3.get_object(Bucket=bucket, Key=key)
            existing_content = resp["Body"].read().decode("utf-8")
        except s3.exceptions.NoSuchKey:
            existing_content = ""
        content = existing_content + block

    s3.put_object(Bucket=bucket, Key=key, Body=content.encode("utf-8"))


def get_content_from_s3(s3, bucket, key):
    resp = s3.get_object(Bucket=bucket, Key=key)
    content = resp["Body"].read().decode("utf-8")
    if key.lower().endswith((".jsonl", ".json", ".txt")):
        return content
    else:
        print(f"Skipping unsupported file format: {key}")
        return None


def extract_doc_title(file_key):
    leaf = os.path.basename(file_key)
    title = leaf.rsplit(".", 1)[0]
    return title


def main():
    s3 = boto3.client("s3")

    resp = s3.list_objects_v2(Bucket=BUCKET, Prefix=PREFIX)

    print("Found keys:", [obj["Key"] for obj in resp.get("Contents", [])])

    files = [
        obj["Key"]
        for obj in resp.get("Contents", [])
        if "/" not in obj["Key"].strip("/")  # only root-level files
        and obj["Key"].lower().endswith((".json", ".jsonl", ".txt"))
    ]

    print("Root-level supported files:", files)

    first_file = True

    for file_key in files:
        prompt_tpl = find_prompt_for_filename(file_key)
        if prompt_tpl is None:
            print(f"Skipping {file_key}: No matching prompt found.")
            continue

        content = get_content_from_s3(s3, BUCKET, file_key)
        if content is None:
            continue

        prompt = prompt_tpl.format(jsonl_content=content)

        print(f"Processing {file_key}...")
        llm_output = call_llm(prompt)

        errors = [line.strip() for line in llm_output.splitlines() if line.strip()]
        doc_title = extract_doc_title(file_key)

        append_errors_to_s3(
            s3,
            doc_title,
            errors,
            BUCKET,
            ERROR_LOG_FILE,
            overwrite=first_file,
        )

        first_file = False


if __name__ == "__main__":
    main()
import os
import re
import boto3
from openai import OpenAI
from prompts import (
  BROCHURE_PROMPT,
  DIPLOMA_PROMPT,
  EMPLOYEE_LIST_PROMPT,
  EMPLOYMENT_LETTER_PROMPT,
  FEIN_PROMPT,
  I94_PROMPT,
  IN_COUNTRY_STATUS_PROMPT,
  PASSPORT_PROMPT,
  RESUME_PROMPT,
  TAX_FILINGS_PROMPT,
  TAX_RETURNS_PROMPT,
  TRANSCRIPT_PROMPT,
  VISA_PROMPT,
)

# OpenAI client
client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

BUCKET = "agent1-staging"
PREFIX = ""  # ROOT
ERROR_LOG_FILE = "2boutput/agent2b_errors.txt"

# Map S3 filename substrings to prompt templates
DOC_PROMPTS = {
  "passport": PASSPORT_PROMPT,
  "visa": VISA_PROMPT,
  "f1": IN_COUNTRY_STATUS_PROMPT,
  "m1": IN_COUNTRY_STATUS_PROMPT,
  "i20": IN_COUNTRY_STATUS_PROMPT,
  "i94": I94_PROMPT,
  "resume": RESUME_PROMPT,
  "cv": RESUME_PROMPT,
  "transcript": TRANSCRIPT_PROMPT,
  "diploma": DIPLOMA_PROMPT,
  "tax_filings": TAX_FILINGS_PROMPT,
  "tax_returns": TAX_RETURNS_PROMPT,
  "fein": FEIN_PROMPT,
  "employee_list": EMPLOYEE_LIST_PROMPT,
  "brochure": BROCHURE_PROMPT,
  "flyer": BROCHURE_PROMPT,
  "employment_letter": EMPLOYMENT_LETTER_PROMPT,
  "letter": EMPLOYMENT_LETTER_PROMPT,
  "offer_letter": EMPLOYMENT_LETTER_PROMPT,
}


def find_prompt_for_filename(filename: str):
  fname = filename.lower()
  for key, tpl in DOC_PROMPTS.items():
    if key in fname:
      return tpl
  return None


def infer_doc_type_from_filename(filename: str) -> str:
  """
  Infer a simple doc_type string from the filename, roughly aligned with Agent3.
  """
  lower = filename.lower()

  if "passport" in lower:
    return "passport"
  if "visa" in lower:
    return "us_visa"
  if "i-94" in lower or "i94" in lower or "i_94" in lower:
    return "i_94"
  if "employment" in lower or "offer_letter" in lower or "offer" in lower or "letter" in lower:
    return "employment_letter"
  if "tax" in lower or "corporate" in lower or "tax_returns" in lower or "tax_filings" in lower:
    return "corporate_tax_returns"
  if "transcript" in lower:
    return "school_transcripts"
  if "diploma" in lower or "degree" in lower:
    return "diplomas"
  if "in_country" in lower or "status" in lower or "i20" in lower or "i-20" in lower or "f1" in lower or "m1" in lower:
    return "proof_of_in_country_status"
  if "resume" in lower or "cv" in lower:
    return "resume"
  if "employee_list" in lower:
    return "employee_list"
  if "fein" in lower:
    return "fein_notice"
  if "brochure" in lower or "flyer" in lower:
    return "company_brochure"

  return "unknown"


def call_llm(prompt: str, model: str = "gpt-4.1-mini-2025-04-14") -> str:
  resp = client.chat.completions.create(
    model=model,
    temperature=0,
    messages=[
      {
        "role": "system",
        "content": (
          "You are a meticulous data validation expert. "
          "Output strictly in the requested format."
        ),
      },
      {"role": "user", "content": prompt},
    ],
  )
  return resp.choices[0].message.content.strip()


def append_errors_to_s3(s3, doc_title: str, errors, bucket: str, key: str, overwrite: bool = False) -> None:
  """
  Legacy helper for writing a plain-text error log; still used by local main().
  """
  if not errors:
    return

  block = doc_title + ":\n" + "\n".join(errors) + "\n\n"

  if overwrite:
    content = block
  else:
    try:
      resp = s3.get_object(Bucket=bucket, Key=key)
      existing_content = resp["Body"].read().decode("utf-8")
    except s3.exceptions.NoSuchKey:
      existing_content = ""
    content = existing_content + block

  s3.put_object(Bucket=bucket, Key=key, Body=content.encode("utf-8"))


def get_content_from_s3(s3, bucket: str, key: str):
  resp = s3.get_object(Bucket=bucket, Key=key)
  content = resp["Body"].read().decode("utf-8")
  if key.lower().endswith((".jsonl", ".json", ".txt")):
    return content
  print(f"Skipping unsupported file format: {key}")
  return None


def extract_doc_title(file_key: str) -> str:
  leaf = os.path.basename(file_key)
  title = leaf.rsplit(".", 1)[0]
  return title


def build_document_result(file_key: str, llm_output: str) -> dict:
  """
  Parse the LLM output for a single document into a structured result
  with doc_title, doc_type, and a list of issues.
  """
  doc_title = extract_doc_title(file_key)
  doc_type = infer_doc_type_from_filename(file_key)

  issues = []
  for line in llm_output.splitlines():
    raw = line.strip()
    if not raw:
      continue

    # Expected pattern: "... | Severity: Critical/Warning/Info"
    m = re.search(r"\|\s*Severity:\s*(Critical|Warning|Info)\s*$", raw, re.IGNORECASE)
    if m:
      severity = m.group(1).upper()
      message = raw[: m.start()].strip()
    else:
      severity = "INFO"
      message = raw

    issues.append(
      {
        "message": message,
        "severity": severity,
        "raw": raw,
      }
    )

  return {
    "doc_title": doc_title,
    "doc_type": doc_type,
    "s3_key": file_key,
    "issues": issues,
  }


def main() -> None:
  """
  Local entrypoint that preserves the legacy text log behavior.
  """
  s3 = boto3.client("s3")

  resp = s3.list_objects_v2(Bucket=BUCKET, Prefix=PREFIX)

  print("Found keys:", [obj["Key"] for obj in resp.get("Contents", [])])

  files = [
    obj["Key"]
    for obj in resp.get("Contents", [])
    if "/" not in obj["Key"].strip("/")  # only root-level files
    and obj["Key"].lower().endswith((".json", ".jsonl", ".txt"))
  ]

  print("Root-level supported files:", files)

  first_file = True

  for file_key in files:
    prompt_tpl = find_prompt_for_filename(file_key)
    if prompt_tpl is None:
      print(f"Skipping {file_key}: No matching prompt found.")
      continue

    content = get_content_from_s3(s3, BUCKET, file_key)
    if content is None:
      continue

    prompt = prompt_tpl.format(jsonl_content=content)

    print(f"Processing {file_key}...")
    llm_output = call_llm(prompt)

    errors = [line.strip() for line in llm_output.splitlines() if line.strip()]
    doc_title = extract_doc_title(file_key)

    append_errors_to_s3(
      s3,
      doc_title,
      errors,
      BUCKET,
      ERROR_LOG_FILE,
      overwrite=first_file,
    )

    first_file = False


if __name__ == "__main__":
  main()
