"""Identify V3 proposal members without changing historical wire ordering."""

from memorii.core.semantic_ingestion.contracts import BootstrapProposalOperationMemberV3


def bootstrap_v3_operation_member_digest(member: BootstrapProposalOperationMemberV3) -> str:
    """Identify the member by its declared content address."""
    return getattr(member, type(member)._digest_field)


def bootstrap_v3_legacy_member_ordering_digest(member: BootstrapProposalOperationMemberV3) -> str:
    """Retain the V3 ordering key; it may identify an endpoint, not the operation."""
    return next(getattr(member, name) for name in type(member).model_fields
                if name.endswith("_digest") and name not in {"logical_action_digest", "execution_branch_digest"})
