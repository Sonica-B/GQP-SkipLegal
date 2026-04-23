"""
Data models for Agent 2A validation and normalization.

This module defines the canonical schemas, validation issues, and report structures
used throughout the Agent 2A pipeline. Models are designed to be compatible with
Agent 1's output while providing a normalized view for downstream agents.
"""

from datetime import datetime
from enum import Enum
from typing import Optional, List, Dict, Any, Literal
from pydantic import BaseModel, Field, field_validator, ConfigDict
import sys
import os

# Add Agent1's src to path to reuse its models
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../../agent1/src"))

# Import reusable models from Agent1
try:
    from agent1.models import Evidence, BoundingBox, OCREngine
except ImportError:
    # Fallback definitions if Agent1 is not available
    class BoundingBox(BaseModel):
        """Normalized bounding box coordinates (0-1 range)."""
        left: float = Field(ge=0, le=1)
        top: float = Field(ge=0, le=1)
        width: float = Field(ge=0, le=1)
        height: float = Field(ge=0, le=1)

    class OCREngine(str, Enum):
        """OCR engines used for extraction."""
        TEXTRACT = "TEXTRACT"
        TROCR = "TROCR"
        TESSERACT = "TESSERACT"
        MANUAL = "MANUAL"

    class Evidence(BaseModel):
        """Evidence bundle for extracted data."""
        page: int = Field(ge=1)
        bbox: Optional[BoundingBox] = None
        engine: OCREngine
        confidence: float = Field(ge=0, le=1)
        text: str
        timestamp: datetime = Field(default_factory=datetime.utcnow)


# Agent 2A specific enums
class Severity(str, Enum):
    """Validation issue severity levels."""
    CRITICAL = "CRITICAL"  # Blocks processing
    MAJOR = "MAJOR"        # Needs review
    MINOR = "MINOR"        # Warning
    INFO = "INFO"          # Informational

class RuleType(str, Enum):
    """Types of validation rules."""
    FORMAT = "FORMAT"           # Regex, pattern matching
    CONFIDENCE = "CONFIDENCE"   # OCR confidence thresholds
    CROSSFIELD = "CROSSFIELD"   # Inter-field consistency
    REQUIRED = "REQUIRED"       # Missing required fields
    RANGE = "RANGE"            # Value range checks
    CONSISTENCY = "CONSISTENCY" # Document consistency

class VisaClassification(str, Enum):
    """Supported visa classifications."""
    H1B = "H1B"
    H1B1 = "H1B1"
    L1A = "L1A"
    L1B = "L1B"
    O1 = "O1"
    E3 = "E3"
    TN = "TN"
    H4 = "H4"
    L2 = "L2"
    UNKNOWN = "UNKNOWN"


# Validation models
class EvidenceRef(BaseModel):
    """Reference to source evidence for a field."""
    page_id: int = Field(ge=1, description="1-indexed page number")
    key: str = Field(description="Original key from extraction")
    value: str = Field(description="Extracted value")
    confidence: float = Field(ge=0, le=1, description="OCR confidence score")
    s3_uri: Optional[str] = Field(default=None, description="S3 URI of page image")
    bbox: Optional[BoundingBox] = Field(default=None, description="Bounding box coordinates")
    engine: Optional[OCREngine] = Field(default=None, description="OCR engine used")

class ValidationIssue(BaseModel):
    """A single validation issue found during processing."""
    code: str = Field(description="Unique error code (e.g., FMT_FEIN_INVALID)")
    message: str = Field(description="Human-readable error message")
    severity: Severity = Field(description="Issue severity level")
    field: Optional[str] = Field(default=None, description="Affected field name")
    evidence: Optional[EvidenceRef] = Field(default=None, description="Source evidence")
    rule: str = Field(description="Rule that triggered this issue")
    rule_type: RuleType = Field(description="Type of validation rule")
    suggestion: Optional[str] = Field(default=None, description="Suggested fix")

    model_config = ConfigDict(use_enum_values=True)


# Canonical data models
class CanonicalEmployer(BaseModel):
    """Normalized employer information."""
    legal_name: Optional[str] = Field(default=None, description="Company legal name")
    dba_name: Optional[str] = Field(default=None, description="Doing business as name")
    fein: Optional[str] = Field(default=None, description="Federal EIN (XX-XXXXXXX)")
    address_line1: Optional[str] = Field(default=None)
    address_line2: Optional[str] = Field(default=None)
    city: Optional[str] = Field(default=None)
    state: Optional[str] = Field(default=None)
    zip_code: Optional[str] = Field(default=None)
    country: Optional[str] = Field(default="USA")
    phone: Optional[str] = Field(default=None)
    email: Optional[str] = Field(default=None)
    signatory_name: Optional[str] = Field(default=None)
    signatory_title: Optional[str] = Field(default=None)
    signatory_date: Optional[str] = Field(default=None)

    # Additional employer fields from Vision API
    type_of_business: Optional[str] = Field(default=None, description="Type of business")
    year_established: Optional[str] = Field(default=None, description="Year company was established")
    number_of_employees: Optional[str] = Field(default=None, description="Number of US employees")
    gross_annual_income: Optional[str] = Field(default=None, description="Gross annual income")
    net_annual_income: Optional[str] = Field(default=None, description="Net annual income")
    h1b_dependent: Optional[str] = Field(default=None, description="Is H1B dependent employer")
    willful_violator: Optional[str] = Field(default=None, description="Is willful violator")

    # Evidence tracking
    evidence: Dict[str, EvidenceRef] = Field(default_factory=dict)

class CanonicalBeneficiary(BaseModel):
    """Normalized beneficiary information."""
    first_name: Optional[str] = Field(default=None)
    middle_name: Optional[str] = Field(default=None)
    last_name: Optional[str] = Field(default=None)
    full_name: Optional[str] = Field(default=None)
    date_of_birth: Optional[str] = Field(default=None, description="Format: YYYY-MM-DD")
    country_of_birth: Optional[str] = Field(default=None)
    country_of_citizenship: Optional[str] = Field(default=None)
    passport_number: Optional[str] = Field(default=None)
    passport_country: Optional[str] = Field(default=None)
    passport_expiry: Optional[str] = Field(default=None, description="Format: YYYY-MM-DD")
    alien_number: Optional[str] = Field(default=None)
    i94_number: Optional[str] = Field(default=None)
    i94_arrival_date: Optional[str] = Field(default=None)
    current_status: Optional[str] = Field(default=None)
    status_expiry: Optional[str] = Field(default=None)
    ssn: Optional[str] = Field(default=None, description="Masked SSN if present")

    # Current US address fields from Vision API
    us_address: Optional[str] = Field(default=None, description="Current US street address")
    us_city: Optional[str] = Field(default=None, description="Current US city")
    us_state: Optional[str] = Field(default=None, description="Current US state")
    us_zip: Optional[str] = Field(default=None, description="Current US ZIP code")

    # Education fields from Vision API
    education_level: Optional[str] = Field(default=None, description="Highest education level")
    field_of_study: Optional[str] = Field(default=None, description="Field of study")

    # Evidence tracking
    evidence: Dict[str, EvidenceRef] = Field(default_factory=dict)

class CanonicalPetition(BaseModel):
    """Normalized petition details."""
    classification: VisaClassification = Field(default=VisaClassification.H1B)
    job_title: Optional[str] = Field(default=None)
    soc_code: Optional[str] = Field(default=None)
    soc_title: Optional[str] = Field(default=None)
    wage_level: Optional[str] = Field(default=None)
    prevailing_wage: Optional[float] = Field(default=None)
    actual_wage: Optional[float] = Field(default=None)
    start_date: Optional[str] = Field(default=None, description="Format: YYYY-MM-DD")
    end_date: Optional[str] = Field(default=None, description="Format: YYYY-MM-DD")
    worksite_address: Optional[str] = Field(default=None)
    worksite_city: Optional[str] = Field(default=None)
    worksite_state: Optional[str] = Field(default=None)
    worksite_zip: Optional[str] = Field(default=None)
    lca_number: Optional[str] = Field(default=None)
    lca_start_date: Optional[str] = Field(default=None)
    lca_end_date: Optional[str] = Field(default=None)
    petition_type: Optional[str] = Field(default=None, description="New, Extension, Amendment")
    premium_processing: Optional[bool] = Field(default=None)

    # Additional petition fields from Vision API
    full_time: Optional[str] = Field(default=None, description="Full time position (Yes/No)")
    hours_per_week: Optional[str] = Field(default=None, description="Hours per week if part time")
    basis_for_classification: Optional[str] = Field(default=None, description="Basis for classification")
    requested_action: Optional[str] = Field(default=None, description="Requested action type")
    receipt_number: Optional[str] = Field(default=None, description="Previous receipt number")
    h1b_registration_number: Optional[str] = Field(default=None, description="H1B registration confirmation")
    job_duties: Optional[str] = Field(default=None, description="Job duties description")
    dot_code: Optional[str] = Field(default=None, description="DOT occupation code")
    naics_code: Optional[str] = Field(default=None, description="NAICS industry code")
    cap_type: Optional[str] = Field(default=None, description="H1B cap type")
    cap_exemption_reason: Optional[str] = Field(default=None, description="Reason for cap exemption")

    # Evidence tracking
    evidence: Dict[str, EvidenceRef] = Field(default_factory=dict)

class CanonicalEducation(BaseModel):
    """Normalized education information."""
    highest_degree: Optional[str] = Field(default=None)
    degree_field: Optional[str] = Field(default=None)
    university_name: Optional[str] = Field(default=None)
    university_country: Optional[str] = Field(default=None)
    graduation_date: Optional[str] = Field(default=None)

    # Evidence tracking
    evidence: Dict[str, EvidenceRef] = Field(default_factory=dict)

class CanonicalI129(BaseModel):
    """
    Canonical normalized I-129 data structure.
    This is the primary output of Agent 2A normalization.
    """
    # Package metadata
    package_id: str = Field(description="Unique package identifier")
    processing_timestamp: datetime = Field(default_factory=datetime.utcnow)
    source_manifest_uri: str = Field(description="S3 URI of source Agent1 manifest")

    # Normalized sections
    employer: CanonicalEmployer = Field(default_factory=CanonicalEmployer)
    beneficiary: CanonicalBeneficiary = Field(default_factory=CanonicalBeneficiary)
    petition: CanonicalPetition = Field(default_factory=CanonicalPetition)
    education: Optional[CanonicalEducation] = Field(default=None)

    # Validation metadata
    classification: VisaClassification = Field(default=VisaClassification.H1B)
    total_pages: int = Field(ge=1)
    extracted_fields: int = Field(ge=0)
    normalized_fields: int = Field(ge=0)

    model_config = ConfigDict(use_enum_values=True)

    @field_validator("package_id")
    @classmethod
    def validate_package_id(cls, v: str) -> str:
        """Validate package ID format."""
        if not v or len(v) < 3:
            raise ValueError("Package ID must be at least 3 characters")
        return v


# Validation report models
class ValidationMetrics(BaseModel):
    """Aggregate validation metrics."""
    total_issues: int = Field(ge=0)
    critical_count: int = Field(ge=0)
    major_count: int = Field(ge=0)
    minor_count: int = Field(ge=0)
    info_count: int = Field(ge=0)

    # Rule type breakdown
    format_issues: int = Field(ge=0)
    confidence_issues: int = Field(ge=0)
    crossfield_issues: int = Field(ge=0)
    required_issues: int = Field(ge=0)

    # Field coverage
    fields_extracted: int = Field(ge=0)
    fields_normalized: int = Field(ge=0)
    fields_validated: int = Field(ge=0)
    field_coverage_percent: float = Field(ge=0, le=100)

    # Confidence metrics
    avg_confidence: float = Field(ge=0, le=1)
    min_confidence: float = Field(ge=0, le=1)
    low_confidence_fields: int = Field(ge=0)

class ValidationReport(BaseModel):
    """Complete validation report for Agent 2A output."""
    package_id: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)

    # Validation results
    issues: List[ValidationIssue] = Field(default_factory=list)
    metrics: ValidationMetrics

    # Quality scoring
    score: float = Field(ge=0, le=100, description="Overall quality score")
    pass_gate: bool = Field(description="Whether document passes validation gate")
    requires_review: bool = Field(default=False)

    # Processing metadata
    processing_time_seconds: Optional[float] = Field(default=None)
    agent_version: str = Field(default="0.1.0")
    rules_version: str = Field(default="1.0.0")

    # Recommendations
    recommendations: List[str] = Field(default_factory=list)

    model_config = ConfigDict(use_enum_values=True)

    def add_issue(self, issue: ValidationIssue):
        """Add a validation issue and update metrics."""
        self.issues.append(issue)
        self.metrics.total_issues += 1

        # Update severity counts
        if issue.severity == Severity.CRITICAL:
            self.metrics.critical_count += 1
        elif issue.severity == Severity.MAJOR:
            self.metrics.major_count += 1
        elif issue.severity == Severity.MINOR:
            self.metrics.minor_count += 1
        else:
            self.metrics.info_count += 1

        # Update rule type counts
        if issue.rule_type == RuleType.FORMAT:
            self.metrics.format_issues += 1
        elif issue.rule_type == RuleType.CONFIDENCE:
            self.metrics.confidence_issues += 1
        elif issue.rule_type == RuleType.CROSSFIELD:
            self.metrics.crossfield_issues += 1
        elif issue.rule_type == RuleType.REQUIRED:
            self.metrics.required_issues += 1


# Field mapping configuration model
class FieldMapping(BaseModel):
    """Configuration for field normalization."""
    canonical_name: str = Field(description="Canonical field name")
    synonyms: List[str] = Field(description="List of synonyms/aliases")
    regex: Optional[str] = Field(default=None, description="Validation regex pattern")
    required: bool = Field(default=False)
    confidence_threshold: float = Field(default=0.9, ge=0, le=1)
    field_type: Literal["text", "date", "number", "boolean"] = Field(default="text")
    max_length: Optional[int] = Field(default=None)

    model_config = ConfigDict(use_enum_values=True)