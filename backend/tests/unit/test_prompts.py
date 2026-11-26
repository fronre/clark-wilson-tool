import json
from typing import Any

import pytest

from cw_tool.application.llm.prompts import MODEL_SCHEMA, REPAIR_SCHEMA, PromptBuilder
from cw_tool.domain.dataset import Scenario
from cw_tool.domain.rules import default_rules
from cw_tool.domain.violation import Severity, Violation
from tests.builders import rich_bank_model

pytestmark = pytest.mark.unit

BUILDER = PromptBuilder(default_rules())


def walk_objects(schema: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(schema, dict):
        if schema.get("type") == "object":
            found.append(schema)
        for value in schema.values():
            found.extend(walk_objects(value))
    elif isinstance(schema, list):
        for item in schema:
            found.extend(walk_objects(item))
    return found


class TestSchemas:
    @pytest.mark.parametrize("schema", [MODEL_SCHEMA, REPAIR_SCHEMA])
    def test_every_object_is_strict(self, schema: dict[str, Any]) -> None:
        objects = walk_objects(schema)
        assert objects
        for obj in objects:
            assert obj["additionalProperties"] is False
            assert sorted(obj["required"]) == sorted(obj["properties"])

    def test_model_schema_has_every_model_field(self) -> None:
        assert set(MODEL_SCHEMA["properties"]) == {
            "users",
            "certifiers",
            "cdis",
            "udis",
            "tps",
            "ivps",
            "triples",
            "separation_of_duties",
            "audit_log",
        }

    def test_audit_log_is_nullable(self) -> None:
        types = {t["type"] for t in MODEL_SCHEMA["properties"]["audit_log"]["anyOf"]}
        assert types == {"string", "null"}

    def test_repair_schema_embeds_model_schema(self) -> None:
        assert REPAIR_SCHEMA["properties"]["model"] is MODEL_SCHEMA


class TestSystemPrompt:
    def test_lists_every_rule(self) -> None:
        for rule in default_rules():
            assert f"- {rule.rule_id}: {rule.description}" in BUILDER.system

    def test_is_stable_for_caching(self) -> None:
        assert PromptBuilder(default_rules()).system == BUILDER.system


class TestExtractionPrompt:
    def test_contains_description_and_faithfulness_rule(self) -> None:
        prompt = BUILDER.extraction("A small shop.", [])
        assert "<description>A small shop.</description>" in prompt
        assert "Model EXACTLY what the text says" in prompt
        assert "<example" not in prompt

    def test_includes_examples_in_order(self) -> None:
        a = Scenario("a", "d", "A", "First system.", rich_bank_model())
        b = Scenario("b", "d", "B", "Second system.", rich_bank_model())
        prompt = BUILDER.extraction("Mine.", [a, b])
        assert prompt.index('<example index="1">') < prompt.index('<example index="2">')
        assert "First system." in prompt and "Second system." in prompt
        model_text = prompt.split("<model>")[1].split("</model>")[0]
        assert json.loads(model_text)["audit_log"] == "journal"
        assert prompt.rstrip().endswith("<description>Mine.</description>")


class TestRepairPrompt:
    def test_lists_violations_with_rule_and_severity(self) -> None:
        violations = [
            Violation("C1", "CDI 'x' is not checked.", "x"),
            Violation("E1", "TP 't' unreachable.", "t", Severity.WARNING),
        ]
        prompt = BUILDER.repair("Bank.", rich_bank_model(), violations)
        assert "- [C1] (error) CDI 'x' is not checked." in prompt
        assert "- [E1] (warning) TP 't' unreachable." in prompt
        assert "<description>Bank.</description>" in prompt
        assert '"audit_log": "journal"' in prompt


def test_format_correction_keeps_original_and_adds_error() -> None:
    text = PromptBuilder.format_correction("ORIGINAL", "model.users must be a list")
    assert text.startswith("ORIGINAL")
    assert "rejected: model.users must be a list" in text
