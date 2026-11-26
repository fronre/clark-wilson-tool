"""Neuro-symbolic pipeline.

    description --LLM--> model --verifier--> violations --LLM--> explanations + fixed model
                                                 ^                          |
                                                 +------ verify again ------+   (repair loop)

The LLM never decides compliance: the deterministic verifier does.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar

from cw_tool.application.codec import FormatError, model_from_dict
from cw_tool.application.llm.ports import (
    ExampleRetriever,
    JsonSchema,
    LlmClient,
    LlmOutputError,
)
from cw_tool.application.llm.prompts import MODEL_SCHEMA, REPAIR_SCHEMA, PromptBuilder
from cw_tool.application.verify_model import VerificationReport, VerifyModelUseCase
from cw_tool.domain.model import ClarkWilsonModel

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class Explanation:
    rule_id: str
    explanation: str
    fix: str


@dataclass(frozen=True, slots=True)
class RepairRound:
    number: int
    rules_before: tuple[str, ...]
    rules_after: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AnalysisResult:
    extracted_model: ClarkWilsonModel
    initial_report: VerificationReport
    examples_used: tuple[str, ...]
    explanations: tuple[Explanation, ...] = ()
    repaired_model: ClarkWilsonModel | None = None
    final_report: VerificationReport | None = None
    rounds: tuple[RepairRound, ...] = ()

    @property
    def repaired(self) -> bool:
        return self.final_report is not None and not self.final_report.violations


@dataclass(frozen=True, slots=True)
class AnalysisSettings:
    few_shot_examples: int = 3
    max_repair_rounds: int = 3
    max_format_retries: int = 2

    def __post_init__(self) -> None:
        if self.few_shot_examples < 0 or self.max_repair_rounds < 0:
            raise ValueError("few_shot_examples and max_repair_rounds must be >= 0.")
        if self.max_format_retries < 0:
            raise ValueError("max_format_retries must be >= 0.")


def _rule_ids(report: VerificationReport) -> tuple[str, ...]:
    return tuple(sorted({v.rule_id for v in report.violations}))


class AnalyzeSystemUseCase:
    def __init__(
        self,
        llm: LlmClient,
        retriever: ExampleRetriever,
        verifier: VerifyModelUseCase,
        prompts: PromptBuilder,
        settings: AnalysisSettings | None = None,
    ) -> None:
        self._llm = llm
        self._retriever = retriever
        self._verifier = verifier
        self._prompts = prompts
        self._settings = settings or AnalysisSettings()

    @property
    def llm_name(self) -> str:
        return self._llm.name

    def execute(self, description: str) -> AnalysisResult:
        description = description.strip()
        if not description:
            raise ValueError("The system description is empty.")

        examples = self._retriever.retrieve(description, self._settings.few_shot_examples)
        extracted = self._ask(
            self._prompts.extraction(description, examples), MODEL_SCHEMA, _parse_model
        )
        initial = self._verifier.execute(extracted)
        result = AnalysisResult(extracted, initial, tuple(e.id for e in examples))
        if not initial.violations or self._settings.max_repair_rounds == 0:
            return result
        return self._repair(description, result)

    def _repair(self, description: str, result: AnalysisResult) -> AnalysisResult:
        model, report = result.extracted_model, result.initial_report
        explanations: list[Explanation] = []
        rounds: list[RepairRound] = []
        for number in range(1, self._settings.max_repair_rounds + 1):
            prompt = self._prompts.repair(description, model, report.violations)
            round_explanations, model = self._ask(prompt, REPAIR_SCHEMA, _parse_repair)
            if number == 1:
                explanations.extend(round_explanations)
            before = _rule_ids(report)
            report = self._verifier.execute(model)
            rounds.append(RepairRound(number, before, _rule_ids(report)))
            if not report.violations:
                break
        return AnalysisResult(
            extracted_model=result.extracted_model,
            initial_report=result.initial_report,
            examples_used=result.examples_used,
            explanations=tuple(explanations),
            repaired_model=model,
            final_report=report,
            rounds=tuple(rounds),
        )

    def _ask(self, prompt: str, schema: JsonSchema, parse: Callable[[str], T]) -> T:
        """Call the LLM; on malformed output, feed the error back and retry."""
        current = prompt
        last_error = ""
        for _ in range(self._settings.max_format_retries + 1):
            text = self._llm.complete_json(self._prompts.system, current, schema)
            try:
                return parse(text)
            except (json.JSONDecodeError, FormatError) as exc:
                last_error = str(exc)
                current = self._prompts.format_correction(prompt, last_error)
        raise LlmOutputError(f"The LLM returned invalid output: {last_error}")


def _parse_model(text: str) -> ClarkWilsonModel:
    return model_from_dict(json.loads(text))


def _parse_repair(text: str) -> tuple[list[Explanation], ClarkWilsonModel]:
    data = json.loads(text)
    if not isinstance(data, dict):
        raise FormatError("repair answer must be an object.")
    raw_explanations = data.get("explanations")
    if not isinstance(raw_explanations, list):
        raise FormatError("repair answer needs an 'explanations' list.")
    explanations: list[Explanation] = []
    for i, item in enumerate(raw_explanations):
        if not isinstance(item, dict) or not all(
            isinstance(item.get(k), str) for k in ("rule_id", "explanation", "fix")
        ):
            raise FormatError(f"explanations[{i}] needs string rule_id, explanation and fix.")
        explanations.append(Explanation(item["rule_id"], item["explanation"], item["fix"]))
    return explanations, model_from_dict(data.get("model"), "model")
