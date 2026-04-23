"""
Field normalization engine for Agent 2A.

This module handles the mapping of extracted key-value pairs to canonical
field names, applying normalization rules, and building the standardized
data structure for downstream processing.
"""

import re
import logging
from typing import Dict, List, Any, Optional, Generator, Tuple
from pathlib import Path
import yaml
from datetime import datetime
import phonenumbers

from agent2a.models import (
    CanonicalI129, CanonicalEmployer, CanonicalBeneficiary,
    CanonicalPetition, CanonicalEducation, EvidenceRef,
    FieldMapping, VisaClassification
)
from agent2a.config import get_config

logger = logging.getLogger(__name__)


class FieldNormalizer:
    """
    Normalizes extracted fields to canonical schema.

    This class handles field mapping, value normalization, and
    construction of the canonical data structures.
    """

    def __init__(self, config=None, mapping_file: Optional[str] = None):
        """
        Initialize the FieldNormalizer.

        Args:
            config: Optional Agent2AConfig instance
            mapping_file: Optional path to custom mapping YAML file
        """
        self.config = config or get_config()
        self.mapping_file = mapping_file or self._get_default_mapping_file()
        self.mappings = self._load_mappings()
        self.synonym_map = self._build_synonym_map()

    def _get_default_mapping_file(self) -> str:
        """Get the default mapping file based on visa classification."""
        mapping_dir = Path(__file__).parent / "mappings"
        classification = self.config.DEFAULT_VISA_CLASSIFICATION.lower()
        mapping_file = mapping_dir / f"{classification}_fields.yaml"

        # Fall back to i129_fields.yaml if specific file doesn't exist
        if not mapping_file.exists():
            mapping_file = mapping_dir / "i129_fields.yaml"

        return str(mapping_file)

    def _load_mappings(self) -> Dict[str, FieldMapping]:
        """Load field mappings from YAML file."""
        mapping_path = Path(self.mapping_file)

        # If file doesn't exist, use default mappings
        if not mapping_path.exists():
            logger.warning(f"Mapping file not found: {mapping_path}, using default mappings")
            return self._get_default_mappings()

        try:
            with open(mapping_path, 'r') as f:
                yaml_data = yaml.safe_load(f) or {}

            mappings = {}
            for field_name, field_config in yaml_data.items():
                mappings[field_name] = FieldMapping(
                    canonical_name=field_name,
                    synonyms=field_config.get("synonyms", []),
                    regex=field_config.get("regex"),
                    required=field_config.get("required", False),
                    confidence_threshold=field_config.get("confidence_threshold", 0.9),
                    field_type=field_config.get("field_type", "text"),
                    max_length=field_config.get("max_length")
                )

            logger.info(f"Loaded {len(mappings)} field mappings from {mapping_path}")
            return mappings

        except Exception as e:
            logger.error(f"Failed to load mappings from {mapping_path}: {e}")
            return self._get_default_mappings()

    def _get_default_mappings(self) -> Dict[str, FieldMapping]:
        """Get default field mappings for I-129."""
        return {
            # Employer fields
            "employer.legal_name": FieldMapping(
                canonical_name="employer.legal_name",
                synonyms=["legal name", "company legal name", "employer name", "legal_name", "organization name"],
                required=True,
                confidence_threshold=0.85
            ),
            "employer.dba_name": FieldMapping(
                canonical_name="employer.dba_name",
                synonyms=["dba", "doing business as", "trade name", "dba_name"],
                required=False
            ),
            "employer.fein": FieldMapping(
                canonical_name="employer.fein",
                synonyms=["fein", "ein", "employer identification number", "federal ein", "tax id"],
                regex=r"^(\d{2}-?\d{7}|[\d\*]{2,}.*[\d\*]+)$",
                required=True,
                confidence_threshold=0.85
            ),
            "employer.address": FieldMapping(
                canonical_name="employer.address",
                synonyms=["employer street", "company address"],
                required=False
            ),
            "employer.address_line1": FieldMapping(
                canonical_name="employer.address_line1",
                synonyms=["address", "street address", "address line 1", "employer address"],
                required=True
            ),
            "employer.city": FieldMapping(
                canonical_name="employer.city",
                synonyms=["city", "employer city"],
                required=True
            ),
            "employer.state": FieldMapping(
                canonical_name="employer.state",
                synonyms=["state", "employer state", "state/province"],
                regex=r"^[A-Z]{2}$",
                required=True
            ),
            "employer.zip_code": FieldMapping(
                canonical_name="employer.zip_code",
                synonyms=["zip", "zip code", "postal code", "employer zip"],
                regex=r"^\d{5}(-\d{4})?$",
                required=True
            ),
            "employer.phone": FieldMapping(
                canonical_name="employer.phone",
                synonyms=["phone", "phone number", "employer phone", "telephone"],
                regex=r"^[\d\s\-\(\)\+\.]+$"
            ),

            # Beneficiary fields
            "beneficiary.first_name": FieldMapping(
                canonical_name="beneficiary.first_name",
                synonyms=["first name", "given name", "beneficiary first name"],
                required=True,
                confidence_threshold=0.9
            ),
            "beneficiary.last_name": FieldMapping(
                canonical_name="beneficiary.last_name",
                synonyms=["last name", "family name", "surname", "beneficiary last name"],
                required=True,
                confidence_threshold=0.9
            ),
            "beneficiary.middle_name": FieldMapping(
                canonical_name="beneficiary.middle_name",
                synonyms=["middle name", "middle initial", "beneficiary middle name"],
                required=False
            ),
            "beneficiary.full_name": FieldMapping(
                canonical_name="beneficiary.full_name",
                synonyms=["full name", "beneficiary name", "employee name", "name"],
                required=True,
                confidence_threshold=0.9
            ),
            "beneficiary.date_of_birth": FieldMapping(
                canonical_name="beneficiary.date_of_birth",
                synonyms=["date of birth", "dob", "birth date", "birthdate"],
                regex=r"^(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})$",
                field_type="date",
                required=True,
                confidence_threshold=0.85
            ),
            "beneficiary.country_of_birth": FieldMapping(
                canonical_name="beneficiary.country_of_birth",
                synonyms=["country of birth", "birth country", "place of birth"],
                required=True
            ),
            "beneficiary.country_of_citizenship": FieldMapping(
                canonical_name="beneficiary.country_of_citizenship",
                synonyms=["country of citizenship", "citizenship", "nationality"],
                required=True
            ),
            "beneficiary.passport_number": FieldMapping(
                canonical_name="beneficiary.passport_number",
                synonyms=["passport number", "passport no", "passport #"],
                regex=r"^[A-Z0-9]{6,12}$",
                confidence_threshold=0.85
            ),
            "beneficiary.i94_number": FieldMapping(
                canonical_name="beneficiary.i94_number",
                synonyms=["i94 number", "i-94 number", "i94#", "arrival number"],
                regex=r"^\d{11}$"
            ),

            # Petition fields
            "petition.job_title": FieldMapping(
                canonical_name="petition.job_title",
                synonyms=["job title", "position", "occupation", "position title"],
                required=True
            ),
            "petition.soc_code": FieldMapping(
                canonical_name="petition.soc_code",
                synonyms=["soc code", "occ code", "occupation code"],
                regex=r"^\d{2}-\d{4}$"
            ),
            "petition.wage_level": FieldMapping(
                canonical_name="petition.wage_level",
                synonyms=["wage level", "prevailing wage level", "pw level"],
                regex=r"^(I|II|III|IV|1|2|3|4)$"
            ),
            "petition.start_date": FieldMapping(
                canonical_name="petition.start_date",
                synonyms=["start date", "employment start date", "begin date", "from"],
                field_type="date",
                required=True
            ),
            "petition.end_date": FieldMapping(
                canonical_name="petition.end_date",
                synonyms=["end date", "employment end date", "expiration date", "to"],
                field_type="date",
                required=True
            ),
            "petition.lca_number": FieldMapping(
                canonical_name="petition.lca_number",
                synonyms=["lca number", "lca case number", "eta case number", "lca_or_eta_case_number"],
                regex=r"^[A-Z]-\d{3,5}-\d{4,6}(-\d{4,7})?$"
            ),
            "petition.worksite_address": FieldMapping(
                canonical_name="petition.worksite_address",
                synonyms=["worksite address", "work location"],
                required=False
            ),
            "petition.worksite_city": FieldMapping(
                canonical_name="petition.worksite_city",
                synonyms=["worksite city"],
                required=False
            ),
            "petition.worksite_state": FieldMapping(
                canonical_name="petition.worksite_state",
                synonyms=["worksite state"],
                regex=r"^[A-Z]{2}$",
                required=False
            ),
            "petition.worksite_zip": FieldMapping(
                canonical_name="petition.worksite_zip",
                synonyms=["worksite zip", "worksite postal code"],
                regex=r"^\d{5}(-\d{4})?$",
                required=False
            ),
            "petition.actual_wage": FieldMapping(
                canonical_name="petition.actual_wage",
                synonyms=["actual wage", "offered wage", "salary", "annual wage"],
                field_type="number",
                required=False
            ),
            "petition.prevailing_wage": FieldMapping(
                canonical_name="petition.prevailing_wage",
                synonyms=["prevailing wage", "pw"],
                field_type="number",
                required=False
            ),
            "petition.classification": FieldMapping(
                canonical_name="petition.classification",
                synonyms=["visa classification", "classification symbol"],
                required=True
            ),
            "petition.basis_for_classification": FieldMapping(
                canonical_name="petition.basis_for_classification",
                synonyms=["basis for classification"],
                required=False
            ),
            "petition.requested_action": FieldMapping(
                canonical_name="petition.requested_action",
                synonyms=["requested action"],
                required=False
            ),
            "petition.receipt_number": FieldMapping(
                canonical_name="petition.receipt_number",
                synonyms=["receipt number", "case number"],
                required=False
            ),
            "petition.full_time": FieldMapping(
                canonical_name="petition.full_time",
                synonyms=["full time", "full time position"],
                field_type="boolean",
                required=False
            ),
            "beneficiary.current_status": FieldMapping(
                canonical_name="beneficiary.current_status",
                synonyms=["current status", "immigration status"],
                required=False
            ),
            "beneficiary.status_expiration": FieldMapping(
                canonical_name="beneficiary.status_expiration",
                synonyms=["status expiration", "i94 expiration"],
                field_type="date",
                required=False
            ),
            "signatory.name": FieldMapping(
                canonical_name="signatory.name",
                synonyms=["signatory name", "authorized signatory"],
                required=False
            ),
            "signatory.title": FieldMapping(
                canonical_name="signatory.title",
                synonyms=["signatory title"],
                required=False
            ),
            "signatory.date": FieldMapping(
                canonical_name="signatory.date",
                synonyms=["signature date"],
                field_type="date",
                required=False
            ),
            # Additional employer fields
            "employer.type_of_business": FieldMapping(
                canonical_name="employer.type_of_business",
                synonyms=["type of business", "business type"],
                required=False
            ),
            "employer.year_established": FieldMapping(
                canonical_name="employer.year_established",
                synonyms=["year established", "established year"],
                required=False
            ),
            "employer.number_of_employees": FieldMapping(
                canonical_name="employer.number_of_employees",
                synonyms=["number of employees", "employee count"],
                required=False
            ),
            "employer.gross_annual_income": FieldMapping(
                canonical_name="employer.gross_annual_income",
                synonyms=["gross annual income", "gross income"],
                required=False
            ),
            "employer.net_annual_income": FieldMapping(
                canonical_name="employer.net_annual_income",
                synonyms=["net annual income", "net income"],
                required=False
            ),
            "employer.h1b_dependent": FieldMapping(
                canonical_name="employer.h1b_dependent",
                synonyms=["h1b dependent", "is h1b dependent"],
                required=False
            ),
            "employer.willful_violator": FieldMapping(
                canonical_name="employer.willful_violator",
                synonyms=["willful violator", "is willful violator"],
                required=False
            ),
            # Additional beneficiary fields
            "beneficiary.us_address": FieldMapping(
                canonical_name="beneficiary.us_address",
                synonyms=["us address", "current address"],
                required=False
            ),
            "beneficiary.us_city": FieldMapping(
                canonical_name="beneficiary.us_city",
                synonyms=["us city", "current city"],
                required=False
            ),
            "beneficiary.us_state": FieldMapping(
                canonical_name="beneficiary.us_state",
                synonyms=["us state", "current state"],
                regex=r"^[A-Z]{2}$",
                required=False
            ),
            "beneficiary.us_zip": FieldMapping(
                canonical_name="beneficiary.us_zip",
                synonyms=["us zip", "current zip"],
                regex=r"^\d{5}(-\d{4})?$",
                required=False
            ),
            "beneficiary.education_level": FieldMapping(
                canonical_name="beneficiary.education_level",
                synonyms=["education level", "highest education"],
                required=False
            ),
            "beneficiary.field_of_study": FieldMapping(
                canonical_name="beneficiary.field_of_study",
                synonyms=["field of study", "major"],
                required=False
            ),
            # Additional petition fields
            "petition.hours_per_week": FieldMapping(
                canonical_name="petition.hours_per_week",
                synonyms=["hours per week", "weekly hours"],
                required=False
            ),
            "petition.h1b_registration_number": FieldMapping(
                canonical_name="petition.h1b_registration_number",
                synonyms=["h1b registration number", "registration number"],
                required=False
            ),
            "petition.job_duties": FieldMapping(
                canonical_name="petition.job_duties",
                synonyms=["job duties", "duties description"],
                required=False
            ),
            "petition.dot_code": FieldMapping(
                canonical_name="petition.dot_code",
                synonyms=["dot code", "occupation code"],
                required=False
            ),
            "petition.naics_code": FieldMapping(
                canonical_name="petition.naics_code",
                synonyms=["naics code", "industry code"],
                required=False
            ),
            "petition.cap_type": FieldMapping(
                canonical_name="petition.cap_type",
                synonyms=["cap type", "h1b cap type"],
                required=False
            ),
            "petition.cap_exemption_reason": FieldMapping(
                canonical_name="petition.cap_exemption_reason",
                synonyms=["cap exemption reason", "exemption reason"],
                required=False
            )
        }

    def _build_synonym_map(self) -> Dict[str, str]:
        """Build a reverse map from synonyms to canonical field names."""
        synonym_map = {}
        for field_name, mapping in self.mappings.items():
            # Add the canonical field name itself as a direct match
            synonym_map[field_name.lower()] = field_name

            for synonym in mapping.synonyms:
                synonym_lower = synonym.lower().strip()
                if synonym_lower not in synonym_map:
                    synonym_map[synonym_lower] = field_name
        return synonym_map

    def normalize_to_canonical(
        self,
        package_id: str,
        key_values: List[Dict[str, Any]],
        manifest_uri: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Tuple[CanonicalI129, Dict[str, EvidenceRef]]:
        """
        Normalize extracted key-values to canonical I-129 structure.

        Args:
            package_id: Unique package identifier
            key_values: List of key-value dictionaries from loader
            manifest_uri: S3 URI of source manifest
            metadata: Optional metadata from Agent 1

        Returns:
            Tuple of (CanonicalI129 object, evidence_map)
        """
        # Initialize canonical structure
        canonical = CanonicalI129(
            package_id=package_id,
            source_manifest_uri=manifest_uri,
            total_pages=1,  # Will be updated from manifest if available
            extracted_fields=0,  # Will be updated after normalization
            normalized_fields=0  # Will be updated after normalization
        )

        # Track which fields have been filled
        filled_fields = set()
        evidence_map = {}

        # Process each key-value pair
        for kv in key_values:
            key = kv.get("key", "").lower().strip()
            value = kv.get("value", "").strip()

            if not key or not value:
                continue

            # Find canonical field name
            canonical_field = self._map_to_canonical(key)
            if not canonical_field:
                continue

            # Skip if already filled (first match wins)
            if canonical_field in filled_fields:
                continue

            # Normalize the value
            normalized_value = self._normalize_value(value, canonical_field)
            if not normalized_value:
                continue

            # Set the field value
            if self._set_canonical_field(canonical, canonical_field, normalized_value):
                filled_fields.add(canonical_field)
                evidence_map[canonical_field] = EvidenceRef(
                    page_id=kv.get("page_id", 1),
                    key=kv.get("raw_key", key),
                    value=kv.get("raw_value", value),
                    confidence=kv.get("confidence", 0.0),
                    s3_uri=kv.get("s3_uri"),
                    bbox=kv.get("bbox")
                )

        # Post-process to fill derived fields
        self._post_process_canonical(canonical)

        # Apply metadata if provided
        if metadata:
            classification = metadata.get("classification", self.config.DEFAULT_VISA_CLASSIFICATION)
            try:
                canonical.classification = VisaClassification[classification.upper()]
            except KeyError:
                canonical.classification = VisaClassification[self.config.DEFAULT_VISA_CLASSIFICATION]

        # Update counts
        canonical.extracted_fields = len(key_values)
        canonical.normalized_fields = len(filled_fields)

        return canonical, evidence_map

    def _map_to_canonical(self, key: str) -> Optional[str]:
        """Map an extracted key to its canonical field name."""
        key_lower = key.lower().strip()

        # Direct match
        if key_lower in self.synonym_map:
            return self.synonym_map[key_lower]

        # Fuzzy matching for common variations
        key_normalized = re.sub(r'[^a-z0-9\s]', ' ', key_lower)
        key_normalized = ' '.join(key_normalized.split())

        if key_normalized in self.synonym_map:
            return self.synonym_map[key_normalized]

        # Try partial matches for compound keys
        for synonym, canonical in self.synonym_map.items():
            if synonym in key_lower or key_lower in synonym:
                return canonical

        return None

    def _normalize_value(self, value: str, field_name: str) -> Optional[str]:
        """
        Normalize a field value based on its type.

        Args:
            value: Raw value string
            field_name: Canonical field name

        Returns:
            Normalized value or None if invalid
        """
        if not value:
            return None

        mapping = self.mappings.get(field_name)
        if not mapping:
            return value

        # Apply max length constraint
        if mapping.max_length and len(value) > mapping.max_length:
            value = value[:mapping.max_length]

        # Normalize by field type
        if mapping.field_type == "date":
            return self._normalize_date(value)
        elif mapping.field_type == "number":
            return self._normalize_number(value)
        elif mapping.field_type == "boolean":
            return self._normalize_boolean(value)
        else:
            return self._normalize_text(value, field_name)

    def _normalize_date(self, value: str) -> Optional[str]:
        """Normalize date to YYYY-MM-DD format."""
        # Remove extra whitespace
        value = value.strip()

        # Common date formats
        date_formats = [
            "%Y-%m-%d",     # 2024-03-15
            "%m/%d/%Y",     # 03/15/2024
            "%m-%d-%Y",     # 03-15-2024
            "%d/%m/%Y",     # 15/03/2024
            "%d-%m-%Y",     # 15-03-2024
            "%b %d, %Y",    # Mar 15, 2024
            "%B %d, %Y",    # March 15, 2024
            "%d %b %Y",     # 15 Mar 2024
            "%d %B %Y",     # 15 March 2024
        ]

        for fmt in date_formats:
            try:
                dt = datetime.strptime(value, fmt)
                return dt.strftime("%Y-%m-%d")
            except ValueError:
                continue

        # Try to handle numeric dates (e.g., "20240315")
        if re.match(r"^\d{8}$", value):
            try:
                dt = datetime.strptime(value, "%Y%m%d")
                return dt.strftime("%Y-%m-%d")
            except ValueError:
                pass

        logger.warning(f"Could not normalize date value: {value}")
        return None

    def _normalize_number(self, value: str) -> Optional[str]:
        """Normalize numeric values."""
        # Remove common formatting
        value = re.sub(r'[,$\s]', '', value)

        try:
            # Try to parse as float
            num = float(value)
            # Return as integer string if whole number
            if num.is_integer():
                return str(int(num))
            else:
                return str(num)
        except ValueError:
            return None

    def _normalize_boolean(self, value: str) -> Optional[str]:
        """Normalize boolean values."""
        value_lower = value.lower().strip()

        true_values = {"yes", "y", "true", "t", "1", "x", "checked"}
        false_values = {"no", "n", "false", "f", "0", "", "unchecked"}

        if value_lower in true_values:
            return "true"
        elif value_lower in false_values:
            return "false"
        else:
            return None

    def _normalize_text(self, value: str, field_name: str) -> str:
        """Normalize text values based on field-specific rules."""
        # General text normalization
        value = value.strip()
        value = re.sub(r'\s+', ' ', value)  # Normalize whitespace

        # Field-specific normalization
        if "phone" in field_name:
            return self._normalize_phone(value)
        elif "email" in field_name:
            return self._normalize_email(value)
        elif "fein" in field_name or "ein" in field_name:
            return self._normalize_ein(value)
        elif "state" in field_name:
            return self._normalize_state(value)
        elif "zip" in field_name:
            return self._normalize_zip(value)
        elif "name" in field_name:
            return self._normalize_name(value)

        return value

    def _normalize_phone(self, value: str) -> Optional[str]:
        """Normalize phone numbers to standard format."""
        # Remove all non-numeric characters except + for international
        cleaned = re.sub(r'[^\d+]', '', value)

        # Try to parse as US number
        if len(cleaned) == 10:
            return f"{cleaned[:3]}-{cleaned[3:6]}-{cleaned[6:]}"
        elif len(cleaned) == 11 and cleaned[0] == '1':
            return f"{cleaned[1:4]}-{cleaned[4:7]}-{cleaned[7:]}"

        # Try international format
        try:
            parsed = phonenumbers.parse(value, "US")
            if phonenumbers.is_valid_number(parsed):
                return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
        except:
            pass

        # Return cleaned version if can't normalize
        return cleaned if cleaned else None

    def _normalize_email(self, value: str) -> Optional[str]:
        """Normalize email addresses."""
        value = value.lower().strip()

        # Basic email validation
        email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if re.match(email_pattern, value):
            return value

        return None

    def _normalize_ein(self, value: str) -> Optional[str]:
        """Normalize EIN/FEIN to XX-XXXXXXX format or accept masked values."""
        # Check if this is a masked/partial FEIN (contains * or similar masking chars)
        if '*' in value or 'x' in value.lower() or '•' in value:
            # Return the value as-is for masked FEINs - they're still valid
            return value.strip()

        # Remove all non-numeric characters
        cleaned = re.sub(r'\D', '', value)

        if len(cleaned) == 9:
            return f"{cleaned[:2]}-{cleaned[2:]}"

        # Accept partial FEIN if it looks reasonable (at least first 2 digits)
        if len(cleaned) >= 2:
            return value.strip()

        return None

    def _normalize_state(self, value: str) -> Optional[str]:
        """Normalize state codes to 2-letter abbreviations."""
        value = value.upper().strip()

        # Already in correct format
        if re.match(r'^[A-Z]{2}$', value):
            return value

        # State name to abbreviation mapping (partial list)
        state_map = {
            "CALIFORNIA": "CA", "TEXAS": "TX", "NEW YORK": "NY",
            "FLORIDA": "FL", "ILLINOIS": "IL", "PENNSYLVANIA": "PA",
            "OHIO": "OH", "GEORGIA": "GA", "NORTH CAROLINA": "NC",
            "MICHIGAN": "MI", "NEW JERSEY": "NJ", "VIRGINIA": "VA",
            "WASHINGTON": "WA", "ARIZONA": "AZ", "MASSACHUSETTS": "MA",
            "TENNESSEE": "TN", "INDIANA": "IN", "MISSOURI": "MO",
            "MARYLAND": "MD", "WISCONSIN": "WI", "COLORADO": "CO",
            "MINNESOTA": "MN", "SOUTH CAROLINA": "SC", "ALABAMA": "AL"
        }

        if value in state_map:
            return state_map[value]

        return value if len(value) == 2 else None

    def _normalize_zip(self, value: str) -> Optional[str]:
        """Normalize ZIP codes."""
        # Remove all non-numeric characters
        cleaned = re.sub(r'\D', '', value)

        if len(cleaned) == 5:
            return cleaned
        elif len(cleaned) == 9:
            return f"{cleaned[:5]}-{cleaned[5:]}"

        return None

    def _normalize_name(self, value: str) -> str:
        """Normalize person names."""
        # Title case
        value = value.title()

        # Fix common issues
        value = re.sub(r'\s+', ' ', value)  # Multiple spaces
        value = re.sub(r'^(Mr|Ms|Mrs|Dr|Prof)\.?\s+', '', value)  # Remove titles

        return value.strip()

    def _set_canonical_field(self, canonical: CanonicalI129, field_path: str, value: str) -> bool:
        """
        Set a field value in the canonical structure.

        Args:
            canonical: CanonicalI129 object
            field_path: Dot-separated field path (e.g., "employer.legal_name")
            value: Normalized value to set

        Returns:
            True if field was set successfully
        """
        try:
            parts = field_path.split('.')

            # Navigate to the correct nested object
            if len(parts) == 2:
                section, field = parts

                # Convert numeric fields to float
                if field in ['actual_wage', 'prevailing_wage']:
                    try:
                        value = float(value.replace(',', '').replace('$', ''))
                    except (ValueError, AttributeError):
                        logger.warning(f"Could not convert {field} value to float: {value}")
                        return False

                if section == "employer":
                    setattr(canonical.employer, field, value)
                elif section == "beneficiary":
                    # Map status_expiration to status_expiry
                    if field == "status_expiration":
                        field = "status_expiry"
                    setattr(canonical.beneficiary, field, value)
                elif section == "petition":
                    setattr(canonical.petition, field, value)
                elif section == "education":
                    if canonical.education is None:
                        canonical.education = CanonicalEducation()
                    setattr(canonical.education, field, value)
                elif section == "signatory":
                    # Map signatory.name to employer.signatory_name
                    setattr(canonical.employer, f"signatory_{field}", value)
                else:
                    return False

                return True

            return False

        except AttributeError as e:
            logger.warning(f"Failed to set field {field_path}: {e}")
            return False

    def _post_process_canonical(self, canonical: CanonicalI129):
        """
        Post-process canonical data to fill derived fields.

        Args:
            canonical: CanonicalI129 object to post-process
        """
        # Build full name from parts if not already set
        if not canonical.beneficiary.full_name:
            name_parts = []
            if canonical.beneficiary.first_name:
                name_parts.append(canonical.beneficiary.first_name)
            if canonical.beneficiary.middle_name:
                name_parts.append(canonical.beneficiary.middle_name)
            if canonical.beneficiary.last_name:
                name_parts.append(canonical.beneficiary.last_name)

            if name_parts:
                canonical.beneficiary.full_name = " ".join(name_parts)

        # Set default country if not specified
        if not canonical.employer.country:
            canonical.employer.country = "USA"

        # Ensure dates are in correct format
        if canonical.beneficiary.date_of_birth:
            canonical.beneficiary.date_of_birth = self._normalize_date(
                canonical.beneficiary.date_of_birth
            )

        if canonical.petition.start_date:
            canonical.petition.start_date = self._normalize_date(
                canonical.petition.start_date
            )

        if canonical.petition.end_date:
            canonical.petition.end_date = self._normalize_date(
                canonical.petition.end_date
            )