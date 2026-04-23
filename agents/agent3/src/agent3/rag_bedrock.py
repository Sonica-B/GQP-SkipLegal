import json
import logging
import os
from typing import Any, Dict, List

import boto3
from botocore.client import Config


logger = logging.getLogger(__name__)


class BedrockClient:
  """
  Thin wrapper around the Bedrock Runtime client.

  Used for both embeddings and RAG-style QA calls.
  """

  def __init__(
    self,
    embed_model_id: str,
    qa_model_id: str,
    region: str | None = None,
  ) -> None:
    self.embed_model_id = embed_model_id
    self.qa_model_id = qa_model_id
    self.region = region or os.environ.get("BEDROCK_REGION", "us-east-1")

    config = Config(retries={"max_attempts": 3, "mode": "standard"})
    self.client = boto3.client(
      "bedrock-runtime",
      region_name=self.region,
      config=config,
    )

  def embed_texts(self, texts: List[str]) -> List[List[float]]:
    """
    Embed a list of texts using a Bedrock embedding model.
    """
    embeddings: List[List[float]] = []

    for text in texts:
      if not text:
        embeddings.append([])
        continue

      body = json.dumps({"inputText": text})
      try:
        response = self.client.invoke_model(
          modelId=self.embed_model_id,
          body=body,
        )
      except Exception as exc:  # pragma: no cover - external service
        logger.error("Error calling Bedrock embeddings: %s", exc)
        embeddings.append([])
        continue

      payload = json.loads(response["body"].read())
      vector = payload.get("embedding") or payload.get("embeddings") or []
      embeddings.append(vector)

    return embeddings

  def qa_with_context(
    self,
    question: str,
    context_chunks: List[Dict[str, Any]],
  ) -> Dict[str, Any]:
    """
    Call a Bedrock LLM with retrieval-augmented context.

    Returns a dict with at minimum an "answer" field containing a string.
    """
    context_parts = []
    for chunk in context_chunks:
      prefix = f"[{chunk.get('chunk_id', '')} {chunk.get('doc_type', '')} page {chunk.get('page', '')}]"
      text = chunk.get("text", "")
      context_parts.append(f"{prefix}\n{text}")

    joined_context = "\n\n".join(context_parts)

    system_prompt = (
      "You are an immigration document validation assistant with expertise in reading OCR text from immigration-related documents. "
      "Use ONLY the provided context to answer each question.\n"
      "- Always try to identify the best-supported value in the context for the requested field.\n"
      "- If there is at least one reasonable candidate value, you MUST return it instead of NOT_FOUND.\n"
      "- Use NOT_FOUND only when no plausible candidate for the value appears anywhere in the context.\n"
      "- Use AMBIGUOUS only when multiple different plausible values exist and you cannot choose a single clearly correct one.\n"
      "- The user question may include a JSON template; you must follow its instructions exactly."
    )

    user_prompt = (
      f"Question:\n{question}\n\n"
      f"Context (OCR text from immigration-related documents):\n{joined_context}\n\n"
      "Answer by filling the JSON template in the question and return ONLY that JSON object."
    )

    # Build request body depending on provider. We primarily target Anthropic
    # Claude models (including those behind inference profiles whose IDs/ARNs
    # contain "anthropic"), and fall back to a simple text-generation schema
    # for other providers if configured.
    is_anthropic = self.qa_model_id.startswith("anthropic.") or "anthropic" in self.qa_model_id
    if is_anthropic:
      # Claude 3 Messages API: `system` is a top-level field, not a message role.
      body = json.dumps(
        {
          "anthropic_version": "bedrock-2023-05-31",
          "max_tokens": 512,
          "temperature": 0.0,
          "system": system_prompt,
          "messages": [
            {
              "role": "user",
              "content": [{"type": "text", "text": user_prompt}],
            }
          ],
        }
      )
    else:
      # Generic fallback for models that accept simple text input (e.g. Titan).
      fallback_input = f"{system_prompt}\n\n{user_prompt}"
      body = json.dumps(
        {
          "inputText": fallback_input,
          "textGenerationConfig": {
            "maxTokenCount": 512,
            "temperature": 0.0,
            "topP": 0.9,
          },
        }
      )

    try:
      response = self.client.invoke_model(
        modelId=self.qa_model_id,
        body=body,
      )
    except Exception as exc:  # pragma: no cover - external service
      logger.error("Error calling Bedrock QA model: %s", exc)
      return {
        "answer": "",
        "status": "rag_error",
        "raw_response": None,
        "error": str(exc),
      }

    raw = response["body"].read()
    try:
      payload = json.loads(raw)
    except json.JSONDecodeError:
      text_answer = raw.decode("utf-8", errors="ignore")
      return {
        "answer": text_answer,
        "status": "ok",
        "raw_response": text_answer,
      }

    answer_text = ""

    # Preferred: Anthropic Claude 3 messages (content at top level)
    content = payload.get("content")
    if isinstance(content, list):
      for block in content:
        if isinstance(block, dict) and block.get("type") == "text":
          answer_text += block.get("text", "")

    # Fallback: some providers wrap the message deeper
    if not answer_text:
      output_msg = payload.get("output", {}).get("message", {})
      for block in output_msg.get("content", []):
        if isinstance(block, dict) and block.get("type") == "text":
          answer_text += block.get("text", "")

    # Fallback for pure completion-style payloads
    if not answer_text and "completion" in payload:
      answer_text = payload.get("completion", "")

    return {
      "answer": answer_text,
      "status": "ok",
      "raw_response": payload,
    }


def cosine_similarity(a: List[float], b: List[float]) -> float:
  """
  Compute cosine similarity between two vectors.
  """
  if not a or not b or len(a) != len(b):
    return 0.0

  dot = 0.0
  norm_a = 0.0
  norm_b = 0.0

  for av, bv in zip(a, b):
    dot += av * bv
    norm_a += av * av
    norm_b += bv * bv

  if norm_a == 0.0 or norm_b == 0.0:
    return 0.0

  return dot / (norm_a ** 0.5 * norm_b ** 0.5)
