"""
Vision API loader for I-129 H1B petition format.
Handles the exact nested JSON structure from Vision API.
"""

import json
import logging
from typing import Dict, List, Any, Optional, Generator, Tuple
from pathlib import Path
import boto3
from botocore.exceptions import ClientError

from agent2a.models import EvidenceRef, BoundingBox
from agent2a.config_vision_only import get_config

logger = logging.getLogger(__name__)


class VisionI129Loader:
    """
    Loads and processes Vision API I-129 H1B petition extractions.
    Handles the specific nested JSON structure provided by Vision API.
    """

    def __init__(self, config=None):
        """Initialize the Vision I-129 loader."""
        self.config = config or get_config()
        self.s3_client = boto3.client('s3', region_name=self.config.AWS_REGION)

    def load_manifest_from_s3(self, bucket: str, key: str) -> Dict[str, Any]:
        """Load Vision API extraction from S3."""
        try:
            logger.info(f"Loading Vision API I-129 extraction from s3://{bucket}/{key}")
            response = self.s3_client.get_object(Bucket=bucket, Key=key)
            content = response['Body'].read()

            manifest = json.loads(content)

            # Handle double-encoded JSON
            if isinstance(manifest, str):
                logger.warning("Extraction appears to be double-encoded JSON, decoding again")
                manifest = json.loads(manifest)

            if not isinstance(manifest, dict):
                raise ValueError(f"Expected extraction to be a dictionary, got {type(manifest).__name__}")

            logger.info(f"Successfully loaded Vision API I-129 extraction")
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
        """Load Vision API extraction from local filesystem."""
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Extraction file not found: {file_path}")

        with open(path, 'r') as f:
            return json.load(f)

    def extract_key_values(self, manifest: Dict[str, Any]) -> Generator[Dict[str, Any], None, None]:
        """
        Extract and flatten all key-value pairs from the Vision API I-129 structure.
        Maps nested fields to Agent2A's expected format.

        Yields:
            Dictionary containing mapped field data for Agent2A
        """
        # Check if the structure is wrapped
        if "i129_h1b_petition" in manifest:
            petition = manifest["i129_h1b_petition"]
        else:
            petition = manifest

        # Extract and map petitioner (employer) information
        if "petitioner_information" in petition:
            petitioner = petition["petitioner_information"]

            # Company information
            if "company_information" in petitioner:
                company = petitioner["company_information"]

                # Map company name
                if company.get("company_name"):
                    yield self._create_field("employer.legal_name", company["company_name"], 1)

                # Map FEIN
                if company.get("fein"):
                    yield self._create_field("employer.fein", company["fein"], 1)

                # Additional employer fields
                if company.get("type_of_business"):
                    yield self._create_field("employer.type_of_business", company["type_of_business"], 1)

                if company.get("year_established"):
                    yield self._create_field("employer.year_established", company["year_established"], 1)

                if company.get("number_of_employees_in_us"):
                    yield self._create_field("employer.number_of_employees", company["number_of_employees_in_us"], 1)

                if company.get("gross_annual_income"):
                    yield self._create_field("employer.gross_annual_income", company["gross_annual_income"], 1)

                if company.get("net_annual_income"):
                    yield self._create_field("employer.net_annual_income", company["net_annual_income"], 1)

            # Mailing address
            if "mailing_address" in petitioner:
                addr = petitioner["mailing_address"]

                if addr.get("street"):
                    yield self._create_field("employer.address_line1", addr["street"], 1)

                if addr.get("city"):
                    yield self._create_field("employer.city", addr["city"], 1)

                if addr.get("state"):
                    yield self._create_field("employer.state", addr["state"], 1)

                if addr.get("zip_code"):
                    yield self._create_field("employer.zip_code", addr["zip_code"], 1)

                if addr.get("country"):
                    yield self._create_field("employer.country", addr["country"], 1)

            # Contact information
            if "contact_information" in petitioner:
                contact = petitioner["contact_information"]

                if contact.get("daytime_phone"):
                    yield self._create_field("employer.phone", contact["daytime_phone"], 1)

                if contact.get("email"):
                    yield self._create_field("employer.email", contact["email"], 1)

        # Extract petition information
        if "petition_information" in petition:
            pet_info = petition["petition_information"]

            if pet_info.get("requested_classification_symbol"):
                yield self._create_field("petition.classification", pet_info["requested_classification_symbol"], 2)

            if pet_info.get("basis_for_classification"):
                yield self._create_field("petition.basis_for_classification", pet_info["basis_for_classification"], 2)

            if pet_info.get("requested_action"):
                yield self._create_field("petition.requested_action", pet_info["requested_action"], 2)

            if pet_info.get("most_recent_receipt_number"):
                yield self._create_field("petition.receipt_number", pet_info["most_recent_receipt_number"], 2)

        # Extract beneficiary information
        if "beneficiary_information" in petition:
            beneficiary = petition["beneficiary_information"]

            # Full name
            if "full_name" in beneficiary:
                name = beneficiary["full_name"]

                if name.get("given_name"):
                    yield self._create_field("beneficiary.first_name", name["given_name"], 3)

                if name.get("family_name"):
                    yield self._create_field("beneficiary.last_name", name["family_name"], 3)

                if name.get("middle_name"):
                    yield self._create_field("beneficiary.middle_name", name["middle_name"], 3)

                # Combine for full name
                full_name_parts = []
                if name.get("given_name"):
                    full_name_parts.append(name["given_name"])
                if name.get("middle_name"):
                    full_name_parts.append(name["middle_name"])
                if name.get("family_name"):
                    full_name_parts.append(name["family_name"])

                if full_name_parts:
                    full_name = " ".join(full_name_parts)
                    yield self._create_field("beneficiary.full_name", full_name, 3)

            # Other beneficiary fields
            if beneficiary.get("date_of_birth"):
                yield self._create_field("beneficiary.date_of_birth", beneficiary["date_of_birth"], 3)

            if beneficiary.get("country_of_birth"):
                yield self._create_field("beneficiary.country_of_birth", beneficiary["country_of_birth"], 3)

            if beneficiary.get("country_of_citizenship"):
                yield self._create_field("beneficiary.country_of_citizenship", beneficiary["country_of_citizenship"], 3)

            if beneficiary.get("alien_number"):
                yield self._create_field("beneficiary.alien_number", beneficiary["alien_number"], 3)

            if beneficiary.get("ssn"):
                yield self._create_field("beneficiary.ssn", beneficiary["ssn"], 3)

            # Passport information
            if "passport" in beneficiary:
                passport = beneficiary["passport"]

                if passport.get("number"):
                    yield self._create_field("beneficiary.passport_number", passport["number"], 3)

                if passport.get("country_of_issuance"):
                    yield self._create_field("beneficiary.passport_country", passport["country_of_issuance"], 3)

                if passport.get("date_expires"):
                    yield self._create_field("beneficiary.passport_expiry", passport["date_expires"], 3)

            # Immigration status
            if beneficiary.get("current_nonimmigrant_status"):
                yield self._create_field("beneficiary.current_status", beneficiary["current_nonimmigrant_status"], 3)

            if beneficiary.get("status_expiration_date"):
                yield self._create_field("beneficiary.status_expiration", beneficiary["status_expiration_date"], 3)

            if beneficiary.get("i94_number"):
                yield self._create_field("beneficiary.i94_number", beneficiary["i94_number"], 3)

            # Current US address
            if "current_us_address" in beneficiary:
                addr = beneficiary["current_us_address"]

                if addr.get("street"):
                    yield self._create_field("beneficiary.us_address", addr["street"], 3)

                if addr.get("city"):
                    yield self._create_field("beneficiary.us_city", addr["city"], 3)

                if addr.get("state"):
                    yield self._create_field("beneficiary.us_state", addr["state"], 3)

                if addr.get("zip_code"):
                    yield self._create_field("beneficiary.us_zip", addr["zip_code"], 3)

        # Extract employment information
        if "employment_information" in petition:
            employment = petition["employment_information"]

            if employment.get("job_title"):
                yield self._create_field("petition.job_title", employment["job_title"], 4)

            if employment.get("lca_or_ETA_case_number"):
                yield self._create_field("petition.lca_number", employment["lca_or_ETA_case_number"], 4)

            # Employment dates
            if "employment_dates" in employment:
                dates = employment["employment_dates"]

                if dates.get("from"):
                    yield self._create_field("petition.start_date", dates["from"], 4)

                if dates.get("to"):
                    yield self._create_field("petition.end_date", dates["to"], 4)

            # Wages - map to actual_wage (the offered wage for this position)
            if "wages" in employment:
                wages = employment["wages"]

                if wages.get("amount"):
                    amount = wages["amount"]
                    frequency = wages.get("frequency", "").lower()

                    if amount:
                        # Convert to annual amount for actual_wage
                        if frequency and frequency != "year":
                            annual_amount = self._convert_to_annual(amount, frequency)
                            if annual_amount:
                                yield self._create_field("petition.actual_wage", str(annual_amount), 4)
                        else:
                            # Already annual or no frequency specified
                            yield self._create_field("petition.actual_wage", amount, 4)

            if employment.get("full_time_position"):
                yield self._create_field("petition.full_time", employment["full_time_position"], 4)

            if employment.get("hours_per_week"):
                yield self._create_field("petition.hours_per_week", employment["hours_per_week"], 4)

            # Worksite addresses
            if "worksite_addresses" in employment and employment["worksite_addresses"]:
                for i, worksite in enumerate(employment["worksite_addresses"]):
                    # Use canonical field names for first worksite
                    if i == 0:
                        if worksite.get("street"):
                            yield self._create_field("petition.worksite_address", worksite["street"], 4)
                        if worksite.get("city"):
                            yield self._create_field("petition.worksite_city", worksite["city"], 4)
                        if worksite.get("state"):
                            yield self._create_field("petition.worksite_state", worksite["state"], 4)
                        if worksite.get("zip_code"):
                            yield self._create_field("petition.worksite_zip", worksite["zip_code"], 4)

        # Extract H1B specific details
        if "h1b_classification_details" in petition:
            h1b = petition["h1b_classification_details"]

            if h1b.get("confirmation_number_h1b_registration"):
                yield self._create_field("petition.h1b_registration_number", h1b["confirmation_number_h1b_registration"], 5)

            if h1b.get("proposed_duties_description"):
                yield self._create_field("petition.job_duties", h1b["proposed_duties_description"], 5)

        # Extract H1B fee and dependency information
        if "h1b_fee_and_dependency_information" in petition:
            fee_info = petition["h1b_fee_and_dependency_information"]

            if fee_info.get("petitioner_is_h1b_dependent"):
                yield self._create_field("employer.h1b_dependent", fee_info["petitioner_is_h1b_dependent"], 6)

            if fee_info.get("petitioner_is_willful_violator"):
                yield self._create_field("employer.willful_violator", fee_info["petitioner_is_willful_violator"], 6)

            if fee_info.get("rate_of_pay_per_year"):
                yield self._create_field("petition.prevailing_wage", fee_info["rate_of_pay_per_year"], 6)

            if fee_info.get("dot_code"):
                yield self._create_field("petition.dot_code", fee_info["dot_code"], 6)

            if fee_info.get("naics_code"):
                yield self._create_field("petition.naics_code", fee_info["naics_code"], 6)

            if fee_info.get("beneficiary_highest_education_level"):
                yield self._create_field("beneficiary.education_level", fee_info["beneficiary_highest_education_level"], 6)

            if fee_info.get("field_of_study"):
                yield self._create_field("beneficiary.field_of_study", fee_info["field_of_study"], 6)

        # Extract numerical cap information
        if "numerical_cap_information" in petition:
            cap_info = petition["numerical_cap_information"]

            if cap_info.get("cap_type"):
                yield self._create_field("petition.cap_type", cap_info["cap_type"], 7)

            if cap_info.get("reason_for_cap_exemption"):
                yield self._create_field("petition.cap_exemption_reason", cap_info["reason_for_cap_exemption"], 7)

        # Extract signatory information
        if "signatory_information" in petition:
            signatory = petition["signatory_information"]

            if signatory.get("authorized_signatory_name"):
                yield self._create_field("signatory.name", signatory["authorized_signatory_name"], 8)

            if signatory.get("title"):
                yield self._create_field("signatory.title", signatory["title"], 8)

            if signatory.get("signature_date"):
                yield self._create_field("signatory.date", signatory["signature_date"], 8)

        # Extract preparer information if applicable
        if "preparer_information" in petition:
            preparer = petition["preparer_information"]

            if preparer.get("preparer_name"):
                yield self._create_field("preparer.name", preparer["preparer_name"], 9)

            if preparer.get("preparer_business_name"):
                yield self._create_field("preparer.business_name", preparer["preparer_business_name"], 9)

    def _create_field(self, key: str, value: str, page: int = 1) -> Dict[str, Any]:
        """Create a field dictionary in Agent2A format."""
        # Only return fields with actual values (not empty strings)
        if value and str(value).strip():
            return {
                "page_id": page,
                "key": key,
                "value": str(value).strip(),
                "s3_uri": None,
                "bbox": None,
                "engine": "VISION_API",
                "raw_key": key,
                "raw_value": str(value).strip()
            }
        return None

    def _convert_to_annual(self, amount: str, frequency: str) -> Optional[int]:
        """Convert wage amount to annual based on frequency."""
        try:
            # Remove currency symbols and commas
            clean_amount = amount.replace("$", "").replace(",", "").strip()
            base_amount = float(clean_amount)

            frequency_lower = frequency.lower()

            if "hour" in frequency_lower:
                # Assume 2080 hours per year (40 hours/week * 52 weeks)
                return int(base_amount * 2080)
            elif "week" in frequency_lower:
                return int(base_amount * 52)
            elif "month" in frequency_lower:
                return int(base_amount * 12)
            elif "year" in frequency_lower or "annual" in frequency_lower:
                return int(base_amount)
            else:
                return None

        except (ValueError, AttributeError):
            return None

    def create_evidence_ref(self, kv_data: Dict[str, Any]) -> EvidenceRef:
        """Create an EvidenceRef object from key-value data."""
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
            engine="VISION_API"
        )

    def validate_manifest_structure(self, manifest: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """Validate that the Vision API extraction has the expected I-129 structure."""
        errors = []

        # Check if manifest is a dictionary
        if not isinstance(manifest, dict):
            return False, [f"Extraction is not a dictionary, got {type(manifest).__name__}"]

        # Check for expected top-level structure
        if "i129_h1b_petition" in manifest:
            petition = manifest["i129_h1b_petition"]
        else:
            petition = manifest

        # Check for required sections
        required_sections = [
            "petitioner_information",
            "beneficiary_information",
            "employment_information"
        ]

        for section in required_sections:
            if section not in petition:
                errors.append(f"Missing required section: {section}")

        # Check petitioner has company information
        if "petitioner_information" in petition:
            if "company_information" not in petition["petitioner_information"]:
                errors.append("Missing company_information in petitioner_information")

        # Check beneficiary has full name
        if "beneficiary_information" in petition:
            if "full_name" not in petition["beneficiary_information"]:
                errors.append("Missing full_name in beneficiary_information")

        # Check employment has dates
        if "employment_information" in petition:
            if "employment_dates" not in petition["employment_information"]:
                errors.append("Missing employment_dates in employment_information")

        return len(errors) == 0, errors