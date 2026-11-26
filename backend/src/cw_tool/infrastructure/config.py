"""Configuration from environment variables + factory for the LLM client.

CW_LLM_PROVIDER   anthropic | ollama | none        (default: none)
CW_LLM_MODEL      model id                         (anthropic default: claude-opus-5-5)
CW_LLM_EFFORT     low | medium | high | xhigh | max (anthropic only, default: high)
CW_OLLAMA_URL     http://localhost:11434
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import cast, get_args

import httpx
from dotenv import load_dotenv

from cw_tool.application.llm.ports import LlmClient
from cw_tool.infrastructure.llm import (
    DEFAULT_CLAUDE_MODEL,
    AnthropicLlmClient,
    Effort,
    OllamaLlmClient,
)

PROVIDERS = ("anthropic", "ollama", "none")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class LlmSettings:
    provider: str = "none"
    model: str | None = None
    effort: Effort = "high"
    ollama_url: str = "http://localhost:11434"

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> LlmSettings:
        provider = env.get("CW_LLM_PROVIDER", "none").strip().lower() or "none"
        if provider not in PROVIDERS:
            raise ConfigError(f"CW_LLM_PROVIDER must be one of {PROVIDERS}, got '{provider}'.")
        effort = env.get("CW_LLM_EFFORT", "high").strip().lower()
        if effort not in get_args(Effort):
            raise ConfigError(f"CW_LLM_EFFORT must be one of {get_args(Effort)}.")
        model = env.get("CW_LLM_MODEL", "").strip() or None
        if provider == "ollama" and model is None:
            raise ConfigError("CW_LLM_MODEL is required with CW_LLM_PROVIDER=ollama.")
        return cls(
            provider=provider,
            model=model,
            effort=cast(Effort, effort),
            ollama_url=env.get("CW_OLLAMA_URL", "http://localhost:11434").strip(),
        )

    @property
    def enabled(self) -> bool:
        return self.provider != "none"

    @property
    def resolved_model(self) -> str | None:
        if self.provider == "anthropic":
            return self.model or DEFAULT_CLAUDE_MODEL
        return self.model


def build_llm_client(settings: LlmSettings) -> LlmClient | None:
    if settings.provider == "anthropic":
        return AnthropicLlmClient.from_environment(
            settings.resolved_model or DEFAULT_CLAUDE_MODEL, settings.effort
        )
    if settings.provider == "ollama":
        return OllamaLlmClient(
            httpx.Client(timeout=300.0), settings.model or "", settings.ollama_url
        )
    return None


def load_env_file(path: Path) -> bool:
    """Load KEY=value pairs from a local .env file (never committed).

    Real environment variables win over the file. Returns True if the file existed.
    """
    if not path.is_file():
        return False
    load_dotenv(path, override=False)
    return True
