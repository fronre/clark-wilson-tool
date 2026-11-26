"""Strict JSON <-> domain codec (plain dicts, no framework).

Decoding rejects unknown keys and wrong types so a typo in a hand-written
scenario never silently produces a different model.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from cw_tool.domain.dataset import Scenario
from cw_tool.domain.model import (
    AccessTriple,
    ClarkWilsonModel,
    IntegrityVerificationProcedure,
    SeparationOfDuty,
    TransformationProcedure,
)

JsonDict = dict[str, Any]
_ID = re.compile(r"^[a-z0-9]+(_[a-z0-9]+)*$")

MODEL_KEYS = frozenset(
    {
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
)


class FormatError(ValueError):
    pass


def _obj(data: object, allowed: frozenset[str], where: str) -> Mapping[str, object]:
    if not isinstance(data, dict):
        raise FormatError(f"{where} must be an object.")
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise FormatError(f"{where} has unknown keys {unknown}.")
    return data


def _name(data: Mapping[str, object], key: str, where: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise FormatError(f"{where}.{key} must be a non-empty string.")
    return value


def _names(data: Mapping[str, object], key: str, where: str) -> frozenset[str]:
    value = data.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise FormatError(f"{where}.{key} must be a list of non-empty strings.")
    return frozenset(value)


def _list(data: Mapping[str, object], key: str, where: str) -> list[object]:
    value = data.get(key, [])
    if not isinstance(value, list):
        raise FormatError(f"{where}.{key} must be a list.")
    return value


def model_from_dict(data: object, where: str = "model") -> ClarkWilsonModel:
    d = _obj(data, MODEL_KEYS, where)
    audit_log = d.get("audit_log")
    if audit_log is not None and (not isinstance(audit_log, str) or not audit_log):
        raise FormatError(f"{where}.audit_log must be a non-empty string or null.")

    tps = []
    for i, raw in enumerate(_list(d, "tps", where)):
        w = f"{where}.tps[{i}]"
        tp = _obj(raw, frozenset({"name", "reads", "writes", "validates_input"}), w)
        validates = tp.get("validates_input", False)
        if not isinstance(validates, bool):
            raise FormatError(f"{w}.validates_input must be a boolean.")
        tps.append(
            TransformationProcedure(
                _name(tp, "name", w), _names(tp, "reads", w), _names(tp, "writes", w), validates
            )
        )

    ivps = []
    for i, raw in enumerate(_list(d, "ivps", where)):
        w = f"{where}.ivps[{i}]"
        ivp = _obj(raw, frozenset({"name", "checks"}), w)
        ivps.append(IntegrityVerificationProcedure(_name(ivp, "name", w), _names(ivp, "checks", w)))

    triples = []
    for i, raw in enumerate(_list(d, "triples", where)):
        w = f"{where}.triples[{i}]"
        t = _obj(raw, frozenset({"user", "tp", "cdis"}), w)
        triples.append(AccessTriple(_name(t, "user", w), _name(t, "tp", w), _names(t, "cdis", w)))

    sods = []
    for i, raw in enumerate(_list(d, "separation_of_duties", where)):
        w = f"{where}.separation_of_duties[{i}]"
        s = _obj(raw, frozenset({"first_tp", "second_tp"}), w)
        sods.append(SeparationOfDuty(_name(s, "first_tp", w), _name(s, "second_tp", w)))

    return ClarkWilsonModel(
        users=_names(d, "users", where),
        certifiers=_names(d, "certifiers", where),
        cdis=_names(d, "cdis", where),
        udis=_names(d, "udis", where),
        tps=tuple(tps),
        ivps=tuple(ivps),
        triples=tuple(triples),
        separation_of_duties=tuple(sods),
        audit_log=audit_log,
    )


def model_to_dict(model: ClarkWilsonModel) -> JsonDict:
    """Deterministic output: sets become sorted lists."""
    return {
        "users": sorted(model.users),
        "certifiers": sorted(model.certifiers),
        "cdis": sorted(model.cdis),
        "udis": sorted(model.udis),
        "tps": [
            {
                "name": tp.name,
                "reads": sorted(tp.reads),
                "writes": sorted(tp.writes),
                "validates_input": tp.validates_input,
            }
            for tp in model.tps
        ],
        "ivps": [{"name": i.name, "checks": sorted(i.checks)} for i in model.ivps],
        "triples": [{"user": t.user, "tp": t.tp, "cdis": sorted(t.cdis)} for t in model.triples],
        "separation_of_duties": [
            {"first_tp": s.first_tp, "second_tp": s.second_tp} for s in model.separation_of_duties
        ],
        "audit_log": model.audit_log,
    }


def scenario_from_dict(data: object, where: str = "scenario") -> Scenario:
    d = _obj(data, frozenset({"id", "domain", "title", "description", "model"}), where)
    scenario_id = _name(d, "id", where)
    if not _ID.match(scenario_id):
        raise FormatError(f"{where}.id '{scenario_id}' must be snake_case.")
    return Scenario(
        id=scenario_id,
        domain=_name(d, "domain", where),
        title=_name(d, "title", where),
        description=_name(d, "description", where),
        model=model_from_dict(d.get("model"), f"{where}.model"),
    )
