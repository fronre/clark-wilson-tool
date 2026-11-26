import pytest

from cw_tool.application.verify_model import VerificationReport
from cw_tool.domain.rules import IvpCoverageRule
from cw_tool.domain.violation import Severity, Violation
from cw_tool.presentation.api.mappers import to_domain, to_report_dto, to_rule_dto
from cw_tool.presentation.api.schemas import ClarkWilsonModelDto
from tests.builders import compliant_bank_model

pytestmark = pytest.mark.unit

BANK_JSON = {
    "users": ["clerk", "manager", "auditor"],
    "certifiers": ["auditor"],
    "cdis": ["balance", "ledger"],
    "udis": ["deposit_form"],
    "tps": [
        {
            "name": "post_deposit",
            "reads": ["deposit_form"],
            "writes": ["balance", "ledger"],
            "validates_input": True,
        },
        {"name": "approve_transfer", "reads": ["balance"], "writes": ["balance", "ledger"]},
    ],
    "ivps": [{"name": "reconcile", "checks": ["balance", "ledger"]}],
    "triples": [
        {"user": "clerk", "tp": "post_deposit", "cdis": ["balance", "ledger"]},
        {"user": "manager", "tp": "approve_transfer", "cdis": ["balance", "ledger"]},
    ],
    "separation_of_duties": [{"first_tp": "post_deposit", "second_tp": "approve_transfer"}],
    "audit_log": "ledger",
}


def test_to_domain_builds_the_equivalent_domain_model() -> None:
    dto = ClarkWilsonModelDto.model_validate(BANK_JSON)
    assert to_domain(dto) == compliant_bank_model()


def test_to_domain_on_empty_dto() -> None:
    model = to_domain(ClarkWilsonModelDto())
    assert model.tps == ()
    assert model.audit_log is None


def test_to_report_dto_copies_fields_and_severity_as_string() -> None:
    report = VerificationReport(
        violations=(Violation("E1", "msg", "tp", Severity.WARNING),), rules_checked=("E1",)
    )
    dto = to_report_dto(report)
    assert dto.is_compliant is True
    assert dto.rules_checked == ["E1"]
    assert dto.violations[0].model_dump() == {
        "rule_id": "E1",
        "message": "msg",
        "subject": "tp",
        "severity": "warning",
    }


def test_to_rule_dto() -> None:
    dto = to_rule_dto(IvpCoverageRule())
    assert dto.rule_id == "C1"
    assert "IVP" in dto.description
