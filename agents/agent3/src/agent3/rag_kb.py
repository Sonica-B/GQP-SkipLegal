import json
import logging
import os
from typing import Any, Dict, List

import boto3
from botocore.exceptions import ClientError


logger = logging.getLogger(__name__)


def _infer_doc_type_from_key(key: str) -> str:
  lower = key.lower()

  if "i129" in lower or "petition" in lower:
    return "i129_form"
  if "passport" in lower:
    return "passport"
  if "i-94" in lower or "i94" in lower or "i_94" in lower:
    return "i_94"
  if "visa" in lower:
    return "us_visa"
  if "employment" in lower or "offer_letter" in lower or "offer" in lower:
    return "employment_letter"
  if "tax" in lower or "corporate" in lower:
    return "corporate_tax_returns"
  if "transcript" in lower:
    return "school_transcripts"
  if "diploma" in lower or "degree" in lower:
    return "diplomas"
  if "in_country" in lower or "status" in lower or "i20" in lower or "i-20" in lower:
    return "proof_of_in_country_status"
  if "resume" in lower or "cv" in lower:
    return "resume"
  return "unknown"


def list_case_pdfs(s3_client: Any, bucket: str, product_id: str) -> List[Dict[str, str]]:
  prefix = f"{product_id}/"
  paginator = s3_client.get_paginator("list_objects_v2")
  results: List[Dict[str, str]] = []

  for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
    for obj in page.get("Contents", []):
      key = obj["Key"]
      if key.lower().endswith(".pdf"):
        results.append(
          {
            "s3_key": key,
            "doc_type": _infer_doc_type_from_key(key),
          }
        )

  logger.info("Found %d PDFs for product_id=%s", len(results), product_id)
  return results


def extract_text_from_pdf(
  textract_client: Any,
  bucket: str,
  key: str,
) -> List[Dict[str, Any]]:
  """
  Extract per-page plain text from a PDF using Textract DetectDocumentText.
  """
  logger.info("Running Textract DetectDocumentText on s3://%s/%s", bucket, key)

  try:
    response = textract_client.detect_document_text(
      Document={"S3Object": {"Bucket": bucket, "Name": key}}
    )
  except ClientError as exc:  # pragma: no cover - external service
    code = exc.response.get("Error", {}).get("Code")
    if code == "UnsupportedDocumentException":
      logger.warning(
        "Textract unsupported document format for s3://%s/%s: %s", bucket, key, exc
      )
      return []
    logger.error("Textract DetectDocumentText failed for s3://%s/%s: %s", bucket, key, exc)
    raise

  pages: Dict[int, List[str]] = {}
  for block in response.get("Blocks", []):
    if block.get("BlockType") == "LINE":
      page = int(block.get("Page", 1))
      pages.setdefault(page, []).append(block.get("Text", ""))

  result: List[Dict[str, Any]] = []
  for page_num, lines in sorted(pages.items(), key=lambda x: x[0]):
    text = "\n".join(lines).strip()
    if not text:
      continue
    result.append(
      {
        "page": page_num,
        "text": text,
      }
    )

  return result


def _flatten_json(prefix: str, value: Any, lines: List[str]) -> None:
  """
  Flatten a nested JSON structure into 'path: value' lines.
  """
  if isinstance(value, dict):
    for key, val in value.items():
      new_prefix = f"{prefix}.{key}" if prefix else str(key)
      _flatten_json(new_prefix, val, lines)
  elif isinstance(value, list):
    for idx, item in enumerate(value):
      new_prefix = f"{prefix}[{idx}]" if prefix else f"[{idx}]"
      _flatten_json(new_prefix, item, lines)
  else:
    if prefix:
      lines.append(f"{prefix}: {value}")


def _json_doc_to_text(doc_type: str, json_doc: Any) -> str:
  """
  Convert an extracted JSON document into a text block suitable for RAG.

  The intent is to mirror the field structure (paths) so that questions
  about specific fields (e.g., employer name, mailing address) can match
  against these lines.
  """
  lines: List[str] = [f"document_type: {doc_type}"]
  _flatten_json("", json_doc, lines)
  return "\n".join(lines)


def build_knowledge_base(product_id: str) -> List[Dict[str, Any]]:
  """
  Build an in-memory knowledge base for a case from the original PDFs.
  """
  incoming_bucket = os.environ.get("INCOMING_BUCKET", "agent1-incoming")
  staging_bucket = os.environ.get("STAGING_BUCKET", "agent1-staging")

  s3_client = boto3.client("s3")
  textract_client = boto3.client("textract", region_name=os.environ.get("AWS_REGION"))

  # Load Agent1 manifest with extracted JSON, if present. When Textract
  # cannot process a PDF (unsupported format / empty result), we will fall
  # back to this JSON as a synthetic text chunk so RAG can still reason
  # over those documents (e.g., scanned passports, employment letters).
  manifest_extracted: Dict[str, Any] = {}
  manifest_key = f"{product_id}/manifest.json"
  try:
    manifest_obj = s3_client.get_object(Bucket=staging_bucket, Key=manifest_key)
    manifest_body = manifest_obj["Body"].read().decode("utf-8")
    manifest = json.loads(manifest_body)
    manifest_extracted = manifest.get("extracted_data", {}) or {}
    logger.info(
      "Loaded manifest.json with %d extracted documents for product_id=%s",
      len(manifest_extracted),
      product_id,
    )
  except s3_client.exceptions.NoSuchKey:
    logger.info("No manifest.json found in staging for product_id=%s", product_id)
  except Exception as exc:  # pragma: no cover - best-effort
    logger.warning(
      "Failed to load manifest.json for product_id=%s from %s: %s",
      product_id,
      staging_bucket,
      exc,
    )

  pdfs = list_case_pdfs(s3_client, incoming_bucket, product_id)

  chunks: List[Dict[str, Any]] = []
  for pdf in pdfs:
    doc_type = pdf["doc_type"]
    # Skip the I-129 form itself; RAG should only use supplementary documents.
    if doc_type == "i129_form":
      continue
    key = pdf["s3_key"]

    pages = extract_text_from_pdf(textract_client, incoming_bucket, key)

    # If Textract cannot process this document but Agent1 has an extracted
    # JSON for it, fall back to the JSON as a single synthetic chunk.
    if not pages and manifest_extracted:
      filename = os.path.basename(key)
      json_doc = manifest_extracted.get(filename)
      if json_doc is not None:
        text = _json_doc_to_text(doc_type, json_doc)
        chunk_id = f"{doc_type}_json/{os.path.splitext(filename)[0]}"
        chunks.append(
          {
            "chunk_id": chunk_id,
            "doc_type": doc_type,
            "s3_key": manifest_key,
            "page": 0,
            "text": text,
          }
        )
        logger.info(
          "Added JSON-based KB chunk for unsupported/empty PDF %s (doc_type=%s)",
          filename,
          doc_type,
        )
        continue
    for page in pages:
      chunk_id = f"{doc_type}/page-{page['page']:03d}"
      chunks.append(
        {
          "chunk_id": chunk_id,
          "doc_type": doc_type,
          "s3_key": key,
          "page": page["page"],
          "text": page["text"],
        }
      )

  logger.info(
    "Built knowledge base with %d chunks for product_id=%s", len(chunks), product_id
  )
  return chunks
