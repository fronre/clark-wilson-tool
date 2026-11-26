"""Test doubles for the LLM ports."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from cw_tool.application.codec import model_to_dict
from cw_tool.application.llm.ports import JsonSchema
from cw_tool.domain.dataset import Scenario
from cw_tool.domain.model import ClarkWilsonModel


@dataclass(frozen=True)
class LlmCall:
    system: str
    user: str
    schema: JsonSchema


class ScriptedLlm:
    """Returns pre-recorded answers in order and records every call."""

    name = "scripted"

    def __init__(self, answers: Sequence[str | Exception]) -> None:
        self._answers = list(answers)
        self.calls: list[LlmCall] = []

    def complete_json(self, system: str, user: str, schema: JsonSchema) -> str:
        self.calls.append(LlmCall(system, user, schema))
        if not self._answers:
            raise AssertionError("ScriptedLlm ran out of answers")
        answer = self._answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


class FixedRetriever:
    def __init__(self, scenarios: Sequence[Scenario] = ()) -> None:
        self._scenarios = list(scenarios)
        self.requests: list[tuple[str, int]] = []

    def retrieve(self, description: str, k: int) -> list[Scenario]:
        self.requests.append((description, k))
        return self._scenarios[:k]


def model_json(model: ClarkWilsonModel) -> str:
    return json.dumps(model_to_dict(model))


def repair_json(model: ClarkWilsonModel, explanations: Sequence[dict[str, Any]] = ()) -> str:
    return json.dumps({"explanations": list(explanations), "model": model_to_dict(model)})
