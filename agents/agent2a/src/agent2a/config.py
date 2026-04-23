"""
Configuration management for Agent 2A.

This module handles environment variables, feature flags, and configuration
settings for the validation and normalization pipeline. It follows the same
patterns as Agent 1 for consistency.
"""

import os
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from pathlib import Path
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class Agent2AConfig:
    """
    Configuration for Agent 2A validation and normalization.

    All settings can be overridden via environment variables with the
    AGENT2A_ prefix (e.g., AGENT2A_AWS_REGION).
    """

    # AWS Configuration
    AWS_REGION: str = field(default_factory=lambda: os.getenv("AGENT2A_AWS_REGION", "us-east-2"))
    AWS_PROFILE: Optional[str] = field(default_factory=lambda: os.getenv("AWS_PROFILE"))

    # S3 Buckets
    S3_OUTPUT_BUCKET: str = field(default_factory=lambda: os.getenv("AGENT2A_S3_OUTPUT_BUCKET", "agent1-staging"))
    S3_STAGING_BUCKET: str = field(default_factory=lambda: os.getenv("AGENT2A_S3_STAGING_BUCKET", "agent1-staging"))
    S3_QUARANTINE_BUCKET: str = field(default_factory=lambda: os.getenv("AGENT2A_S3_QUARANTINE_BUCKET", "agent1-quarantine"))

    # Output Configuration
    OUTPUT_PREFIX: str = field(default_factory=lambda: os.getenv("AGENT2A_OUTPUT_PREFIX", "agent2a"))
    OUTPUT_FORMATS: List[str] = field(default_factory=lambda: os.getenv("AGENT2A_OUTPUT_FORMATS", "json,metrics").split(","))
    GENERATE_HTML_REPORT: bool = field(default_factory=lambda: os.getenv("AGENT2A_GENERATE_HTML_REPORT", "false").lower() == "true")
    GENERATE_PARQUET: bool = field(default_factory=lambda: os.getenv("AGENT2A_GENERATE_PARQUET", "false").lower() == "true")

    # Validation Thresholds
    CONF_THRESHOLD_CRITICAL: float = field(default_factory=lambda: float(os.getenv("AGENT2A_CONF_THRESHOLD_CRITICAL", "0.85")))
    CONF_THRESHOLD_STANDARD: float = field(default_factory=lambda: float(os.getenv("AGENT2A_CONF_THRESHOLD_STANDARD", "0.90")))
    CONF_THRESHOLD_LOW: float = field(default_factory=lambda: float(os.getenv("AGENT2A_CONF_THRESHOLD_LOW", "0.75")))

    # Validation Strictness
    VALIDATION_STRICTNESS: str = field(default_factory=lambda: os.getenv("AGENT2A_VALIDATION_STRICTNESS", "STANDARD"))  # LENIENT, STANDARD, STRICT
    ENABLE_CROSSFIELD_VALIDATION: bool = field(default_factory=lambda: os.getenv("AGENT2A_ENABLE_CROSSFIELD", "true").lower() == "true")
    ENABLE_FORMAT_VALIDATION: bool = field(default_factory=lambda: os.getenv("AGENT2A_ENABLE_FORMAT", "true").lower() == "true")
    ENABLE_CONFIDENCE_VALIDATION: bool = field(default_factory=lambda: os.getenv("AGENT2A_ENABLE_CONFIDENCE", "true").lower() == "true")
    ENABLE_REQUIRED_VALIDATION: bool = field(default_factory=lambda: os.getenv("AGENT2A_ENABLE_REQUIRED", "true").lower() == "true")

    # Vision API Configuration
    VISION_API_MODE: bool = field(default_factory=lambda: os.getenv("AGENT2A_VISION_API_MODE", "false").lower() == "true")
    DISABLE_CONFIDENCE_FOR_VISION: bool = field(default_factory=lambda: os.getenv("AGENT2A_DISABLE_CONFIDENCE_FOR_VISION", "true").lower() == "true")
    DEFAULT_VISION_CONFIDENCE: float = field(default_factory=lambda: float(os.getenv("AGENT2A_DEFAULT_VISION_CONFIDENCE", "0.95")))

    # Scoring Configuration
    SCORE_THRESHOLD_PASS: float = field(default_factory=lambda: float(os.getenv("AGENT2A_SCORE_THRESHOLD_PASS", "80")))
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
    RULES_VERSION: str = field(default_factory=lambda: os.getenv("AGENT2A_RULES_VERSION", "1.0.0"))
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
        # Set logging level
        logging.getLogger().setLevel(getattr(logging, self.LOG_LEVEL))

        # Validate thresholds
        if self.CONF_THRESHOLD_CRITICAL > self.CONF_THRESHOLD_STANDARD:
            raise ValueError("Critical confidence threshold cannot be higher than standard threshold")

        if self.SCORE_THRESHOLD_PASS < 0 or self.SCORE_THRESHOLD_PASS > 100:
            raise ValueError("Score threshold must be between 0 and 100")

        # Validate strictness level
        if self.VALIDATION_STRICTNESS not in ["LENIENT", "STANDARD", "STRICT"]:
            raise ValueError(f"Invalid validation strictness: {self.VALIDATION_STRICTNESS}")

        # Log configuration in debug mode
        if self.DEBUG_MODE:
            logger.info("Agent 2A Configuration:")
            for field_name in self.__dataclass_fields__:
                value = getattr(self, field_name)
                if "SECRET" not in field_name and "KEY" not in field_name:
                    logger.info(f"  {field_name}: {value}")

    def get_critical_fields(self) -> List[str]:
        """Get list of critical fields based on visa classification."""
        critical_fields = [
            "employer.fein",
            "beneficiary.full_name",
            "beneficiary.date_of_birth",
            "petition.classification",
            "petition.start_date",
            "petition.end_date"
        ]

        if self.DEFAULT_VISA_CLASSIFICATION == "H1B":
            critical_fields.extend([
                "petition.lca_number",
                "petition.wage_level",
                "petition.job_title"
            ])
        elif self.DEFAULT_VISA_CLASSIFICATION in ["L1A", "L1B"]:
            critical_fields.extend([
                "beneficiary.passport_number",
                "employer.legal_name"
            ])

        return critical_fields

    def get_confidence_threshold(self, field_name: str) -> float:
        """Get confidence threshold for a specific field."""
        if field_name in self.get_critical_fields():
            return self.CONF_THRESHOLD_CRITICAL
        else:
            return self.CONF_THRESHOLD_STANDARD

    def get_severity_weight(self, severity: str) -> int:
        """Get score weight for a severity level."""
        weights = {
            "CRITICAL": self.SCORE_WEIGHT_CRITICAL,
            "MAJOR": self.SCORE_WEIGHT_MAJOR,
            "MINOR": self.SCORE_WEIGHT_MINOR,
            "INFO": self.SCORE_WEIGHT_INFO
        }
        return weights.get(severity, 0)

    def to_dict(self) -> Dict[str, Any]:
        """Convert configuration to dictionary."""
        return {
            field_name: getattr(self, field_name)
            for field_name in self.__dataclass_fields__
            if "SECRET" not in field_name and "KEY" not in field_name
        }

    @classmethod
    def from_env_file(cls, env_file: str = ".env") -> "Agent2AConfig":
        """Load configuration from an environment file."""
        env_path = Path(env_file)
        if env_path.exists():
            with open(env_path) as f:
                for line in f:
                    if line.strip() and not line.startswith("#"):
                        key, value = line.strip().split("=", 1)
                        os.environ[key] = value.strip('"\'')
        return cls()


# Singleton configuration instance
_config_instance: Optional[Agent2AConfig] = None

def get_config() -> Agent2AConfig:
    """Get the global configuration instance."""
    global _config_instance
    if _config_instance is None:
        _config_instance = Agent2AConfig()
    return _config_instance

def reset_config():
    """Reset the configuration instance (mainly for testing)."""
    global _config_instance
    _config_instance = None