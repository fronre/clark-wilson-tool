"""One test class per rule. Each rule is tested:
1. on the compliant baseline (no violation),
2. on the minimal change that breaks it,
3. on edge cases.
"""

from dataclasses import replace

import pytest

from cw_tool.domain.model import (
    AccessTriple,
    ClarkWilsonModel,
    IntegrityVerificationProcedure,
    SeparationOfDuty,
    TransformationProcedure,
)
from cw_tool.domain.rules import (
    AuditLogRule,
    AuthorizedTpRule,
    CertifierSeparationRule,
    IntegrityRule,
    IvpCoverageRule,
    ReferentialIntegrityRule,
    SeparationOfDutyRule,
    TripleCertificationRule,
    UdiValidationRule,
    default_rules,
)
from cw_tool.domain.violation import Severity
from tests.builders import bank_model, compliant_bank_model, fs

pytestmark = pytest.mark.unit

ALL_RULES = default_rules()


@pytest.mark.parametrize("rule", ALL_RULES, ids=lambda r: r.rule_id)
def test_compliant_model_passes_every_rule(rule: IntegrityRule) -> None:
    assert rule.check(compliant_bank_model()) == []


@pytest.mark.parametrize("rule", ALL_RULES, ids=lambda r: r.rule_id)
def test_empty_model_passes_every_rule(rule: IntegrityRule) -> None:
    assert rule.check(ClarkWilsonModel()) == []


@pytest.mark.parametrize("rule", ALL_RULES, ids=lambda r: r.rule_id)
def test_every_rule_implements_the_strategy_interface(rule: IntegrityRule) -> None:
    assert isinstance(rule, IntegrityRule)
    assert rule.rule_id
    assert rule.description


def test_default_rules_ids_are_unique_and_ordered() -> None:
    ids = [r.rule_id for r in ALL_RULES]
    assert ids == ["REF", "C1", "C2", "C3", "C4", "C5", "E1", "E4"]


class TestReferentialIntegrityRule:
    rule = ReferentialIntegrityRule()

    def test_tp_touching_undeclared_item(self) -> None:
        model = bank_model(
            tps=(TransformationProcedure("t", writes=fs("ghost")),),
            triples=(),
            separation_of_duties=(),
        )
        [v] = self.rule.check(model)
        assert v.rule_id == "REF"
        assert v.subject == "ghost"
        assert "TP 't'" in v.message

    def test_ivp_checking_a_udi_is_reported(self) -> None:
        model = bank_model(ivps=(IntegrityVerificationProcedure("i", fs("deposit_form")),))
        [v] = self.rule.check(model)
        assert v.subject == "deposit_form"

    def test_triple_with_undeclared_user_tp_and_cdi(self) -> None:
        model = bank_model(triples=(AccessTriple("ghost_user", "ghost_tp", fs("ghost_cdi")),))
        subjects = {v.subject for v in self.rule.check(model)}
        assert subjects == {"ghost_user", "ghost_tp", "ghost_cdi"}

    def test_separation_of_duty_with_undeclared_tp(self) -> None:
        model = bank_model(separation_of_duties=(SeparationOfDuty("post_deposit", "ghost"),))
        [v] = self.rule.check(model)
        assert v.subject == "ghost"

    def test_audit_log_must_be_a_cdi(self) -> None:
        [v] = self.rule.check(bank_model(audit_log="deposit_form"))
        assert v.subject == "deposit_form"


class TestIvpCoverageRule:
    rule = IvpCoverageRule()

    def test_cdi_without_ivp(self) -> None:
        model = bank_model(ivps=(IntegrityVerificationProcedure("i", fs("ledger")),))
        [v] = self.rule.check(model)
        assert (v.rule_id, v.subject) == ("C1", "balance")

    def test_no_ivp_at_all_reports_every_cdi_sorted(self) -> None:
        subjects = [v.subject for v in self.rule.check(bank_model(ivps=()))]
        assert subjects == ["balance", "ledger"]


class TestTripleCertificationRule:
    rule = TripleCertificationRule()

    def test_triple_grants_cdi_the_tp_never_touches(self) -> None:
        model = bank_model(
            cdis=fs("balance", "ledger", "salary"),
            triples=(AccessTriple("clerk", "post_deposit", fs("balance", "salary")),),
        )
        [v] = self.rule.check(model)
        assert v.rule_id == "C2"
        assert "salary" in v.message

    def test_triple_with_unknown_tp_is_left_to_ref_rule(self) -> None:
        model = bank_model(triples=(AccessTriple("clerk", "ghost", fs("balance")),))
        assert self.rule.check(model) == []


class TestSeparationOfDutyRule:
    rule = SeparationOfDutyRule()

    def test_user_with_both_conflicting_tps(self) -> None:
        base = compliant_bank_model()
        model = replace(
            base,
            triples=(*base.triples, AccessTriple("clerk", "approve_transfer", fs("balance"))),
        )
        [v] = self.rule.check(model)
        assert (v.rule_id, v.subject) == ("C3", "clerk")

    def test_no_constraints_means_no_violation(self) -> None:
        model = bank_model(
            separation_of_duties=(),
            triples=(
                AccessTriple("clerk", "post_deposit"),
                AccessTriple("clerk", "approve_transfer"),
            ),
        )
        assert self.rule.check(model) == []


class TestAuditLogRule:
    rule = AuditLogRule()

    def test_missing_audit_log(self) -> None:
        [v] = self.rule.check(bank_model(audit_log=None))
        assert (v.rule_id, v.subject) == ("C4", "audit_log")

    def test_writer_not_logging(self) -> None:
        model = bank_model(
            tps=(
                TransformationProcedure("silent", writes=fs("balance")),
                TransformationProcedure("loud", writes=fs("balance", "ledger")),
            )
        )
        [v] = self.rule.check(model)
        assert v.subject == "silent"

    def test_read_only_model_needs_no_audit_log(self) -> None:
        model = bank_model(
            audit_log=None, tps=(TransformationProcedure("report", reads=fs("balance")),)
        )
        assert self.rule.check(model) == []


class TestUdiValidationRule:
    rule = UdiValidationRule()

    def test_tp_reading_udi_without_validation(self) -> None:
        model = bank_model(
            tps=(TransformationProcedure("raw", reads=fs("deposit_form"), writes=fs("ledger")),)
        )
        [v] = self.rule.check(model)
        assert (v.rule_id, v.subject) == ("C5", "raw")
        assert "deposit_form" in v.message

    def test_tp_not_reading_udi_needs_no_validation(self) -> None:
        model = bank_model(tps=(TransformationProcedure("t", reads=fs("balance")),))
        assert self.rule.check(model) == []


class TestAuthorizedTpRule:
    rule = AuthorizedTpRule()

    def test_unreachable_writer_is_a_warning(self) -> None:
        model = bank_model(triples=(AccessTriple("clerk", "post_deposit", fs("balance")),))
        [v] = self.rule.check(model)
        assert (v.rule_id, v.subject) == ("E1", "approve_transfer")
        assert v.severity is Severity.WARNING

    def test_unreachable_read_only_tp_is_fine(self) -> None:
        model = bank_model(
            tps=(TransformationProcedure("report", reads=fs("balance")),), triples=()
        )
        assert self.rule.check(model) == []


class TestCertifierSeparationRule:
    rule = CertifierSeparationRule()

    def test_certifier_who_executes(self) -> None:
        model = bank_model(certifiers=fs("auditor", "manager"))
        [v] = self.rule.check(model)
        assert (v.rule_id, v.subject) == ("E4", "manager")
