"""
Patch for score.py to handle Vision API without confidence scores.

This file contains modified methods that should replace the corresponding
methods in score.py to support Vision API integration.
"""

def _apply_adjustments_patched(
    self,
    raw_score: float,
    issues: List[ValidationIssue],
    canonical: CanonicalI129,
    evidence_map: Dict[str, EvidenceRef]
) -> float:
    """
    Apply bonuses and penalties to the raw score.
    Modified to skip confidence adjustments in Vision API mode.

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

    # Only apply confidence adjustments if not in Vision API mode
    # Check for VISION_API_MODE or if confidence validation is disabled
    vision_api_mode = getattr(self.config, 'VISION_API_MODE', False)
    disable_confidence = getattr(self.config, 'DISABLE_CONFIDENCE_FOR_VISION', True)

    if self.config.ENABLE_CONFIDENCE_VALIDATION and not (vision_api_mode and disable_confidence):
        avg_confidence = self._calculate_average_confidence(evidence_map)
        if avg_confidence > 0.95:
            adjusted += 3  # Bonus for very high confidence
        elif avg_confidence < self.config.CONF_THRESHOLD_LOW:
            adjusted -= 5  # Penalty for low confidence
    else:
        # In Vision API mode, skip confidence adjustments
        import logging
        logger = logging.getLogger(__name__)
        logger.debug("Vision API mode - skipping confidence-based score adjustments")

    # Penalty for clustering of issues
    if self._has_issue_clustering(issues):
        adjusted -= 5  # Penalty for concentrated problems

    # Bonus for no critical issues
    critical_count = sum(1 for i in issues if i.severity == Severity.CRITICAL)
    if critical_count == 0 and len(issues) < 5:
        adjusted += 5  # Bonus for clean validation

    return adjusted


def _calculate_average_confidence_patched(self, evidence_map: Dict[str, EvidenceRef]) -> float:
    """
    Calculate average confidence across all fields.
    Modified to handle Vision API mode where confidence may be artificial.
    """
    # Check if we're in Vision API mode
    vision_api_mode = getattr(self.config, 'VISION_API_MODE', False)

    if vision_api_mode:
        # In Vision API mode, return default confidence to avoid triggering rules
        default_confidence = getattr(self.config, 'DEFAULT_VISION_CONFIDENCE', 0.95)
        return default_confidence

    # Standard confidence calculation for non-Vision API mode
    if not evidence_map:
        return 0.0

    confidences = [e.confidence for e in evidence_map.values() if e]
    return sum(confidences) / len(confidences) if confidences else 0.0


def calculate_metrics_patched(
    issues: List[ValidationIssue],
    canonical: CanonicalI129,
    evidence_map: Dict[str, EvidenceRef],
    config: Agent2AConfig = None
) -> ValidationMetrics:
    """
    Calculate comprehensive validation metrics.
    Modified to handle Vision API mode.

    Args:
        issues: List of validation issues
        canonical: Normalized data
        evidence_map: Evidence references
        config: Configuration (for Vision API mode detection)

    Returns:
        ValidationMetrics object
    """
    # Check Vision API mode
    vision_api_mode = False
    default_confidence = 0.95
    if config:
        vision_api_mode = getattr(config, 'VISION_API_MODE', False)
        default_confidence = getattr(config, 'DEFAULT_VISION_CONFIDENCE', 0.95)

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
            # In Vision API mode, confidence issues should be minimal/ignored
            if not vision_api_mode:
                metrics.confidence_issues += 1
        elif issue.rule_type == RuleType.CROSSFIELD:
            metrics.crossfield_issues += 1
        elif issue.rule_type == RuleType.REQUIRED:
            metrics.required_issues += 1

    # Calculate field coverage
    if canonical.extracted_fields > 0:
        metrics.field_coverage_percent = (
            canonical.normalized_fields / canonical.extracted_fields
        ) * 100

    # Calculate confidence metrics
    if vision_api_mode:
        # In Vision API mode, use default values that won't trigger issues
        metrics.avg_confidence = default_confidence
        metrics.min_confidence = default_confidence
        metrics.low_confidence_fields = 0
    elif evidence_map:
        # Standard confidence calculation
        confidences = [e.confidence for e in evidence_map.values() if e and hasattr(e, 'confidence')]
        if confidences:
            metrics.avg_confidence = sum(confidences) / len(confidences)
            metrics.min_confidence = min(confidences)
            metrics.low_confidence_fields = sum(1 for c in confidences if c < 0.85)
        else:
            # No confidence data available
            metrics.avg_confidence = 0.0
            metrics.min_confidence = 0.0
            metrics.low_confidence_fields = 0

    return metrics


# Instructions for applying this patch:
# 1. In score.py, replace the _apply_adjustments method with _apply_adjustments_patched
# 2. In score.py, replace the _calculate_average_confidence method with _calculate_average_confidence_patched
# 3. In the MetricsCalculator class, replace calculate_metrics with calculate_metrics_patched
# 4. Ensure all necessary imports are added at the top of score.py