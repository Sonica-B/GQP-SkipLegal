"""
Scoring system for Agent 2A validation.

This module calculates quality scores based on validation issues,
determines pass/fail gates, and generates recommendations.
"""

import logging
from typing import List, Dict, Any, Tuple
from dataclasses import dataclass

from agent2a.models import (
    ValidationIssue, ValidationReport, ValidationMetrics,
    Severity, RuleType, CanonicalI129, EvidenceRef
)
from agent2a.config import Agent2AConfig

logger = logging.getLogger(__name__)


@dataclass
class ScoringResult:
    """Result from the scoring engine."""
    score: float  # 0-100
    pass_gate: bool
    requires_review: bool
    recommendations: List[str]
    metadata: Dict[str, Any]


class ValidationScorer:
    """
    Calculates quality scores and gates based on validation issues.

    The scoring system uses a weighted approach where different
    severity levels have different impacts on the overall score.
    """

    def __init__(self, config: Agent2AConfig):
        """
        Initialize the scorer with configuration.

        Args:
            config: Agent 2A configuration
        """
        self.config = config

    def calculate_score(
        self,
        issues: List[ValidationIssue],
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef]
    ) -> ScoringResult:
        """
        Calculate the overall quality score.

        Args:
            issues: List of validation issues found
            canonical: Normalized data
            evidence_map: Evidence references

        Returns:
            ScoringResult with score and recommendations
        """
        # Start with perfect score
        base_score = 100.0

        # Count issues by severity
        severity_counts = self._count_by_severity(issues)

        # Apply severity weights
        weighted_deduction = 0
        weighted_deduction += severity_counts[Severity.CRITICAL] * abs(self.config.SCORE_WEIGHT_CRITICAL)
        weighted_deduction += severity_counts[Severity.MAJOR] * abs(self.config.SCORE_WEIGHT_MAJOR)
        weighted_deduction += severity_counts[Severity.MINOR] * abs(self.config.SCORE_WEIGHT_MINOR)
        weighted_deduction += severity_counts[Severity.INFO] * abs(self.config.SCORE_WEIGHT_INFO)

        # Calculate raw score
        raw_score = base_score - weighted_deduction

        # Apply bonuses/penalties
        adjusted_score = self._apply_adjustments(raw_score, issues, canonical, evidence_map)

        # Ensure score is in valid range
        final_score = max(0.0, min(100.0, adjusted_score))

        # Determine gate status
        pass_gate = self._determine_gate(final_score, severity_counts)

        # Determine if manual review is required
        requires_review = self._requires_review(final_score, severity_counts, issues)

        # Generate recommendations
        recommendations = self._generate_recommendations(issues, final_score, canonical)

        # Compile metadata
        metadata = {
            "raw_score": raw_score,
            "adjusted_score": adjusted_score,
            "final_score": final_score,
            "severity_counts": {k.value: v for k, v in severity_counts.items()},
            "total_issues": len(issues),
            "weight_applied": weighted_deduction,
            "adjustments_applied": adjusted_score - raw_score
        }

        logger.info(f"Calculated score: {final_score:.1f} (pass_gate={pass_gate}, review={requires_review})")

        return ScoringResult(
            score=final_score,
            pass_gate=pass_gate,
            requires_review=requires_review,
            recommendations=recommendations,
            metadata=metadata
        )

    def _count_by_severity(self, issues: List[ValidationIssue]) -> Dict[Severity, int]:
        """Count issues by severity level."""
        counts = {
            Severity.CRITICAL: 0,
            Severity.MAJOR: 0,
            Severity.MINOR: 0,
            Severity.INFO: 0
        }

        for issue in issues:
            counts[issue.severity] = counts.get(issue.severity, 0) + 1

        return counts

    def _apply_adjustments(
        self,
        raw_score: float,
        issues: List[ValidationIssue],
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef]
    ) -> float:
        """
        Apply bonuses and penalties to the raw score.

        Args:
            raw_score: Initial calculated score
            issues: Validation issues
            canonical: Normalized data
            evidence_map: Evidence references

        Returns:
            Adjusted score
        """
        adjusted = raw_score

        # Bonus / penalty for field coverage
        field_coverage = self._calculate_field_coverage(canonical, evidence_map)
        if field_coverage > 0.9:
            adjusted += 5  # Bonus for >90% coverage
        elif field_coverage < 0.5:
            adjusted -= 10  # Penalty for <50% coverage

        # Bonus / penalty for average confidence
        avg_confidence = self._calculate_average_confidence(evidence_map)

        # Safely get low-confidence threshold with a sensible fallback
        low_conf_threshold = getattr(
            self.config,
            "CONF_THRESHOLD_LOW",
            getattr(self.config, "CONF_THRESHOLD_STANDARD", 0.75),
        )

        if avg_confidence > 0.95:
            adjusted += 3  # Bonus for very high confidence
        elif avg_confidence < low_conf_threshold:
            adjusted -= 5  # Penalty for low confidence

        # Penalty for clustering of issues
        if self._has_issue_clustering(issues):
            adjusted -= 5  # Penalty for concentrated problems

        # Bonus for no critical issues and few total issues
        critical_count = sum(1 for i in issues if i.severity == Severity.CRITICAL)
        if critical_count == 0 and len(issues) < 5:
            adjusted += 5  # Bonus for clean validation

        return adjusted


    def _determine_gate(self, score: float, severity_counts: Dict[Severity, int]) -> bool:
        """
        Determine if the document passes the validation gate.

        Args:
            score: Calculated quality score
            severity_counts: Count of issues by severity

        Returns:
            True if document passes gate
        """
        # Check score threshold
        if score < self.config.SCORE_THRESHOLD_PASS:
            return False

        # Check critical issues
        if severity_counts[Severity.CRITICAL] > 0 and not self.config.GATE_ALLOW_CRITICAL:
            return False

        # Check major issues limit
        if severity_counts[Severity.MAJOR] > self.config.GATE_MAX_MAJOR_ISSUES:
            return False

        return True

    def _requires_review(
        self,
        score: float,
        severity_counts: Dict[Severity, int],
        issues: List[ValidationIssue]
    ) -> bool:
        """
        Determine if manual review is required.

        Args:
            score: Calculated quality score
            severity_counts: Count of issues by severity
            issues: All validation issues

        Returns:
            True if manual review is required
        """
        # Always require review for critical issues
        if severity_counts[Severity.CRITICAL] > 0:
            return True

        # Require review for low scores
        if score < self.config.GATE_REQUIRE_REVIEW_THRESHOLD:
            return True

        # Require review for many major issues
        if severity_counts[Severity.MAJOR] >= 3:
            return True

        # Require review for specific issue types
        review_codes = {
            "FEIN_MISSING", "BENEFICIARY_NAME_MISSING",
            "DATE_ORDER_PETITION", "WAGE_BELOW_PREVAILING",
            "PETITION_BEFORE_LCA", "PETITION_AFTER_LCA"
        }

        for issue in issues:
            if issue.code in review_codes:
                return True

        return False

    def _generate_recommendations(
        self,
        issues: List[ValidationIssue],
        score: float,
        canonical: CanonicalI129
    ) -> List[str]:
        """
        Generate actionable recommendations based on issues.

        Args:
            issues: Validation issues found
            score: Calculated quality score
            canonical: Normalized data

        Returns:
            List of recommendation strings
        """
        recommendations = []

        # Group issues by type for recommendations
        format_issues = [i for i in issues if i.rule_type == RuleType.FORMAT]
        confidence_issues = [i for i in issues if i.rule_type == RuleType.CONFIDENCE]
        crossfield_issues = [i for i in issues if i.rule_type == RuleType.CROSSFIELD]

        # Format recommendations
        if len(format_issues) > 3:
            recommendations.append(
                f"Review and correct {len(format_issues)} format issues - focus on FEIN, dates, and phone numbers"
            )
        elif format_issues:
            fields = list(set(i.field for i in format_issues if i.field))[:3]
            if fields:
                recommendations.append(f"Fix format issues in: {', '.join(fields)}")

        # Confidence recommendations
        low_conf_fields = [i.field for i in confidence_issues if i.severity in [Severity.CRITICAL, Severity.MAJOR]]
        if low_conf_fields:
            recommendations.append(
                f"Manually verify {len(low_conf_fields)} low-confidence fields"
            )

        # Cross-field recommendations
        if crossfield_issues:
            date_issues = [i for i in crossfield_issues if "DATE" in i.code]
            if date_issues:
                recommendations.append("Review and correct date inconsistencies")

            wage_issues = [i for i in crossfield_issues if "WAGE" in i.code]
            if wage_issues:
                recommendations.append("Verify wage information meets prevailing wage requirements")

        # Score-based recommendations
        if score < 50:
            recommendations.insert(0, "URGENT: Document requires significant corrections before processing")
        elif score < 70:
            recommendations.insert(0, "Document needs review and corrections before final submission")
        elif score < 85:
            recommendations.append("Minor improvements recommended for optimal processing")

        # Classification-specific recommendations
        if canonical.classification.value == "H1B" and not canonical.petition.lca_number:
            recommendations.insert(0, "Add certified LCA number (required for H1B)")

        # Limit recommendations
        return recommendations[:5]

    def _calculate_field_coverage(self, canonical: CanonicalI129, evidence_map: Dict[str, EvidenceRef]) -> float:
        """Calculate percentage of expected fields that are filled."""
        expected_fields = [
            "employer.legal_name", "employer.fein", "employer.address_line1",
            "employer.city", "employer.state", "employer.zip_code",
            "beneficiary.full_name", "beneficiary.date_of_birth",
            "petition.job_title", "petition.start_date", "petition.end_date"
        ]

        filled_count = 0
        for field_path in expected_fields:
            try:
                parts = field_path.split('.')
                obj = canonical
                for part in parts:
                    obj = getattr(obj, part)
                if obj:
                    filled_count += 1
            except AttributeError:
                pass

        return filled_count / len(expected_fields) if expected_fields else 0

    def _calculate_average_confidence(self, evidence_map: Dict[str, EvidenceRef]) -> float:
        """Calculate average confidence across all fields."""
        if not evidence_map:
            return 0.0

        confidences = [e.confidence for e in evidence_map.values() if e]
        return sum(confidences) / len(confidences) if confidences else 0.0

    def _has_issue_clustering(self, issues: List[ValidationIssue]) -> bool:
        """Detect if issues are clustered in specific areas."""
        if len(issues) < 5:
            return False

        # Count issues by field prefix (section)
        section_counts = {}
        for issue in issues:
            if issue.field:
                section = issue.field.split('.')[0]
                section_counts[section] = section_counts.get(section, 0) + 1

        # Check if any section has more than 50% of issues
        max_section_issues = max(section_counts.values()) if section_counts else 0
        return max_section_issues > len(issues) * 0.5


class MetricsCalculator:
    """Calculates detailed metrics for validation reports."""

    @staticmethod
    def calculate_metrics(
        issues: List[ValidationIssue],
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef]
    ) -> ValidationMetrics:
        """
        Calculate comprehensive validation metrics.

        Args:
            issues: List of validation issues
            canonical: Normalized data
            evidence_map: Evidence references

        Returns:
            ValidationMetrics object
        """
        metrics = ValidationMetrics(
            total_issues=len(issues),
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
        )

        # Count by severity
        for issue in issues:
            if issue.severity == Severity.CRITICAL:
                metrics.critical_count += 1
            elif issue.severity == Severity.MAJOR:
                metrics.major_count += 1
            elif issue.severity == Severity.MINOR:
                metrics.minor_count += 1
            else:
                metrics.info_count += 1

            # Count by rule type
            if issue.rule_type == RuleType.FORMAT:
                metrics.format_issues += 1
            elif issue.rule_type == RuleType.CONFIDENCE:
                metrics.confidence_issues += 1
            elif issue.rule_type == RuleType.CROSSFIELD:
                metrics.crossfield_issues += 1
            elif issue.rule_type == RuleType.REQUIRED:
                metrics.required_issues += 1

        # Calculate field coverage
        if canonical.extracted_fields > 0:
            metrics.field_coverage_percent = (
                metrics.fields_normalized / canonical.extracted_fields
            ) * 100

        # Calculate confidence metrics
        if evidence_map:
            confidences = [e.confidence for e in evidence_map.values() if e]
            if confidences:
                metrics.avg_confidence = sum(confidences) / len(confidences)
                metrics.min_confidence = min(confidences)
                metrics.low_confidence_fields = sum(
                    1 for c in confidences if c < 0.85
                )

        return metrics