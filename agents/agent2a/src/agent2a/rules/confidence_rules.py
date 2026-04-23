"""
Stub confidence rules for Vision API only mode.
Confidence validation is disabled since Vision API doesn't provide confidence scores.
"""

from agent2a.rules.base import BaseRule, RuleResult


class ConfidenceRuleSet:
    """
    Stub confidence rule set for compatibility.
    All confidence validation is disabled for Vision API mode.
    """

    def __init__(self, config=None):
        """Initialize empty confidence rule set."""
        self.rules = []
        self.enabled = False
        self._name = "confidence"

    @property
    def name(self) -> str:
        """Return rule set name."""
        return self._name

    def validate(self, data, context=None):
        """No-op validation for Vision API mode."""
        return []

    def add_rule(self, rule):
        """No-op for adding rules."""
        pass

    def is_enabled(self):
        """Always returns False for Vision API mode."""
        return False