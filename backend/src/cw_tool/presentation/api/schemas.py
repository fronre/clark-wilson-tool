"""HTTP DTOs (Pydantic). Kept separate from domain objects on purpose:
the API contract can evolve without touching business rules.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Name = Field(min_length=1, max_length=100)


class _Dto(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class TransformationProcedureDto(_Dto):
    name: str = Name
    reads: list[str] = []
    writes: list[str] = []
    validates_input: bool = False


class IvpDto(_Dto):
    name: str = Name
    checks: list[str] = []


class AccessTripleDto(_Dto):
    user: str = Name
    tp: str = Name
    cdis: list[str] = []


class SeparationOfDutyDto(_Dto):
    first_tp: str = Name
    second_tp: str = Name


class ClarkWilsonModelDto(_Dto):
    users: list[str] = []
    certifiers: list[str] = []
    cdis: list[str] = []
    udis: list[str] = []
    tps: list[TransformationProcedureDto] = []
    ivps: list[IvpDto] = []
    triples: list[AccessTripleDto] = []
    separation_of_duties: list[SeparationOfDutyDto] = []
    audit_log: str | None = None


class ViolationDto(_Dto):
    rule_id: str
    message: str
    subject: str
    severity: Literal["error", "warning"]


class VerificationReportDto(_Dto):
    is_compliant: bool
    violations: list[ViolationDto]
    rules_checked: list[str]


class RuleDto(_Dto):
    rule_id: str
    description: str


class HealthDto(_Dto):
    status: Literal["ok"] = "ok"


class AnalyzeRequestDto(_Dto):
    description: str = Field(min_length=20, max_length=8000)


class ExplanationDto(_Dto):
    rule_id: str
    explanation: str
    fix: str


class RepairRoundDto(_Dto):
    number: int
    rules_before: list[str]
    rules_after: list[str]


class AnalysisDto(_Dto):
    llm: str
    examples_used: list[str]
    extracted_model: ClarkWilsonModelDto
    initial_report: VerificationReportDto
    explanations: list[ExplanationDto]
    repaired_model: ClarkWilsonModelDto | None
    final_report: VerificationReportDto | None
    rounds: list[RepairRoundDto]
    repaired: bool


class LlmStatusDto(_Dto):
    enabled: bool
    provider: str | None
    model: str | None
    error: str | None
