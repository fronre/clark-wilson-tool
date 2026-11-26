"""Every mutation is checked against the REAL verifier: the rules it claims to break
must be exactly the rules the verifier reports - no more, no less."""

from dataclasses import replace

import pytest

from cw_tool.application.dataset.mutations import (
    CertifierExecutes,
    CompositeMutation,
    DropAuditLog,
    GrantUnusedCdi,
    Mutation,
    OrphanWriterTp,
    RemoveAuditLogging,
    RemoveIvpCoverage,
    SkipInputValidation,
    UndeclaredReference,
    ViolateSeparationOfDuty,
    default_mutations,
)
from cw_tool.application.verify_model import VerifyModelUseCase
from cw_tool.domain.model import (
    AccessTriple,
    ClarkWilsonModel,
    SeparationOfDuty,
    TransformationProcedure,
)
from cw_tool.domain.rules import default_rules
from tests.builders import fs, rich_bank_model

pytestmark = pytest.mark.unit

VERIFIER = VerifyModelUseCase(default_rules())
ALL = default_mutations()


def reported_rules(model: ClarkWilsonModel) -> frozenset[str]:
    return frozenset(v.rule_id for v in VERIFIER.execute(model).violations)


def apply(mutation: Mutation, model: ClarkWilsonModel | None = None) -> ClarkWilsonModel:
    result = mutation.apply(model or rich_bank_model())
    assert result is not None
    return result.model


def test_baseline_is_clean() -> None:
    assert reported_rules(rich_bank_model()) == frozenset()


@pytest.mark.parametrize("mutation", ALL, ids=lambda m: m.mutation_id)
class TestEveryMutation:
    def test_implements_protocol(self, mutation: Mutation) -> None:
        assert isinstance(mutation, Mutation)
        assert mutation.expected_rules

    def test_breaks_exactly_the_expected_rules(self, mutation: Mutation) -> None:
        assert reported_rules(apply(mutation)) == mutation.expected_rules

    def test_produces_a_note(self, mutation: Mutation) -> None:
        result = mutation.apply(rich_bank_model())
        assert result is not None
        assert result.note.endswith(".")

    def test_is_deterministic(self, mutation: Mutation) -> None:
        assert mutation.apply(rich_bank_model()) == mutation.apply(rich_bank_model())

    def test_does_not_modify_the_input(self, mutation: Mutation) -> None:
        model = rich_bank_model()
        mutation.apply(model)
        assert model == rich_bank_model()

    def test_not_applicable_to_empty_model(self, mutation: Mutation) -> None:
        assert mutation.apply(ClarkWilsonModel()) is None


def test_default_mutation_ids_are_unique() -> None:
    ids = [m.mutation_id for m in ALL]
    assert len(ids) == len(set(ids)) == 12


class TestRemoveIvpCoverage:
    def test_removes_first_covered_cdi_alphabetically(self) -> None:
        model = apply(RemoveIvpCoverage())
        assert all("balance" not in i.checks for i in model.ivps)
        assert any("journal" in i.checks for i in model.ivps)


class TestGrantUnusedCdi:
    def test_widens_first_triple_with_unused_cdi(self) -> None:
        assert apply(GrantUnusedCdi()).triples[0].cdis == fs("balance", "journal", "loan_book")

    def test_skips_triples_with_unknown_tp(self) -> None:
        base = rich_bank_model()
        model = replace(base, triples=(AccessTriple("teller", "ghost"), *base.triples))
        result = GrantUnusedCdi().apply(model)
        assert result is not None
        assert result.model.triples[0] == AccessTriple("teller", "ghost")

    def test_none_when_every_tp_uses_every_cdi(self) -> None:
        model = ClarkWilsonModel(
            cdis=fs("a"),
            tps=(TransformationProcedure("t", writes=fs("a")),),
            triples=(AccessTriple("u", "t", fs("a")),),
        )
        assert GrantUnusedCdi().apply(model) is None


class TestViolateSeparationOfDuty:
    def test_gives_second_tp_to_holder_of_first(self) -> None:
        model = apply(ViolateSeparationOfDuty())
        assert AccessTriple("teller", "approve_withdrawal", fs("balance", "journal")) in (
            model.triples
        )

    def test_skips_conflicts_on_unknown_tps(self) -> None:
        base = rich_bank_model()
        model = replace(
            base,
            separation_of_duties=(
                SeparationOfDuty("post_deposit", "ghost"),
                *base.separation_of_duties,
            ),
        )
        assert ViolateSeparationOfDuty().apply(model) is not None

    def test_none_when_nobody_holds_first_tp(self) -> None:
        assert ViolateSeparationOfDuty().apply(replace(rich_bank_model(), triples=())) is None


class TestRemoveAuditLogging:
    def test_first_writer_stops_logging_and_triples_stay_consistent(self) -> None:
        model = apply(RemoveAuditLogging())
        tp = model.find_tp("post_deposit")
        assert tp is not None
        assert "journal" not in tp.writes
        assert model.triples[0].cdis == fs("balance")

    def test_keeps_triples_when_tp_still_reads_the_log(self) -> None:
        base = rich_bank_model()
        reader = replace(base.tps[0], reads=base.tps[0].reads | {"journal"})
        model = apply(RemoveAuditLogging(), replace(base, tps=(reader, *base.tps[1:])))
        assert model.triples[0].cdis == fs("balance", "journal")

    def test_none_without_audit_log(self) -> None:
        assert RemoveAuditLogging().apply(replace(rich_bank_model(), audit_log=None)) is None

    def test_none_when_no_tp_logs_other_changes(self) -> None:
        model = ClarkWilsonModel(
            cdis=fs("log"), tps=(TransformationProcedure("t", writes=fs("log")),), audit_log="log"
        )
        assert RemoveAuditLogging().apply(model) is None


class TestDropAuditLog:
    def test_none_for_read_only_model(self) -> None:
        model = ClarkWilsonModel(
            cdis=fs("a"), tps=(TransformationProcedure("r", reads=fs("a")),), audit_log="a"
        )
        assert DropAuditLog().apply(model) is None


class TestSkipInputValidation:
    def test_disables_validation(self) -> None:
        tp = apply(SkipInputValidation()).find_tp("post_deposit")
        assert tp is not None
        assert tp.validates_input is False


class TestOrphanWriterTp:
    def test_removes_every_triple_of_first_writer(self) -> None:
        assert all(t.tp != "post_deposit" for t in apply(OrphanWriterTp()).triples)


class TestCertifierExecutes:
    def test_grants_first_tp_to_certifier(self) -> None:
        assert apply(CertifierExecutes()).triples[-1] == AccessTriple(
            "auditor", "post_deposit", fs("balance", "journal")
        )

    def test_ignores_certifiers_not_declared_as_users(self) -> None:
        model = replace(rich_bank_model(), certifiers=fs("outsider"))
        assert CertifierExecutes().apply(model) is None


class TestUndeclaredReference:
    def test_adds_undeclared_write(self) -> None:
        assert "undeclared_post_deposit_cache" in apply(UndeclaredReference()).tps[0].writes


class TestCompositeMutation:
    def test_requires_two_parts(self) -> None:
        with pytest.raises(ValueError):
            CompositeMutation([DropAuditLog()])

    def test_id_and_rules_are_combined(self) -> None:
        composite = CompositeMutation([DropAuditLog(), SkipInputValidation()])
        assert composite.mutation_id == "drop_audit_log+skip_input_validation"
        assert composite.expected_rules == fs("C4", "C5")

    def test_notes_are_joined(self) -> None:
        result = CompositeMutation([DropAuditLog(), SkipInputValidation()]).apply(rich_bank_model())
        assert result is not None
        assert "audit log" in result.note and "without validating" in result.note

    def test_none_if_a_later_part_is_not_applicable(self) -> None:
        model = replace(rich_bank_model(), udis=frozenset())
        assert CompositeMutation([DropAuditLog(), SkipInputValidation()]).apply(model) is None
