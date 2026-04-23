"""
Vision API Adapter for Agent2A.

This module provides adapter functionality to convert Vision API output
(which lacks confidence scores) to Agent2A's expected format.
Since Vision API doesn't provide confidence scores, we use default values
that prevent breaking the pipeline while effectively disabling confidence validation.
"""

import logging
from typing import Dict, Any, List, Optional, Generator

logger = logging.getLogger(__name__)

# Default confidence value when Vision API doesn't provide it
# Set to 0.95 to avoid triggering low-confidence rules
DEFAULT_CONFIDENCE = 0.95

# Vision API to Agent2A field mapping
FIELD_MAPPING = {
    # Vision API field names -> Agent2A field names
    "employer_name": "employer.legal_name",
    "employer_legal_name": "employer.legal_name",
    "employer_ein": "employer.fein",
    "ein": "employer.fein",
    "fein": "employer.fein",
    "employer_address": "employer.address",
    "employer_city": "employer.city",
    "employer_state": "employer.state",
    "employer_zip": "employer.zip_code",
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
    "petition_start_date": "petition.start_date",
    "start_date": "petition.start_date",
    "petition_end_date": "petition.end_date",
    "end_date": "petition.end_date",
    "petition_job_title": "petition.job_title",
    "job_title": "petition.job_title",
    "petition_lca_number": "petition.lca_number",
    "lca_number": "petition.lca_number",
    "petition_wage_level": "petition.wage_level",
    "wage_level": "petition.wage_level",
    "petition_prevailing_wage": "petition.prevailing_wage",
    "prevailing_wage": "petition.prevailing_wage",
    "petition_offered_wage": "petition.offered_wage",
    "offered_wage": "petition.offered_wage",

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


class VisionAPIAdapter:
    """Adapter to convert Vision API output to Agent2A format."""

    def __init__(self, disable_confidence_validation: bool = True):
        """
        Initialize the Vision API adapter.

        Args:
            disable_confidence_validation: If True, sets confidence values that
                                          won't trigger validation rules
        """
        self.disable_confidence_validation = disable_confidence_validation
        self.default_confidence = DEFAULT_CONFIDENCE if disable_confidence_validation else 0.0

    def adapt_manifest(self, vision_output: Dict[str, Any]) -> Dict[str, Any]:
        """
        Convert Vision API output to Agent2A manifest format.

        Args:
            vision_output: Raw output from Vision API

        Returns:
            Manifest in Agent2A expected format with confidence scores added
        """
        logger.info("Adapting Vision API output to Agent2A format")

        # Detect Vision API format variations
        if "extraction_results" in vision_output:
            extracted_fields = vision_output["extraction_results"]
        elif "extracted_fields" in vision_output:
            extracted_fields = vision_output["extracted_fields"]
        elif "fields" in vision_output:
            # Already in a compatible format
            return self._ensure_confidence_scores(vision_output)
        else:
            # Assume the entire output is the extracted fields
            extracted_fields = vision_output

        # Build Agent2A compatible manifest
        manifest = {
            "package_id": vision_output.get("package_id", "vision-api-extraction"),
            "document_type": vision_output.get("document_type", "I-129"),
            "extraction_method": "vision_api",
            "fields": []  # Using fields array format for simplicity
        }

        # Process extracted fields
        field_count = 0
        for vision_field_name, field_value in extracted_fields.items():
            # Skip metadata fields
            if vision_field_name in ["document_type", "classification", "extraction_model", "prompt_version"]:
                continue

            # Handle nested field structures
            if isinstance(field_value, dict):
                # Field has structure like {"value": "...", "page": 1}
                value = field_value.get("value", "")
                page = field_value.get("page", 1)
                bbox = field_value.get("bbox")
                # Vision API might provide confidence, use it if available
                confidence = field_value.get("confidence", self.default_confidence)
            else:
                # Field is just the value
                value = str(field_value) if field_value is not None else ""
                page = 1
                bbox = None
                confidence = self.default_confidence

            # Skip empty values
            if not value:
                continue

            # Map Vision API field name to Agent2A field name
            agent2a_field_name = self._map_field_name(vision_field_name)

            # Create field entry
            field_entry = {
                "key": agent2a_field_name,
                "value": value,
                "confidence": confidence,  # Always include confidence to prevent breaks
                "page": page,
                "extraction_method": "vision_api"
            }

            if bbox:
                field_entry["bbox"] = bbox

            manifest["fields"].append(field_entry)
            field_count += 1

        # Add page information if available
        if "pages" in vision_output:
            manifest["pages"] = vision_output["pages"]
        else:
            # Create minimal page structure
            manifest["pages"] = [{"id": 1, "page_num": 1}]

        logger.info(f"Adapted {field_count} fields from Vision API output")

        return manifest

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

    def _ensure_confidence_scores(self, manifest: Dict[str, Any]) -> Dict[str, Any]:
        """
        Ensure all fields in manifest have confidence scores.

        Args:
            manifest: Manifest that might be missing confidence scores

        Returns:
            Manifest with confidence scores added where missing
        """
        if "fields" in manifest:
            for field in manifest.get("fields", []):
                if "confidence" not in field:
                    field["confidence"] = self.default_confidence
                    logger.debug(f"Added default confidence to field: {field.get('key')}")

        if "pages" in manifest:
            for page in manifest.get("pages", []):
                if "key_values" in page:
                    for kv in page.get("key_values", []):
                        if "evidence" not in kv:
                            kv["evidence"] = {}
                        if "confidence" not in kv.get("evidence", {}):
                            kv["evidence"]["confidence"] = self.default_confidence

        return manifest

    def extract_key_values_from_vision(self, vision_output: Dict[str, Any]) -> Generator[Dict[str, Any], None, None]:
        """
        Generator that yields key-value pairs from Vision API output in Agent2A format.

        This is an alternative to adapt_manifest that works directly with the loader.

        Yields:
            Dictionary containing key-value data with confidence scores
        """
        # Detect Vision API format
        if "extraction_results" in vision_output:
            extracted_fields = vision_output["extraction_results"]
        elif "extracted_fields" in vision_output:
            extracted_fields = vision_output["extracted_fields"]
        else:
            extracted_fields = vision_output

        for vision_field_name, field_value in extracted_fields.items():
            # Skip metadata
            if vision_field_name in ["document_type", "classification", "extraction_model"]:
                continue

            # Parse field value
            if isinstance(field_value, dict):
                value = field_value.get("value", "")
                page = field_value.get("page", 1)
                bbox = field_value.get("bbox")
                confidence = field_value.get("confidence", self.default_confidence)
            else:
                value = str(field_value) if field_value is not None else ""
                page = 1
                bbox = None
                confidence = self.default_confidence

            # Skip empty values
            if not value:
                continue

            # Map field name
            agent2a_field_name = self._map_field_name(vision_field_name)

            yield {
                "page_id": page,
                "key": agent2a_field_name,
                "value": value,
                "confidence": confidence,
                "s3_uri": None,
                "bbox": bbox,
                "engine": "VISION_API",
                "raw_key": vision_field_name,
                "raw_value": value
            }


def create_vision_compatible_manifest(vision_output: Dict[str, Any]) -> Dict[str, Any]:
    """
    Convenience function to create Agent2A compatible manifest from Vision API output.

    Args:
        vision_output: Raw Vision API output

    Returns:
        Agent2A compatible manifest with confidence scores
    """
    adapter = VisionAPIAdapter(disable_confidence_validation=True)
    return adapter.adapt_manifest(vision_output)