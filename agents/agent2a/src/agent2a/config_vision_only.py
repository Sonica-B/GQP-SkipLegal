"""
Simplified configuration for Agent 2A with Vision API only.

This module handles environment variables and configuration
settings for the validation and normalization pipeline.
All confidence-related settings have been removed.
"""

import os
from dataclasses import dataclass, field
from typing import Optional, List
from pathlib import Path
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class Agent2AConfig:
    """
    Configuration for Agent 2A validation and normalization.
    Simplified for Vision API only - no confidence settings.
    """

    # AWS Configuration
    AWS_REGION: str = field(default_factory=lambda: os.getenv("AGENT2A_AWS_REGION", "us-east-2"))
    AWS_PROFILE: Optional[str] = field(default_factory=lambda: os.getenv("AWS_PROFILE"))

    # S3 Buckets
    S3_OUTPUT_BUCKET: str = field(default_factory=lambda: os.getenv("AGENT2A_S3_OUTPUT_BUCKET", "vision-api-output"))
    S3_STAGING_BUCKET: str = field(default_factory=lambda: os.getenv("AGENT2A_S3_STAGING_BUCKET", "vision-api-staging"))
    S3_QUARANTINE_BUCKET: str = field(default_factory=lambda: os.getenv("AGENT2A_S3_QUARANTINE_BUCKET", "vision-api-quarantine"))

    # Output Configuration
    OUTPUT_PREFIX: str = field(default_factory=lambda: os.getenv("AGENT2A_OUTPUT_PREFIX", "agent2a"))
    OUTPUT_FORMATS: List[str] = field(default_factory=lambda: os.getenv("AGENT2A_OUTPUT_FORMATS", "json,metrics").split(","))
    GENERATE_HTML_REPORT: bool = field(default_factory=lambda: os.getenv("AGENT2A_GENERATE_HTML_REPORT", "true").lower() == "true")
    GENERATE_PARQUET: bool = field(default_factory=lambda: os.getenv("AGENT2A_GENERATE_PARQUET", "false").lower() == "true")

    # Validation Settings (confidence removed)
    VALIDATION_STRICTNESS: str = field(default_factory=lambda: os.getenv("AGENT2A_VALIDATION_STRICTNESS", "STANDARD"))  # LENIENT, STANDARD, STRICT
    ENABLE_CROSSFIELD_VALIDATION: bool = field(default_factory=lambda: os.getenv("AGENT2A_ENABLE_CROSSFIELD", "true").lower() == "true")
    ENABLE_FORMAT_VALIDATION: bool = field(default_factory=lambda: os.getenv("AGENT2A_ENABLE_FORMAT", "true").lower() == "true")
    ENABLE_REQUIRED_VALIDATION: bool = field(default_factory=lambda: os.getenv("AGENT2A_ENABLE_REQUIRED", "true").lower() == "true")

    # Scoring Configuration (simplified without confidence)
    SCORE_THRESHOLD_PASS: float = field(default_factory=lambda: float(os.getenv("AGENT2A_SCORE_THRESHOLD_PASS", "75")))  # Lowered since no confidence bonus
    SCORE_WEIGHT_CRITICAL: int = field(default_factory=lambda: int(os.getenv("AGENT2A_SCORE_WEIGHT_CRITICAL", "-40")))
    SCORE_WEIGHT_MAJOR: int = field(default_factory=lambda: int(os.getenv("AGENT2A_SCORE_WEIGHT_MAJOR", "-15")))
    SCORE_WEIGHT_MINOR: int = field(default_factory=lambda: int(os.getenv("AGENT2A_SCORE_WEIGHT_MINOR", "-5")))
    SCORE_WEIGHT_INFO: int = field(default_factory=lambda: int(os.getenv("AGENT2A_SCORE_WEIGHT_INFO", "0")))

    # Gate Configuration
    GATE_ALLOW_CRITICAL: bool = field(default_factory=lambda: os.getenv("AGENT2A_GATE_ALLOW_CRITICAL", "false").lower() == "true")
    GATE_MAX_MAJOR_ISSUES: int = field(default_factory=lambda: int(os.getenv("AGENT2A_GATE_MAX_MAJOR_ISSUES", "5")))
    GATE_REQUIRE_REVIEW_THRESHOLD: float = field(default_factory=lambda: float(os.getenv("AGENT2A_GATE_REVIEW_THRESHOLD", "60")))

    # Processing Configuration
    MAX_PROCESSING_TIME_SECONDS: int = field(default_factory=lambda: int(os.getenv("AGENT2A_MAX_PROCESSING_TIME", "30")))
    BATCH_SIZE: int = field(default_factory=lambda: int(os.getenv("AGENT2A_BATCH_SIZE", "1")))
    ENABLE_PARALLEL_PROCESSING: bool = field(default_factory=lambda: os.getenv("AGENT2A_ENABLE_PARALLEL", "false").lower() == "true")

    # Field Mapping Configuration
    MAPPINGS_PATH: str = field(default_factory=lambda: os.getenv("AGENT2A_MAPPINGS_PATH", "agent2a/mappings"))
    DEFAULT_VISA_CLASSIFICATION: str = field(default_factory=lambda: os.getenv("AGENT2A_DEFAULT_CLASSIFICATION", "H1B"))

    # Rule Configuration
    RULES_VERSION: str = field(default_factory=lambda: os.getenv("AGENT2A_RULES_VERSION", "2.0.0"))  # Version 2.0 for Vision API
    CUSTOM_RULES_PATH: Optional[str] = field(default_factory=lambda: os.getenv("AGENT2A_CUSTOM_RULES_PATH"))

    # EventBridge Configuration
    EVENTBUS_NAME: str = field(default_factory=lambda: os.getenv("AGENT2A_EVENTBUS_NAME", "default"))
    EMIT_EVENTS: bool = field(default_factory=lambda: os.getenv("AGENT2A_EMIT_EVENTS", "true").lower() == "true")

    # Monitoring and Logging
    LOG_LEVEL: str = field(default_factory=lambda: os.getenv("AGENT2A_LOG_LEVEL", "INFO"))
    ENABLE_METRICS: bool = field(default_factory=lambda: os.getenv("AGENT2A_ENABLE_METRICS", "true").lower() == "true")
    METRICS_NAMESPACE: str = field(default_factory=lambda: os.getenv("AGENT2A_METRICS_NAMESPACE", "SkipLegal/Agent2A"))

    # Error Handling
    RETRY_ATTEMPTS: int = field(default_factory=lambda: int(os.getenv("AGENT2A_RETRY_ATTEMPTS", "3")))
    RETRY_DELAY_SECONDS: int = field(default_factory=lambda: int(os.getenv("AGENT2A_RETRY_DELAY", "5")))
    QUARANTINE_ON_ERROR: bool = field(default_factory=lambda: os.getenv("AGENT2A_QUARANTINE_ON_ERROR", "true").lower() == "true")

    # Development/Debug Settings
    DEBUG_MODE: bool = field(default_factory=lambda: os.getenv("AGENT2A_DEBUG", "false").lower() == "true")
    DRY_RUN: bool = field(default_factory=lambda: os.getenv("AGENT2A_DRY_RUN", "false").lower() == "true")
    SAVE_INTERMEDIATE_OUTPUTS: bool = field(default_factory=lambda: os.getenv("AGENT2A_SAVE_INTERMEDIATE", "false").lower() == "true")

    def __post_init__(self):
        """Validate configuration after initialization."""
        # Set appropriate log level
        log_level = getattr(logging, self.LOG_LEVEL.upper(), logging.INFO)
        logging.getLogger().setLevel(log_level)

        # Log configuration mode
        logger.info("Agent2A configured for Vision API only mode")

        # Ensure output directory exists if running locally
        if self.DEBUG_MODE and self.SAVE_INTERMEDIATE_OUTPUTS:
            Path("./debug_output").mkdir(exist_ok=True)

    def get_visa_classifications(self) -> List[str]:
        """Get list of supported visa classifications."""
        return ["H1B", "L1A", "L1B", "H1B1", "E3", "TN"]

    def get_critical_fields(self, classification: str = None) -> List[str]:
        """
        Get list of critical fields that must be present and valid.
        No confidence requirements anymore.

        Args:
            classification: Visa classification (H1B, L1, etc.)

        Returns:
            List of critical field names
        """
        # Base critical fields for all classifications
        critical = [
            "employer.legal_name",
            "employer.fein",
            "beneficiary.full_name",
            "beneficiary.date_of_birth",
            "petition.classification",
            "petition.start_date",
            "petition.end_date"
        ]

        # Add classification-specific critical fields
        if classification == "H1B":
            critical.extend([
                "petition.lca_number",
                "petition.wage_level",
                "petition.job_title",
                "petition.prevailing_wage",
                "petition.offered_wage"
            ])
        elif classification in ["L1A", "L1B"]:
            critical.extend([
                "beneficiary.passport_number",
                "employer.legal_name",
                "petition.job_title"
            ])

        return critical


# Singleton config instance
_config = None


def get_config() -> Agent2AConfig:
    """Get or create the singleton configuration instance."""
    global _config
    if _config is None:
        _config = Agent2AConfig()
    return _config


def reload_config() -> Agent2AConfig:
    """Force reload of configuration from environment."""
    global _config
    _config = Agent2AConfig()
    return _config