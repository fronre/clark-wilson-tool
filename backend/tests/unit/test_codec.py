from typing import Any

import pytest

from cw_tool.application.codec import (
    FormatError,
    model_from_dict,
    model_to_dict,
    scenario_from_dict,
)
from tests.builders import rich_bank_model

pytestmark = pytest.mark.unit


def rich_dict() -> dict[str, Any]:
    return model_to_dict(rich_bank_model())


class TestModelRoundTrip:
    def test_round_trip_preserves_the_model(self) -> None:
        assert model_from_dict(rich_dict()) == rich_bank_model()

    def test_output_lists_are_sorted(self) -> None:
        assert rich_dict()["cdis"] == ["balance", "journal", "loan_book"]

    def test_empty_dict_is_empty_model(self) -> None:
        model = model_from_dict({})
        assert model.tps == () and model.audit_log is None

    def test_validates_input_defaults_to_false(self) -> None:
        assert model_from_dict({"tps": [{"name": "t"}]}).tps[0].validates_input is False


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ("nope", "model must be an object"),
        ({"hackers": []}, "unknown keys ['hackers']"),
        ({"users": "clerk"}, "model.users must be a list of non-empty strings"),
        ({"users": [""]}, "model.users must be a list"),
        ({"users": [1]}, "model.users must be a list"),
        ({"tps": {}}, "model.tps must be a list"),
        ({"tps": [{}]}, "model.tps[0].name must be a non-empty string"),
        ({"tps": [{"name": " "}]}, "model.tps[0].name must be a non-empty string"),
        ({"tps": [{"name": "t", "validates_input": "yes"}]}, "validates_input must be a boolean"),
        ({"tps": [{"name": "t", "x": 1}]}, "model.tps[0] has unknown keys ['x']"),
        ({"ivps": [{"checks": []}]}, "model.ivps[0].name"),
        ({"triples": [{"user": "u"}]}, "model.triples[0].tp"),
        ({"separation_of_duties": [{"first_tp": "a"}]}, "separation_of_duties[0].second_tp"),
        ({"audit_log": ""}, "audit_log must be a non-empty string or null"),
        ({"audit_log": 5}, "audit_log must be a non-empty string or null"),
    ],
)
def test_invalid_model_is_rejected_with_location(data: object, message: str) -> None:
    with pytest.raises(FormatError, match=message.replace("[", r"\[").replace("]", r"\]")):
        model_from_dict(data)


def scenario_dict(**changes: Any) -> dict[str, Any]:
    base = {
        "id": "small_bank",
        "domain": "finance",
        "title": "Small bank",
        "description": "Tellers post deposits.",
        "model": rich_dict(),
    }
    return {**base, **changes}


class TestScenarioCodec:
    def test_parses_valid_scenario(self) -> None:
        s = scenario_from_dict(scenario_dict())
        assert (s.id, s.domain, s.title) == ("small_bank", "finance", "Small bank")
        assert s.model == rich_bank_model()

    @pytest.mark.parametrize("bad_id", ["Bank", "bank-1", "_bank", "bank__x", "bank "])
    def test_id_must_be_snake_case(self, bad_id: str) -> None:
        with pytest.raises(FormatError, match="snake_case"):
            scenario_from_dict(scenario_dict(id=bad_id))

    def test_missing_description(self) -> None:
        with pytest.raises(FormatError, match=r"scenario\.description"):
            scenario_from_dict(scenario_dict(description=""))

    def test_model_errors_are_located(self) -> None:
        with pytest.raises(FormatError, match=r"scenario\.model\.users"):
            scenario_from_dict(scenario_dict(model={"users": 3}))

    def test_unknown_scenario_key(self) -> None:
        with pytest.raises(FormatError, match="unknown keys"):
            scenario_from_dict(scenario_dict(author="me"))
