import json
from dataclasses import replace
from pathlib import Path

import pytest

from cw_tool.application.codec import FormatError, model_to_dict
from cw_tool.application.dataset.validate import VerifiedExample
from cw_tool.application.verify_model import VerifyModelUseCase
from cw_tool.domain.dataset import LabeledExample
from cw_tool.domain.rules import default_rules
from cw_tool.infrastructure.files import JsonlExampleSink, JsonScenarioSource, to_record
from tests.builders import fs, rich_bank_model

pytestmark = pytest.mark.integration


def write_scenario(directory: Path, sid: str) -> None:
    data = {
        "id": sid,
        "domain": "finance",
        "title": sid.title(),
        "description": "desc",
        "model": model_to_dict(rich_bank_model()),
    }
    (directory / f"{sid}.json").write_text(json.dumps(data), encoding="utf-8")


class TestJsonScenarioSource:
    def test_loads_files_in_name_order(self, tmp_path: Path) -> None:
        write_scenario(tmp_path, "zoo")
        write_scenario(tmp_path, "atm")
        (tmp_path / "notes.txt").write_text("ignored")
        assert [s.id for s in JsonScenarioSource(tmp_path).load_all()] == ["atm", "zoo"]

    def test_empty_directory(self, tmp_path: Path) -> None:
        assert JsonScenarioSource(tmp_path).load_all() == []

    def test_missing_directory(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            JsonScenarioSource(tmp_path / "nope").load_all()

    def test_invalid_json_names_the_file(self, tmp_path: Path) -> None:
        (tmp_path / "broken.json").write_text("{oops", encoding="utf-8")
        with pytest.raises(FormatError, match=r"broken\.json: invalid JSON"):
            JsonScenarioSource(tmp_path).load_all()

    def test_invalid_content_names_the_file(self, tmp_path: Path) -> None:
        (tmp_path / "bad.json").write_text('{"id": "bad"}', encoding="utf-8")
        with pytest.raises(FormatError, match=r"bad\.json: bad\.domain"):
            JsonScenarioSource(tmp_path).load_all()


def verified(expected: frozenset[str] = frozenset()) -> VerifiedExample:
    example = LabeledExample(
        "bank__x", "bank", "finance", "Bank", "Desc é", rich_bank_model(), expected, "x"
    )
    return VerifiedExample(example, VerifyModelUseCase(default_rules()).execute(example.model))


class TestJsonlSink:
    def test_record_shape(self) -> None:
        record = to_record(verified(fs("C4", "C1")))
        assert record["id"] == "bank__x"
        assert record["mutation"] == "x"
        assert record["expected_rules"] == ["C1", "C4"]
        assert record["is_compliant"] is True
        assert record["violations"] == []
        assert record["model"]["audit_log"] == "journal"

    def test_writes_one_line_per_example_and_creates_dirs(self, tmp_path: Path) -> None:
        out = tmp_path / "build" / "examples.jsonl"
        JsonlExampleSink(out).write([verified(), verified()])
        lines = out.read_text(encoding="utf-8").splitlines()
        assert len(lines) == 2
        assert json.loads(lines[0])["description"] == "Desc é"

    def test_violations_are_serialized(self) -> None:
        broken = replace(rich_bank_model(), ivps=())
        example = LabeledExample("e", "s", "d", "t", "x", broken, fs("C1"))
        item = VerifiedExample(example, VerifyModelUseCase(default_rules()).execute(broken))
        record = to_record(item)
        assert record["is_compliant"] is False
        assert {v["rule_id"] for v in record["violations"]} == {"C1"}
        assert set(record["violations"][0]) == {"rule_id", "subject", "severity", "message"}
