import json
import logging
import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

import boto3

from .rag_bedrock import BedrockClient, cosine_similarity
from .rag_kb import build_knowledge_base
from .rag_queries import build_question, label_to_json_key
from .deterministic import FIELD_LABELS
from .config import FIELD_TO_DOC_MAP


logger = logging.getLogger(__name__)


def _extract_answer_value(field_path: str, raw_answer: str) -> str:
  """
  Given the raw model answer (expected to be a JSON object), extract the
  value for the JSON key derived from the field label.

  If parsing fails or the expected key is missing, fall back to the raw
  answer string so we still get a usable value.
  """
  if not raw_answer:
    return ""

  try:
    candidate = raw_answer.strip()
    data: Any

    # First try to parse the whole response as JSON.
    try:
      data = json.loads(candidate)
    except json.JSONDecodeError:
      # Some models prepend/append explanations around the JSON object.
      # Try to extract the first JSON object substring.
      match = re.search(r"\{.*\}", raw_answer, re.DOTALL)
      if not match:
        return raw_answer
      json_str = match.group(0)
      data = json.loads(json_str)
  except json.JSONDecodeError:
    return raw_answer

  if isinstance(data, dict):
    label = FIELD_LABELS.get(field_path, field_path)
    json_key = label_to_json_key(label)
    value = data.get(json_key, "")
    if value is None:
      return ""
    return str(value)

  # If the model returned a bare string or other structure, just use it.
  return str(data)


def _normalize_value(value: Any) -> str:
  if value is None:
    return ""
  return str(value).strip().lower()


def _determine_status_after(
  normalized_i129: str,
  normalized_answer: str,
  rag_status: str,
) -> str:
  if rag_status == "rag_error":
    return "rag_error"

  upper = normalized_answer.upper()
  if upper == "NOT_FOUND":
    return "not_found"
  if upper == "AMBIGUOUS":
    return "ambiguous"

  if normalized_i129 and normalized_answer and normalized_i129 == normalized_answer:
    return "rag_match"

  if not normalized_answer:
    return "not_found"

  return "rag_mismatch"


def _summarize_fields(fields: List[Dict[str, Any]]) -> Dict[str, int]:
  summary = {
    "total_fields_for_rag": len(fields),
    "rag_matches": 0,
    "rag_mismatches": 0,
    "not_found": 0,
    "ambiguous": 0,
    "rag_errors": 0,
  }

  for f in fields:
    status = f.get("status_after")
    if status == "rag_match":
      summary["rag_matches"] += 1
    elif status == "rag_mismatch":
      summary["rag_mismatches"] += 1
    elif status == "not_found":
      summary["not_found"] += 1
    elif status == "ambiguous":
      summary["ambiguous"] += 1
    elif status == "rag_error":
      summary["rag_errors"] += 1

  return summary


def _select_top_k_chunks(
  chunks: List[Dict[str, Any]],
  embeddings: Dict[str, List[float]],
  query_embedding: List[float],
  top_k: int = 8,
) -> List[Dict[str, Any]]:
  scored: List[Tuple[float, Dict[str, Any]]] = []
  for chunk in chunks:
    emb = embeddings.get(chunk["chunk_id"]) or []
    score = cosine_similarity(query_embedding, emb)
    scored.append((score, chunk))

  scored.sort(key=lambda x: x[0], reverse=True)
  top = scored[:top_k]

  result: List[Dict[str, Any]] = []
  for score, chunk in top:
    enriched = dict(chunk)
    enriched["similarity_score"] = score
    result.append(enriched)
  return result


def run_rag_for_product(product_id: str) -> Dict[str, Any]:
  """
  Main entrypoint used by the Agent3 RAG Lambda.
  """
  staging_bucket = _get_env("STAGING_BUCKET", "agent1-staging")

  s3_client = boto3.client("s3")

  comparison_key = f"{product_id}/agent2c/comparison_results.json"
  try:
    obj = s3_client.get_object(Bucket=staging_bucket, Key=comparison_key)
  except s3_client.exceptions.NoSuchKey:
    logger.error("comparison_results.json not found for product_id=%s", product_id)
    created_at = datetime.now(timezone.utc).isoformat()
    return {
      "case_id": product_id,
      "product_id": product_id,
      "agent": "agent3_rag",
      "created_at": created_at,
      "deterministic_status": "missing_agent2c",
      "rag_status": "embedding_failed",
      "summary": {
        "total_fields_for_rag": 0,
        "rag_matches": 0,
        "rag_mismatches": 0,
        "not_found": 0,
        "ambiguous": 0,
        "rag_errors": 1,
      },
      "fields": [],
      "errors": [
        {
          "code": "AGENT2C_MISSING",
          "message": "Agent2C comparison_results.json not found",
          "details": {"bucket": staging_bucket, "key": comparison_key},
        }
      ],
      "debug": {},
    }

  body = obj["Body"].read().decode("utf-8")
  decision_dict = json.loads(body)

  deterministic_status = decision_dict.get("status", "")
  fields_for_rag: List[Dict[str, Any]] = decision_dict.get("fields_for_rag", [])

  created_at = datetime.now(timezone.utc).isoformat()

  if deterministic_status != "fallback_to_rag" or not fields_for_rag:
    result = {
      "case_id": product_id,
      "product_id": product_id,
      "agent": "agent3_rag",
      "created_at": created_at,
      "deterministic_status": deterministic_status,
      "rag_status": "rag_not_needed",
      "summary": {
        "total_fields_for_rag": len(fields_for_rag),
        "rag_matches": 0,
        "rag_mismatches": 0,
        "not_found": 0,
        "ambiguous": 0,
        "rag_errors": 0,
      },
      "fields": [],
      "errors": [],
      "debug": {},
    }
    return result

  chunks = build_knowledge_base(product_id)

  debug_info: Dict[str, Any] = {
    "bedrock_region": _get_env("BEDROCK_REGION", "us-east-1"),
    "embedding_model_id": _get_env("BEDROCK_EMBED_MODEL_ID", ""),
    "qa_model_id": _get_env("BEDROCK_QA_MODEL_ID", ""),
    "retrieved_chunks_per_field": 8,
    "total_chunks": len(chunks),
  }

  if not chunks:
    return {
      "case_id": product_id,
      "product_id": product_id,
      "agent": "agent3_rag",
      "created_at": created_at,
      "deterministic_status": deterministic_status,
      "rag_status": "embedding_failed",
      "summary": {
        "total_fields_for_rag": len(fields_for_rag),
        "rag_matches": 0,
        "rag_mismatches": 0,
        "not_found": len(fields_for_rag),
        "ambiguous": 0,
        "rag_errors": 0,
      },
      "fields": [],
      "errors": [
        {
          "code": "NO_KB_CHUNKS",
          "message": "Knowledge base contains no chunks",
        }
      ],
      "debug": debug_info,
    }

  embed_model_id = _get_env("BEDROCK_EMBED_MODEL_ID", "")
  qa_model_id = _get_env("BEDROCK_QA_MODEL_ID", "")
  bedrock_region = _get_env("BEDROCK_REGION", "us-east-1")

  bedrock_client = BedrockClient(
    embed_model_id=embed_model_id,
    qa_model_id=qa_model_id,
    region=bedrock_region,
  )

  chunk_texts = [c.get("text", "") for c in chunks]
  chunk_vectors = bedrock_client.embed_texts(chunk_texts)
  chunk_embeddings: Dict[str, List[float]] = {}
  for chunk, emb in zip(chunks, chunk_vectors):
    chunk_embeddings[chunk["chunk_id"]] = emb

  rag_fields: List[Dict[str, Any]] = []
  errors: List[Dict[str, Any]] = []

  for field_entry in fields_for_rag:
    field_path = field_entry.get("field_path", "")
    label = FIELD_LABELS.get(field_path, field_path)

    i129_value = field_entry.get("i129_value")
    per_doc_values = field_entry.get("per_doc_values", {})
    status_before = field_entry.get("status")
    deterministic_reasons = field_entry.get("reasons", [])

    question = build_question(field_entry)

    query_emb_list = bedrock_client.embed_texts([question])
    query_emb = query_emb_list[0] if query_emb_list else []

    # Restrict retrieval to chunks from the document types that are
    # configured for this field (e.g., corporate_tax_returns for employer
    # name). If none are found, fall back to all chunks.
    mapped_docs = FIELD_TO_DOC_MAP.get(field_path, {})
    allowed_doc_types = {dt for dt in mapped_docs.keys()}

    candidate_chunks = chunks
    if allowed_doc_types:
      filtered = [c for c in chunks if c.get("doc_type") in allowed_doc_types]
      if filtered:
        candidate_chunks = filtered

    top_chunks = _select_top_k_chunks(
      candidate_chunks, chunk_embeddings, query_emb, top_k=debug_info["retrieved_chunks_per_field"]
    )

    qa_result = bedrock_client.qa_with_context(question, top_chunks)

    raw_answer = qa_result.get("answer", "") or ""
    answer = _extract_answer_value(field_path, raw_answer)
    rag_status = qa_result.get("status", "ok")

    normalized_i129 = _normalize_value(i129_value)
    normalized_answer = _normalize_value(answer)

    status_after = _determine_status_after(
      normalized_i129=normalized_i129,
      normalized_answer=normalized_answer,
      rag_status=rag_status,
    )

    if rag_status == "rag_error":
      errors.append(
        {
          "code": "BEDROCK_QA_ERROR",
          "message": "Error from Bedrock QA model",
          "details": {
            "field_path": field_path,
            "error": qa_result.get("error"),
          },
        }
      )

    rag_fields.append(
      {
        "field_path": field_path,
        "field_label": label,
        "status_before": status_before,
        "status_after": status_after,
        "i129_value": i129_value,
        "per_doc_values_before": per_doc_values,
        "deterministic_reasons": deterministic_reasons,
        "normalized_i129_value": normalized_i129,
        "normalized_rag_answer": normalized_answer,
        "rag_answer": answer,
        "rag_answer_raw": raw_answer,
        "comparison_explanation": "",
        "evidence_chunks": [
          {
            "chunk_id": c.get("chunk_id"),
            "similarity_score": c.get("similarity_score", 0.0),
            "doc_type": c.get("doc_type"),
            "s3_pdf_key": c.get("s3_key"),
            "page": c.get("page"),
          }
          for c in top_chunks
        ],
        "raw_rag_response": qa_result.get("raw_response"),
      }
    )

  summary = _summarize_fields(rag_fields)

  result = {
    "case_id": product_id,
    "product_id": product_id,
    "agent": "agent3_rag",
    "created_at": created_at,
    "deterministic_status": deterministic_status,
    "rag_status": "completed",
    "summary": summary,
    "fields": rag_fields,
    "errors": errors,
    "debug": debug_info,
  }
  return result


def _get_env(name: str, default: str) -> str:
  value = os.environ.get(name)
  if value is None or value == "":
    return default
  return value
