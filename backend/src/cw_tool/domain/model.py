"""Immutable value objects describing a system modeled with Clark-Wilson.

Vocabulary (Clark & Wilson, 1987):
- CDI  Constrained Data Item   - data whose integrity must be preserved.
- UDI  Unconstrained Data Item - untrusted input (forms, sensors, ...).
- TP   Transformation Procedure - the only certified way to change CDIs.
- IVP  Integrity Verification Procedure - checks CDIs are in a valid state.
- Access triple (user, TP, {CDIs}) - who may run which TP on which CDIs.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class TransformationProcedure:
    name: str
    reads: frozenset[str] = field(default_factory=frozenset)
    writes: frozenset[str] = field(default_factory=frozenset)
    validates_input: bool = False

    @property
    def touches(self) -> frozenset[str]:
        return self.reads | self.writes


@dataclass(frozen=True, slots=True)
class IntegrityVerificationProcedure:
    name: str
    checks: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True, slots=True)
class AccessTriple:
    user: str
    tp: str
    cdis: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True, slots=True)
class SeparationOfDuty:
    """Two TPs that must never be executable by the same user."""

    first_tp: str
    second_tp: str


@dataclass(frozen=True, slots=True)
class ClarkWilsonModel:
    users: frozenset[str] = field(default_factory=frozenset)
    certifiers: frozenset[str] = field(default_factory=frozenset)
    cdis: frozenset[str] = field(default_factory=frozenset)
    udis: frozenset[str] = field(default_factory=frozenset)
    tps: tuple[TransformationProcedure, ...] = ()
    ivps: tuple[IntegrityVerificationProcedure, ...] = ()
    triples: tuple[AccessTriple, ...] = ()
    separation_of_duties: tuple[SeparationOfDuty, ...] = ()
    audit_log: str | None = None

    @property
    def data_items(self) -> frozenset[str]:
        return self.cdis | self.udis

    @property
    def tp_names(self) -> frozenset[str]:
        return frozenset(tp.name for tp in self.tps)

    def find_tp(self, name: str) -> TransformationProcedure | None:
        return next((tp for tp in self.tps if tp.name == name), None)

    def tps_authorized_for(self, user: str) -> frozenset[str]:
        return frozenset(t.tp for t in self.triples if t.user == user)
