"""Adapters are tested with fakes of their transport - no network, no API key."""

import json
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx
import httpx2
import pytest

from cw_tool.application.llm.ports import LlmRefusalError, LlmUnavailableError
from cw_tool.infrastructure.llm import (
    DEFAULT_CLAUDE_MODEL,
    FALLBACK_BETA,
    AnthropicLlmClient,
    OllamaLlmClient,
)

pytestmark = pytest.mark.unit

SCHEMA = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}


def message(stop_reason: str = "end_turn", blocks: list[Any] | None = None) -> SimpleNamespace:
    if blocks is None:
        blocks = [SimpleNamespace(type="text", text='{"ok": true}')]
    return SimpleNamespace(stop_reason=stop_reason, content=blocks)


class FakeMessages:
    def __init__(self, outcome: Any) -> None:
        self.outcome = outcome
        self.kwargs: dict[str, Any] = {}

    def create(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


class TestAnthropicLlmClient:
    def test_sends_structured_output_request(self) -> None:
        fake = FakeMessages(message())
        AnthropicLlmClient(fake, effort="medium").complete_json("SYS", "USER", SCHEMA)
        kw = fake.kwargs
        assert kw["model"] == DEFAULT_CLAUDE_MODEL == "claude-opus-5-5"
        assert kw["system"] == "SYS"
        assert kw["messages"] == [{"role": "user", "content": "USER"}]
        assert kw["output_config"] == {
            "effort": "medium",
            "format": {"type": "json_schema", "schema": SCHEMA},
        }
        assert kw["max_tokens"] == 16000

    def test_enables_server_side_refusal_fallback(self) -> None:
        fake = FakeMessages(message())
        AnthropicLlmClient(fake).complete_json("S", "U", SCHEMA)
        assert fake.kwargs["betas"] == [FALLBACK_BETA]
        assert fake.kwargs["fallbacks"] == "default"

    def test_returns_first_text_block_skipping_thinking(self) -> None:
        blocks = [
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text='{"a": 1}'),
        ]
        out = AnthropicLlmClient(FakeMessages(message(blocks=blocks))).complete_json(
            "S", "U", SCHEMA
        )
        assert json.loads(out) == {"a": 1}

    def test_name_includes_model(self) -> None:
        assert AnthropicLlmClient(FakeMessages(message()), "claude-x").name == "anthropic:claude-x"

    def test_refusal(self) -> None:
        client = AnthropicLlmClient(FakeMessages(message(stop_reason="refusal", blocks=[])))
        with pytest.raises(LlmRefusalError):
            client.complete_json("S", "U", SCHEMA)

    def test_truncated_output(self) -> None:
        client = AnthropicLlmClient(FakeMessages(message(stop_reason="max_tokens")))
        with pytest.raises(LlmUnavailableError, match="output tokens"):
            client.complete_json("S", "U", SCHEMA)

    def test_no_text_block(self) -> None:
        client = AnthropicLlmClient(FakeMessages(message(blocks=[])))
        with pytest.raises(LlmUnavailableError, match="no text"):
            client.complete_json("S", "U", SCHEMA)

    def test_connection_error(self) -> None:
        request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
        client = AnthropicLlmClient(FakeMessages(anthropic.APIConnectionError(request=request)))
        with pytest.raises(LlmUnavailableError, match="Cannot reach"):
            client.complete_json("S", "U", SCHEMA)

    def test_status_error(self) -> None:
        request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
        response = httpx2.Response(401, request=request)
        error = anthropic.AuthenticationError("invalid x-api-key", response=response, body=None)
        client = AnthropicLlmClient(FakeMessages(error))
        with pytest.raises(LlmUnavailableError, match="401"):
            client.complete_json("S", "U", SCHEMA)

    def test_from_environment_builds_a_real_sdk_client(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-used")
        client = AnthropicLlmClient.from_environment("claude-opus-5-5", "low")
        assert client.name == "anthropic:claude-opus-5-5"


def ollama(handler: Any, model: str = "qwen2.5:7b") -> OllamaLlmClient:
    http = httpx.Client(transport=httpx.MockTransport(handler))
    return OllamaLlmClient(http, model, "http://ollama:11434/")


class TestOllamaLlmClient:
    def test_posts_chat_request_with_schema(self) -> None:
        seen: dict[str, Any] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["url"] = str(request.url)
            seen["body"] = json.loads(request.content)
            return httpx.Response(200, json={"message": {"content": '{"x": 1}'}})

        assert ollama(handler).complete_json("SYS", "USER", SCHEMA) == '{"x": 1}'
        assert seen["url"] == "http://ollama:11434/api/chat"
        assert seen["body"] == {
            "model": "qwen2.5:7b",
            "stream": False,
            "format": SCHEMA,
            "messages": [
                {"role": "system", "content": "SYS"},
                {"role": "user", "content": "USER"},
            ],
        }

    def test_name(self) -> None:
        assert ollama(lambda r: httpx.Response(200)).name == "ollama:qwen2.5:7b"

    def test_http_error_status(self) -> None:
        client = ollama(lambda r: httpx.Response(404, text="model not found"))
        with pytest.raises(LlmUnavailableError, match="404: model not found"):
            client.complete_json("S", "U", SCHEMA)

    def test_connection_error(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("refused", request=request)

        with pytest.raises(LlmUnavailableError, match="Cannot reach Ollama"):
            ollama(handler).complete_json("S", "U", SCHEMA)

    @pytest.mark.parametrize("body", [{"nope": 1}, {"message": {"content": 5}}, {"message": None}])
    def test_unexpected_payload(self, body: dict[str, Any]) -> None:
        client = ollama(lambda r: httpx.Response(200, json=body))
        with pytest.raises(LlmUnavailableError, match="unexpected"):
            client.complete_json("S", "U", SCHEMA)

    def test_non_json_payload(self) -> None:
        client = ollama(lambda r: httpx.Response(200, text="<html>"))
        with pytest.raises(LlmUnavailableError, match="unexpected"):
            client.complete_json("S", "U", SCHEMA)
