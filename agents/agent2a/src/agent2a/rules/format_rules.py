"""
Format validation rules for Agent 2A.

This module contains rules that validate field formats using
regular expressions and other pattern matching techniques.
"""

import re
import logging
from typing import Dict, Any, Optional
from datetime import datetime

from agent2a.rules.base import BaseRule, RuleSet, RuleResult
from agent2a.models import (
    CanonicalI129, EvidenceRef, Severity, RuleType
)
from agent2a.config import Agent2AConfig

logger = logging.getLogger(__name__)


class FEINFormatRule(BaseRule):
    """Validates FEIN/EIN format (XX-XXXXXXX)."""

    @property
    def name(self) -> str:
        return "fein_format"

    @property
    def rule_type(self) -> RuleType:
        return RuleType.FORMAT

    def validate(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> RuleResult:
        issues = []
        fein = canonical.employer.fein

        if not fein:
            issues.append(self.create_issue(
                code="FEIN_MISSING",
                message="Federal EIN is required but not found",
                severity=Severity.CRITICAL,
                field="employer.fein",
                evidence=evidence_map.get("employer.fein"),
                suggestion="Add the employer's Federal EIN in format XX-XXXXXXX"
            ))
        elif not re.match(r"^\d{2}-\d{7}$", fein):
            issues.append(self.create_issue(
                code="FEIN_FORMAT_INVALID",
                message=f"FEIN format is invalid: {fein}",
                severity=Severity.MAJOR,
                field="employer.fein",
                evidence=evidence_map.get("employer.fein"),
                suggestion="FEIN should be in format XX-XXXXXXX (e.g., 12-3456789)"
            ))

        return RuleResult(passed=len(issues) == 0, issues=issues)


class DateFormatRule(BaseRule):
    """Validates date field formats."""

    @property
    def name(self) -> str:
        return "date_format"

    @property
    def rule_type(self) -> RuleType:
        return RuleType.FORMAT

    def validate(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> RuleResult:
        issues = []
        date_fields = [
            ("beneficiary.date_of_birth", canonical.beneficiary.date_of_birth, "Date of birth"),
            ("petition.start_date", canonical.petition.start_date, "Employment start date"),
            ("petition.end_date", canonical.petition.end_date, "Employment end date"),
            ("petition.lca_start_date", canonical.petition.lca_start_date, "LCA start date"),
            ("petition.lca_end_date", canonical.petition.lca_end_date, "LCA end date"),
        ]

        for field_path, value, field_name in date_fields:
            if value:
                if not self._is_valid_date(value):
                    issues.append(self.create_issue(
                        code=f"{field_path.upper().replace('.', '_')}_FORMAT",
                        message=f"{field_name} has invalid format: {value}",
                        severity=Severity.MAJOR,
                        field=field_path,
                        evidence=evidence_map.get(field_path),
                        suggestion="Date should be in format YYYY-MM-DD"
                    ))

        return RuleResult(passed=len(issues) == 0, issues=issues)

    def _is_valid_date(self, date_str: str) -> bool:
        """Check if date string is in YYYY-MM-DD format."""
        try:
            datetime.strptime(date_str, "%Y-%m-%d")
            return True
        except ValueError:
            return False


class PassportNumberFormatRule(BaseRule):
    """Validates passport number format."""

    @property
    def name(self) -> str:
        return "passport_format"

    @property
    def rule_type(self) -> RuleType:
        return RuleType.FORMAT

    def validate(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> RuleResult:
        issues = []
        passport = canonical.beneficiary.passport_number

        if passport:
            if not re.match(r"^[A-Z0-9]{6,12}$", passport.upper()):
                issues.append(self.create_issue(
                    code="PASSPORT_FORMAT_INVALID",
                    message=f"Passport number format is invalid: {passport}",
                    severity=Severity.MINOR,
                    field="beneficiary.passport_number",
                    evidence=evidence_map.get("beneficiary.passport_number"),
                    suggestion="Passport number should be 6-12 alphanumeric characters"
                ))

        return RuleResult(passed=len(issues) == 0, issues=issues)


class PhoneNumberFormatRule(BaseRule):
    """Validates phone number formats."""

    @property
    def name(self) -> str:
        return "phone_format"

    @property
    def rule_type(self) -> RuleType:
        return RuleType.FORMAT

    def validate(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> RuleResult:
        issues = []
        phone = canonical.employer.phone

        if phone:
            # Basic phone validation - should have at least 10 digits
            digits = re.sub(r'\D', '', phone)
            if len(digits) < 10 or len(digits) > 15:
                issues.append(self.create_issue(
                    code="PHONE_FORMAT_INVALID",
                    message=f"Phone number appears invalid: {phone}",
                    severity=Severity.MINOR,
                    field="employer.phone",
                    evidence=evidence_map.get("employer.phone"),
                    suggestion="Phone number should contain 10-15 digits"
                ))

        return RuleResult(passed=len(issues) == 0, issues=issues)


class EmailFormatRule(BaseRule):
    """Validates email address format."""

    @property
    def name(self) -> str:
        return "email_format"

    @property
    def rule_type(self) -> RuleType:
        return RuleType.FORMAT

    def validate(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> RuleResult:
        issues = []
        email = canonical.employer.email

        if email:
            email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
            if not re.match(email_pattern, email):
                issues.append(self.create_issue(
                    code="EMAIL_FORMAT_INVALID",
                    message=f"Email address format is invalid: {email}",
                    severity=Severity.MINOR,
                    field="employer.email",
                    evidence=evidence_map.get("employer.email"),
                    suggestion="Email should be in format user@domain.com"
                ))

        return RuleResult(passed=len(issues) == 0, issues=issues)


class ZipCodeFormatRule(BaseRule):
    """Validates ZIP code formats."""

    @property
    def name(self) -> str:
        return "zip_format"

    @property
    def rule_type(self) -> RuleType:
        return RuleType.FORMAT

    def validate(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> RuleResult:
        issues = []
        zip_fields = [
            ("employer.zip_code", canonical.employer.zip_code, "Employer ZIP code"),
            ("petition.worksite_zip", canonical.petition.worksite_zip, "Worksite ZIP code"),
        ]

        for field_path, value, field_name in zip_fields:
            if value:
                if not re.match(r"^\d{5}(-\d{4})?$", value):
                    issues.append(self.create_issue(
                        code=f"{field_path.upper().replace('.', '_')}_FORMAT",
                        message=f"{field_name} format is invalid: {value}",
                        severity=Severity.MINOR,
                        field=field_path,
                        evidence=evidence_map.get(field_path),
                        suggestion="ZIP code should be in format 12345 or 12345-6789"
                    ))

        return RuleResult(passed=len(issues) == 0, issues=issues)


class StateCodeFormatRule(BaseRule):
    """Validates state code formats."""

    @property
    def name(self) -> str:
        return "state_format"

    @property
    def rule_type(self) -> RuleType:
        return RuleType.FORMAT

    def validate(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> RuleResult:
        issues = []
        valid_states = {
            "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA",
            "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD",
            "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ",
            "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC",
            "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY",
            "DC", "PR", "VI", "GU", "AS", "MP"
        }

        state_fields = [
            ("employer.state", canonical.employer.state, "Employer state"),
            ("petition.worksite_state", canonical.petition.worksite_state, "Worksite state"),
        ]

        for field_path, value, field_name in state_fields:
            if value:
                if value.upper() not in valid_states:
                    issues.append(self.create_issue(
                        code=f"{field_path.upper().replace('.', '_')}_FORMAT",
                        message=f"{field_name} is not a valid US state code: {value}",
                        severity=Severity.MINOR,
                        field=field_path,
                        evidence=evidence_map.get(field_path),
                        suggestion="State should be a 2-letter US state code (e.g., CA, TX, NY)"
                    ))

        return RuleResult(passed=len(issues) == 0, issues=issues)


class SOCCodeFormatRule(BaseRule):
    """Validates SOC code format."""

    @property
    def name(self) -> str:
        return "soc_code_format"

    @property
    def rule_type(self) -> RuleType:
        return RuleType.FORMAT

    def validate(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> RuleResult:
        issues = []
        soc_code = canonical.petition.soc_code

        if soc_code:
            if not re.match(r"^\d{2}-\d{4}(\.\d{2})?$", soc_code):
                issues.append(self.create_issue(
                    code="SOC_CODE_FORMAT_INVALID",
                    message=f"SOC code format is invalid: {soc_code}",
                    severity=Severity.MINOR,
                    field="petition.soc_code",
                    evidence=evidence_map.get("petition.soc_code"),
                    suggestion="SOC code should be in format XX-XXXX or XX-XXXX.XX"
                ))

        return RuleResult(passed=len(issues) == 0, issues=issues)


class LCANumberFormatRule(BaseRule):
    """Validates LCA case number format."""

    @property
    def name(self) -> str:
        return "lca_number_format"

    @property
    def rule_type(self) -> RuleType:
        return RuleType.FORMAT

    def validate(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> RuleResult:
        issues = []
        lca_number = canonical.petition.lca_number

        # LCA is required for H1B
        if canonical.classification.value == "H1B":
            if not lca_number:
                issues.append(self.create_issue(
                    code="LCA_NUMBER_MISSING",
                    message="LCA case number is required for H1B petitions",
                    severity=Severity.CRITICAL,
                    field="petition.lca_number",
                    evidence=evidence_map.get("petition.lca_number"),
                    suggestion="Add the certified LCA case number"
                ))
            elif not re.match(r"^[A-Z]-\d{5}-\d{5}$", lca_number):
                issues.append(self.create_issue(
                    code="LCA_NUMBER_FORMAT_INVALID",
                    message=f"LCA case number format is invalid: {lca_number}",
                    severity=Severity.MAJOR,
                    field="petition.lca_number",
                    evidence=evidence_map.get("petition.lca_number"),
                    suggestion="LCA number should be in format X-00000-00000"
                ))

        return RuleResult(passed=len(issues) == 0, issues=issues)


class I94NumberFormatRule(BaseRule):
    """Validates I-94 number format."""

    @property
    def name(self) -> str:
        return "i94_number_format"

    @property
    def rule_type(self) -> RuleType:
        return RuleType.FORMAT

    def validate(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> RuleResult:
        issues = []
        i94 = canonical.beneficiary.i94_number

        if i94:
            if not re.match(r"^\d{11}$", i94):
                issues.append(self.create_issue(
                    code="I94_NUMBER_FORMAT_INVALID",
                    message=f"I-94 number format is invalid: {i94}",
                    severity=Severity.MINOR,
                    field="beneficiary.i94_number",
                    evidence=evidence_map.get("beneficiary.i94_number"),
                    suggestion="I-94 number should be 11 digits"
                ))

        return RuleResult(passed=len(issues) == 0, issues=issues)


class WageLevelFormatRule(BaseRule):
    """Validates wage level format."""

    @property
    def name(self) -> str:
        return "wage_level_format"

    @property
    def rule_type(self) -> RuleType:
        return RuleType.FORMAT

    def validate(
        self,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef],
        context: Optional[Dict[str, Any]] = None
    ) -> RuleResult:
        issues = []
        wage_level = canonical.petition.wage_level

        if wage_level:
            valid_levels = {"I", "II", "III", "IV", "1", "2", "3", "4"}
            if wage_level not in valid_levels:
                issues.append(self.create_issue(
                    code="WAGE_LEVEL_FORMAT_INVALID",
                    message=f"Wage level format is invalid: {wage_level}",
                    severity=Severity.MINOR,
                    field="petition.wage_level",
                    evidence=evidence_map.get("petition.wage_level"),
                    suggestion="Wage level should be I, II, III, IV (or 1, 2, 3, 4)"
                ))

        return RuleResult(passed=len(issues) == 0, issues=issues)


class FormatRuleSet(RuleSet):
    """Collection of format validation rules."""

    @property
    def name(self) -> str:
        return "format"

    def _initialize_rules(self):
        """Initialize all format validation rules."""
        if not self.config.ENABLE_FORMAT_VALIDATION:
            logger.info("Format validation is disabled")
            return

        # Add all format rules
        self.add_rule(FEINFormatRule(self.config))
        self.add_rule(DateFormatRule(self.config))
        self.add_rule(PassportNumberFormatRule(self.config))
        self.add_rule(PhoneNumberFormatRule(self.config))
        self.add_rule(EmailFormatRule(self.config))
        self.add_rule(ZipCodeFormatRule(self.config))
        self.add_rule(StateCodeFormatRule(self.config))
        self.add_rule(SOCCodeFormatRule(self.config))
        self.add_rule(LCANumberFormatRule(self.config))
        self.add_rule(I94NumberFormatRule(self.config))
        self.add_rule(WageLevelFormatRule(self.config))

        logger.info(f"Initialized {len(self.rules)} format validation rules")