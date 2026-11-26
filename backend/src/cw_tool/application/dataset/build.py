from __future__ import annotations

from collections.abc import Sequence

from cw_tool.application.dataset.mutations import Mutation
from cw_tool.application.dataset.ports import ScenarioSource
from cw_tool.domain.dataset import LabeledExample, Scenario


class DuplicateScenarioError(ValueError):
    pass


class BuildDatasetUseCase:
    """For each scenario: one compliant example + one example per applicable mutation."""

    def __init__(self, source: ScenarioSource, mutations: Sequence[Mutation]) -> None:
        self._source = source
        self._mutations = tuple(mutations)

    def execute(self) -> list[LabeledExample]:
        scenarios = self._source.load_all()
        self._ensure_unique_ids(scenarios)
        return [example for s in scenarios for example in self._examples_for(s)]

    def _examples_for(self, scenario: Scenario) -> list[LabeledExample]:
        examples = [
            LabeledExample(
                id=f"{scenario.id}__compliant",
                scenario_id=scenario.id,
                domain=scenario.domain,
                title=scenario.title,
                description=scenario.description,
                model=scenario.model,
                expected_rules=frozenset(),
            )
        ]
        for mutation in self._mutations:
            result = mutation.apply(scenario.model)
            if result is None:
                continue
            examples.append(
                LabeledExample(
                    id=f"{scenario.id}__{mutation.mutation_id}",
                    scenario_id=scenario.id,
                    domain=scenario.domain,
                    title=scenario.title,
                    description=f"{scenario.description} {result.note}",
                    model=result.model,
                    expected_rules=mutation.expected_rules,
                    mutation=mutation.mutation_id,
                )
            )
        return examples

    @staticmethod
    def _ensure_unique_ids(scenarios: Sequence[Scenario]) -> None:
        seen: set[str] = set()
        for scenario in scenarios:
            if scenario.id in seen:
                raise DuplicateScenarioError(f"Duplicate scenario id '{scenario.id}'.")
            seen.add(scenario.id)
