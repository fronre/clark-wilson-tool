"""Certification rules C1-C5 of the Clark-Wilson model."""

from __future__ import annotations

from cw_tool.domain.model import ClarkWilsonModel
from cw_tool.domain.violation import Violation


class IvpCoverageRule:
    """C1: every CDI must be checked by at least one IVP."""

    rule_id = "C1"
    description = "Every CDI must be verified by at least one IVP."

    def check(self, model: ClarkWilsonModel) -> list[Violation]:
        covered = frozenset().union(*(ivp.checks for ivp in model.ivps))
        return [
            Violation(self.rule_id, f"CDI '{cdi}' is not checked by any IVP.", cdi)
            for cdi in sorted(model.cdis - covered)
        ]


class TripleCertificationRule:
    """C2: a triple may only grant a TP access to CDIs that the TP really manipulates."""

    rule_id = "C2"
    description = "Access triples must only list CDIs that the TP reads or writes."

    def check(self, model: ClarkWilsonModel) -> list[Violation]:
        violations: list[Violation] = []
        for triple in model.triples:
            tp = model.find_tp(triple.tp)
            if tp is None:
                continue  # reported by ReferentialIntegrityRule
            for cdi in sorted(triple.cdis - tp.touches):
                violations.append(
                    Violation(
                        self.rule_id,
                        f"Triple ({triple.user}, {tp.name}) grants CDI '{cdi}' "
                        f"which TP '{tp.name}' never reads or writes.",
                        tp.name,
                    )
                )
        return violations


class SeparationOfDutyRule:
    """C3: no single user may be authorized for two conflicting TPs."""

    rule_id = "C3"
    description = "Separation of duty: one user cannot run two conflicting TPs."

    def check(self, model: ClarkWilsonModel) -> list[Violation]:
        violations: list[Violation] = []
        for user in sorted(model.users):
            allowed = model.tps_authorized_for(user)
            for sod in model.separation_of_duties:
                if sod.first_tp in allowed and sod.second_tp in allowed:
                    violations.append(
                        Violation(
                            self.rule_id,
                            f"User '{user}' can run both '{sod.first_tp}' and "
                            f"'{sod.second_tp}', violating separation of duty.",
                            user,
                        )
                    )
        return violations


class AuditLogRule:
    """C4: every TP that modifies a CDI must append to the audit log."""

    rule_id = "C4"
    description = "TPs that write CDIs must write to the audit log."

    def check(self, model: ClarkWilsonModel) -> list[Violation]:
        writers = [tp for tp in model.tps if tp.writes & model.cdis]
        if not writers:
            return []
        if model.audit_log is None:
            return [
                Violation(
                    self.rule_id,
                    "The model modifies CDIs but declares no audit log.",
                    "audit_log",
                )
            ]
        return [
            Violation(
                self.rule_id,
                f"TP '{tp.name}' writes CDIs but does not log to '{model.audit_log}'.",
                tp.name,
            )
            for tp in writers
            if model.audit_log not in tp.writes
        ]


class UdiValidationRule:
    """C5: a TP consuming a UDI must validate it before producing CDIs."""

    rule_id = "C5"
    description = "TPs that take UDIs as input must validate them."

    def check(self, model: ClarkWilsonModel) -> list[Violation]:
        return [
            Violation(
                self.rule_id,
                f"TP '{tp.name}' reads untrusted input "
                f"{sorted(tp.reads & model.udis)} without validating it.",
                tp.name,
            )
            for tp in model.tps
            if tp.reads & model.udis and not tp.validates_input
        ]
