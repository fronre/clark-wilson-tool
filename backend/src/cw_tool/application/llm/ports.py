"""Ports for the LLM features. Concrete adapters live in cw_tool.infrastructure.llm."""

from __future__ import annotations

from typing import Any, Protocol

from cw_tool.domain.dataset import Scenario

JsonSchema = dict[str, Any]


class LlmError(Exception):
    """Base class for every LLM failure the application knows how to report."""


class LlmUnavailableError(LlmError):
    """The provider could not be reached or rejected the request."""


class LlmRefusalError(LlmError):
    """The model declined to answer."""


class LlmOutputError(LlmError):
    """The model kept producing output that does not match the expected schema."""


class LlmClient(Protocol):
    """Single responsibility: send a prompt, get back JSON text matching `schema`."""

    @property
    def name(self) -> str: ...

    def complete_json(self, system: str, user: str, schema: JsonSchema) -> str: ...


class ExampleRetriever(Protocol):
    """Finds the scenarios most similar to a description (few-shot examples / RAG)."""

    def retrieve(self, description: str, k: int) -> list[Scenario]: ...
