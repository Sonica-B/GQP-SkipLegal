"""
AWS Lambda handler for Agent 2A validation.

This module provides the Lambda function entry point for processing
Agent 1 manifests triggered by S3 events.
"""

import os
import sys
import json
import logging
import urllib.parse
from typing import Dict, Any

# Add src to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../src"))

from agent2a.validator import Agent2AValidator
from agent2a.config import Agent2AConfig

# Configure logging
logger = logging.getLogger()
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

# Initialize validator (reused across invocations)
config = Agent2AConfig()
validator = Agent2AValidator(config)


def handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    AWS Lambda handler for Agent 2A validation.

    This function is triggered by S3 events when a new manifest.json
    is created by Agent 1.

    Args:
        event: Lambda event containing S3 trigger information
        context: Lambda context object

    Returns:
        Response dictionary with validation results
    """
    try:
        # Parse S3 event
        if "Records" not in event:
            # Direct invocation with explicit parameters
            return handle_direct_invocation(event)

        # S3 trigger event
        return handle_s3_event(event, context)

    except Exception as e:
        logger.error(f"Lambda handler error: {e}", exc_info=True)
        return {
            "statusCode": 500,
            "body": json.dumps({
                "error": str(e),
                "message": "Internal server error during validation"
            })
        }


def handle_s3_event(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Handle S3 trigger event.

    Args:
        event: S3 event dictionary
        context: Lambda context

    Returns:
        Response with validation results
    """
    results = []

    for record in event.get("Records", []):
        # Extract S3 information
        s3_info = record.get("s3", {})
        bucket = s3_info.get("bucket", {}).get("name")
        key = urllib.parse.unquote_plus(s3_info.get("object", {}).get("key", ""))

        if not bucket or not key:
            logger.error(f"Invalid S3 record: {record}")
            continue

        logger.info(f"Processing S3 event: s3://{bucket}/{key}")

        # Skip if not a manifest file
        if not key.endswith("manifest.json"):
            logger.info(f"Skipping non-manifest file: {key}")
            continue

        try:
            # Validate the package
            report, output_uris = validator.validate_package(bucket, key)

            result = {
                "package_id": report.package_id,
                "status": "success",
                "score": report.score,
                "pass_gate": report.pass_gate,
                "requires_review": report.requires_review,
                "issues": {
                    "total": report.metrics.total_issues,
                    "critical": report.metrics.critical_count,
                    "major": report.metrics.major_count,
                    "minor": report.metrics.minor_count
                },
                "outputs": output_uris,
                "processing_time": report.processing_time_seconds,
                "recommendations": report.recommendations[:3]  # Top 3 recommendations
            }

            results.append(result)
            logger.info(f"Successfully validated {report.package_id}: score={report.score:.1f}")

        except Exception as e:
            logger.error(f"Failed to process {bucket}/{key}: {e}")
            results.append({
                "location": f"s3://{bucket}/{key}",
                "status": "failed",
                "error": str(e)
            })

    return {
        "statusCode": 200,
        "body": json.dumps({
            "message": "Validation completed",
            "processed": len(results),
            "results": results
        })
    }


def handle_direct_invocation(event: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handle direct Lambda invocation from Step Function.

    Args:
        event: Event with bucket, key, and product_id parameters

    Returns:
        Response with validation results
    """
    bucket = event.get("bucket")
    key = event.get("key")
    product_id = event.get("product_id")

    if not bucket or not key:
        return {
            "statusCode": 400,
            "body": json.dumps({
                "error": "Missing required parameters: bucket and key"
            })
        }

    # Extract product_id from key if not provided
    if not product_id:
        # Key format: product_123/i129.pdf.json
        product_id = key.split('/')[0] if '/' in key else "unknown"

    logger.info(f"Processing validation for s3://{bucket}/{key}, product_id={product_id}")

    try:
        # Validate using Vision API output format
        report, output_uris = validator.validate_from_vision_output(bucket, key, product_id)

        return {
            "statusCode": 200,
            "product_id": product_id,
            "status": "success",
            "validation_result": {
                "score": report.score,
                "pass_gate": report.pass_gate,
                "requires_review": report.requires_review
            },
            "metrics": {
                "total_issues": report.metrics.total_issues,
                "critical": report.metrics.critical_count,
                "major": report.metrics.major_count,
                "minor": report.metrics.minor_count,
                "fields_normalized": report.metrics.fields_normalized,
                "field_coverage": report.metrics.field_coverage_percent
            },
            "outputs": output_uris,
            "recommendations": report.recommendations,
            "processing_time": report.processing_time_seconds,
            "next_agent": "agent2b" if report.pass_gate else "manual_review"
        }

    except Exception as e:
        logger.error(f"Validation failed: {e}", exc_info=True)
        return {
            "statusCode": 500,
            "product_id": product_id,
            "error": str(e),
            "location": f"s3://{bucket}/{key}",
            "status": "failed"
        }


def warmup_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Lambda warmup handler for keeping the container warm.

    Args:
        event: Warmup event
        context: Lambda context

    Returns:
        Warmup response
    """
    if event.get("source") == "serverless-plugin-warmup":
        logger.info("Warmup request received")
        return {
            "statusCode": 200,
            "body": json.dumps({"message": "Container warmed"})
        }
    return handler(event, context)