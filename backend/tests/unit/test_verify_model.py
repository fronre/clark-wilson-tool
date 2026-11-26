import pytest

from cw_tool.application.verify_model import VerificationReport, VerifyModelUseCase
from cw_tool.domain.model import ClarkWilsonModel
from cw_tool.domain.rules import default_rules
from cw_tool.domain.violation import Severity, Violation
from tests.builders import bank_model, compliant_bank_model

pytestmark = pytest.mark.unit


class FakeRule:
    """Test double: returns pre-programmed violations and records calls."""

    def __init__(self, rule_id: str, violations: list[Violation] | None = None) -> None:
        self.rule_id = rule_id
        self.description = f"fake {rule_id}"
        self._violations = violations or []
        self.calls: list[ClarkWilsonModel] = []

    def check(self, model: ClarkWilsonModel) -> list[Violation]:
        self.calls.append(model)
        return self._violations


class TestVerificationReport:
    def test_compliant_when_no_violations(self) -> None:
        assert VerificationReport((), ("C1",)).is_compliant

    def test_warnings_do_not_break_compliance(self) -> None:
        warn = Violation("E1", "m", "s", Severity.WARNING)
        assert VerificationReport((warn,), ("E1",)).is_compliant

    def test_errors_break_compliance(self) -> None:
        assert not VerificationReport((Violation("C1", "m", "s"),), ("C1",)).is_compliant


class TestVerifyModelUseCase:
    def test_requires_at_least_one_rule(self) -> None:
        with pytest.raises(ValueError):
            VerifyModelUseCase([])

    def test_runs_every_rule_once_on_the_model(self) -> None:
        rules = [FakeRule("A"), FakeRule("B")]
        model = ClarkWilsonModel()
        VerifyModelUseCase(rules).execute(model)
        assert all(rule.calls == [model] for rule in rules)

    def test_collects_violations_in_rule_order(self) -> None:
        v1, v2 = Violation("A", "a", "x"), Violation("B", "b", "y")
        report = VerifyModelUseCase([FakeRule("A", [v1]), FakeRule("B", [v2])]).execute(
            ClarkWilsonModel()
        )
        assert report.violations == (v1, v2)
        assert report.rules_checked == ("A", "B")

    def test_real_rules_accept_compliant_bank(self) -> None:
        report = VerifyModelUseCase(default_rules()).execute(compliant_bank_model())
        assert report.is_compliant
        assert report.violations == ()

    def test_real_rules_reject_broken_bank(self) -> None:
        report = VerifyModelUseCase(default_rules()).execute(bank_model(ivps=(), audit_log=None))
        assert not report.is_compliant
        assert {v.rule_id for v in report.violations} == {"C1", "C4"}
