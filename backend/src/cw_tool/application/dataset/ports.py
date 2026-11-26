"""Ports (interfaces) the dataset use cases depend on. Adapters live in infrastructure."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from cw_tool.application.dataset.validate import VerifiedExample
from cw_tool.domain.dataset import Scenario


class ScenarioSource(Protocol):
    def load_all(self) -> list[Scenario]: ...


class ExampleSink(Protocol):
    def write(self, examples: Sequence[VerifiedExample]) -> None: ...
