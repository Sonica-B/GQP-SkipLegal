"""
Simplified scoring system for Agent 2A with Vision API only.
All confidence-related scoring has been removed.
"""

import logging
from typing import List, Dict, Any, Tuple
from dataclasses import dataclass

from agent2a.models import (
    ValidationIssue, ValidationReport, ValidationMetrics,
    Severity, RuleType, CanonicalI129, EvidenceRef
)
from agent2a.config_vision_only import Agent2AConfig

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
    Simplified scoring system without confidence metrics.
    Focuses on format validation, completeness, and business logic.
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
        Calculate the overall quality score without confidence metrics.

        Args:
            issues: List of validation issues found
            canonical: Normalized data
            evidence_map: Evidence references (no confidence)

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

        # Apply adjustments (simplified without confidence)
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
        Simplified version without confidence adjustments.

        Args:
            raw_score: Initial calculated score
            issues: Validation issues
            canonical: Normalized data
            evidence_map: Evidence references

        Returns:
            Adjusted score
        """
        adjusted = raw_score

        # Bonus for high field coverage
        field_coverage = self._calculate_field_coverage(canonical, evidence_map)
        if field_coverage > 0.9:
            adjusted += 5  # Bonus for >90% coverage
        elif field_coverage < 0.5:
            adjusted -= 10  # Penalty for <50% coverage

        # Penalty for clustering of issues
        if self._has_issue_clustering(issues):
            adjusted -= 5  # Penalty for concentrated problems

        # Bonus for no critical issues
        critical_count = sum(1 for i in issues if i.severity == Severity.CRITICAL)
        if critical_count == 0 and len(issues) < 5:
            adjusted += 5  # Bonus for clean validation

        # Bonus for complete critical fields
        critical_fields = self.config.get_critical_fields(canonical.petition.classification)
        if self._has_all_critical_fields(canonical, critical_fields):
            adjusted += 3  # Bonus for having all critical fields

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
            issues: List of validation issues
            score: Calculated score
            canonical: Normalized data

        Returns:
            List of recommendation strings
        """
        recommendations = []

        # Count issues by type
        issue_types = {}
        for issue in issues:
            issue_types[issue.rule_type] = issue_types.get(issue.rule_type, 0) + 1

        # Format validation recommendations
        if issue_types.get(RuleType.FORMAT, 0) > 0:
            format_fields = set(i.field for i in issues if i.rule_type == RuleType.FORMAT)
            recommendations.append(f"Review format of {len(format_fields)} fields: {', '.join(list(format_fields)[:3])}")

        # Required fields recommendations
        if issue_types.get(RuleType.REQUIRED, 0) > 0:
            missing_fields = [i.field for i in issues if i.rule_type == RuleType.REQUIRED and i.field]
            if missing_fields:
                recommendations.append(f"Add missing required fields: {', '.join(missing_fields[:3])}")

        # Cross-field validation recommendations
        if issue_types.get(RuleType.CROSSFIELD, 0) > 0:
            recommendations.append("Review date consistency and wage comparisons")

        # Critical issues
        critical_issues = [i for i in issues if i.severity == Severity.CRITICAL]
        if critical_issues:
            recommendations.insert(0, f"Address {len(critical_issues)} critical issues immediately")

        # Low score recommendation
        if score < 60:
            recommendations.append("Document requires significant corrections before approval")

        # Field coverage
        field_coverage = self._calculate_field_coverage(canonical, {})
        if field_coverage < 0.7:
            recommendations.append("Increase field coverage by extracting more data points")

        return recommendations[:5]  # Return top 5 recommendations

    def _calculate_field_coverage(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef]
    ) -> float:
        """Calculate percentage of expected fields that have values."""
        # Define expected fields based on classification
        expected_fields = [
            'employer.legal_name', 'employer.fein',
            'beneficiary.full_name', 'beneficiary.date_of_birth',
            'petition.start_date', 'petition.end_date',
            'petition.classification'
        ]

        if canonical.petition.classification == "H1B":
            expected_fields.extend([
                'petition.lca_number', 'petition.job_title',
                'petition.prevailing_wage', 'petition.offered_wage'
            ])

        # Count how many expected fields have values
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

    def _has_all_critical_fields(self, canonical: CanonicalI129, critical_fields: List[str]) -> bool:
        """Check if all critical fields have values."""
        for field_path in critical_fields:
            try:
                parts = field_path.split('.')
                obj = canonical
                for part in parts:
                    obj = getattr(obj, part)
                if not obj:
                    return False
            except AttributeError:
                return False
        return True


class MetricsCalculator:
    """Calculates metrics for validation reports without confidence metrics."""

    @staticmethod
    def calculate_metrics(
        issues: List[ValidationIssue],
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef]
    ) -> ValidationMetrics:
        """
        Calculate validation metrics without confidence scores.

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
            confidence_issues=0,  # Always 0 for Vision API
            crossfield_issues=0,
            required_issues=0,
            fields_extracted=canonical.extracted_fields,
            fields_normalized=canonical.normalized_fields,
            fields_validated=len(evidence_map),
            field_coverage_percent=0.0,
            avg_confidence=1.0,  # Default to 1.0 (not used)
            min_confidence=1.0,  # Default to 1.0 (not used)
            low_confidence_fields=0  # Always 0 for Vision API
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

            # Count by rule type (excluding confidence)
            if issue.rule_type == RuleType.FORMAT:
                metrics.format_issues += 1
            elif issue.rule_type == RuleType.CROSSFIELD:
                metrics.crossfield_issues += 1
            elif issue.rule_type == RuleType.REQUIRED:
                metrics.required_issues += 1

        # Calculate field coverage
        if canonical.extracted_fields > 0:
            metrics.field_coverage_percent = (
                canonical.normalized_fields / canonical.extracted_fields
            ) * 100

        return metrics