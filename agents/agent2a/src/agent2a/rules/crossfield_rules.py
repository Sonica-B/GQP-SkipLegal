"""
Cross-field validation rules for Agent 2A.

This module contains rules that validate relationships and
consistency between different fields.
"""

import logging
from typing import Dict, Any, Optional
from datetime import datetime, timedelta

from agent2a.rules.base import BaseRule, RuleSet, RuleResult
from agent2a.models import (
    CanonicalI129, EvidenceRef, Severity, RuleType, VisaClassification
)
from agent2a.config import Agent2AConfig

logger = logging.getLogger(__name__)


class DateOrderRule(BaseRule):
    """Validates logical ordering of date fields."""

    @property
    def name(self) -> str:
        return "date_order"

    @property
    def rule_type(self) -> RuleType:
        return RuleType.CROSSFIELD

    def validate(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> RuleResult:
        issues = []

        # Check petition dates
        if canonical.petition.start_date and canonical.petition.end_date:
            start = self._parse_date(canonical.petition.start_date)
            end = self._parse_date(canonical.petition.end_date)

            if start and end:
                if start > end:
                    issues.append(self.create_issue(
                        code="DATE_ORDER_PETITION",
                        message=f"Petition end date ({canonical.petition.end_date}) is before start date ({canonical.petition.start_date})",
                        severity=Severity.CRITICAL,
                        field="petition.end_date",
                        evidence=evidence_map.get("petition.end_date"),
                        suggestion="End date must be after start date"
                    ))

                # Check for reasonable duration (max 3 years for H1B)
                if canonical.classification == VisaClassification.H1B:
                    duration = (end - start).days / 365.25
                    if duration > 3.1:  # Allow slight buffer
                        issues.append(self.create_issue(
                            code="PETITION_DURATION_EXCESSIVE",
                            message=f"Petition duration exceeds 3 years: {duration:.1f} years",
                            severity=Severity.MAJOR,
                            suggestion="H1B petitions are limited to 3 years maximum"
                        ))

        # Check LCA dates if present
        if canonical.petition.lca_start_date and canonical.petition.lca_end_date:
            lca_start = self._parse_date(canonical.petition.lca_start_date)
            lca_end = self._parse_date(canonical.petition.lca_end_date)

            if lca_start and lca_end and lca_start > lca_end:
                issues.append(self.create_issue(
                    code="DATE_ORDER_LCA",
                    message=f"LCA end date is before start date",
                    severity=Severity.MAJOR,
                    field="petition.lca_end_date",
                    evidence=evidence_map.get("petition.lca_end_date"),
                    suggestion="LCA end date must be after start date"
                ))

        # Check DOB is reasonable
        if canonical.beneficiary.date_of_birth:
            dob = self._parse_date(canonical.beneficiary.date_of_birth)
            if dob:
                today = datetime.now()
                age = (today - dob).days / 365.25

                if age < 18:
                    issues.append(self.create_issue(
                        code="BENEFICIARY_UNDERAGE",
                        message=f"Beneficiary appears to be under 18 years old",
                        severity=Severity.CRITICAL,
                        field="beneficiary.date_of_birth",
                        evidence=evidence_map.get("beneficiary.date_of_birth")
                    ))
                elif age > 70:
                    issues.append(self.create_issue(
                        code="BENEFICIARY_AGE_HIGH",
                        message=f"Beneficiary age ({age:.0f}) is unusually high",
                        severity=Severity.MINOR,
                        field="beneficiary.date_of_birth",
                        evidence=evidence_map.get("beneficiary.date_of_birth"),
                        suggestion="Verify date of birth is correct"
                    ))

        return RuleResult(passed=len(issues) == 0, issues=issues)

    def _parse_date(self, date_str: str) -> Optional[datetime]:
        """Parse date string to datetime object."""
        try:
            return datetime.strptime(date_str, "%Y-%m-%d")
        except ValueError:
            return None


class LCAConsistencyRule(BaseRule):
    """Validates consistency between petition and LCA dates."""

    @property
    def name(self) -> str:
        return "lca_consistency"

    @property
    def rule_type(self) -> RuleType:
        return RuleType.CROSSFIELD

    def validate(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> RuleResult:
        issues = []

        # Only check for H1B petitions
        if canonical.classification != VisaClassification.H1B:
            return RuleResult(passed=True, issues=[])

        # Check petition dates fall within LCA dates
        if all([canonical.petition.start_date, canonical.petition.end_date,
                canonical.petition.lca_start_date, canonical.petition.lca_end_date]):

            pet_start = self._parse_date(canonical.petition.start_date)
            pet_end = self._parse_date(canonical.petition.end_date)
            lca_start = self._parse_date(canonical.petition.lca_start_date)
            lca_end = self._parse_date(canonical.petition.lca_end_date)

            if pet_start and lca_start and pet_start < lca_start:
                issues.append(self.create_issue(
                    code="PETITION_BEFORE_LCA",
                    message=f"Petition start date is before LCA start date",
                    severity=Severity.MAJOR,
                    field="petition.start_date",
                    evidence=evidence_map.get("petition.start_date"),
                    suggestion="Petition dates must be within LCA validity period"
                ))

            if pet_end and lca_end and pet_end > lca_end:
                issues.append(self.create_issue(
                    code="PETITION_AFTER_LCA",
                    message=f"Petition end date is after LCA end date",
                    severity=Severity.MAJOR,
                    field="petition.end_date",
                    evidence=evidence_map.get("petition.end_date"),
                    suggestion="Petition dates must be within LCA validity period"
                ))

        return RuleResult(passed=len(issues) == 0, issues=issues)

    def _parse_date(self, date_str: str) -> Optional[datetime]:
        """Parse date string to datetime object."""
        try:
            return datetime.strptime(date_str, "%Y-%m-%d")
        except ValueError:
            return None


class WageConsistencyRule(BaseRule):
    """Validates wage information consistency."""

    @property
    def name(self) -> str:
        return "wage_consistency"

    @property
    def rule_type(self) -> RuleType:
        return RuleType.CROSSFIELD

    def validate(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> RuleResult:
        issues = []

        # Check actual wage vs prevailing wage
        if canonical.petition.actual_wage and canonical.petition.prevailing_wage:
            if canonical.petition.actual_wage < canonical.petition.prevailing_wage:
                issues.append(self.create_issue(
                    code="WAGE_BELOW_PREVAILING",
                    message=f"Actual wage (${canonical.petition.actual_wage:,.2f}) is below prevailing wage (${canonical.petition.prevailing_wage:,.2f})",
                    severity=Severity.CRITICAL,
                    suggestion="Actual wage must meet or exceed prevailing wage"
                ))

        # Check wage level is appropriate
        if canonical.petition.wage_level and canonical.petition.actual_wage:
            # Rough wage level checks (these would be more sophisticated in production)
            wage_level_map = {"I": 1, "II": 2, "III": 3, "IV": 4, "1": 1, "2": 2, "3": 3, "4": 4}
            level_num = wage_level_map.get(canonical.petition.wage_level)

            if level_num:
                # Example thresholds (would be based on actual DOL data)
                if level_num >= 3 and canonical.petition.actual_wage < 80000:
                    issues.append(self.create_issue(
                        code="WAGE_LEVEL_MISMATCH",
                        message=f"Wage level {canonical.petition.wage_level} typically requires higher salary",
                        severity=Severity.MINOR,
                        field="petition.wage_level",
                        evidence=evidence_map.get("petition.wage_level"),
                        suggestion="Verify wage level matches job requirements and salary"
                    ))

        return RuleResult(passed=len(issues) == 0, issues=issues)


class AddressConsistencyRule(BaseRule):
    """Validates address consistency and completeness."""

    @property
    def name(self) -> str:
        return "address_consistency"

    @property
    def rule_type(self) -> RuleType:
        return RuleType.CROSSFIELD

    def validate(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> RuleResult:
        issues = []

        # Check employer address completeness
        employer_addr_fields = [
            canonical.employer.address_line1,
            canonical.employer.city,
            canonical.employer.state,
            canonical.employer.zip_code
        ]

        if any(employer_addr_fields) and not all(employer_addr_fields):
            missing = []
            if not canonical.employer.address_line1:
                missing.append("street address")
            if not canonical.employer.city:
                missing.append("city")
            if not canonical.employer.state:
                missing.append("state")
            if not canonical.employer.zip_code:
                missing.append("ZIP code")

            issues.append(self.create_issue(
                code="EMPLOYER_ADDRESS_INCOMPLETE",
                message=f"Employer address is incomplete - missing: {', '.join(missing)}",
                severity=Severity.MAJOR,
                suggestion="Complete employer address is required"
            ))

        # Check worksite address if different
        worksite_fields = [
            canonical.petition.worksite_address,
            canonical.petition.worksite_city,
            canonical.petition.worksite_state,
            canonical.petition.worksite_zip
        ]

        if any(worksite_fields) and not all(worksite_fields):
            issues.append(self.create_issue(
                code="WORKSITE_ADDRESS_INCOMPLETE",
                message="Worksite address is incomplete",
                severity=Severity.MINOR,
                suggestion="If worksite differs from employer address, complete all fields"
            ))

        return RuleResult(passed=len(issues) == 0, issues=issues)


class NameConsistencyRule(BaseRule):
    """Validates name consistency across fields."""

    @property
    def name(self) -> str:
        return "name_consistency"

    @property
    def rule_type(self) -> RuleType:
        return RuleType.CROSSFIELD

    def validate(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> RuleResult:
        issues = []

        # Check beneficiary name consistency
        if canonical.beneficiary.full_name:
            # Build expected full name from parts
            name_parts = []
            if canonical.beneficiary.first_name:
                name_parts.append(canonical.beneficiary.first_name)
            if canonical.beneficiary.middle_name:
                name_parts.append(canonical.beneficiary.middle_name)
            if canonical.beneficiary.last_name:
                name_parts.append(canonical.beneficiary.last_name)

            if name_parts:
                expected_full = " ".join(name_parts)
                # Normalize for comparison
                expected_normalized = expected_full.upper().replace(" ", "")
                actual_normalized = canonical.beneficiary.full_name.upper().replace(" ", "")

                if expected_normalized != actual_normalized:
                    # Check if it's just a different format (e.g., Last, First vs First Last)
                    if canonical.beneficiary.last_name and canonical.beneficiary.first_name:
                        alt_format = f"{canonical.beneficiary.last_name}, {canonical.beneficiary.first_name}"
                        alt_normalized = alt_format.upper().replace(" ", "").replace(",", "")

                        if actual_normalized != alt_normalized:
                            issues.append(self.create_issue(
                                code="NAME_PARTS_MISMATCH",
                                message=f"Full name doesn't match name parts",
                                severity=Severity.MINOR,
                                field="beneficiary.full_name",
                                evidence=evidence_map.get("beneficiary.full_name"),
                                suggestion=f"Expected: {expected_full}"
                            ))

        # Check for required name fields
        if not canonical.beneficiary.full_name and not (
            canonical.beneficiary.first_name and canonical.beneficiary.last_name
        ):
            issues.append(self.create_issue(
                code="BENEFICIARY_NAME_MISSING",
                message="Beneficiary name is required",
                severity=Severity.CRITICAL,
                suggestion="Provide beneficiary's full name or first and last name"
            ))

        if not canonical.employer.legal_name:
            issues.append(self.create_issue(
                code="EMPLOYER_NAME_MISSING",
                message="Employer legal name is required",
                severity=Severity.CRITICAL,
                field="employer.legal_name",
                suggestion="Provide employer's legal name"
            ))

        return RuleResult(passed=len(issues) == 0, issues=issues)


class ClassificationRequirementsRule(BaseRule):
    """Validates visa classification-specific requirements."""

    @property
    def name(self) -> str:
        return "classification_requirements"

    @property
    def rule_type(self) -> RuleType:
        return RuleType.CROSSFIELD

    def validate(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> RuleResult:
        issues = []

        # H1B specific requirements
        if canonical.classification == VisaClassification.H1B:
            required_fields = [
                ("petition.lca_number", "LCA number"),
                ("petition.job_title", "Job title"),
                ("petition.wage_level", "Wage level"),
                ("employer.fein", "Employer FEIN")
            ]

            for field_path, field_name in required_fields:
                value = self._get_field_value(canonical, field_path)
                if not value:
                    issues.append(self.create_issue(
                        code=f"H1B_MISSING_{field_path.upper().replace('.', '_')}",
                        message=f"{field_name} is required for H1B petitions",
                        severity=Severity.CRITICAL,
                        field=field_path,
                        evidence=evidence_map.get(field_path),
                        suggestion=f"Add {field_name} for H1B petition"
                    ))

        # L1 specific requirements
        elif canonical.classification in [VisaClassification.L1A, VisaClassification.L1B]:
            if not canonical.beneficiary.passport_number:
                issues.append(self.create_issue(
                    code="L1_MISSING_PASSPORT",
                    message="Passport number is required for L1 petitions",
                    severity=Severity.MAJOR,
                    field="beneficiary.passport_number",
                    suggestion="Add beneficiary's passport number"
                ))

        return RuleResult(passed=len(issues) == 0, issues=issues)

    def _get_field_value(self, canonical: CanonicalI129, field_path: str) -> Optional[Any]:
        """Get value from nested field path."""
        try:
            parts = field_path.split('.')
            obj = canonical
            for part in parts:
                obj = getattr(obj, part)
            return obj
        except AttributeError:
            return None


class DocumentCompletenessRule(BaseRule):
    """Validates document completeness based on context."""

    @property
    def name(self) -> str:
        return "document_completeness"

    @property
    def rule_type(self) -> RuleType:
        return RuleType.CROSSFIELD

    def validate(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> RuleResult:
        issues = []

        # Check completeness from Agent 1 context
        if context and "completeness" in context:
            completeness = context["completeness"]

            if "missing_documents" in completeness:
                for doc_type in completeness["missing_documents"]:
                    # Check if it's critical for this visa type
                    if self._is_critical_document(doc_type, canonical.classification):
                        issues.append(self.create_issue(
                            code=f"MISSING_DOCUMENT_{doc_type}",
                            message=f"Required document missing: {doc_type}",
                            severity=Severity.CRITICAL,
                            suggestion=f"Add {doc_type} to complete the petition"
                        ))
                    else:
                        issues.append(self.create_issue(
                            code=f"OPTIONAL_DOCUMENT_{doc_type}",
                            message=f"Optional document missing: {doc_type}",
                            severity=Severity.INFO,
                            suggestion=f"Consider adding {doc_type} to strengthen the petition"
                        ))

            if "completeness_score" in completeness:
                score = completeness["completeness_score"]
                if score < 0.8:
                    issues.append(self.create_issue(
                        code="LOW_COMPLETENESS_SCORE",
                        message=f"Document completeness score is low: {score:.2f}",
                        severity=Severity.MAJOR,
                        suggestion="Review missing documents and add required items"
                    ))

        return RuleResult(passed=len(issues) == 0, issues=issues)

    def _is_critical_document(self, doc_type: str, classification: VisaClassification) -> bool:
        """Determine if a document type is critical for the visa classification."""
        critical_docs = {
            VisaClassification.H1B: ["I129_FORM", "I129_SUPPLEMENT", "LCA", "DEGREE", "TRANSCRIPT"],
            VisaClassification.L1A: ["I129_FORM", "I129_SUPPLEMENT", "PASSPORT", "ORGANIZATIONAL_CHART"],
            VisaClassification.L1B: ["I129_FORM", "I129_SUPPLEMENT", "PASSPORT", "SPECIALIZED_KNOWLEDGE"],
        }

        return doc_type in critical_docs.get(classification, ["I129_FORM", "I129_SUPPLEMENT"])


class CrossFieldRuleSet(RuleSet):
    """Collection of cross-field validation rules."""

    @property
    def name(self) -> str:
        return "crossfield"

    def _initialize_rules(self):
        """Initialize all cross-field validation rules."""
        if not self.config.ENABLE_CROSSFIELD_VALIDATION:
            logger.info("Cross-field validation is disabled")
            return

        # Add all cross-field rules
        self.add_rule(DateOrderRule(self.config))
        self.add_rule(LCAConsistencyRule(self.config))
        self.add_rule(WageConsistencyRule(self.config))
        self.add_rule(AddressConsistencyRule(self.config))
        self.add_rule(NameConsistencyRule(self.config))
        self.add_rule(ClassificationRequirementsRule(self.config))
        self.add_rule(DocumentCompletenessRule(self.config))

        logger.info(f"Initialized {len(self.rules)} cross-field validation rules")