import os
from pathlib import Path

import pytest

from cw_tool.infrastructure.config import (
    ConfigError,
    LlmSettings,
    build_llm_client,
    load_env_file,
)
from cw_tool.infrastructure.llm import AnthropicLlmClient, OllamaLlmClient
from cw_tool.infrastructure.paths import BACKEND_ENV_FILE

pytestmark = pytest.mark.unit


class TestLlmSettings:
    def test_defaults_to_disabled(self) -> None:
        settings = LlmSettings.from_env({})
        assert settings.provider == "none"
        assert settings.enabled is False
        assert settings.resolved_model is None

    def test_anthropic_defaults_to_opus(self) -> None:
        settings = LlmSettings.from_env({"CW_LLM_PROVIDER": "Anthropic "})
        assert settings.enabled
        assert settings.resolved_model == "claude-opus-5-5"
        assert settings.effort == "high"

    def test_anthropic_custom_model_and_effort(self) -> None:
        settings = LlmSettings.from_env(
            {
                "CW_LLM_PROVIDER": "anthropic",
                "CW_LLM_MODEL": "claude-sonnet-5-5",
                "CW_LLM_EFFORT": "LOW",
            }
        )
        assert (settings.resolved_model, settings.effort) == ("claude-sonnet-5-5", "low")

    def test_ollama_requires_model(self) -> None:
        with pytest.raises(ConfigError, match="CW_LLM_MODEL is required"):
            LlmSettings.from_env({"CW_LLM_PROVIDER": "ollama"})

    def test_ollama_settings(self) -> None:
        settings = LlmSettings.from_env(
            {
                "CW_LLM_PROVIDER": "ollama",
                "CW_LLM_MODEL": "qwen2.5:7b",
                "CW_OLLAMA_URL": "http://gpu:11434",
            }
        )
        assert settings.resolved_model == "qwen2.5:7b"
        assert settings.ollama_url == "http://gpu:11434"

    def test_unknown_provider(self) -> None:
        with pytest.raises(ConfigError, match="CW_LLM_PROVIDER"):
            LlmSettings.from_env({"CW_LLM_PROVIDER": "skynet"})

    def test_unknown_effort(self) -> None:
        with pytest.raises(ConfigError, match="CW_LLM_EFFORT"):
            LlmSettings.from_env({"CW_LLM_PROVIDER": "anthropic", "CW_LLM_EFFORT": "turbo"})

    def test_blank_provider_means_none(self) -> None:
        assert LlmSettings.from_env({"CW_LLM_PROVIDER": "  "}).provider == "none"


class TestBuildLlmClient:
    def test_none(self) -> None:
        assert build_llm_client(LlmSettings()) is None

    def test_anthropic(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-used")
        client = build_llm_client(LlmSettings(provider="anthropic"))
        assert isinstance(client, AnthropicLlmClient)
        assert client.name == "anthropic:claude-opus-5-5"

    def test_ollama(self) -> None:
        client = build_llm_client(LlmSettings(provider="ollama", model="llama3.1:8b"))
        assert isinstance(client, OllamaLlmClient)
        assert client.name == "ollama:llama3.1:8b"


class TestLoadEnvFile:
    def test_missing_file(self, tmp_path: Path) -> None:
        assert load_env_file(tmp_path / ".env") is False

    def test_loads_values(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("CW_TEST_ONLY_VAR", raising=False)
        env = tmp_path / ".env"
        env.write_text("CW_TEST_ONLY_VAR=from-file\n", encoding="utf-8")
        assert load_env_file(env) is True
        assert os.environ["CW_TEST_ONLY_VAR"] == "from-file"
        monkeypatch.delenv("CW_TEST_ONLY_VAR")

    def test_real_environment_wins(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("CW_TEST_ONLY_VAR", "from-env")
        env = tmp_path / ".env"
        env.write_text("CW_TEST_ONLY_VAR=from-file\n", encoding="utf-8")
        load_env_file(env)
        assert os.environ["CW_TEST_ONLY_VAR"] == "from-env"


def test_env_file_lives_in_backend_folder() -> None:
    assert BACKEND_ENV_FILE.parent.name == "backend"
    assert BACKEND_ENV_FILE.name == ".env"


def test_example_env_file_has_no_real_key() -> None:
    example = (BACKEND_ENV_FILE.parent / ".env.example").read_text(encoding="utf-8")
    assert "ANTHROPIC_API_KEY=\n" in example
