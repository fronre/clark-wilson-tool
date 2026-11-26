"""Mutation operators: inject exactly one known Clark-Wilson flaw into a compliant model.

Patterns:
- Strategy: every operator implements the `Mutation` protocol.
- Composite: `CompositeMutation` chains operators to build multi-flaw examples.

Each operator is deterministic (always picks the first eligible element in a stable
order) and returns None when the model offers nothing to mutate.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Protocol, runtime_checkable

from cw_tool.domain.model import AccessTriple, ClarkWilsonModel


@dataclass(frozen=True, slots=True)
class MutationResult:
    model: ClarkWilsonModel
    note: str  # natural-language sentence describing the injected flaw


@runtime_checkable
class Mutation(Protocol):
    @property
    def mutation_id(self) -> str: ...

    @property
    def expected_rules(self) -> frozenset[str]: ...

    def apply(self, model: ClarkWilsonModel) -> MutationResult | None: ...


class RemoveIvpCoverage:
    """Breaks C1: the first covered CDI is no longer checked by any IVP."""

    mutation_id = "remove_ivp_coverage"
    expected_rules = frozenset({"C1"})

    def apply(self, model: ClarkWilsonModel) -> MutationResult | None:
        covered = sorted(c for c in model.cdis if any(c in i.checks for i in model.ivps))
        if not covered:
            return None
        cdi = covered[0]
        ivps = tuple(replace(i, checks=i.checks - {cdi}) for i in model.ivps)
        return MutationResult(
            replace(model, ivps=ivps),
            f"No integrity verification procedure checks '{cdi}' anymore.",
        )


class GrantUnusedCdi:
    """Breaks C2: a triple grants a CDI its TP never reads or writes."""

    mutation_id = "grant_unused_cdi"
    expected_rules = frozenset({"C2"})

    def apply(self, model: ClarkWilsonModel) -> MutationResult | None:
        for index, triple in enumerate(model.triples):
            tp = model.find_tp(triple.tp)
            if tp is None:
                continue
            unused = sorted(model.cdis - tp.touches - triple.cdis)
            if unused:
                widened = replace(triple, cdis=triple.cdis | {unused[0]})
                triples = (*model.triples[:index], widened, *model.triples[index + 1 :])
                return MutationResult(
                    replace(model, triples=triples),
                    f"User '{triple.user}' is also granted '{unused[0]}' through "
                    f"'{tp.name}', although that procedure never uses it.",
                )
        return None


class ViolateSeparationOfDuty:
    """Breaks C3: a user holding the first TP of a conflict also gets the second."""

    mutation_id = "violate_separation_of_duty"
    expected_rules = frozenset({"C3"})

    def apply(self, model: ClarkWilsonModel) -> MutationResult | None:
        for sod in model.separation_of_duties:
            second = model.find_tp(sod.second_tp)
            if second is None:
                continue
            for user in sorted(model.users - model.certifiers):
                allowed = model.tps_authorized_for(user)
                if sod.first_tp in allowed and second.name not in allowed:
                    triple = AccessTriple(user, second.name, second.touches & model.cdis)
                    return MutationResult(
                        replace(model, triples=(*model.triples, triple)),
                        f"User '{user}' is now also allowed to run '{second.name}'.",
                    )
        return None


class RemoveAuditLogging:
    """Breaks C4: one CDI-writing TP stops appending to the audit log."""

    mutation_id = "remove_audit_logging"
    expected_rules = frozenset({"C4"})

    def apply(self, model: ClarkWilsonModel) -> MutationResult | None:
        log = model.audit_log
        if log is None:
            return None
        for tp in model.tps:
            if log in tp.writes and (tp.writes & model.cdis) - {log}:
                silent = replace(tp, writes=tp.writes - {log})
                tps = tuple(silent if t is tp else t for t in model.tps)
                triples = model.triples
                if log not in silent.touches:  # keep triples consistent (C2)
                    triples = tuple(
                        replace(t, cdis=t.cdis - {log}) if t.tp == tp.name else t
                        for t in model.triples
                    )
                return MutationResult(
                    replace(model, tps=tps, triples=triples),
                    f"'{tp.name}' changes data without writing to the audit log '{log}'.",
                )
        return None


class DropAuditLog:
    """Breaks C4: the model no longer declares any audit log."""

    mutation_id = "drop_audit_log"
    expected_rules = frozenset({"C4"})

    def apply(self, model: ClarkWilsonModel) -> MutationResult | None:
        if model.audit_log is None or not any(tp.writes & model.cdis for tp in model.tps):
            return None
        return MutationResult(
            replace(model, audit_log=None),
            "The system does not designate any audit log.",
        )


class SkipInputValidation:
    """Breaks C5: a TP consuming untrusted input stops validating it."""

    mutation_id = "skip_input_validation"
    expected_rules = frozenset({"C5"})

    def apply(self, model: ClarkWilsonModel) -> MutationResult | None:
        for tp in model.tps:
            udis = sorted(tp.reads & model.udis)
            if udis and tp.validates_input:
                lax = replace(tp, validates_input=False)
                tps = tuple(lax if t is tp else t for t in model.tps)
                return MutationResult(
                    replace(model, tps=tps),
                    f"'{tp.name}' accepts '{udis[0]}' without validating it.",
                )
        return None


class OrphanWriterTp:
    """Breaks E1 (warning): a CDI-writing TP loses every access triple."""

    mutation_id = "orphan_writer_tp"
    expected_rules = frozenset({"E1"})

    def apply(self, model: ClarkWilsonModel) -> MutationResult | None:
        granted = {t.tp for t in model.triples}
        for tp in model.tps:
            if tp.writes & model.cdis and tp.name in granted:
                triples = tuple(t for t in model.triples if t.tp != tp.name)
                return MutationResult(
                    replace(model, triples=triples),
                    f"No user is authorized to run '{tp.name}' anymore.",
                )
        return None


class CertifierExecutes:
    """Breaks E4: a certifier is granted the right to execute a TP."""

    mutation_id = "certifier_executes"
    expected_rules = frozenset({"E4"})

    def apply(self, model: ClarkWilsonModel) -> MutationResult | None:
        executing = {t.user for t in model.triples}
        certifiers = sorted((model.certifiers & model.users) - executing)
        if not certifiers or not model.tps:
            return None
        certifier, tp = certifiers[0], model.tps[0]
        triple = AccessTriple(certifier, tp.name, tp.touches & model.cdis)
        return MutationResult(
            replace(model, triples=(*model.triples, triple)),
            f"Certifier '{certifier}' can now also run '{tp.name}'.",
        )


class UndeclaredReference:
    """Breaks REF: a TP writes to a data item that is never declared."""

    mutation_id = "undeclared_reference"
    expected_rules = frozenset({"REF"})

    def apply(self, model: ClarkWilsonModel) -> MutationResult | None:
        if not model.tps:
            return None
        tp = model.tps[0]
        ghost = f"undeclared_{tp.name}_cache"
        widened = replace(tp, writes=tp.writes | {ghost})
        return MutationResult(
            replace(model, tps=(widened, *model.tps[1:])),
            f"'{tp.name}' also writes '{ghost}', which is not declared anywhere.",
        )


class CompositeMutation:
    """Applies several mutations in sequence; fails if any part is not applicable."""

    def __init__(self, parts: Sequence[Mutation]) -> None:
        if len(parts) < 2:
            raise ValueError("A composite mutation needs at least two parts.")
        self._parts = tuple(parts)
        self.mutation_id = "+".join(p.mutation_id for p in self._parts)
        self.expected_rules = frozenset().union(*(p.expected_rules for p in self._parts))

    def apply(self, model: ClarkWilsonModel) -> MutationResult | None:
        notes: list[str] = []
        for part in self._parts:
            result = part.apply(model)
            if result is None:
                return None
            model = result.model
            notes.append(result.note)
        return MutationResult(model, " ".join(notes))


def default_mutations() -> tuple[Mutation, ...]:
    """Factory: 9 single-flaw operators + 3 multi-flaw composites."""
    return (
        UndeclaredReference(),
        RemoveIvpCoverage(),
        GrantUnusedCdi(),
        ViolateSeparationOfDuty(),
        RemoveAuditLogging(),
        DropAuditLog(),
        SkipInputValidation(),
        OrphanWriterTp(),
        CertifierExecutes(),
        CompositeMutation([RemoveIvpCoverage(), ViolateSeparationOfDuty()]),
        CompositeMutation([DropAuditLog(), SkipInputValidation()]),
        CompositeMutation([GrantUnusedCdi(), CertifierExecutes()]),
    )
