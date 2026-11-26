"""Composition root for the HTTP layer (Dependency Injection via FastAPI Depends).

Tests override these providers with `app.dependency_overrides`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException

from cw_tool.application.llm.analyze import AnalyzeSystemUseCase
from cw_tool.application.llm.ports import ExampleRetriever, LlmClient
from cw_tool.application.llm.prompts import PromptBuilder
from cw_tool.application.verify_model import VerifyModelUseCase
from cw_tool.domain.rules import IntegrityRule, default_rules
from cw_tool.infrastructure.config import LlmSettings, build_llm_client
from cw_tool.infrastructure.files import JsonScenarioSource
from cw_tool.infrastructure.paths import DEFAULT_SCENARIOS
from cw_tool.infrastructure.retrieval import TfidfExampleRetriever


def get_rules() -> tuple[IntegrityRule, ...]:
    return default_rules()


RulesDep = Annotated[tuple[IntegrityRule, ...], Depends(get_rules)]


def get_verify_use_case(rules: RulesDep) -> VerifyModelUseCase:
    return VerifyModelUseCase(rules)


VerifyUseCaseDep = Annotated[VerifyModelUseCase, Depends(get_verify_use_case)]


@dataclass(frozen=True, slots=True)
class LlmState:
    client: LlmClient | None
    settings: LlmSettings | None
    error: str | None = None


def load_llm_state(env: dict[str, str]) -> LlmState:
    try:
        settings = LlmSettings.from_env(env)
        return LlmState(build_llm_client(settings), settings)
    except Exception as exc:  # misconfiguration must not crash the API
        return LlmState(None, None, str(exc))


@lru_cache(maxsize=1)
def get_llm_state() -> LlmState:
    return load_llm_state(dict(os.environ))


LlmStateDep = Annotated[LlmState, Depends(get_llm_state)]


@lru_cache(maxsize=1)
def get_retriever() -> ExampleRetriever:
    return TfidfExampleRetriever(JsonScenarioSource(DEFAULT_SCENARIOS).load_all())


def get_analyze_use_case(
    state: LlmStateDep,
    retriever: Annotated[ExampleRetriever, Depends(get_retriever)],
    rules: RulesDep,
) -> AnalyzeSystemUseCase:
    if state.client is None:
        detail = state.error or (
            "No LLM is configured. Set CW_LLM_PROVIDER=anthropic (with ANTHROPIC_API_KEY) "
            "or CW_LLM_PROVIDER=ollama with CW_LLM_MODEL, then restart the server."
        )
        raise HTTPException(status_code=503, detail=detail)
    return AnalyzeSystemUseCase(
        state.client, retriever, VerifyModelUseCase(rules), PromptBuilder(rules)
    )


AnalyzeUseCaseDep = Annotated[AnalyzeSystemUseCase, Depends(get_analyze_use_case)]
