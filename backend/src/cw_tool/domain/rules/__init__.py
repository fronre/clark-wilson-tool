from cw_tool.domain.rules.base import IntegrityRule
from cw_tool.domain.rules.certification import (
    AuditLogRule,
    IvpCoverageRule,
    SeparationOfDutyRule,
    TripleCertificationRule,
    UdiValidationRule,
)
from cw_tool.domain.rules.enforcement import AuthorizedTpRule, CertifierSeparationRule
from cw_tool.domain.rules.references import ReferentialIntegrityRule


def default_rules() -> tuple[IntegrityRule, ...]:
    """Factory returning the full Clark-Wilson rule set, in reporting order."""
    return (
        ReferentialIntegrityRule(),
        IvpCoverageRule(),
        TripleCertificationRule(),
        SeparationOfDutyRule(),
        AuditLogRule(),
        UdiValidationRule(),
        AuthorizedTpRule(),
        CertifierSeparationRule(),
    )


__all__ = [
    "AuditLogRule",
    "AuthorizedTpRule",
    "CertifierSeparationRule",
    "IntegrityRule",
    "IvpCoverageRule",
    "ReferentialIntegrityRule",
    "SeparationOfDutyRule",
    "TripleCertificationRule",
    "UdiValidationRule",
    "default_rules",
]
