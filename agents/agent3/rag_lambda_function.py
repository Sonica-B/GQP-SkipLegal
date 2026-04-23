import json
import logging
import os
from typing import Any, Dict

import boto3

from src.agent3.rag_validator import run_rag_for_product


logger = logging.getLogger()
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

s3 = boto3.client("s3")


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
  """
  Lambda entrypoint for Agent3 RAG validator.

  Expects event to contain product_id. Writes rag_validation.json
  to the staging bucket under {product_id}/agent3_rag/.
  """
  product_id = event.get("product_id")
  if not product_id:
    return {
      "statusCode": 400,
      "body": json.dumps({"error": "product_id not found in input"}),
    }

  logger.info("Starting Agent3 RAG for product_id=%s", product_id)

  rag_result = run_rag_for_product(product_id)

  staging_bucket = os.environ.get("STAGING_BUCKET", "agent1-staging")
  output_key = f"{product_id}/agent3_rag/rag_validation.json"

  s3.put_object(
    Bucket=staging_bucket,
    Key=output_key,
    Body=json.dumps(rag_result, indent=2),
    ContentType="application/json",
  )

  logger.info("RAG validation written to s3://%s/%s", staging_bucket, output_key)

  return {
    "statusCode": 200,
    "product_id": product_id,
    "rag_status": rag_result.get("rag_status"),
    "output_location": f"s3://{staging_bucket}/{output_key}",
  }

