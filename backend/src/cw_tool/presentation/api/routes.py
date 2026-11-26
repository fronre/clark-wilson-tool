from __future__ import annotations

from fastapi import APIRouter, HTTPException

from cw_tool.application.llm.ports import LlmError, LlmRefusalError
from cw_tool.presentation.api.dependencies import (
    AnalyzeUseCaseDep,
    LlmStateDep,
    RulesDep,
    VerifyUseCaseDep,
)
from cw_tool.presentation.api.mappers import (
    to_analysis_dto,
    to_domain,
    to_report_dto,
    to_rule_dto,
)
from cw_tool.presentation.api.schemas import (
    AnalysisDto,
    AnalyzeRequestDto,
    ClarkWilsonModelDto,
    HealthDto,
    LlmStatusDto,
    RuleDto,
    VerificationReportDto,
)

router = APIRouter(prefix="/api/v1")


@router.get("/health", response_model=HealthDto)
def health() -> HealthDto:
    return HealthDto()


@router.get("/rules", response_model=list[RuleDto])
def list_rules(rules: RulesDep) -> list[RuleDto]:
    return [to_rule_dto(rule) for rule in rules]


@router.post("/models/verify", response_model=VerificationReportDto)
def verify_model(body: ClarkWilsonModelDto, use_case: VerifyUseCaseDep) -> VerificationReportDto:
    return to_report_dto(use_case.execute(to_domain(body)))


@router.get("/llm/status", response_model=LlmStatusDto)
def llm_status(state: LlmStateDep) -> LlmStatusDto:
    settings = state.settings
    return LlmStatusDto(
        enabled=state.client is not None,
        provider=settings.provider if settings else None,
        model=settings.resolved_model if settings else None,
        error=state.error,
    )


@router.post("/models/analyze", response_model=AnalysisDto)
def analyze_model(body: AnalyzeRequestDto, use_case: AnalyzeUseCaseDep) -> AnalysisDto:
    """Sync endpoint on purpose: FastAPI runs it in a worker thread (LLM calls are slow)."""
    try:
        result = use_case.execute(body.description)
    except LlmRefusalError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LlmError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return to_analysis_dto(result, use_case.llm_name)
