"""Strategy interface shared by every Clark-Wilson rule.

Each rule is a small, single-responsibility class. New rules are added by
writing a new class - existing ones never change (Open/Closed principle).
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from cw_tool.domain.model import ClarkWilsonModel
from cw_tool.domain.violation import Violation


@runtime_checkable
class IntegrityRule(Protocol):
    @property
    def rule_id(self) -> str: ...

    @property
    def description(self) -> str: ...

    def check(self, model: ClarkWilsonModel) -> list[Violation]: ...
