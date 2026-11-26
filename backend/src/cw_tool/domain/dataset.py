"""Dataset concepts: hand-written scenarios and the labeled examples derived from them."""

from __future__ import annotations

from dataclasses import dataclass

from cw_tool.domain.model import ClarkWilsonModel


@dataclass(frozen=True, slots=True)
class Scenario:
    """A realistic system, written by hand, whose model is fully compliant."""

    id: str
    domain: str
    title: str
    description: str
    model: ClarkWilsonModel


@dataclass(frozen=True, slots=True)
class LabeledExample:
    """One dataset row: a model plus the rule ids it is expected to violate.

    `mutation` is None for the original (compliant) scenario.
    """

    id: str
    scenario_id: str
    domain: str
    title: str
    description: str
    model: ClarkWilsonModel
    expected_rules: frozenset[str]
    mutation: str | None = None
