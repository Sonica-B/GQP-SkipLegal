"""
Main validator orchestrator for Agent 2A.

This module coordinates the entire validation pipeline, from loading
the Agent 1 manifest through normalization, validation, scoring, and
output emission.
"""

import logging
import time
from typing import Dict, Any, Optional, Tuple, List
from datetime import datetime

from agent2a.config import Agent2AConfig
from agent2a.loader import ManifestLoader
from agent2a.vision_loader_i129 import VisionI129Loader
from agent2a.normalize import FieldNormalizer
from agent2a.rules import RuleEngine, FormatRuleSet, ConfidenceRuleSet, CrossFieldRuleSet
from agent2a.score import ValidationScorer, MetricsCalculator
from agent2a.emit import OutputEmitter, QuarantineManager
from agent2a.models import ValidationReport, ValidationMetrics

logger = logging.getLogger(__name__)


class Agent2AValidator:
    """
    Main orchestrator for Agent 2A validation and normalization.

    This class coordinates all components of the validation pipeline
    to process Agent 1 manifests and produce normalized, validated output.
    """

    def __init__(self, config: Optional[Agent2AConfig] = None):
        """
        Initialize the validator.

        Args:
            config: Optional configuration object
        """
        self.config = config or Agent2AConfig()

        # Initialize components
        self.loader = ManifestLoader(self.config)
        self.normalizer = FieldNormalizer(self.config)
        self.rule_engine = RuleEngine(self.config)
        self.scorer = ValidationScorer(self.config)
        self.emitter = OutputEmitter(self.config)
        self.quarantine_manager = QuarantineManager(self.config)

        # Initialize rule sets
        self._initialize_rule_sets()

    def _initialize_rule_sets(self):
        """Initialize and register validation rule sets."""
        logger.info("Initializing validation rule sets")

        # Add standard rule sets
        self.rule_engine.add_rule_set(FormatRuleSet(self.config))
        # self.rule_engine.add_rule_set(ConfidenceRuleSet(self.config))
        self.rule_engine.add_rule_set(CrossFieldRuleSet(self.config))

        # Load custom rules if configured
        if self.config.CUSTOM_RULES_PATH:
            self._load_custom_rules()

        enabled_rules = self.rule_engine.get_enabled_rules()
        logger.info(f"Initialized {len(enabled_rules)} validation rules")

    def _load_custom_rules(self):
        """Load custom validation rules from external source."""
        # This would load custom rules from a file or module
        # For now, we'll just log a placeholder
        logger.info(f"Would load custom rules from: {self.config.CUSTOM_RULES_PATH}")

    def validate_package(
        self,
        bucket: str,
        key: str
    ) -> Tuple[ValidationReport, Dict[str, str]]:
        """
        Validate a package from S3.

        Args:
            bucket: S3 bucket containing the manifest
            key: S3 key of the manifest.json file

        Returns:
            Tuple of (ValidationReport, output_uris)
        """
        start_time = time.time()
        package_id = self._extract_package_id(key)

        logger.info(f"Starting validation for package: {package_id}")
        logger.info(f"Loading manifest from s3://{bucket}/{key}")

        try:
            # Step 1: Load manifest
            manifest = self.loader.load_manifest_from_s3(bucket, key)
            manifest_uri = f"s3://{bucket}/{key}"

            # Validate manifest structure
            is_valid, errors = self.loader.validate_manifest_structure(manifest)
            if not is_valid:
                raise ValueError(f"Invalid manifest structure: {', '.join(errors)}")

            # Step 2: Extract data
            key_values = list(self.loader.extract_key_values(manifest))
            metadata = self.loader.get_metadata(manifest)

            # Add context data
            context = {
                "completeness": self.loader.get_completeness_info(manifest),
                "groups": self.loader.get_document_groups(manifest),
                "classifications": self.loader.get_page_classifications(manifest),
                "low_confidence_regions": self.loader.get_low_confidence_regions(manifest)
            }

            logger.info(f"Extracted {len(key_values)} key-value pairs")

            # Step 3: Normalize to canonical form
            canonical, evidence_map = self.normalizer.normalize_to_canonical(
                package_id=package_id,
                key_values=key_values,
                manifest_uri=manifest_uri,
                metadata=metadata
            )

            logger.info(f"Normalized {canonical.normalized_fields} fields")

            # Step 4: Run validation rules
            report = ValidationReport(
                package_id=package_id,
                metrics=ValidationMetrics(
                    total_issues=0,
                    critical_count=0,
                    major_count=0,
                    minor_count=0,
                    info_count=0,
                    format_issues=0,
                    confidence_issues=0,
                    crossfield_issues=0,
                    required_issues=0,
                    fields_extracted=canonical.extracted_fields,
                    fields_normalized=canonical.normalized_fields,
                    fields_validated=len(evidence_map),
                    field_coverage_percent=0.0,
                    avg_confidence=0.0,
                    min_confidence=1.0,
                    low_confidence_fields=0
                ),
                score=100.0,
                pass_gate=True,
                agent_version=self.config.AGENT2A_VERSION if hasattr(self.config, 'AGENT2A_VERSION') else "0.1.0",
                rules_version=self.config.RULES_VERSION
            )

            issues = self.rule_engine.execute_all(
                canonical=canonical,
                evidence_map=evidence_map,
                context=context,
                report=report
            )

            logger.info(f"Found {len(issues)} validation issues")

            # Step 5: Calculate metrics
            metrics = MetricsCalculator.calculate_metrics(
                issues=issues,
                canonical=canonical,
                evidence_map=evidence_map
            )
            report.metrics = metrics

            # Step 6: Calculate score
            scoring_result = self.scorer.calculate_score(
                issues=issues,
                canonical=canonical,
                evidence_map=evidence_map
            )

            report.score = scoring_result.score
            report.pass_gate = scoring_result.pass_gate
            report.requires_review = scoring_result.requires_review
            report.recommendations = scoring_result.recommendations

            # Set processing time
            processing_time = time.time() - start_time
            report.processing_time_seconds = processing_time

            logger.info(f"Validation score: {report.score:.1f} (pass={report.pass_gate})")

            # Step 7: Emit outputs
            output_uris = self.emitter.emit_all(
                package_id=package_id,
                canonical=canonical,
                report=report,
                evidence_map=evidence_map,
                processing_time=processing_time
            )

            logger.info(f"Successfully validated {package_id} in {processing_time:.2f}s")

            return report, output_uris

        except Exception as e:
            logger.error(f"Validation failed for {package_id}: {e}")

            # Quarantine on error if configured
            if self.config.QUARANTINE_ON_ERROR:
                self.quarantine_manager.quarantine_package(
                    package_id=package_id,
                    reason=str(e),
                    metadata={
                        "bucket": bucket,
                        "key": key,
                        "timestamp": datetime.utcnow().isoformat()
                    }
                )

            raise
            
    def validate_from_vision_output(
            self,
            bucket: str,
            key: str,
            product_id: str
        ) -> Tuple[ValidationReport, Dict[str, str]]:
        """
        Validate a Vision API output file (e.g., i129.pdf.json).

        Args:
            bucket: S3 bucket containing the file
            key: S3 key to the Vision API output JSON
            product_id: Product identifier for output path

        Returns:
            Tuple of (ValidationReport, output_uris)
        """
        import time
        start_time = time.time()

        try:
            # Step 1: Load the Vision API output using VisionI129Loader
            logger.info(f"Loading Vision API output from s3://{bucket}/{key}")
            vision_loader = VisionI129Loader(self.config)
            vision_data = vision_loader.load_manifest_from_s3(bucket, key)

            # Step 2: VisionI129Loader handles i129_h1b_petition format directly
            manifest = vision_data
            logger.info("Using VisionI129Loader for i129 format")

            # Step 3: Extract key-value pairs using VisionI129Loader
            kv_pairs = [kv for kv in vision_loader.extract_key_values(manifest) if kv is not None]
            logger.info(f"Extracted {len(kv_pairs)} key-value pairs")

            # Step 4: Normalize to canonical schema
            manifest_uri = f"s3://{bucket}/{key}"
            canonical, evidence_map = self.normalizer.normalize_to_canonical(
                package_id=product_id,
                key_values=kv_pairs,
                manifest_uri=manifest_uri,
                metadata=None
            )

            # Step 5: Initialize report
            report = ValidationReport(
                package_id=product_id,
                metrics=ValidationMetrics(
                    total_issues=0,
                    critical_count=0,
                    major_count=0,
                    minor_count=0,
                    info_count=0,
                    format_issues=0,
                    confidence_issues=0,
                    crossfield_issues=0,
                    required_issues=0,
                    fields_extracted=canonical.extracted_fields,
                    fields_normalized=canonical.normalized_fields,
                    fields_validated=len(evidence_map),
                    field_coverage_percent=0.0,
                    avg_confidence=0.0,
                    min_confidence=1.0,
                    low_confidence_fields=0
                ),
                score=100.0,
                pass_gate=True,
                agent_version=getattr(self.config, 'AGENT2A_VERSION', '0.1.0'),
                rules_version=self.config.RULES_VERSION
            )

            # Step 6: Validate
            issues = self.rule_engine.execute_all(canonical, evidence_map, report=report)
            logger.info(f"Validation found {len(issues)} issues")

            # Step 7: Calculate metrics
            metrics = MetricsCalculator.calculate_metrics(
                issues=issues,
                canonical=canonical,
                evidence_map=evidence_map
            )
            report.metrics = metrics

            # Step 8: Score
            scoring_result = self.scorer.calculate_score(
                issues=issues,
                canonical=canonical,
                evidence_map=evidence_map
            )
            report.score = scoring_result.score
            report.pass_gate = scoring_result.pass_gate
            report.requires_review = scoring_result.requires_review
            report.recommendations = scoring_result.recommendations

            # Step 9: Set processing time
            processing_time = time.time() - start_time
            report.processing_time_seconds = processing_time

            # Step 10: Emit outputs
            output_uris = self.emitter.emit_all(
                package_id=product_id,
                canonical=canonical,
                report=report,
                evidence_map=evidence_map,
                processing_time=processing_time
            )

            logger.info(f"Emitted outputs to {output_uris}")
            return report, output_uris

        except Exception as e:
            logger.error(f"Validation failed for {key}: {e}", exc_info=True)
            raise

    def validate_local(
        self,
        manifest_path: str
    ) -> Tuple[ValidationReport, Dict[str, Any]]:
        """
        Validate a local manifest file (for testing).

        Args:
            manifest_path: Path to local manifest JSON file

        Returns:
            Tuple of (ValidationReport, normalized_data)
        """
        start_time = time.time()
        package_id = "local_test_" + str(int(time.time()))

        logger.info(f"Starting local validation: {manifest_path}")

        # Load manifest from file
        manifest = self.loader.load_manifest_from_file(manifest_path)

        # Validate structure
        is_valid, errors = self.loader.validate_manifest_structure(manifest)
        if not is_valid:
            raise ValueError(f"Invalid manifest structure: {', '.join(errors)}")

        # Extract data
        key_values = list(self.loader.extract_key_values(manifest))
        metadata = self.loader.get_metadata(manifest)

        context = {
            "completeness": self.loader.get_completeness_info(manifest),
            "groups": self.loader.get_document_groups(manifest),
            "classifications": self.loader.get_page_classifications(manifest)
        }

        # Normalize
        canonical, evidence_map = self.normalizer.normalize_to_canonical(
            package_id=package_id,
            key_values=key_values,
            manifest_uri=f"file://{manifest_path}",
            metadata=metadata
        )

        # Create report
        report = ValidationReport(
            package_id=package_id,
            metrics=ValidationMetrics(
                total_issues=0,
                critical_count=0,
                major_count=0,
                minor_count=0,
                info_count=0,
                format_issues=0,
                confidence_issues=0,
                crossfield_issues=0,
                required_issues=0,
                fields_extracted=canonical.extracted_fields,
                fields_normalized=canonical.normalized_fields,
                fields_validated=len(evidence_map),
                field_coverage_percent=0.0,
                avg_confidence=0.0,
                min_confidence=1.0,
                low_confidence_fields=0
            ),
            score=100.0,
            pass_gate=True,
            agent_version="0.1.0",
            rules_version=self.config.RULES_VERSION
        )

        # Run validation
        issues = self.rule_engine.execute_all(
            canonical=canonical,
            evidence_map=evidence_map,
            context=context,
            report=report
        )

        # Calculate metrics and score
        metrics = MetricsCalculator.calculate_metrics(
            issues=issues,
            canonical=canonical,
            evidence_map=evidence_map
        )
        report.metrics = metrics

        scoring_result = self.scorer.calculate_score(
            issues=issues,
            canonical=canonical,
            evidence_map=evidence_map
        )

        report.score = scoring_result.score
        report.pass_gate = scoring_result.pass_gate
        report.requires_review = scoring_result.requires_review
        report.recommendations = scoring_result.recommendations

        # Set processing time
        processing_time = time.time() - start_time
        report.processing_time_seconds = processing_time

        logger.info(f"Local validation complete: score={report.score:.1f}, issues={len(issues)}")

        # Return report and normalized data
        return report, {
            "canonical": canonical.model_dump(),
            "evidence": {k: v.model_dump() for k, v in evidence_map.items()},
            "issues": [i.model_dump() for i in issues]
        }

    def _extract_package_id(self, key: str) -> str:
        """Extract package ID from S3 key."""
        # Expected format: <package_id>/manifest.json
        parts = key.split('/')
        if len(parts) >= 2:
            return parts[0]
        return key.replace('.json', '').replace('manifest', '')

    def get_statistics(self) -> Dict[str, Any]:
        """Get current validator statistics."""
        return {
            "config": self.config.to_dict(),
            "enabled_rules": self.rule_engine.get_enabled_rules(),
            "rule_count": len(self.rule_engine.get_enabled_rules()),
            "thresholds": {
                "confidence_critical": self.config.CONF_THRESHOLD_CRITICAL,
                "confidence_standard": self.config.CONF_THRESHOLD_STANDARD,
                "score_pass": self.config.SCORE_THRESHOLD_PASS
            }
        }


class ValidationOrchestrator:
    """
    High-level orchestrator for batch validation operations.
    """

    def __init__(self, config: Optional[Agent2AConfig] = None):
        """Initialize orchestrator."""
        self.config = config or Agent2AConfig()
        self.validator = Agent2AValidator(self.config)

    def process_batch(
        self,
        manifest_locations: List[Tuple[str, str]]
    ) -> Dict[str, Any]:
        """
        Process a batch of manifests.

        Args:
            manifest_locations: List of (bucket, key) tuples

        Returns:
            Batch processing results
        """
        results = {
            "total": len(manifest_locations),
            "successful": 0,
            "failed": 0,
            "passed_gate": 0,
            "requires_review": 0,
            "packages": []
        }

        for bucket, key in manifest_locations:
            try:
                report, output_uris = self.validator.validate_package(bucket, key)

                results["successful"] += 1
                if report.pass_gate:
                    results["passed_gate"] += 1
                if report.requires_review:
                    results["requires_review"] += 1

                results["packages"].append({
                    "package_id": report.package_id,
                    "status": "success",
                    "score": report.score,
                    "pass_gate": report.pass_gate,
                    "outputs": output_uris
                })

            except Exception as e:
                logger.error(f"Failed to process {bucket}/{key}: {e}")
                results["failed"] += 1
                results["packages"].append({
                    "location": f"s3://{bucket}/{key}",
                    "status": "failed",
                    "error": str(e)
                })

        return results