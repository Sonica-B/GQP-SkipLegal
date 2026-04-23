"""
Streamlined AWS Lambda handler for Agent 2A with Vision API only.
Simplified version without Agent1 support or confidence validation.
"""

import os
import sys
import json
import logging
import urllib.parse
from typing import Dict, Any

# Add src to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from agent2a.validator import Agent2AValidator
from agent2a.config_vision_only import Agent2AConfig

# Configure logging
logger = logging.getLogger()
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

# Initialize configuration and validator
config = Agent2AConfig()
validator = Agent2AValidator(config)

logger.info("Agent2A Lambda initialized for Vision API only mode")


def handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    AWS Lambda handler for Agent 2A validation with Vision API only.

    This function is triggered by S3 events when a new extraction result
    is created by Vision API.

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
    Handle S3 trigger event for Vision API extractions.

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

        logger.info(f"Processing Vision API extraction: s3://{bucket}/{key}")

        # Process JSON extraction files
        if not (key.endswith(".json") or key.endswith("extraction.json")):
            logger.info(f"Skipping non-JSON file: {key}")
            continue

        try:
            # Validate the Vision API extraction
            # Extract product_id from key (format: product_<id>/i129.pdf.json)
            product_id = key.split('/')[0] if '/' in key else "unknown"
            report, output_uris = validator.validate_from_vision_output(bucket, key, product_id)

            result = {
                "package_id": report.package_id,
                "status": "success",
                "document_type": "I-129",  # Fixed document type for Vision API mode
                "score": report.score,
                "pass_gate": report.pass_gate,
                "requires_review": report.requires_review,
                "issues": {
                    "total": report.metrics.total_issues,
                    "critical": report.metrics.critical_count,
                    "major": report.metrics.major_count,
                    "minor": report.metrics.minor_count,
                    "format": report.metrics.format_issues,
                    "required": report.metrics.required_issues,
                    "crossfield": report.metrics.crossfield_issues
                },
                "field_coverage": f"{report.metrics.field_coverage_percent:.1f}%",
                "outputs": output_uris,
                "processing_time": report.processing_time_seconds,
                "recommendations": report.recommendations[:3]  # Top 3 recommendations
            }

            results.append(result)
            logger.info(
                f"Successfully validated {report.package_id}: "
                f"score={report.score:.1f}, "
                f"issues={report.metrics.total_issues}"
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
            "message": "Vision API validation completed",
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
    product_id = event.get("product_id")
    
    # Extract product_id from key if not provided
    if not product_id and key:
        product_id = key.split('/')[0] if '/' in key else "unknown"

    if not bucket or not key:
        return {
            "statusCode": 400,
            "body": json.dumps({
                "error": "Missing required parameters",
                "message": "Both 'bucket' and 'key' parameters are required"
            })
        }

    logger.info(f"Direct invocation for Vision API extraction: s3://{bucket}/{key}")

    try:
        # Validate Vision API extraction
        report, output_uris = validator.validate_from_vision_output(bucket, key, product_id)

        # Build detailed response
        response_data = {
            "status": "success",
            "package_id": report.package_id,
            "document_type": "I-129",  # Fixed document type for Vision API mode
            "validation_results": {
                "score": report.score,
                "pass_gate": report.pass_gate,
                "requires_review": report.requires_review
            },
            "issues_summary": {
                "total": report.metrics.total_issues,
                "by_severity": {
                    "critical": report.metrics.critical_count,
                    "major": report.metrics.major_count,
                    "minor": report.metrics.minor_count,
                    "info": report.metrics.info_count
                },
                "by_type": {
                    "format": report.metrics.format_issues,
                    "required": report.metrics.required_issues,
                    "crossfield": report.metrics.crossfield_issues
                }
            },
            "field_metrics": {
                "extracted": report.metrics.fields_extracted,
                "normalized": report.metrics.fields_normalized,
                "validated": report.metrics.fields_validated,
                "coverage_percent": report.metrics.field_coverage_percent
            },
            "recommendations": report.recommendations,
            "outputs": output_uris,
            "processing_time_seconds": report.processing_time_seconds
        }

        # Add detailed issues if requested
        if event.get("include_details", False):
            response_data["detailed_issues"] = [
                {
                    "field": issue.field,
                    "severity": issue.severity.value,
                    "type": issue.rule_type.value,
                    "message": issue.message,
                    "code": issue.code
                }
                for issue in report.issues
            ]

        return {
            "statusCode": 200,
            "body": json.dumps(response_data)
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


# Health check endpoint
def health_check(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Health check endpoint for Lambda.

    Returns:
        Health status and configuration info
    """
    return {
        "statusCode": 200,
        "body": json.dumps({
            "status": "healthy",
            "mode": "vision_api_only",
            "version": config.RULES_VERSION,
            "configuration": {
                "validation_strictness": config.VALIDATION_STRICTNESS,
                "score_threshold": config.SCORE_THRESHOLD_PASS,
                "max_major_issues": config.GATE_MAX_MAJOR_ISSUES,
                "review_threshold": config.GATE_REQUIRE_REVIEW_THRESHOLD
            }
        })
    }


if __name__ == "__main__":
    # Test with sample event for local development
    test_event = {
        "bucket": "vision-api-output",
        "key": "test/extraction.json",
        "include_details": True
    }
    print(json.dumps(handler(test_event, None), indent=2))