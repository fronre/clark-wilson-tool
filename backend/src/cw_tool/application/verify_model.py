from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from cw_tool.domain.model import ClarkWilsonModel
from cw_tool.domain.rules import IntegrityRule
from cw_tool.domain.violation import Severity, Violation


@dataclass(frozen=True, slots=True)
class VerificationReport:
    violations: tuple[Violation, ...]
    rules_checked: tuple[str, ...]

    @property
    def is_compliant(self) -> bool:
        return not any(v.severity is Severity.ERROR for v in self.violations)


class VerifyModelUseCase:
    """Runs every injected rule against a model (Dependency Inversion: rules are injected)."""

    def __init__(self, rules: Sequence[IntegrityRule]) -> None:
        if not rules:
            raise ValueError("VerifyModelUseCase needs at least one rule.")
        self._rules = tuple(rules)

    def execute(self, model: ClarkWilsonModel) -> VerificationReport:
        violations = tuple(v for rule in self._rules for v in rule.check(model))
        return VerificationReport(
            violations=violations,
            rules_checked=tuple(rule.rule_id for rule in self._rules),
        )
