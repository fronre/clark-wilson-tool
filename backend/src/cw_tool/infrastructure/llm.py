"""LLM adapters implementing the LlmClient port (Adapter pattern).

- AnthropicLlmClient: Claude via the official Anthropic SDK, structured outputs.
- OllamaLlmClient: local open models (e.g. a LoRA fine-tuned model) via Ollama's /api/chat.
"""

from __future__ import annotations

from typing import Any, Literal, Protocol, cast

import anthropic
import httpx

from cw_tool.application.llm.ports import (
    JsonSchema,
    LlmRefusalError,
    LlmUnavailableError,
)

Effort = Literal["low", "medium", "high", "xhigh", "max"]

DEFAULT_CLAUDE_MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class _BetaMessages(Protocol):
    def create(self, **kwargs: Any) -> Any: ...


class AnthropicLlmClient:
    def __init__(
        self,
        messages: _BetaMessages,
        model: str = DEFAULT_CLAUDE_MODEL,
        effort: Effort = "high",
        max_tokens: int = 16000,
    ) -> None:
        self._messages = messages
        self._model = model
        self._effort = effort
        self._max_tokens = max_tokens

    @classmethod
    def from_environment(cls, model: str, effort: Effort) -> AnthropicLlmClient:
        """Credentials are resolved by the SDK (ANTHROPIC_API_KEY, auth profile...)."""
        messages = cast(_BetaMessages, anthropic.Anthropic().beta.messages)
        return cls(messages, model, effort)

    @property
    def name(self) -> str:
        return f"anthropic:{self._model}"

    def complete_json(self, system: str, user: str, schema: JsonSchema) -> str:
        try:
            response = self._messages.create(
                model=self._model,
                max_tokens=self._max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config={
                    "effort": self._effort,
                    "format": {"type": "json_schema", "schema": schema},
                },
                betas=[FALLBACK_BETA],
                fallbacks="default",
            )
        except anthropic.APIConnectionError as exc:
            raise LlmUnavailableError(f"Cannot reach the Anthropic API: {exc}") from exc
        except anthropic.APIStatusError as exc:
            raise LlmUnavailableError(
                f"Anthropic API error {exc.status_code}: {exc.message}"
            ) from exc

        if response.stop_reason == "refusal":
            raise LlmRefusalError("The model declined to analyze this description.")
        if response.stop_reason == "max_tokens":
            raise LlmUnavailableError("The model ran out of output tokens.")
        texts = [b.text for b in response.content if b.type == "text"]
        if not texts:
            raise LlmUnavailableError("The model returned no text.")
        return str(texts[0])


class OllamaLlmClient:
    def __init__(
        self, http: httpx.Client, model: str, base_url: str = "http://localhost:11434"
    ) -> None:
        self._http = http
        self._model = model
        self._base_url = base_url.rstrip("/")

    @property
    def name(self) -> str:
        return f"ollama:{self._model}"

    def complete_json(self, system: str, user: str, schema: JsonSchema) -> str:
        try:
            response = self._http.post(
                f"{self._base_url}/api/chat",
                json={
                    "model": self._model,
                    "stream": False,
                    "format": schema,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                },
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise LlmUnavailableError(
                f"Ollama error {exc.response.status_code}: {exc.response.text[:200]}"
            ) from exc
        except httpx.HTTPError as exc:
            raise LlmUnavailableError(f"Cannot reach Ollama at {self._base_url}: {exc}") from exc
        try:
            content = response.json()["message"]["content"]
        except (ValueError, KeyError, TypeError) as exc:
            raise LlmUnavailableError("Ollama returned an unexpected response.") from exc
        if not isinstance(content, str):
            raise LlmUnavailableError("Ollama returned an unexpected response.")
        return content
