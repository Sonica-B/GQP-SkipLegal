"""
AWS Lambda handler for Agent 2A validation with Vision API support.

This module provides the Lambda function entry point for processing
both Agent 1 manifests and Vision API outputs triggered by S3 events.
"""

import os
import sys
import json
import logging
import urllib.parse
from typing import Dict, Any
import boto3

# Add src to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from agent2a.validator import Agent2AValidator
from agent2a.config import Agent2AConfig

# Configure logging
logger = logging.getLogger()
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

# S3 client for manifest detection
s3_client = boto3.client('s3')


def detect_manifest_type(bucket: str, key: str) -> str:
    """
    Detect whether manifest is from Agent1 or Vision API.

    Args:
        bucket: S3 bucket name
        key: S3 object key

    Returns:
        'vision_api' or 'agent1'
    """
    try:
        # Download and parse manifest
        response = s3_client.get_object(Bucket=bucket, Key=key)
        content = response['Body'].read()
        manifest = json.loads(content)

        # Check for Vision API indicators
        vision_api_indicators = [
            "extraction_results" in manifest,
            "extracted_fields" in manifest,
            "extraction_method" in manifest and manifest.get("extraction_method") == "vision_api",
            # Check if fields lack confidence scores
            all(
                "confidence" not in field
                for field in manifest.get("fields", [{}])[:5]  # Check first 5 fields
                if isinstance(field, dict)
            ) and len(manifest.get("fields", [])) > 0,
            # Vision API specific metadata
            any(key in manifest for key in ["document_understanding", "prompt_version", "model_used"])
        ]

        if any(vision_api_indicators):
            logger.info(f"Detected Vision API format for {bucket}/{key}")
            return "vision_api"
        else:
            logger.info(f"Detected Agent1 format for {bucket}/{key}")
            return "agent1"

    except Exception as e:
        logger.warning(f"Could not detect manifest type, assuming Agent1: {e}")
        return "agent1"


def get_config_for_manifest_type(manifest_type: str) -> Agent2AConfig:
    """
    Get appropriate configuration based on manifest type.

    Args:
        manifest_type: 'vision_api' or 'agent1'

    Returns:
        Configured Agent2AConfig instance
    """
    config = Agent2AConfig()

    if manifest_type == "vision_api":
        # Override config for Vision API
        logger.info("Configuring Agent2A for Vision API mode")

        # Disable confidence validation for Vision API
        config.VISION_API_MODE = True
        config.ENABLE_CONFIDENCE_VALIDATION = False
        config.DISABLE_CONFIDENCE_FOR_VISION = True
        config.DEFAULT_VISION_CONFIDENCE = 0.95

        # Set lenient validation for Vision API
        if config.VALIDATION_STRICTNESS == "STRICT":
            config.VALIDATION_STRICTNESS = "STANDARD"

        # Adjust thresholds if needed
        config.CONF_THRESHOLD_CRITICAL = 0.95  # Won't be used but set high to avoid issues
        config.CONF_THRESHOLD_STANDARD = 0.95
        config.CONF_THRESHOLD_LOW = 0.95

        logger.info("Vision API configuration applied: confidence validation disabled")
    else:
        logger.info("Using standard Agent1 configuration")

    return config


def handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    AWS Lambda handler for Agent 2A validation with Vision API support.

    This function is triggered by S3 events when a new manifest.json
    is created by Agent 1 or Vision API.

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
    Handle S3 trigger event with Vision API detection.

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
        if not key.endswith("manifest.json") and not key.endswith("extraction.json"):
            logger.info(f"Skipping non-manifest file: {key}")
            continue

        try:
            # Detect manifest type (Agent1 vs Vision API)
            manifest_type = detect_manifest_type(bucket, key)

            # Get appropriate configuration
            config = get_config_for_manifest_type(manifest_type)

            # Create validator with specific config
            validator = Agent2AValidator(config)

            # Validate the package
            report, output_uris = validator.validate_package(bucket, key)

            result = {
                "package_id": report.package_id,
                "status": "success",
                "manifest_type": manifest_type,  # Include source type
                "score": report.score,
                "pass_gate": report.pass_gate,
                "requires_review": report.requires_review,
                "issues": {
                    "total": report.metrics.total_issues,
                    "critical": report.metrics.critical_count,
                    "major": report.metrics.major_count,
                    "minor": report.metrics.minor_count,
                    "confidence_issues": report.metrics.confidence_issues if manifest_type == "agent1" else 0
                },
                "outputs": output_uris,
                "processing_time": report.processing_time_seconds,
                "recommendations": report.recommendations[:3],  # Top 3 recommendations
                "metadata": {
                    "vision_api_mode": manifest_type == "vision_api",
                    "confidence_validation_enabled": config.ENABLE_CONFIDENCE_VALIDATION
                }
            }

            results.append(result)
            logger.info(
                f"Successfully validated {report.package_id} "
                f"(type={manifest_type}): score={report.score:.1f}"
            )

        except Exception as e:
            logger.error(f"Failed to process {bucket}/{key}: {e}", exc_info=True)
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
    Handle direct Lambda invocation with explicit parameters.

    Args:
        event: Event with bucket and key parameters

    Returns:
        Response with validation results
    """
    bucket = event.get("bucket")
    key = event.get("key")
    manifest_type = event.get("manifest_type", "auto")  # Allow explicit type specification

    if not bucket or not key:
        return {
            "statusCode": 400,
            "body": json.dumps({
                "error": "Missing required parameters",
                "message": "Both 'bucket' and 'key' parameters are required"
            })
        }

    logger.info(f"Direct invocation for s3://{bucket}/{key}")

    try:
        # Auto-detect or use specified manifest type
        if manifest_type == "auto":
            manifest_type = detect_manifest_type(bucket, key)

        # Get appropriate configuration
        config = get_config_for_manifest_type(manifest_type)

        # Create validator with specific config
        validator = Agent2AValidator(config)

        # Validate
        report, output_uris = validator.validate_package(bucket, key)

        return {
            "statusCode": 200,
            "body": json.dumps({
                "status": "success",
                "manifest_type": manifest_type,
                "package_id": report.package_id,
                "score": report.score,
                "pass_gate": report.pass_gate,
                "requires_review": report.requires_review,
                "total_issues": report.metrics.total_issues,
                "outputs": output_uris,
                "recommendations": report.recommendations,
                "metadata": {
                    "vision_api_mode": manifest_type == "vision_api",
                    "confidence_validation_enabled": config.ENABLE_CONFIDENCE_VALIDATION
                }
            })
        }

    except Exception as e:
        logger.error(f"Direct invocation failed: {e}", exc_info=True)
        return {
            "statusCode": 500,
            "body": json.dumps({
                "status": "failed",
                "error": str(e),
                "location": f"s3://{bucket}/{key}"
            })
        }


# For backwards compatibility
if __name__ == "__main__":
    # Test event for local development
    test_event = {
        "bucket": "agent1-output",
        "key": "test/manifest.json",
        "manifest_type": "vision_api"
    }
    print(json.dumps(handler(test_event, None), indent=2))