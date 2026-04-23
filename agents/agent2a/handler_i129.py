"""
AWS Lambda handler for Agent 2A with Vision API I-129 format support.
Handles the specific nested JSON structure from Vision API for I-129 H1B petitions.
"""

import os
import sys
import json
import logging
import urllib.parse
from typing import Dict, Any
import boto3

# Add src to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from agent2a.vision_loader_i129 import VisionI129Loader
from agent2a.validator import Agent2AValidator
from agent2a.config_vision_only import Agent2AConfig

# Configure logging
logger = logging.getLogger()
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

# Initialize configuration
config = Agent2AConfig()

# S3 client for validation
s3_client = boto3.client('s3')

logger.info("Agent2A Lambda initialized for Vision API I-129 format")


def handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    AWS Lambda handler for Agent 2A validation with Vision API I-129 format.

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
    Handle S3 trigger event for Vision API I-129 extractions.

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

        logger.info(f"Processing Vision API I-129 extraction: s3://{bucket}/{key}")

        # Process JSON extraction files
        if not key.endswith(".json"):
            logger.info(f"Skipping non-JSON file: {key}")
            continue

        try:
            # Process with I-129 specific loader and validator
            result = process_i129_extraction(bucket, key)
            results.append(result)

            logger.info(
                f"Successfully validated I-129: "
                f"score={result['validation_score']:.1f}, "
                f"issues={result['total_issues']}"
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
            "message": "Vision API I-129 validation completed",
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

    if not bucket or not key:
        return {
            "statusCode": 400,
            "body": json.dumps({
                "error": "Missing required parameters",
                "message": "Both 'bucket' and 'key' parameters are required"
            })
        }

    logger.info(f"Direct invocation for Vision API I-129: s3://{bucket}/{key}")

    try:
        # Process I-129 extraction
        result = process_i129_extraction(bucket, key)

        # Build detailed response
        response_data = {
            "status": "success",
            "document_type": "I-129 H1B",
            "validation_results": result,
            "s3_location": f"s3://{bucket}/{key}"
        }

        # Add detailed issues if requested
        if event.get("include_details", False) and "detailed_issues" in result:
            response_data["detailed_issues"] = result["detailed_issues"]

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


def process_i129_extraction(bucket: str, key: str) -> Dict[str, Any]:
    """
    Process Vision API I-129 extraction through Agent2A validation pipeline.

    Args:
        bucket: S3 bucket name
        key: S3 object key

    Returns:
        Validation results dictionary
    """
    # Initialize I-129 loader
    loader = VisionI129Loader(config)

    # Load extraction from S3
    manifest = loader.load_manifest_from_s3(bucket, key)

    # Validate structure
    is_valid, structure_errors = loader.validate_manifest_structure(manifest)
    if not is_valid:
        logger.warning(f"Structure validation issues: {structure_errors}")

    # Extract fields in Agent2A format
    extracted_fields = []
    field_count = 0
    critical_fields_found = set()

    # Critical fields to check
    critical_fields = [
        "employer.legal_name", "employer.fein",
        "beneficiary.full_name", "beneficiary.date_of_birth",
        "petition.classification", "petition.start_date", "petition.end_date",
        "petition.job_title", "petition.lca_number"
    ]

    for kv in loader.extract_key_values(manifest):
        if kv:  # Skip None values
            extracted_fields.append(kv)
            field_count += 1

            # Track critical fields
            if kv["key"] in critical_fields:
                critical_fields_found.add(kv["key"])

    logger.info(f"Extracted {field_count} fields from I-129")

    # Calculate field coverage
    critical_coverage = len(critical_fields_found) / len(critical_fields) * 100

    # Create validator and process
    validator = Agent2AValidator(config)

    # Convert extracted fields to format expected by validator
    adapted_manifest = {
        "document_type": "I-129",
        "extraction_method": "vision_api",
        "fields": extracted_fields,
        "pages": [{"page_num": i, "id": i} for i in range(1, 10)]  # Assume up to 9 pages
    }

    # Run validation
    try:
        report = validator.validate_manifest(adapted_manifest)

        # Build result summary
        result = {
            "status": "success",
            "document_type": "I-129 H1B",
            "validation_score": report.score,
            "pass_gate": report.pass_gate,
            "requires_review": report.requires_review,
            "total_issues": report.metrics.total_issues,
            "issues_by_severity": {
                "critical": report.metrics.critical_count,
                "major": report.metrics.major_count,
                "minor": report.metrics.minor_count,
                "info": report.metrics.info_count
            },
            "issues_by_type": {
                "format": report.metrics.format_issues,
                "required": report.metrics.required_issues,
                "crossfield": report.metrics.crossfield_issues
            },
            "field_metrics": {
                "total_extracted": field_count,
                "critical_fields_found": len(critical_fields_found),
                "critical_coverage_percent": critical_coverage,
                "missing_critical_fields": list(set(critical_fields) - critical_fields_found)
            },
            "recommendations": report.recommendations[:3],
            "processing_time_seconds": report.processing_time_seconds
        }

        # Add output URIs if available
        if hasattr(report, 'output_uris'):
            result["outputs"] = report.output_uris

        # Add detailed issues for debugging
        if hasattr(report, 'issues') and report.issues:
            result["detailed_issues"] = [
                {
                    "field": issue.field,
                    "severity": issue.severity.value,
                    "type": issue.rule_type.value,
                    "message": issue.message,
                    "code": issue.code
                }
                for issue in report.issues[:10]  # Limit to first 10 issues
            ]

    except Exception as e:
        logger.error(f"Validation failed: {e}")
        result = {
            "status": "error",
            "error": str(e),
            "field_count": field_count,
            "critical_coverage_percent": critical_coverage
        }

    return result


def validate_critical_fields(extracted_fields: list) -> Dict[str, Any]:
    """
    Validate that critical I-129 fields are present.

    Args:
        extracted_fields: List of extracted field dictionaries

    Returns:
        Validation results for critical fields
    """
    # Define critical fields for I-129 H1B
    critical_fields = {
        "employer.legal_name": "Employer Legal Name",
        "employer.fein": "Employer FEIN",
        "beneficiary.full_name": "Beneficiary Full Name",
        "beneficiary.date_of_birth": "Beneficiary Date of Birth",
        "beneficiary.passport_number": "Beneficiary Passport Number",
        "petition.classification": "Petition Classification",
        "petition.start_date": "Employment Start Date",
        "petition.end_date": "Employment End Date",
        "petition.job_title": "Job Title",
        "petition.lca_number": "LCA Number",
        "petition.offered_wage": "Offered Wage"
    }

    # Check which critical fields are present
    found_fields = {field["key"] for field in extracted_fields if field}
    missing_critical = []
    found_critical = []

    for field_key, field_name in critical_fields.items():
        if field_key in found_fields:
            found_critical.append(field_name)
        else:
            missing_critical.append(field_name)

    return {
        "total_critical": len(critical_fields),
        "found": len(found_critical),
        "missing": len(missing_critical),
        "missing_fields": missing_critical,
        "coverage_percent": (len(found_critical) / len(critical_fields)) * 100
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
            "mode": "vision_api_i129",
            "version": "2.0.0",
            "document_type": "I-129 H1B",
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
        "key": "vision_i129_test.json",
        "include_details": True
    }
    print(json.dumps(handler(test_event, None), indent=2))