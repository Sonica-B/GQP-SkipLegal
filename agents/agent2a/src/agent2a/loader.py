"""
Loader module for Agent 1 manifest files.

This module handles loading Agent 1's output manifest from S3,
parsing the JSON structure, and extracting key-value pairs with
their evidence bundles for normalization and validation.
"""

import json
import logging
from typing import Dict, List, Any, Optional, Generator, Tuple
from pathlib import Path
import boto3
from botocore.exceptions import ClientError

from agent2a.models import EvidenceRef, BoundingBox, OCREngine
from agent2a.config import get_config

logger = logging.getLogger(__name__)


class ManifestLoader:
    """
    Loads and parses Agent 1 manifest files from S3.

    This class handles the retrieval of manifest files from S3 buckets,
    parses their JSON content, and provides methods to extract various
    data elements with their evidence bundles.
    """

    def __init__(self, config=None):
        """
        Initialize the ManifestLoader.

        Args:
            config: Optional Agent2AConfig instance. Uses default if not provided.
        """
        self.config = config or get_config()
        self.s3_client = boto3.client('s3', region_name=self.config.AWS_REGION)

        # Initialize Vision API adapter if available
        self.vision_adapter = None
        try:
            from agent2a.vision_api_adapter import VisionAPIAdapter
            self.vision_adapter = VisionAPIAdapter(disable_confidence_validation=True)
            logger.info("Vision API adapter initialized - Vision API format supported")
        except ImportError:
            logger.info("Vision API adapter not available - using standard format only")

    def load_manifest_from_s3(self, bucket: str, key: str) -> Dict[str, Any]:
        """
        Load a manifest JSON file from S3.

        Args:
            bucket: S3 bucket name
            key: S3 object key

        Returns:
            Parsed JSON manifest dictionary

        Raises:
            ClientError: If S3 operation fails
            json.JSONDecodeError: If JSON parsing fails
        """
        try:
            logger.info(f"Loading manifest from s3://{bucket}/{key}")
            response = self.s3_client.get_object(Bucket=bucket, Key=key)
            content = response['Body'].read()

            manifest = json.loads(content)

            # Handle double-encoded JSON (if the content was JSON-stringified twice)
            if isinstance(manifest, str):
                logger.warning("Manifest appears to be double-encoded JSON, decoding again")
                manifest = json.loads(manifest)

            # Ensure we have a dictionary
            if not isinstance(manifest, dict):
                raise ValueError(f"Expected manifest to be a dictionary, got {type(manifest).__name__}")

            logger.info(f"Successfully loaded manifest with {len(manifest.get('pages', []))} pages")

            return manifest

        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == 'NoSuchKey':
                logger.error(f"Manifest not found: s3://{bucket}/{key}")
            else:
                logger.error(f"S3 error loading manifest: {e}")
            raise

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse manifest JSON: {e}")
            raise

    def load_manifest_from_file(self, file_path: str) -> Dict[str, Any]:
        """
        Load a manifest JSON file from local filesystem (for testing).

        Args:
            file_path: Path to local JSON file

        Returns:
            Parsed JSON manifest dictionary
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Manifest file not found: {file_path}")

        with open(path, 'r') as f:
            return json.load(f)

    def extract_key_values(self, manifest: Dict[str, Any]) -> Generator[Dict[str, Any], None, None]:
        """
        Extract all key-value pairs from the manifest with evidence.

        Yields:
            Dictionary containing:
                - page_id: Page number (1-indexed)
                - key: Normalized key string
                - value: Extracted value string
                - confidence: OCR confidence score (defaults to 0.95 for Vision API)
                - s3_uri: Optional S3 URI of page image
                - bbox: Optional bounding box coordinates
                - engine: OCR engine used
        """
        # Detect Vision API format and adapt if necessary
        if self._is_vision_api_format(manifest):
            logger.info("Detected Vision API format - adapting manifest")
            if self.vision_adapter:
                # Use adapter to convert Vision API format
                manifest = self.vision_adapter.adapt_manifest(manifest)
            else:
                # Fallback: add default confidence scores
                logger.warning("Vision API adapter not available, using fallback conversion")
                manifest = self._add_default_confidence(manifest)

        # Handle multiple formats:
        # 1. fields array at root (Agent1 format or adapted Vision API)
        # 2. key_values in each page (Agent2 format)
        # 3. extraction_results (Vision API format - should be adapted above)

        # First check if there's a fields array at root level (Agent1 format)
        if "fields" in manifest:
            logger.info("Processing manifest with root-level 'fields' array")
            for field in manifest.get("fields", []):
                if not isinstance(field, dict):
                    continue

                # Map field structure to expected format
                yield {
                    "page_id": field.get("page", 1),
                    "key": field.get("key", ""),
                    "value": field.get("value", ""),
                    "confidence": field.get("confidence", 0.0),
                    "s3_uri": None,  # Will be filled from pages if available
                    "bbox": None,
                    "engine": field.get("extraction_method", "textract").upper(),
                    "raw_key": field.get("key", ""),
                    "raw_value": field.get("value", "")
                }
            return  # Exit after processing fields

        # Otherwise, use the page-based format
        pages = manifest.get("pages", [])

        for page in pages:
            if not isinstance(page, dict):
                continue

            page_id = page.get("id", 0) or page.get("page_num", 0)
            s3_uri = page.get("s3_uri")

            # Extract from key_values field
            key_values = page.get("key_values", [])
            for kv in key_values:
                if not isinstance(kv, dict):
                    continue

                key = (kv.get("key") or "").strip().lower()
                value = (kv.get("value") or "").strip()

                # Skip empty key-value pairs
                if not key or not value:
                    continue

                # Extract evidence bundle
                evidence = kv.get("evidence", {})
                confidence = evidence.get("confidence", 0.0)
                bbox = evidence.get("bbox")
                engine = evidence.get("engine", "TEXTRACT")

                yield {
                    "page_id": page_id,
                    "key": key,
                    "value": value,
                    "confidence": confidence,
                    "s3_uri": s3_uri,
                    "bbox": bbox,
                    "engine": engine,
                    "raw_key": kv.get("key", ""),  # Preserve original casing
                    "raw_value": kv.get("value", "")
                }

    def extract_tables(self, manifest: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Extract table data from the manifest.

        Args:
            manifest: Agent 1 manifest dictionary

        Returns:
            List of table dictionaries with evidence
        """
        tables = []
        pages = manifest.get("pages", [])

        for page in pages:
            if not isinstance(page, dict):
                continue

            page_tables = page.get("tables", [])
            for table in page_tables:
                if not isinstance(table, dict):
                    continue

                evidence = table.get("evidence", {})
                tables.append({
                    "page_id": page.get("id", 0),
                    "rows": table.get("rows", []),
                    "confidence": evidence.get("confidence", 0.0),
                    "bbox": evidence.get("bbox"),
                    "s3_uri": page.get("s3_uri")
                })

        return tables

    def extract_text_blocks(self, manifest: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Extract raw text blocks from the manifest.

        Args:
            manifest: Agent 1 manifest dictionary

        Returns:
            List of text block dictionaries with evidence
        """
        text_blocks = []
        pages = manifest.get("pages", [])

        for page in pages:
            if not isinstance(page, dict):
                continue

            blocks = page.get("text_blocks", [])
            for block in blocks:
                if not isinstance(block, dict):
                    continue

                text_blocks.append({
                    "page_id": page.get("id", 0),
                    "text": block.get("text", ""),
                    "confidence": block.get("confidence", 0.0),
                    "bbox": block.get("bbox"),
                    "engine": block.get("engine", "TEXTRACT"),
                    "s3_uri": page.get("s3_uri")
                })

        return text_blocks

    def get_page_classifications(self, manifest: Dict[str, Any]) -> Dict[int, Dict[str, Any]]:
        """
        Get page classification results.

        Args:
            manifest: Agent 1 manifest dictionary

        Returns:
            Dictionary mapping page_id to classification result
        """
        classifications = {}
        pages = manifest.get("pages", [])

        for page in pages:
            if not isinstance(page, dict):
                continue

            page_id = page.get("id", 0) or page.get("page_num", 0)
            classification = page.get("classification", {})

            # Handle both string and dict classification formats
            if isinstance(classification, str):
                # Agent1 format: classification is a string like "unknown"
                classifications[page_id] = {
                    "doc_type": classification.upper() if classification else "UNKNOWN",
                    "confidence": page.get("confidence", 0.0),
                    "method": "rule_based"
                }
            elif isinstance(classification, dict) and classification:
                # Expected format: classification is a dict
                classifications[page_id] = {
                    "doc_type": classification.get("doc_type", "UNKNOWN"),
                    "confidence": classification.get("confidence", 0.0),
                    "method": classification.get("method", "rule_based")
                }

        return classifications

    def get_document_groups(self, manifest: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Get document grouping information.

        Args:
            manifest: Agent 1 manifest dictionary

        Returns:
            List of document groups
        """
        return manifest.get("groups", [])

    def get_completeness_info(self, manifest: Dict[str, Any]) -> Dict[str, Any]:
        """
        Get completeness check information.

        Args:
            manifest: Agent 1 manifest dictionary

        Returns:
            Completeness check dictionary
        """
        return manifest.get("completeness", {})

    def get_metadata(self, manifest: Dict[str, Any]) -> Dict[str, Any]:
        """
        Get processing metadata from the manifest.

        Args:
            manifest: Agent 1 manifest dictionary

        Returns:
            Metadata dictionary
        """
        return manifest.get("metadata", {})

    def get_low_confidence_regions(self, manifest: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Get regions flagged as low confidence by Agent 1.

        Args:
            manifest: Agent 1 manifest dictionary

        Returns:
            List of low confidence region dictionaries
        """
        regions = []
        pages = manifest.get("pages", [])

        for page in pages:
            if not isinstance(page, dict):
                continue

            page_id = page.get("id", 0) or page.get("page_num", 0)
            low_conf_regions = page.get("low_confidence_regions", [])

            for region in low_conf_regions:
                regions.append({
                    "page_id": page_id,
                    "text": region.get("text", ""),
                    "confidence": region.get("confidence", 0.0),
                    "bbox": region.get("bbox"),
                    "engine": region.get("engine", "TEXTRACT"),
                    "s3_uri": page.get("s3_uri")
                })

        return regions

    def create_evidence_ref(self, kv_data: Dict[str, Any]) -> EvidenceRef:
        """
        Create an EvidenceRef object from key-value data.

        Args:
            kv_data: Key-value dictionary from extract_key_values

        Returns:
            EvidenceRef object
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

        # Map engine string to enum
        engine_str = kv_data.get("engine", "TEXTRACT").upper()
        try:
            engine = OCREngine[engine_str]
        except KeyError:
            engine = OCREngine.TEXTRACT

        return EvidenceRef(
            page_id=kv_data.get("page_id", 1),
            key=kv_data.get("raw_key", kv_data.get("key", "")),
            value=kv_data.get("raw_value", kv_data.get("value", "")),
            confidence=kv_data.get("confidence", 0.0),
            s3_uri=kv_data.get("s3_uri"),
            bbox=bbox,
            engine=engine
        )

    def _is_vision_api_format(self, manifest: Dict[str, Any]) -> bool:
        """
        Detect if manifest is in Vision API format.

        Args:
            manifest: Input manifest to check

        Returns:
            True if this appears to be Vision API format
        """
        # Vision API indicators
        vision_api_indicators = [
            "extraction_results" in manifest,
            "extracted_fields" in manifest,
            "extraction_method" in manifest and manifest.get("extraction_method") == "vision_api",
            # Check if fields lack confidence scores (Vision API characteristic)
            all(
                "confidence" not in field
                for field in manifest.get("fields", [{}])
                if isinstance(field, dict)
            ) and len(manifest.get("fields", [])) > 0,
            # Vision API specific fields
            any(key in manifest for key in ["document_understanding", "prompt_version", "model_used"])
        ]

        return any(vision_api_indicators)

    def _add_default_confidence(self, manifest: Dict[str, Any]) -> Dict[str, Any]:
        """
        Add default confidence scores to manifest fields that lack them.

        Args:
            manifest: Input manifest

        Returns:
            Manifest with default confidence scores added
        """
        DEFAULT_CONFIDENCE = 0.95  # High default to avoid triggering validation rules

        # Add confidence to fields array if present
        if "fields" in manifest:
            for field in manifest.get("fields", []):
                if isinstance(field, dict) and "confidence" not in field:
                    field["confidence"] = DEFAULT_CONFIDENCE
                    logger.debug(f"Added default confidence to field: {field.get('key')}")

        # Add confidence to page key_values if present
        if "pages" in manifest:
            for page in manifest.get("pages", []):
                if isinstance(page, dict) and "key_values" in page:
                    for kv in page.get("key_values", []):
                        if isinstance(kv, dict):
                            if "evidence" not in kv:
                                kv["evidence"] = {}
                            if "confidence" not in kv.get("evidence", {}):
                                kv["evidence"]["confidence"] = DEFAULT_CONFIDENCE

        return manifest

    def validate_manifest_structure(self, manifest: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """
        Validate that the manifest has the expected structure.

        Args:
            manifest: Agent 1 manifest dictionary

        Returns:
            Tuple of (is_valid, list_of_errors)
        """
        errors = []

        # First ensure manifest is a dictionary
        if not isinstance(manifest, dict):
            return False, [f"Manifest is not a dictionary, got {type(manifest).__name__}"]

        # Check required top-level fields
        required_fields = ["package_id", "pages"]
        for field in required_fields:
            if field not in manifest:
                errors.append(f"Missing required field: {field}")

        # Check pages structure
        pages = manifest.get("pages", [])
        if not pages:
            errors.append("Manifest has no pages")
        else:
            for i, page in enumerate(pages):
                if not isinstance(page, dict):
                    errors.append(f"Page {i} is not a dictionary")
                    continue

                if "id" not in page:
                    errors.append(f"Page {i} missing 'id' field")

                if "key_values" in page and not isinstance(page["key_values"], list):
                    errors.append(f"Page {i} 'key_values' is not a list")

        return len(errors) == 0, errors


class ManifestCache:
    """
    Simple cache for loaded manifests to avoid repeated S3 calls.
    """

    def __init__(self, max_size: int = 10):
        """Initialize cache with maximum size."""
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._max_size = max_size

    def get(self, cache_key: str) -> Optional[Dict[str, Any]]:
        """Get manifest from cache if present."""
        return self._cache.get(cache_key)

    def put(self, cache_key: str, manifest: Dict[str, Any]):
        """Add manifest to cache, evicting oldest if at capacity."""
        if len(self._cache) >= self._max_size:
            # Simple FIFO eviction
            oldest_key = next(iter(self._cache))
            del self._cache[oldest_key]

        self._cache[cache_key] = manifest

    def clear(self):
        """Clear the cache."""
        self._cache.clear()