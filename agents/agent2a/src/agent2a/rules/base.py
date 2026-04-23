"""
Base classes for validation rules in Agent 2A.

This module defines the abstract base classes and interfaces for
implementing validation rules, as well as the rule engine that
orchestrates their execution.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Dict, Any, Optional, Callable
import logging

from agent2a.models import (
    ValidationIssue, Severity, RuleType, EvidenceRef,
    CanonicalI129, ValidationReport
)
from agent2a.config import Agent2AConfig

logger = logging.getLogger(__name__)


@dataclass
class RuleResult:
    """Result from executing a single validation rule."""
    passed: bool
    issues: List[ValidationIssue]
    metadata: Optional[Dict[str, Any]] = None


class BaseRule(ABC):
    """
    Abstract base class for validation rules.

    All validation rules must inherit from this class and implement
    the validate method.
    """

    def __init__(self, config: Agent2AConfig):
        """
        Initialize the rule with configuration.

        Args:
            config: Agent 2A configuration
        """
        self.config = config
        self.enabled = True

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the unique name of this rule."""
        pass

    @property
    @abstractmethod
    def rule_type(self) -> RuleType:
        """Return the type of this rule."""
        pass

    @property
    def description(self) -> str:
        """Return a human-readable description of this rule."""
        return f"{self.rule_type.value} rule: {self.name}"

    @abstractmethod
    def validate(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> RuleResult:
        """
        Execute the validation rule.

        Args:
            canonical: Normalized canonical data
            evidence_map: Map of field names to evidence references
            context: Optional context data (e.g., manifest metadata)

        Returns:
            RuleResult containing validation outcome
        """
        pass

    def create_issue(
        self,
        code: str,
        message: str,
        severity: Severity,
        field: Optional[str] = None,
        evidence: Optional[EvidenceRef] = None,
        suggestion: Optional[str] = None
    ) -> ValidationIssue:
        """
        Helper method to create a validation issue.

        Args:
            code: Unique error code
            message: Human-readable error message
            severity: Issue severity level
            field: Optional field name
            evidence: Optional evidence reference
            suggestion: Optional fix suggestion

        Returns:
            ValidationIssue object
        """
        return ValidationIssue(
            code=code,
            message=message,
            severity=severity,
            field=field,
            evidence=evidence,
            rule=self.name,
            rule_type=self.rule_type,
            suggestion=suggestion
        )


class RuleSet(ABC):
    """
    Abstract base class for a collection of related rules.

    Rule sets group related validation rules and provide methods
    to execute them as a unit.
    """

    def __init__(self, config: Agent2AConfig):
        """
        Initialize the rule set.

        Args:
            config: Agent 2A configuration
        """
        self.config = config
        self.rules: List[BaseRule] = []
        self._initialize_rules()

    @abstractmethod
    def _initialize_rules(self):
        """Initialize the rules in this rule set."""
        pass

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the name of this rule set."""
        pass

    def add_rule(self, rule: BaseRule):
        """Add a rule to this rule set."""
        self.rules.append(rule)

    def remove_rule(self, rule_name: str):
        """Remove a rule by name."""
        self.rules = [r for r in self.rules if r.name != rule_name]

    def get_rule(self, rule_name: str) -> Optional[BaseRule]:
        """Get a rule by name."""
        for rule in self.rules:
            if rule.name == rule_name:
                return rule
        return None

    def execute(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> List[ValidationIssue]:
        """
        Execute all rules in this rule set.

        Args:
            canonical: Normalized canonical data
            evidence_map: Map of field names to evidence references
            context: Optional context data

        Returns:
            List of validation issues found
        """
        all_issues = []

        for rule in self.rules:
            if not rule.enabled:
                continue

            try:
                result = rule.validate(canonical, evidence_map, context)
                all_issues.extend(result.issues)

                if result.metadata:
                    logger.debug(f"Rule {rule.name} metadata: {result.metadata}")

            except Exception as e:
                logger.error(f"Error executing rule {rule.name}: {e}")
                # Create a system error issue
                all_issues.append(
                    ValidationIssue(
                        code="RULE_ERROR",
                        message=f"Error executing rule {rule.name}: {str(e)}",
                        severity=Severity.MAJOR,
                        rule=rule.name,
                        rule_type=rule.rule_type
                    )
                )

        return all_issues


class RuleEngine:
    """
    Main rule engine that orchestrates validation rule execution.

    This class manages multiple rule sets and coordinates their
    execution to produce a complete validation report.
    """

    def __init__(self, config: Agent2AConfig):
        """
        Initialize the rule engine.

        Args:
            config: Agent 2A configuration
        """
        self.config = config
        self.rule_sets: Dict[str, RuleSet] = {}
        self.custom_rules: List[BaseRule] = []

    def add_rule_set(self, rule_set: RuleSet):
        """Add a rule set to the engine."""
        self.rule_sets[rule_set.name] = rule_set
        logger.info(f"Added rule set: {rule_set.name} with {len(rule_set.rules)} rules")

    def remove_rule_set(self, name: str):
        """Remove a rule set by name."""
        if name in self.rule_sets:
            del self.rule_sets[name]
            logger.info(f"Removed rule set: {name}")

    def add_custom_rule(self, rule: BaseRule):
        """Add a custom rule outside of rule sets."""
        self.custom_rules.append(rule)
        logger.info(f"Added custom rule: {rule.name}")

    def execute_all(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None,
        report: Optional[ValidationReport] = None
    ) -> List[ValidationIssue]:
        """
        Execute all registered rules and rule sets.

        Args:
            canonical: Normalized canonical data
            evidence_map: Map of field names to evidence references
            context: Optional context data
            report: Optional ValidationReport to update

        Returns:
            List of all validation issues found
        """
        all_issues = []

        # Execute rule sets
        for name, rule_set in self.rule_sets.items():
            logger.debug(f"Executing rule set: {name}")
            issues = rule_set.execute(canonical, evidence_map, context)
            all_issues.extend(issues)

            # Update report if provided
            if report:
                for issue in issues:
                    report.add_issue(issue)

        # Execute custom rules
        for rule in self.custom_rules:
            if not rule.enabled:
                continue

            try:
                logger.debug(f"Executing custom rule: {rule.name}")
                result = rule.validate(canonical, evidence_map, context)
                all_issues.extend(result.issues)

                if report:
                    for issue in result.issues:
                        report.add_issue(issue)

            except Exception as e:
                logger.error(f"Error executing custom rule {rule.name}: {e}")
                error_issue = ValidationIssue(
                    code="RULE_ERROR",
                    message=f"Error executing rule {rule.name}: {str(e)}",
                    severity=Severity.MAJOR,
                    rule=rule.name,
                    rule_type=RuleType.CONSISTENCY
                )
                all_issues.append(error_issue)

                if report:
                    report.add_issue(error_issue)

        logger.info(f"Rule engine found {len(all_issues)} issues")
        return all_issues

    def execute_subset(
        self,
        rule_set_names: List[str],
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> List[ValidationIssue]:
        """
        Execute only specified rule sets.

        Args:
            rule_set_names: Names of rule sets to execute
            canonical: Normalized canonical data
            evidence_map: Map of field names to evidence references
            context: Optional context data

        Returns:
            List of validation issues from specified rule sets
        """
        all_issues = []

        for name in rule_set_names:
            if name not in self.rule_sets:
                logger.warning(f"Rule set not found: {name}")
                continue

            rule_set = self.rule_sets[name]
            issues = rule_set.execute(canonical, evidence_map, context)
            all_issues.extend(issues)

        return all_issues

    def get_enabled_rules(self) -> List[str]:
        """Get list of all enabled rule names."""
        enabled = []

        for rule_set in self.rule_sets.values():
            for rule in rule_set.rules:
                if rule.enabled:
                    enabled.append(f"{rule_set.name}.{rule.name}")

        for rule in self.custom_rules:
            if rule.enabled:
                enabled.append(f"custom.{rule.name}")

        return enabled

    def disable_rule(self, rule_path: str):
        """
        Disable a specific rule.

        Args:
            rule_path: Path to rule (e.g., "format.fein_format")
        """
        parts = rule_path.split(".")
        if len(parts) != 2:
            logger.warning(f"Invalid rule path: {rule_path}")
            return

        set_name, rule_name = parts

        if set_name == "custom":
            for rule in self.custom_rules:
                if rule.name == rule_name:
                    rule.enabled = False
                    logger.info(f"Disabled custom rule: {rule_name}")
                    return
        elif set_name in self.rule_sets:
            rule = self.rule_sets[set_name].get_rule(rule_name)
            if rule:
                rule.enabled = False
                logger.info(f"Disabled rule: {rule_path}")

    def enable_rule(self, rule_path: str):
        """
        Enable a specific rule.

        Args:
            rule_path: Path to rule (e.g., "format.fein_format")
        """
        parts = rule_path.split(".")
        if len(parts) != 2:
            logger.warning(f"Invalid rule path: {rule_path}")
            return

        set_name, rule_name = parts

        if set_name == "custom":
            for rule in self.custom_rules:
                if rule.name == rule_name:
                    rule.enabled = True
                    logger.info(f"Enabled custom rule: {rule_name}")
                    return
        elif set_name in self.rule_sets:
            rule = self.rule_sets[set_name].get_rule(rule_name)
            if rule:
                rule.enabled = True
                logger.info(f"Enabled rule: {rule_path}")