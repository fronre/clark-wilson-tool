from collections.abc import Iterator
from dataclasses import replace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from cw_tool.application.llm.analyze import AnalyzeSystemUseCase
from cw_tool.application.llm.ports import (
    LlmOutputError,
    LlmRefusalError,
    LlmUnavailableError,
)
from cw_tool.application.llm.prompts import PromptBuilder
from cw_tool.application.verify_model import VerifyModelUseCase
from cw_tool.domain.rules import default_rules
from cw_tool.infrastructure.config import LlmSettings
from cw_tool.infrastructure.retrieval import TfidfExampleRetriever
from cw_tool.main import create_app
from cw_tool.presentation.api.dependencies import (
    LlmState,
    get_analyze_use_case,
    get_llm_state,
    get_retriever,
    load_llm_state,
)
from tests.builders import rich_bank_model
from tests.fakes import FixedRetriever, ScriptedLlm, model_json, repair_json

pytestmark = pytest.mark.integration

URL = "/api/v1/models/analyze"
DESCRIPTION = "A bank where tellers post deposits and supervisors approve withdrawals."
GOOD = rich_bank_model()
NO_IVP = replace(GOOD, ivps=())


@pytest.fixture
def app() -> Iterator[FastAPI]:
    application = create_app()
    yield application
    application.dependency_overrides.clear()


def use_llm(app: FastAPI, llm: ScriptedLlm) -> None:
    app.dependency_overrides[get_llm_state] = lambda: LlmState(llm, LlmSettings("anthropic"))
    app.dependency_overrides[get_retriever] = lambda: FixedRetriever()


class TestLlmStatus:
    def test_disabled(self, app: FastAPI) -> None:
        app.dependency_overrides[get_llm_state] = lambda: LlmState(None, LlmSettings())
        body = TestClient(app).get("/api/v1/llm/status").json()
        assert body == {"enabled": False, "provider": "none", "model": None, "error": None}

    def test_enabled(self, app: FastAPI) -> None:
        use_llm(app, ScriptedLlm([]))
        body = TestClient(app).get("/api/v1/llm/status").json()
        assert body == {
            "enabled": True,
            "provider": "anthropic",
            "model": "claude-opus-5-5",
            "error": None,
        }

    def test_misconfigured(self, app: FastAPI) -> None:
        app.dependency_overrides[get_llm_state] = lambda: load_llm_state(
            {"CW_LLM_PROVIDER": "skynet"}
        )
        body = TestClient(app).get("/api/v1/llm/status").json()
        assert body["enabled"] is False
        assert body["provider"] is None
        assert "CW_LLM_PROVIDER" in body["error"]


class TestLoadLlmState:
    def test_default_env_is_disabled(self) -> None:
        state = load_llm_state({})
        assert state.client is None and state.error is None

    def test_ollama_env_builds_client(self) -> None:
        state = load_llm_state({"CW_LLM_PROVIDER": "ollama", "CW_LLM_MODEL": "m"})
        assert state.client is not None and state.client.name == "ollama:m"


class TestAnalyze:
    def test_503_when_no_llm_configured(self, app: FastAPI) -> None:
        app.dependency_overrides[get_llm_state] = lambda: LlmState(None, LlmSettings())
        response = TestClient(app).post(URL, json={"description": DESCRIPTION})
        assert response.status_code == 503
        assert "CW_LLM_PROVIDER" in response.json()["detail"]

    def test_503_shows_configuration_error(self, app: FastAPI) -> None:
        app.dependency_overrides[get_llm_state] = lambda: LlmState(None, None, "bad config")
        response = TestClient(app).post(URL, json={"description": DESCRIPTION})
        assert response.json()["detail"] == "bad config"

    def test_compliant_extraction(self, app: FastAPI) -> None:
        use_llm(app, ScriptedLlm([model_json(GOOD)]))
        body = TestClient(app).post(URL, json={"description": DESCRIPTION}).json()
        assert body["llm"] == "scripted"
        assert body["initial_report"]["is_compliant"] is True
        assert body["extracted_model"]["audit_log"] == "journal"
        assert body["repaired_model"] is None and body["final_report"] is None
        assert body["rounds"] == [] and body["repaired"] is False

    def test_extraction_with_repair(self, app: FastAPI) -> None:
        explain = {"rule_id": "C1", "explanation": "why", "fix": "how"}
        use_llm(app, ScriptedLlm([model_json(NO_IVP), repair_json(GOOD, [explain])]))
        body = TestClient(app).post(URL, json={"description": DESCRIPTION}).json()
        assert body["initial_report"]["is_compliant"] is False
        assert body["explanations"] == [explain]
        assert body["repaired"] is True
        assert body["final_report"]["violations"] == []
        assert body["rounds"] == [{"number": 1, "rules_before": ["C1"], "rules_after": []}]
        assert len(body["repaired_model"]["ivps"]) == 2

    @pytest.mark.parametrize("description", ["too short", "x" * 8001])
    def test_description_length_is_validated(self, app: FastAPI, description: str) -> None:
        use_llm(app, ScriptedLlm([]))
        assert TestClient(app).post(URL, json={"description": description}).status_code == 422

    @pytest.mark.parametrize(
        ("error", "status"),
        [
            (LlmRefusalError("declined"), 422),
            (LlmUnavailableError("down"), 502),
            (LlmOutputError("garbage"), 502),
        ],
    )
    def test_llm_errors_are_mapped(self, app: FastAPI, error: Exception, status: int) -> None:
        use_llm(app, ScriptedLlm([error]))
        response = TestClient(app).post(URL, json={"description": DESCRIPTION})
        assert response.status_code == status
        assert response.json()["detail"] == str(error)

    def test_use_case_can_be_injected_directly(self, app: FastAPI) -> None:
        llm = ScriptedLlm([model_json(GOOD)])
        rules = default_rules()
        app.dependency_overrides[get_analyze_use_case] = lambda: AnalyzeSystemUseCase(
            llm, FixedRetriever(), VerifyModelUseCase(rules), PromptBuilder(rules)
        )
        assert TestClient(app).post(URL, json={"description": DESCRIPTION}).status_code == 200


def test_real_retriever_loads_the_dataset() -> None:
    get_retriever.cache_clear()
    retriever = get_retriever()
    assert isinstance(retriever, TfidfExampleRetriever)
    [best] = retriever.retrieve("smart meter telemetry and energy invoices", 1)
    assert best.id == "smart_meter_billing"


def test_real_llm_state_reads_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CW_LLM_PROVIDER", raising=False)
    get_llm_state.cache_clear()
    try:
        assert get_llm_state().client is None
    finally:
        get_llm_state.cache_clear()
