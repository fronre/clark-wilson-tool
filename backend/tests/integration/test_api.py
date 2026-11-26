from collections.abc import Iterator
from copy import deepcopy
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from cw_tool.domain.model import ClarkWilsonModel
from cw_tool.domain.violation import Violation
from cw_tool.main import create_app
from cw_tool.presentation.api.dependencies import get_rules
from tests.unit.test_mappers import BANK_JSON

pytestmark = pytest.mark.integration


@pytest.fixture
def app() -> FastAPI:
    return create_app()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def bank(**changes: Any) -> dict[str, Any]:
    body = deepcopy(BANK_JSON)
    body.update(changes)
    return body


class TestHealth:
    def test_health_returns_ok(self, client: TestClient) -> None:
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}


class TestRules:
    def test_lists_all_rules(self, client: TestClient) -> None:
        response = client.get("/api/v1/rules")
        assert response.status_code == 200
        ids = [r["rule_id"] for r in response.json()]
        assert ids == ["REF", "C1", "C2", "C3", "C4", "C5", "E1", "E4"]


class TestVerify:
    URL = "/api/v1/models/verify"

    def test_compliant_model(self, client: TestClient) -> None:
        response = client.post(self.URL, json=BANK_JSON)
        assert response.status_code == 200
        body = response.json()
        assert body["is_compliant"] is True
        assert body["violations"] == []
        assert len(body["rules_checked"]) == 8

    def test_model_without_ivp_is_not_compliant(self, client: TestClient) -> None:
        body = client.post(self.URL, json=bank(ivps=[])).json()
        assert body["is_compliant"] is False
        assert {v["rule_id"] for v in body["violations"]} == {"C1"}
        assert all(v["severity"] == "error" for v in body["violations"])

    def test_empty_body_is_a_valid_empty_model(self, client: TestClient) -> None:
        body = client.post(self.URL, json={}).json()
        assert body["is_compliant"] is True

    def test_unknown_field_is_rejected(self, client: TestClient) -> None:
        assert client.post(self.URL, json={"hackers": ["x"]}).status_code == 422

    def test_tp_with_empty_name_is_rejected(self, client: TestClient) -> None:
        assert client.post(self.URL, json={"tps": [{"name": ""}]}).status_code == 422

    def test_wrong_type_is_rejected(self, client: TestClient) -> None:
        assert client.post(self.URL, json={"users": "clerk"}).status_code == 422

    def test_rules_can_be_injected(self, app: FastAPI) -> None:
        class AlwaysFails:
            rule_id = "X"
            description = "always fails"

            def check(self, model: ClarkWilsonModel) -> list[Violation]:
                return [Violation("X", "boom", "all")]

        app.dependency_overrides[get_rules] = lambda: (AlwaysFails(),)
        with TestClient(app) as client:
            body = client.post(self.URL, json=BANK_JSON).json()
        assert body["rules_checked"] == ["X"]
        assert body["violations"][0]["message"] == "boom"


class TestCors:
    def test_frontend_origin_is_allowed(self, client: TestClient) -> None:
        response = client.options(
            "/api/v1/health",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert response.headers["access-control-allow-origin"] == "http://localhost:5173"

    def test_unknown_origin_is_not_allowed(self, client: TestClient) -> None:
        response = client.options(
            "/api/v1/health",
            headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"},
        )
        assert "access-control-allow-origin" not in response.headers
