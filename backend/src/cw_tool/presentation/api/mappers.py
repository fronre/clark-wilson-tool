"""Mapper pattern: translate between HTTP DTOs and domain objects."""

from __future__ import annotations

from cw_tool.application.codec import model_to_dict
from cw_tool.application.llm.analyze import AnalysisResult
from cw_tool.application.verify_model import VerificationReport
from cw_tool.domain.model import (
    AccessTriple,
    ClarkWilsonModel,
    IntegrityVerificationProcedure,
    SeparationOfDuty,
    TransformationProcedure,
)
from cw_tool.domain.rules import IntegrityRule
from cw_tool.presentation.api.schemas import (
    AnalysisDto,
    ClarkWilsonModelDto,
    ExplanationDto,
    RepairRoundDto,
    RuleDto,
    VerificationReportDto,
    ViolationDto,
)


def to_domain(dto: ClarkWilsonModelDto) -> ClarkWilsonModel:
    return ClarkWilsonModel(
        users=frozenset(dto.users),
        certifiers=frozenset(dto.certifiers),
        cdis=frozenset(dto.cdis),
        udis=frozenset(dto.udis),
        tps=tuple(
            TransformationProcedure(
                tp.name, frozenset(tp.reads), frozenset(tp.writes), tp.validates_input
            )
            for tp in dto.tps
        ),
        ivps=tuple(
            IntegrityVerificationProcedure(ivp.name, frozenset(ivp.checks)) for ivp in dto.ivps
        ),
        triples=tuple(AccessTriple(t.user, t.tp, frozenset(t.cdis)) for t in dto.triples),
        separation_of_duties=tuple(
            SeparationOfDuty(s.first_tp, s.second_tp) for s in dto.separation_of_duties
        ),
        audit_log=dto.audit_log,
    )


def to_report_dto(report: VerificationReport) -> VerificationReportDto:
    return VerificationReportDto(
        is_compliant=report.is_compliant,
        violations=[
            ViolationDto(
                rule_id=v.rule_id, message=v.message, subject=v.subject, severity=v.severity.value
            )
            for v in report.violations
        ],
        rules_checked=list(report.rules_checked),
    )


def to_rule_dto(rule: IntegrityRule) -> RuleDto:
    return RuleDto(rule_id=rule.rule_id, description=rule.description)


def to_model_dto(model: ClarkWilsonModel) -> ClarkWilsonModelDto:
    return ClarkWilsonModelDto.model_validate(model_to_dict(model))


def to_analysis_dto(result: AnalysisResult, llm: str) -> AnalysisDto:
    return AnalysisDto(
        llm=llm,
        examples_used=list(result.examples_used),
        extracted_model=to_model_dto(result.extracted_model),
        initial_report=to_report_dto(result.initial_report),
        explanations=[
            ExplanationDto(rule_id=e.rule_id, explanation=e.explanation, fix=e.fix)
            for e in result.explanations
        ],
        repaired_model=(
            to_model_dto(result.repaired_model) if result.repaired_model is not None else None
        ),
        final_report=(
            to_report_dto(result.final_report) if result.final_report is not None else None
        ),
        rounds=[
            RepairRoundDto(
                number=r.number, rules_before=list(r.rules_before), rules_after=list(r.rules_after)
            )
            for r in result.rounds
        ],
        repaired=result.repaired,
    )
