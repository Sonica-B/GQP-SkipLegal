import json
import boto3
import os
from datetime import datetime, timezone
from main import (
  get_content_from_s3,
  find_prompt_for_filename,
  call_llm,
  build_document_result,
)

s3 = boto3.client("s3")


def lambda_handler(event, context):
  """
  Lambda handler for Agent2B - processes all JSON files in staging bucket.

  Input:  product_id from aggregate_lambda
  Output: Structured validation JSON saved to staging/{product_id}/agent2b/validation_results.json
  """
  try:
    product_id = event.get("product_id")
    if not product_id:
      return {
        "statusCode": 400,
        "body": json.dumps({"error": "product_id not found in input"}),
      }

    staging_bucket = os.environ.get("STAGING_BUCKET", "agent1-staging")
    prefix = f"{product_id}/"
    results_key = f"{product_id}/agent2b/validation_results.json"

    # List all JSON files in product folder (excluding manifest)
    resp = s3.list_objects_v2(Bucket=staging_bucket, Prefix=prefix)
    files = [
      obj["Key"]
      for obj in resp.get("Contents", [])
      if obj["Key"].endswith(".json") and "manifest.json" not in obj["Key"]
    ]

    print(f"Found {len(files)} JSON files to validate for product_id: {product_id}")

    documents = []
    processed_count = 0

    for file_key in files:
      prompt_tpl = find_prompt_for_filename(file_key)
      if prompt_tpl is None:
        print(f"Skipping {file_key}: No matching prompt found.")
        continue

      content = get_content_from_s3(s3, staging_bucket, file_key)
      if content is None:
        continue

      prompt = prompt_tpl.format(jsonl_content=content)
      print(f"Processing {file_key}...")
      llm_output = call_llm(prompt)

      doc_result = build_document_result(file_key, llm_output)
      documents.append(doc_result)
      processed_count += 1

    created_at = datetime.now(timezone.utc).isoformat()

    # Build summary counts
    total_documents = len(documents)
    documents_with_issues = 0
    total_issues = 0
    critical = 0
    warning = 0
    info = 0

    for doc in documents:
      issues = doc.get("issues", [])
      if issues:
        documents_with_issues += 1
      for issue in issues:
        total_issues += 1
        sev = (issue.get("severity") or "").upper()
        if sev == "CRITICAL":
          critical += 1
        elif sev == "WARNING":
          warning += 1
        elif sev == "INFO":
          info += 1

    result = {
      "case_id": product_id,
      "product_id": product_id,
      "agent": "agent2b",
      "created_at": created_at,
      "status": "completed",
      "summary": {
        "total_documents": total_documents,
        "documents_processed": processed_count,
        "documents_with_issues": documents_with_issues,
        "total_issues": total_issues,
        "critical": critical,
        "warning": warning,
        "info": info,
      },
      "documents": documents,
      "errors": [],
    }

    # Persist structured JSON output for downstream aggregation
    s3.put_object(
      Bucket=staging_bucket,
      Key=results_key,
      Body=json.dumps(result, indent=2).encode("utf-8"),
      ContentType="application/json",
    )

    return {
      "statusCode": 200,
      "product_id": product_id,
      "processed_files": processed_count,
      "validation_output": results_key,
    }

  except Exception as e:
    print(f"Error in Agent2B: {str(e)}")
    return {
      "statusCode": 500,
      "body": json.dumps({"error": str(e)}),
    }
