import dataclasses

import pytest

from cw_tool.domain.model import (
    AccessTriple,
    ClarkWilsonModel,
    IntegrityVerificationProcedure,
    TransformationProcedure,
)
from cw_tool.domain.violation import Severity, Violation
from tests.builders import compliant_bank_model, fs

pytestmark = pytest.mark.unit


class TestTransformationProcedure:
    def test_touches_is_union_of_reads_and_writes(self) -> None:
        tp = TransformationProcedure("t", reads=fs("a", "b"), writes=fs("b", "c"))
        assert tp.touches == fs("a", "b", "c")

    def test_defaults_are_empty_and_not_validating(self) -> None:
        tp = TransformationProcedure("t")
        assert tp.reads == frozenset()
        assert tp.writes == frozenset()
        assert tp.validates_input is False

    def test_is_immutable(self) -> None:
        tp = TransformationProcedure("t")
        with pytest.raises(dataclasses.FrozenInstanceError):
            tp.name = "other"  # type: ignore[misc]

    def test_equal_when_same_values(self) -> None:
        assert TransformationProcedure("t", fs("a")) == TransformationProcedure("t", fs("a"))


class TestIvpAndTriple:
    def test_ivp_defaults_to_no_checks(self) -> None:
        assert IntegrityVerificationProcedure("i").checks == frozenset()

    def test_triple_defaults_to_no_cdis(self) -> None:
        assert AccessTriple("u", "t").cdis == frozenset()


class TestClarkWilsonModel:
    def test_empty_model_has_no_items(self) -> None:
        model = ClarkWilsonModel()
        assert model.data_items == frozenset()
        assert model.tp_names == frozenset()
        assert model.audit_log is None

    def test_data_items_is_union_of_cdis_and_udis(self) -> None:
        model = ClarkWilsonModel(cdis=fs("a"), udis=fs("b"))
        assert model.data_items == fs("a", "b")

    def test_tp_names(self) -> None:
        assert compliant_bank_model().tp_names == fs("post_deposit", "approve_transfer")

    def test_find_tp_returns_matching_tp(self) -> None:
        tp = compliant_bank_model().find_tp("post_deposit")
        assert tp is not None
        assert tp.name == "post_deposit"

    def test_find_tp_returns_none_when_missing(self) -> None:
        assert compliant_bank_model().find_tp("ghost") is None

    def test_tps_authorized_for_user(self) -> None:
        assert compliant_bank_model().tps_authorized_for("clerk") == fs("post_deposit")

    def test_tps_authorized_for_unknown_user_is_empty(self) -> None:
        assert compliant_bank_model().tps_authorized_for("nobody") == frozenset()


class TestViolation:
    def test_default_severity_is_error(self) -> None:
        assert Violation("C1", "msg", "x").severity is Severity.ERROR

    def test_severity_serializes_as_lowercase_string(self) -> None:
        assert Severity.WARNING == "warning"
        assert Severity.ERROR == "error"
