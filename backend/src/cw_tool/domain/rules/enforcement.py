"""Enforcement rules (E1-E4) of the Clark-Wilson model."""

from __future__ import annotations

from cw_tool.domain.model import ClarkWilsonModel
from cw_tool.domain.violation import Severity, Violation


class AuthorizedTpRule:
    """E1/E2: a TP that changes CDIs must be reachable through an access triple."""

    rule_id = "E1"
    description = "Every TP that writes CDIs must be granted by at least one access triple."

    def check(self, model: ClarkWilsonModel) -> list[Violation]:
        granted = frozenset(t.tp for t in model.triples)
        return [
            Violation(
                self.rule_id,
                f"TP '{tp.name}' writes CDIs but no user is authorized to run it.",
                tp.name,
                Severity.WARNING,
            )
            for tp in model.tps
            if tp.writes & model.cdis and tp.name not in granted
        ]


class CertifierSeparationRule:
    """E4: whoever certifies TPs/triples must not be able to execute them."""

    rule_id = "E4"
    description = "Certifiers must not appear as executing users in access triples."

    def check(self, model: ClarkWilsonModel) -> list[Violation]:
        executing = frozenset(t.user for t in model.triples)
        return [
            Violation(
                self.rule_id,
                f"Certifier '{user}' is also authorized to execute TPs.",
                user,
            )
            for user in sorted(model.certifiers & executing)
        ]
