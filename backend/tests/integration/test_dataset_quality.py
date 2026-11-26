"""Quality gate on the REAL hand-written dataset (dataset/scenarios/*.json).

If anyone adds or edits a scenario, these tests guarantee it is still a valid,
fully-mutable, correctly-labeled training example.
"""

import pytest

from cw_tool.application.dataset.build import BuildDatasetUseCase
from cw_tool.application.dataset.mutations import default_mutations
from cw_tool.application.dataset.validate import ValidateDatasetUseCase
from cw_tool.application.verify_model import VerifyModelUseCase
from cw_tool.domain.dataset import LabeledExample, Scenario
from cw_tool.domain.rules import default_rules
from cw_tool.infrastructure.files import JsonScenarioSource
from cw_tool.presentation.cli import DEFAULT_SCENARIOS

pytestmark = pytest.mark.integration

SCENARIOS = JsonScenarioSource(DEFAULT_SCENARIOS).load_all()
MUTATIONS = default_mutations()
VERIFIER = VerifyModelUseCase(default_rules())


@pytest.fixture(scope="module")
def examples() -> list[LabeledExample]:
    return BuildDatasetUseCase(JsonScenarioSource(DEFAULT_SCENARIOS), MUTATIONS).execute()


def test_at_least_twenty_scenarios() -> None:
    assert len(SCENARIOS) >= 20


def test_scenario_ids_are_unique() -> None:
    ids = [s.id for s in SCENARIOS]
    assert len(ids) == len(set(ids))


def test_covers_many_domains_including_iot() -> None:
    domains = {s.domain for s in SCENARIOS}
    assert len(domains) >= 10
    assert sum(d.startswith("iot") for d in domains) >= 3


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.id)
class TestEachScenario:
    def test_base_model_has_no_violation_at_all(self, scenario: Scenario) -> None:
        assert VERIFIER.execute(scenario.model).violations == ()

    def test_every_mutation_is_applicable(self, scenario: Scenario) -> None:
        missing = [m.mutation_id for m in MUTATIONS if m.apply(scenario.model) is None]
        assert missing == []

    def test_certifiers_are_declared_users(self, scenario: Scenario) -> None:
        assert scenario.model.certifiers <= scenario.model.users

    def test_description_is_rich_enough_for_an_llm(self, scenario: Scenario) -> None:
        assert len(scenario.description.split()) >= 50

    def test_description_mentions_every_user_role(self, scenario: Scenario) -> None:
        text = scenario.description.lower()
        for user in scenario.model.users:
            first_word = user.split("_")[0]
            assert first_word in text, f"'{user}' not mentioned"

    def test_has_separation_of_duty_and_untrusted_input(self, scenario: Scenario) -> None:
        assert scenario.model.separation_of_duties
        assert scenario.model.udis


def test_dataset_size(examples: list[LabeledExample]) -> None:
    assert len(examples) == len(SCENARIOS) * (1 + len(MUTATIONS))


def test_every_label_matches_the_verifier(examples: list[LabeledExample]) -> None:
    result = ValidateDatasetUseCase(VERIFIER).execute(examples)
    assert [str(m) for m in result.mismatches] == []


def test_every_rule_is_represented(examples: list[LabeledExample]) -> None:
    labeled = {r for e in examples for r in e.expected_rules}
    assert labeled == {r.rule_id for r in default_rules()}


def test_example_ids_are_unique(examples: list[LabeledExample]) -> None:
    ids = [e.id for e in examples]
    assert len(ids) == len(set(ids))
