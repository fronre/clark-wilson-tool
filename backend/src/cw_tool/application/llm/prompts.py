"""Prompt templates and JSON schemas (Builder pattern: PromptBuilder assembles prompts).

The system prompt is constant so the provider can cache it; everything that varies
(description, examples, violations) goes in the user message.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from cw_tool.application.codec import model_to_dict
from cw_tool.application.llm.ports import JsonSchema
from cw_tool.domain.dataset import Scenario
from cw_tool.domain.model import ClarkWilsonModel
from cw_tool.domain.rules import IntegrityRule
from cw_tool.domain.violation import Violation


def _strict_object(properties: dict[str, Any]) -> JsonSchema:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


_NAMES: JsonSchema = {"type": "array", "items": {"type": "string"}}

MODEL_SCHEMA: JsonSchema = _strict_object(
    {
        "users": _NAMES,
        "certifiers": _NAMES,
        "cdis": _NAMES,
        "udis": _NAMES,
        "tps": {
            "type": "array",
            "items": _strict_object(
                {
                    "name": {"type": "string"},
                    "reads": _NAMES,
                    "writes": _NAMES,
                    "validates_input": {"type": "boolean"},
                }
            ),
        },
        "ivps": {
            "type": "array",
            "items": _strict_object({"name": {"type": "string"}, "checks": _NAMES}),
        },
        "triples": {
            "type": "array",
            "items": _strict_object(
                {"user": {"type": "string"}, "tp": {"type": "string"}, "cdis": _NAMES}
            ),
        },
        "separation_of_duties": {
            "type": "array",
            "items": _strict_object(
                {"first_tp": {"type": "string"}, "second_tp": {"type": "string"}}
            ),
        },
        "audit_log": {"anyOf": [{"type": "string"}, {"type": "null"}]},
    }
)

REPAIR_SCHEMA: JsonSchema = _strict_object(
    {
        "explanations": {
            "type": "array",
            "items": _strict_object(
                {
                    "rule_id": {"type": "string"},
                    "explanation": {"type": "string"},
                    "fix": {"type": "string"},
                }
            ),
        },
        "model": MODEL_SCHEMA,
    }
)

SYSTEM_PROMPT = """\
You are a security engineer specialised in the Clark-Wilson integrity model.

Vocabulary:
- users: every human role or automated system that acts on data.
- certifiers: users who certify procedures and triples (auditors, inspectors).
  They must not execute TPs.
- CDIs (constrained data items): data whose integrity must be preserved (ledgers, records, logs).
- UDIs (unconstrained data items): untrusted input (forms, scans, sensor readings, submissions).
- TPs (transformation procedures): the only operations allowed to change CDIs. List what each TP
  reads and writes. validates_input is true only if the text says the input is validated/checked.
- IVPs (integrity verification procedures): procedures that check CDIs are valid
  (audits, reconciliations, counts).
- triples: (user, TP, CDIs) - who may run which TP on which CDIs.
- separation_of_duties: pairs of TPs that must never be run by the same user.
- audit_log: the CDI that records every change, or null if the text names none.

Conventions:
- Use short snake_case identifiers derived from the text (e.g. "account_balance", "post_deposit").
- Every name used in TPs, IVPs, triples and separation_of_duties must be declared in the lists.
- Read-only procedures are TPs with an empty "writes" list.

Rules a compliant model satisfies:
{rules}
"""

EXTRACTION_INSTRUCTIONS = """\
Translate the system description below into a Clark-Wilson model.
Model EXACTLY what the text says, including its weaknesses. Never add controls, validations,
IVPs, audit logging or separations of duty that the text does not mention: the model is used to
detect flaws, so silently fixing them would hide real problems.
"""

REPAIR_INSTRUCTIONS = """\
The model below was extracted from the system description and violates Clark-Wilson rules.
1. For every violation, explain in one or two plain sentences why it is a risk for THIS system,
   and the concrete fix (rule_id must be the id of the violated rule).
2. Return a corrected model that fixes every violation with the smallest realistic change:
   keep all existing users, data items and procedures unless removing one is the fix.
"""


class PromptBuilder:
    def __init__(self, rules: Sequence[IntegrityRule]) -> None:
        rules_text = "\n".join(f"- {r.rule_id}: {r.description}" for r in rules)
        self._system = SYSTEM_PROMPT.format(rules=rules_text)

    @property
    def system(self) -> str:
        return self._system

    def extraction(self, description: str, examples: Sequence[Scenario]) -> str:
        parts = [EXTRACTION_INSTRUCTIONS]
        for i, example in enumerate(examples, start=1):
            parts.append(
                f'<example index="{i}">\n<description>{example.description}</description>\n'
                f"<model>{_dump(example.model)}</model>\n</example>"
            )
        parts.append(f"<description>{description}</description>")
        return "\n\n".join(parts)

    def repair(
        self, description: str, model: ClarkWilsonModel, violations: Sequence[Violation]
    ) -> str:
        listed = "\n".join(f"- [{v.rule_id}] ({v.severity.value}) {v.message}" for v in violations)
        return (
            f"{REPAIR_INSTRUCTIONS}\n<description>{description}</description>\n\n"
            f"<model>{_dump(model)}</model>\n\n<violations>\n{listed}\n</violations>"
        )

    @staticmethod
    def format_correction(previous_prompt: str, error: str) -> str:
        return (
            f"{previous_prompt}\n\nYour previous answer was rejected: {error}\n"
            "Answer again with a JSON object that fixes this problem."
        )


def _dump(model: ClarkWilsonModel) -> str:
    return json.dumps(model_to_dict(model), ensure_ascii=False)
