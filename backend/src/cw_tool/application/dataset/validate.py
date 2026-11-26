from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from cw_tool.application.verify_model import VerificationReport, VerifyModelUseCase
from cw_tool.domain.dataset import LabeledExample


@dataclass(frozen=True, slots=True)
class VerifiedExample:
    example: LabeledExample
    report: VerificationReport


@dataclass(frozen=True, slots=True)
class LabelMismatch:
    example_id: str
    expected: frozenset[str]
    actual: frozenset[str]

    def __str__(self) -> str:
        return (
            f"{self.example_id}: expected {sorted(self.expected)}, "
            f"verifier reported {sorted(self.actual)}"
        )


@dataclass(frozen=True, slots=True)
class DatasetValidation:
    verified: tuple[VerifiedExample, ...]
    mismatches: tuple[LabelMismatch, ...]

    @property
    def is_valid(self) -> bool:
        return not self.mismatches

    def rule_counts(self) -> Counter[str]:
        return Counter(r for v in self.verified for r in v.example.expected_rules)

    def domain_counts(self) -> Counter[str]:
        return Counter(v.example.domain for v in self.verified)


class ValidateDatasetUseCase:
    """Cross-checks every label against the deterministic verifier."""

    def __init__(self, verifier: VerifyModelUseCase) -> None:
        self._verifier = verifier

    def execute(self, examples: Sequence[LabeledExample]) -> DatasetValidation:
        verified: list[VerifiedExample] = []
        mismatches: list[LabelMismatch] = []
        for example in examples:
            report = self._verifier.execute(example.model)
            verified.append(VerifiedExample(example, report))
            actual = frozenset(v.rule_id for v in report.violations)
            if actual != example.expected_rules:
                mismatches.append(LabelMismatch(example.id, example.expected_rules, actual))
        return DatasetValidation(tuple(verified), tuple(mismatches))
