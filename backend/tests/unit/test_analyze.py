import re
from dataclasses import replace

import pytest

from cw_tool.application.llm.analyze import (
    AnalysisSettings,
    AnalyzeSystemUseCase,
    Explanation,
    RepairRound,
)
from cw_tool.application.llm.ports import LlmOutputError, LlmUnavailableError
from cw_tool.application.llm.prompts import MODEL_SCHEMA, REPAIR_SCHEMA, PromptBuilder
from cw_tool.application.verify_model import VerifyModelUseCase
from cw_tool.domain.dataset import Scenario
from cw_tool.domain.rules import default_rules
from tests.builders import rich_bank_model
from tests.fakes import FixedRetriever, ScriptedLlm, model_json, repair_json

pytestmark = pytest.mark.unit

GOOD = rich_bank_model()
NO_IVP = replace(GOOD, ivps=())  # violates C1 on every CDI
EXPLAIN_C1 = {"rule_id": "C1", "explanation": "Nobody checks balances.", "fix": "Add an IVP."}
DESCRIPTION = "A bank where tellers post deposits and supervisors approve withdrawals."


def make(
    llm: ScriptedLlm,
    retriever: FixedRetriever | None = None,
    settings: AnalysisSettings | None = None,
) -> AnalyzeSystemUseCase:
    return AnalyzeSystemUseCase(
        llm,
        retriever or FixedRetriever(),
        VerifyModelUseCase(default_rules()),
        PromptBuilder(default_rules()),
        settings,
    )


class TestSettings:
    def test_defaults(self) -> None:
        s = AnalysisSettings()
        assert (s.few_shot_examples, s.max_repair_rounds, s.max_format_retries) == (3, 3, 2)

    @pytest.mark.parametrize(
        "kwargs",
        [{"few_shot_examples": -1}, {"max_repair_rounds": -1}, {"max_format_retries": -1}],
    )
    def test_negative_values_rejected(self, kwargs: dict[str, int]) -> None:
        with pytest.raises(ValueError):
            AnalysisSettings(**kwargs)


class TestExtraction:
    def test_compliant_extraction_needs_a_single_call(self) -> None:
        llm = ScriptedLlm([model_json(GOOD)])
        result = make(llm).execute(DESCRIPTION)
        assert len(llm.calls) == 1
        assert result.extracted_model == GOOD
        assert result.initial_report.violations == ()
        assert result.repaired_model is None and result.final_report is None
        assert result.rounds == () and result.explanations == ()
        assert result.repaired is False

    def test_sends_system_prompt_schema_and_description(self) -> None:
        llm = ScriptedLlm([model_json(GOOD)])
        make(llm).execute(DESCRIPTION)
        call = llm.calls[0]
        assert call.schema is MODEL_SCHEMA
        assert call.system == PromptBuilder(default_rules()).system
        assert f"<description>{DESCRIPTION}</description>" in call.user

    def test_uses_retrieved_examples(self) -> None:
        example = Scenario("shop", "retail", "Shop", "An example shop.", GOOD)
        retriever = FixedRetriever([example])
        llm = ScriptedLlm([model_json(GOOD)])
        result = make(llm, retriever, AnalysisSettings(few_shot_examples=2)).execute(DESCRIPTION)
        assert retriever.requests == [(DESCRIPTION, 2)]
        assert "An example shop." in llm.calls[0].user
        assert result.examples_used == ("shop",)

    def test_description_is_trimmed(self) -> None:
        llm = ScriptedLlm([model_json(GOOD)])
        make(llm).execute(f"  {DESCRIPTION}\n")
        assert f"<description>{DESCRIPTION}</description>" in llm.calls[0].user

    @pytest.mark.parametrize("blank", ["", "   \n"])
    def test_empty_description_rejected_without_calling_llm(self, blank: str) -> None:
        llm = ScriptedLlm([])
        with pytest.raises(ValueError, match="empty"):
            make(llm).execute(blank)
        assert llm.calls == []


class TestFormatRetries:
    def test_invalid_json_is_retried_with_the_error(self) -> None:
        llm = ScriptedLlm(["not json", model_json(GOOD)])
        result = make(llm).execute(DESCRIPTION)
        assert result.extracted_model == GOOD
        assert "Your previous answer was rejected" in llm.calls[1].user
        assert f"<description>{DESCRIPTION}</description>" in llm.calls[1].user

    def test_schema_violation_is_retried(self) -> None:
        llm = ScriptedLlm(['{"users": "clerk"}', model_json(GOOD)])
        make(llm).execute(DESCRIPTION)
        assert "model.users must be a list" in llm.calls[1].user

    def test_gives_up_after_max_retries(self) -> None:
        llm = ScriptedLlm(["bad", "bad", "bad"])
        with pytest.raises(LlmOutputError, match="invalid output"):
            make(llm, settings=AnalysisSettings(max_format_retries=2)).execute(DESCRIPTION)
        assert len(llm.calls) == 3

    def test_provider_errors_propagate(self) -> None:
        llm = ScriptedLlm([LlmUnavailableError("down")])
        with pytest.raises(LlmUnavailableError):
            make(llm).execute(DESCRIPTION)


class TestRepairLoop:
    def test_repairs_in_one_round(self) -> None:
        llm = ScriptedLlm([model_json(NO_IVP), repair_json(GOOD, [EXPLAIN_C1])])
        result = make(llm).execute(DESCRIPTION)
        assert {v.rule_id for v in result.initial_report.violations} == {"C1"}
        assert result.repaired_model == GOOD
        assert result.final_report is not None and result.final_report.violations == ()
        assert result.repaired is True
        assert result.explanations == (Explanation("C1", "Nobody checks balances.", "Add an IVP."),)
        assert result.rounds == (RepairRound(1, ("C1",), ()),)

    def test_repair_prompt_lists_the_violations_and_uses_repair_schema(self) -> None:
        llm = ScriptedLlm([model_json(NO_IVP), repair_json(GOOD)])
        make(llm).execute(DESCRIPTION)
        assert llm.calls[1].schema is REPAIR_SCHEMA
        assert "[C1] (error)" in llm.calls[1].user

    def test_keeps_trying_until_clean(self) -> None:
        still_broken = replace(GOOD, audit_log=None)
        llm = ScriptedLlm(
            [model_json(NO_IVP), repair_json(still_broken, [EXPLAIN_C1]), repair_json(GOOD)]
        )
        result = make(llm).execute(DESCRIPTION)
        assert result.rounds == (RepairRound(1, ("C1",), ("C4",)), RepairRound(2, ("C4",), ()))
        assert "[C4]" in llm.calls[2].user
        assert result.explanations == (Explanation("C1", "Nobody checks balances.", "Add an IVP."),)
        assert result.repaired is True

    def test_stops_after_max_rounds_and_reports_remaining_violations(self) -> None:
        llm = ScriptedLlm([model_json(NO_IVP), repair_json(NO_IVP), repair_json(NO_IVP)])
        result = make(llm, settings=AnalysisSettings(max_repair_rounds=2)).execute(DESCRIPTION)
        assert len(result.rounds) == 2
        assert result.repaired is False
        assert result.repaired_model == NO_IVP

    def test_repair_disabled(self) -> None:
        llm = ScriptedLlm([model_json(NO_IVP)])
        result = make(llm, settings=AnalysisSettings(max_repair_rounds=0)).execute(DESCRIPTION)
        assert len(llm.calls) == 1
        assert result.repaired_model is None

    def test_warnings_also_trigger_repair(self) -> None:
        orphan = replace(GOOD, triples=GOOD.triples[1:])  # E1 warning only
        llm = ScriptedLlm([model_json(orphan), repair_json(GOOD)])
        result = make(llm).execute(DESCRIPTION)
        assert result.initial_report.is_compliant
        assert result.repaired is True


class TestRepairParsing:
    @pytest.mark.parametrize(
        ("bad_answer", "message"),
        [
            ("[]", "must be an object"),
            ('{"model": {}}', "'explanations' list"),
            ('{"explanations": [{"rule_id": "C1"}], "model": {}}', r"explanations\[0\]"),
            ('{"explanations": ["x"], "model": {}}', r"explanations\[0\]"),
            ('{"explanations": [], "model": "nope"}', "model must be an object"),
        ],
    )
    def test_malformed_repair_is_retried_with_reason(self, bad_answer: str, message: str) -> None:
        llm = ScriptedLlm([model_json(NO_IVP), bad_answer, repair_json(GOOD)])
        result = make(llm).execute(DESCRIPTION)
        assert result.repaired is True
        assert re.search(message, llm.calls[2].user)
