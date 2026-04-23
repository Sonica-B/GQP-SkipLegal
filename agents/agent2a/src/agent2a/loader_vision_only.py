"""
Simplified loader module for Vision API outputs only.

This module handles loading Vision API extraction results from S3,
parsing the JSON structure, and extracting key-value pairs for
normalization and validation.
"""

import json
import logging
from typing import Dict, List, Any, Optional, Generator, Tuple
from pathlib import Path
import boto3
from botocore.exceptions import ClientError

from agent2a.models import EvidenceRef, BoundingBox
from agent2a.config import get_config

logger = logging.getLogger(__name__)

# Vision API to Agent2A field mapping
FIELD_MAPPING = {
    # Employer fields
    "employer_name": "employer.legal_name",
    "employer_legal_name": "employer.legal_name",
    "employer_ein": "employer.fein",
    "employer_fein": "employer.fein",
    "ein": "employer.fein",
    "fein": "employer.fein",
    "employer_address": "employer.address",
    "employer_city": "employer.city",
    "employer_state": "employer.state",
    "employer_zip": "employer.zip_code",
    "employer_zip_code": "employer.zip_code",
    "employer_country": "employer.country",

    # Beneficiary fields
    "beneficiary_name": "beneficiary.full_name",
    "beneficiary_full_name": "beneficiary.full_name",
    "beneficiary_first_name": "beneficiary.first_name",
    "beneficiary_last_name": "beneficiary.last_name",
    "beneficiary_middle_name": "beneficiary.middle_name",
    "beneficiary_dob": "beneficiary.date_of_birth",
    "beneficiary_date_of_birth": "beneficiary.date_of_birth",
    "beneficiary_country_of_birth": "beneficiary.country_of_birth",
    "beneficiary_passport_number": "beneficiary.passport_number",
    "beneficiary_ssn": "beneficiary.ssn",
    "beneficiary_alien_number": "beneficiary.alien_number",
    "beneficiary_i94_number": "beneficiary.i94_number",

    # Petition fields
    "petition_classification": "petition.classification",
    "classification": "petition.classification",
    "visa_classification": "petition.classification",
    "petition_start_date": "petition.start_date",
    "start_date": "petition.start_date",
    "employment_start_date": "petition.start_date",
    "petition_end_date": "petition.end_date",
    "end_date": "petition.end_date",
    "employment_end_date": "petition.end_date",
    "petition_job_title": "petition.job_title",
    "job_title": "petition.job_title",
    "position_title": "petition.job_title",
    "petition_lca_number": "petition.lca_number",
    "lca_number": "petition.lca_number",
    "petition_wage_level": "petition.wage_level",
    "wage_level": "petition.wage_level",
    "petition_prevailing_wage": "petition.prevailing_wage",
    "prevailing_wage": "petition.prevailing_wage",
    "petition_offered_wage": "petition.offered_wage",
    "offered_wage": "petition.offered_wage",
    "actual_wage": "petition.offered_wage",

    # Additional fields
    "receipt_number": "petition.receipt_number",
    "priority_date": "petition.priority_date",
    "attorney_name": "attorney.name",
    "attorney_bar_number": "attorney.bar_number",
    "attorney_uscis_number": "attorney.uscis_number",
    "preparer_name": "preparer.name",
    "preparer_signature": "preparer.signature",
    "preparer_date": "preparer.date_signed",
}


class VisionManifestLoader:
    """
    Loads and parses Vision API extraction results from S3.
    Simplified version that only handles Vision API format.
    """

    def __init__(self, config=None):
        """
        Initialize the VisionManifestLoader.

        Args:
            config: Optional Agent2AConfig instance. Uses default if not provided.
        """
        self.config = config or get_config()
        self.s3_client = boto3.client('s3', region_name=self.config.AWS_REGION)

    def load_manifest_from_s3(self, bucket: str, key: str) -> Dict[str, Any]:
        """
        Load a Vision API extraction result from S3.

        Args:
            bucket: S3 bucket name
            key: S3 object key

        Returns:
            Parsed JSON extraction result

        Raises:
            ClientError: If S3 operation fails
            json.JSONDecodeError: If JSON parsing fails
        """
        try:
            logger.info(f"Loading Vision API extraction from s3://{bucket}/{key}")
            response = self.s3_client.get_object(Bucket=bucket, Key=key)
            content = response['Body'].read()

            manifest = json.loads(content)

            # Handle double-encoded JSON (if the content was JSON-stringified twice)
            if isinstance(manifest, str):
                logger.warning("Extraction appears to be double-encoded JSON, decoding again")
                manifest = json.loads(manifest)

            # Ensure we have a dictionary
            if not isinstance(manifest, dict):
                raise ValueError(f"Expected extraction to be a dictionary, got {type(manifest).__name__}")

            logger.info(f"Successfully loaded Vision API extraction")

            return manifest

        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == 'NoSuchKey':
                logger.error(f"Extraction file not found: s3://{bucket}/{key}")
            else:
                logger.error(f"S3 error loading extraction: {e}")
            raise

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse extraction JSON: {e}")
            raise

    def load_manifest_from_file(self, file_path: str) -> Dict[str, Any]:
        """
        Load a Vision API extraction from local filesystem (for testing).

        Args:
            file_path: Path to local JSON file

        Returns:
            Parsed JSON extraction result
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Extraction file not found: {file_path}")

        with open(path, 'r') as f:
            return json.load(f)

    def extract_key_values(self, manifest: Dict[str, Any]) -> Generator[Dict[str, Any], None, None]:
        """
        Extract all key-value pairs from the Vision API extraction.

        Yields:
            Dictionary containing:
                - page_id: Page number (1-indexed)
                - key: Normalized key string (Agent2A format)
                - value: Extracted value string
                - s3_uri: Optional S3 URI of page image
                - bbox: Optional bounding box coordinates
                - engine: Always "VISION_API"
        """
        # Check for extraction results in various possible locations
        extracted_fields = {}

        if "extraction_results" in manifest:
            extracted_fields = manifest["extraction_results"]
        elif "extracted_fields" in manifest:
            extracted_fields = manifest["extracted_fields"]
        elif "fields" in manifest:
            # Already in a compatible format
            extracted_fields = {field["key"]: field for field in manifest["fields"]}
        else:
            # Assume the entire manifest is the extracted fields
            # (excluding known metadata keys)
            metadata_keys = {"document_type", "extraction_method", "model_used",
                           "prompt_version", "pages", "document_understanding"}
            extracted_fields = {k: v for k, v in manifest.items()
                              if k not in metadata_keys}

        # Process extracted fields
        for vision_field_name, field_data in extracted_fields.items():
            # Skip metadata fields
            if vision_field_name in ["document_type", "classification",
                                    "extraction_model", "prompt_version"]:
                continue

            # Parse field data
            if isinstance(field_data, dict):
                value = field_data.get("value", "")
                page = field_data.get("page", 1)
                bbox = field_data.get("bbox")
            else:
                # Field is just the value
                value = str(field_data) if field_data is not None else ""
                page = 1
                bbox = None

            # Skip empty values
            if not value:
                continue

            # Map Vision API field name to Agent2A field name
            agent2a_field_name = self._map_field_name(vision_field_name)

            yield {
                "page_id": page,
                "key": agent2a_field_name,
                "value": value,
                "s3_uri": None,  # Vision API doesn't provide image URIs
                "bbox": bbox,
                "engine": "VISION_API",
                "raw_key": vision_field_name,
                "raw_value": value
            }

    def _map_field_name(self, vision_field_name: str) -> str:
        """
        Map Vision API field name to Agent2A field name.

        Args:
            vision_field_name: Field name from Vision API

        Returns:
            Corresponding Agent2A field name
        """
        # Clean the field name
        clean_name = vision_field_name.lower().strip().replace(" ", "_")

        # Direct mapping
        if clean_name in FIELD_MAPPING:
            return FIELD_MAPPING[clean_name]

        # Try to infer mapping from patterns
        if "employer" in clean_name and "name" in clean_name:
            return "employer.legal_name"
        if "beneficiary" in clean_name and "name" in clean_name:
            return "beneficiary.full_name"
        if "ein" in clean_name or "fein" in clean_name:
            return "employer.fein"
        if "classification" in clean_name:
            return "petition.classification"
        if "start" in clean_name and "date" in clean_name:
            return "petition.start_date"
        if "end" in clean_name and "date" in clean_name:
            return "petition.end_date"

        # Default: use cleaned name with dots for nested structure
        if "_" in clean_name:
            parts = clean_name.split("_", 1)
            return f"{parts[0]}.{parts[1]}"

        return clean_name

    def create_evidence_ref(self, kv_data: Dict[str, Any]) -> EvidenceRef:
        """
        Create an EvidenceRef object from key-value data.
        Simplified version without confidence scores.

        Args:
            kv_data: Key-value dictionary from extract_key_values

        Returns:
            EvidenceRef object (without confidence)
        """
        bbox = None
        if kv_data.get("bbox"):
            bbox_data = kv_data["bbox"]
            bbox = BoundingBox(
                left=bbox_data.get("left", 0),
                top=bbox_data.get("top", 0),
                width=bbox_data.get("width", 0),
                height=bbox_data.get("height", 0)
            )

        return EvidenceRef(
            page_id=kv_data.get("page_id", 1),
            key=kv_data.get("raw_key", kv_data.get("key", "")),
            value=kv_data.get("raw_value", kv_data.get("value", "")),
            s3_uri=kv_data.get("s3_uri"),
            bbox=bbox,
            engine="VISION_API"  # Always Vision API
        )

    def validate_manifest_structure(self, manifest: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """
        Validate that the Vision API extraction has the expected structure.

        Args:
            manifest: Vision API extraction dictionary

        Returns:
            Tuple of (is_valid, list_of_errors)
        """
        errors = []

        # First ensure manifest is a dictionary
        if not isinstance(manifest, dict):
            return False, [f"Extraction is not a dictionary, got {type(manifest).__name__}"]

        # Check for extraction results
        has_extraction = any([
            "extraction_results" in manifest,
            "extracted_fields" in manifest,
            "fields" in manifest,
            # Or has actual field data
            any(k not in ["document_type", "extraction_method", "model_used"]
                for k in manifest.keys())
        ])

        if not has_extraction:
            errors.append("No extraction results found in Vision API output")

        # Check document type if available
        if "document_type" in manifest:
            doc_type = manifest["document_type"]
            if doc_type not in ["I-129", "H1B", "L1A", "L1B"]:
                errors.append(f"Unknown document type: {doc_type}")

        return len(errors) == 0, errors