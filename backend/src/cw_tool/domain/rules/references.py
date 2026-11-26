from __future__ import annotations

from collections.abc import Iterator

from cw_tool.domain.model import ClarkWilsonModel
from cw_tool.domain.violation import Violation


class ReferentialIntegrityRule:
    """Every name used in the model must be declared (structural sanity check)."""

    rule_id = "REF"
    description = "All referenced users, TPs and data items must be declared."

    def check(self, model: ClarkWilsonModel) -> list[Violation]:
        return list(self._violations(model))

    def _violations(self, model: ClarkWilsonModel) -> Iterator[Violation]:
        for tp in model.tps:
            for item in sorted(tp.touches - model.data_items):
                yield self._undeclared(f"TP '{tp.name}'", "data item", item)
        for ivp in model.ivps:
            for item in sorted(ivp.checks - model.cdis):
                yield self._undeclared(f"IVP '{ivp.name}'", "CDI", item)
        for triple in model.triples:
            subject = f"triple ({triple.user}, {triple.tp})"
            if triple.user not in model.users:
                yield self._undeclared(subject, "user", triple.user)
            if triple.tp not in model.tp_names:
                yield self._undeclared(subject, "TP", triple.tp)
            for cdi in sorted(triple.cdis - model.cdis):
                yield self._undeclared(subject, "CDI", cdi)
        for sod in model.separation_of_duties:
            for tp_name in (sod.first_tp, sod.second_tp):
                if tp_name not in model.tp_names:
                    yield self._undeclared("separation of duty", "TP", tp_name)
        if model.audit_log is not None and model.audit_log not in model.cdis:
            yield self._undeclared("audit log", "CDI", model.audit_log)

    def _undeclared(self, where: str, kind: str, name: str) -> Violation:
        return Violation(self.rule_id, f"{where} references undeclared {kind} '{name}'.", name)
