"""Test Data Builder pattern: start from a fully compliant bank model and tweak it.

Each test changes only what it is about, which keeps tests short and readable.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from cw_tool.domain.model import (
    AccessTriple,
    ClarkWilsonModel,
    IntegrityVerificationProcedure,
    SeparationOfDuty,
    TransformationProcedure,
)


def fs(*items: str) -> frozenset[str]:
    return frozenset(items)


def compliant_bank_model() -> ClarkWilsonModel:
    return ClarkWilsonModel(
        users=fs("clerk", "manager", "auditor"),
        certifiers=fs("auditor"),
        cdis=fs("balance", "ledger"),
        udis=fs("deposit_form"),
        tps=(
            TransformationProcedure(
                "post_deposit",
                reads=fs("deposit_form"),
                writes=fs("balance", "ledger"),
                validates_input=True,
            ),
            TransformationProcedure(
                "approve_transfer", reads=fs("balance"), writes=fs("balance", "ledger")
            ),
        ),
        ivps=(IntegrityVerificationProcedure("reconcile", checks=fs("balance", "ledger")),),
        triples=(
            AccessTriple("clerk", "post_deposit", fs("balance", "ledger")),
            AccessTriple("manager", "approve_transfer", fs("balance", "ledger")),
        ),
        separation_of_duties=(SeparationOfDuty("post_deposit", "approve_transfer"),),
        audit_log="ledger",
    )


def bank_model(**changes: Any) -> ClarkWilsonModel:
    return replace(compliant_bank_model(), **changes)


def rich_bank_model() -> ClarkWilsonModel:
    """Compliant model offering a target for every mutation operator."""
    return ClarkWilsonModel(
        users=fs("teller", "supervisor", "manager", "auditor"),
        certifiers=fs("auditor"),
        cdis=fs("balance", "loan_book", "journal"),
        udis=fs("deposit_slip"),
        tps=(
            TransformationProcedure(
                "post_deposit",
                reads=fs("deposit_slip"),
                writes=fs("balance", "journal"),
                validates_input=True,
            ),
            TransformationProcedure(
                "approve_withdrawal", reads=fs("balance"), writes=fs("balance", "journal")
            ),
            TransformationProcedure(
                "grant_loan", reads=fs("balance"), writes=fs("loan_book", "journal")
            ),
        ),
        ivps=(
            IntegrityVerificationProcedure("reconcile", checks=fs("balance", "journal")),
            IntegrityVerificationProcedure("review_loans", checks=fs("loan_book")),
        ),
        triples=(
            AccessTriple("teller", "post_deposit", fs("balance", "journal")),
            AccessTriple("supervisor", "approve_withdrawal", fs("balance", "journal")),
            AccessTriple("manager", "grant_loan", fs("loan_book", "journal")),
        ),
        separation_of_duties=(SeparationOfDuty("post_deposit", "approve_withdrawal"),),
        audit_log="journal",
    )
