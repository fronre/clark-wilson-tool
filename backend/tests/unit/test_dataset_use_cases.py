from collections import Counter
from dataclasses import replace

import pytest

from cw_tool.application.dataset.build import BuildDatasetUseCase, DuplicateScenarioError
from cw_tool.application.dataset.mutations import (
    DropAuditLog,
    GrantUnusedCdi,
    SkipInputValidation,
)
from cw_tool.application.dataset.validate import LabelMismatch, ValidateDatasetUseCase
from cw_tool.application.verify_model import VerifyModelUseCase
from cw_tool.domain.dataset import LabeledExample, Scenario
from cw_tool.domain.model import ClarkWilsonModel
from cw_tool.domain.rules import default_rules
from tests.builders import compliant_bank_model, fs, rich_bank_model

pytestmark = pytest.mark.unit


def scenario(sid: str = "bank", model: ClarkWilsonModel | None = None) -> Scenario:
    return Scenario(sid, "finance", "Bank", "A small bank.", model or rich_bank_model())


class FakeSource:
    def __init__(self, *scenarios: Scenario) -> None:
        self._scenarios = list(scenarios)

    def load_all(self) -> list[Scenario]:
        return self._scenarios


class TestBuildDataset:
    def test_first_example_is_the_compliant_original(self) -> None:
        [first, *_] = BuildDatasetUseCase(FakeSource(scenario()), [DropAuditLog()]).execute()
        assert first.id == "bank__compliant"
        assert first.mutation is None
        assert first.expected_rules == frozenset()
        assert first.model == rich_bank_model()
        assert first.description == "A small bank."

    def test_one_example_per_applicable_mutation(self) -> None:
        examples = BuildDatasetUseCase(
            FakeSource(scenario()), [DropAuditLog(), SkipInputValidation()]
        ).execute()
        assert [e.id for e in examples] == [
            "bank__compliant",
            "bank__drop_audit_log",
            "bank__skip_input_validation",
        ]

    def test_mutated_example_carries_label_and_note(self) -> None:
        [_, mutated] = BuildDatasetUseCase(FakeSource(scenario()), [DropAuditLog()]).execute()
        assert mutated.expected_rules == fs("C4")
        assert mutated.mutation == "drop_audit_log"
        assert mutated.description.startswith("A small bank. ")
        assert "audit log" in mutated.description
        assert mutated.model.audit_log is None

    def test_non_applicable_mutations_are_skipped(self) -> None:
        # compliant_bank_model: every TP touches every CDI -> GrantUnusedCdi not applicable
        examples = BuildDatasetUseCase(
            FakeSource(scenario(model=compliant_bank_model())), [GrantUnusedCdi()]
        ).execute()
        assert [e.id for e in examples] == ["bank__compliant"]

    def test_handles_several_scenarios_in_order(self) -> None:
        examples = BuildDatasetUseCase(
            FakeSource(scenario("a"), scenario("b")), [DropAuditLog()]
        ).execute()
        assert [e.scenario_id for e in examples] == ["a", "a", "b", "b"]

    def test_empty_source_gives_empty_dataset(self) -> None:
        assert BuildDatasetUseCase(FakeSource(), [DropAuditLog()]).execute() == []

    def test_duplicate_scenario_ids_are_rejected(self) -> None:
        with pytest.raises(DuplicateScenarioError, match="bank"):
            BuildDatasetUseCase(FakeSource(scenario(), scenario()), []).execute()


def example(expected: frozenset[str], model: ClarkWilsonModel | None = None) -> LabeledExample:
    return LabeledExample(
        "x", "s", "finance", "T", "D", model or rich_bank_model(), expected_rules=expected
    )


class TestValidateDataset:
    use_case = ValidateDatasetUseCase(VerifyModelUseCase(default_rules()))

    def test_correct_labels_are_valid(self) -> None:
        result = self.use_case.execute([example(frozenset())])
        assert result.is_valid
        assert result.verified[0].report.is_compliant

    def test_wrong_label_is_reported(self) -> None:
        result = self.use_case.execute([example(fs("C1"))])
        assert not result.is_valid
        assert result.mismatches == (LabelMismatch("x", fs("C1"), frozenset()),)

    def test_missing_label_is_reported(self) -> None:
        broken = replace(rich_bank_model(), ivps=())
        [mismatch] = self.use_case.execute([example(frozenset(), broken)]).mismatches
        assert mismatch.actual == fs("C1")

    def test_mismatch_is_readable(self) -> None:
        text = str(LabelMismatch("bank__x", fs("C1"), fs("C3")))
        assert text == "bank__x: expected ['C1'], verifier reported ['C3']"

    def test_counts(self) -> None:
        result = self.use_case.execute([example(frozenset()), example(fs("C1", "C3"))])
        assert result.rule_counts() == Counter({"C1": 1, "C3": 1})
        assert result.domain_counts() == Counter({"finance": 2})
