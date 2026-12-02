"""Policy for source-backed status observations of named execution branches."""

from __future__ import annotations

import re
from dataclasses import dataclass
from hashlib import sha256

from memorii.core.memory_evolution.execution import WorkStateStatus
from memorii.core.semantic_ingestion.contracts import (
    AcceptedActionTransitionReference,
    ActionProposalCatalog,
    ActionProposalRoleContract,
    ActionProposalStateContract,
    ActionTransitionApplicabilityKey,
    BootstrapNativePlanningConstructionAuthorityV3,
    BootstrapProposalActionStateV3,
    BootstrapSemanticProposalRequestV3,
    ProviderActionState,
    ProviderSemanticProposal,
    RequiredOutcomeScopeSet,
    contract_digest,
)
from memorii.domain.enums import SourceModality

BRANCH_STATE_PREDICATE = "execution_branch_state"
_BRANCH_KIND = "named_task_branch"
_UNALLOCATED_BRANCH = "unallocated"
_PREVIOUS = {
    WorkStateStatus.STARTED: None,
    WorkStateStatus.IN_PROGRESS: WorkStateStatus.STARTED,
    WorkStateStatus.BLOCKED: WorkStateStatus.STARTED,
}
_BRANCH_STATE = re.compile(
    r"(?:(?P<declaration>[A-Z][A-Za-z0-9]*(?: [A-Za-z0-9]+){0,15}) is a task\. )?"
    r"(?P<branch>[A-Z][A-Za-z0-9]*(?: [A-Za-z0-9]+){0,15}) status is "
    r"(?P<state>started|in_progress|blocked)\."
)
BRANCH_ACTION_POLICY_FINGERPRINT = contract_digest(
    b"memorii.semantic-ingestion.named-task-branch-policy.v1",
    {
        "branch_kind": _BRANCH_KIND,
        "pattern": _BRANCH_STATE.pattern,
        "previous": tuple(
            (state.value, _UNALLOCATED_BRANCH if previous is None else previous.value)
            for state, previous in _PREVIOUS.items()
        ),
        "source_authority": "authenticated_participant",
        "requires_authenticated_interval": True,
        "role_bindings": (),
    },
)


@dataclass(frozen=True)
class ScopedActionCoordinates:
    branch_id: str
    action_id: str

    def revision_id(self, state: WorkStateStatus) -> str:
        return contract_digest(
            b"memorii.execution.named-task-branch.revision.v1",
            (self.action_id, state.value),
        )


def branch_action_catalog(capability: str) -> ActionProposalCatalog:
    """Offer the closed states. Actor mentions are optional in source text."""
    return ActionProposalCatalog.create(
        vocabulary_namespace="memorii.named_task_branch",
        proposal_capability_fingerprint=capability,
        roles=(ActionProposalRoleContract(
            role_id="actor", endpoint_kind="actor", description="Optional action actor",
            grounding_requirement="verbatim_source_mention",
        ),),
        states=tuple(
            ActionProposalStateContract(
                state_id=state.value, description=state.value.replace("_", " "),
                allowed_role_ids=("actor",), required_state_anchor=True,
            )
            for state in sorted(_PREVIOUS)
        ),
        catalog_schema_fingerprint="0fb700ec5d56481e582f70d89a66627708cd95ad2393e9df78559e0f1f0b16fe",
    )


def _matched_assertion(text: str):
    match = _BRANCH_STATE.fullmatch(text)
    if match is None:
        return None
    declaration = match["declaration"]
    if (match["state"] == "started") != (declaration is not None):
        return None
    if declaration is not None and declaration != match["branch"]:
        return None
    return match


def propose_named_branch_state(request: BootstrapSemanticProposalRequestV3) -> ProviderSemanticProposal | None:
    """Recognize an exact direct branch assertion under the installed action catalog."""
    segment = request.segment
    if (
        segment.segment_governance.modality is not SourceModality.ASSERTION
        or request.action_proposal_catalog != branch_action_catalog(request.proposal_capability_fingerprint)
    ):
        return None
    match = _matched_assertion(segment.segment_text)
    if match is None:
        return None
    route = segment.bootstrap_projection.bootstrap_route
    if not (route.unicode_scalar_start <= match.start("state") and match.end("state") <= route.unicode_scalar_end):
        return ProviderSemanticProposal(abstained=True)
    # Initial statements name the branch twice. The actual transition clause
    # has one exact occurrence and supplies all local action proof coordinates.
    branch, state = match["branch"], match["state"]
    claim = f"{branch} status is {state}."
    return ProviderSemanticProposal(action_states=(ProviderActionState(
        local_id="branch-state", logical_action_local_id="branch-action",
        action_anchor_quote=branch, role_bindings=(), state_id=state,
        state_anchor_quote=state, execution_branch_local_id="branch",
        execution_branch_anchor_quote=branch, assertion_quote=claim,
    ),), abstained=False)


def scoped_action_coordinates(
    member: BootstrapProposalActionStateV3,
    scopes: RequiredOutcomeScopeSet,
) -> ScopedActionCoordinates | None:
    """Derive a cross-delivery identity from retained scope and exact branch text."""
    tasks = {scope.task_id for scope in scopes.scopes if scope.task_id is not None}
    if len(tasks) != 1 or member.execution_branch is None:
        return None
    branch = contract_digest(
        b"memorii.execution.named-task-branch.v1",
        (scopes.tenant_partition_id, scopes.required_scope_set_digest,
         member.execution_branch.span.projection_span.substring_digest),
    )
    return ScopedActionCoordinates(
        branch_id=branch,
        action_id=contract_digest(b"memorii.execution.named-task-branch.action.v1", branch),
    )


def scoped_action_transition(
    member: BootstrapProposalActionStateV3,
    scopes: RequiredOutcomeScopeSet,
) -> AcceptedActionTransitionReference | None:
    """Select one policy rule from retained evidence before snapshot validation."""
    state = _branch_state(member)
    coordinates = scoped_action_coordinates(member, scopes)
    if state is None or coordinates is None:
        return None
    predecessor = _PREVIOUS[state]
    key = {
        "from_state_id": _UNALLOCATED_BRANCH if predecessor is None else predecessor.value,
        "to_state_id": state.value,
        "execution_branch_kind": _BRANCH_KIND,
    }
    return AcceptedActionTransitionReference(
        transition_rule_id=f"named-task-branch:{state.value}",
        applicability_key=ActionTransitionApplicabilityKey(
            from_state_id=key["from_state_id"], to_state_id=state.value, execution_branch_kind=_BRANCH_KIND,
            applicability_key_digest=contract_digest(
                b"memorii.semantic-ingestion.action-transition-applicability.v1", key,
            ),
        ),
        action_policy_fingerprint=BRANCH_ACTION_POLICY_FINGERPRINT,
        resolution_evidence_digest=contract_digest(
            b"memorii.execution.named-task-branch.transition-evidence.v1",
            (coordinates.branch_id, member.action_state_digest, scopes.required_scope_set_digest,
             None if predecessor is None else coordinates.revision_id(predecessor)),
        ),
    )


def _branch_state(member: BootstrapProposalActionStateV3) -> WorkStateStatus | None:
    branch = member.execution_branch
    if (
        branch is None or branch.span != member.action_anchor.span
        or member.role_bindings or member.temporal_qualifiers
        or member.state_id not in _PREVIOUS
    ):
        return None
    # The normalized operation references the one status sentence. The source
    # owner validates its enclosing declaration separately before sealing.
    state = WorkStateStatus(member.state_id)
    quote = f"{branch.quote} status is {state.value}."
    if member.assertion.quote != quote or member.state_anchor.quote != state.value:
        return None
    start = member.assertion.span.projection_span.start
    anchor = branch.span.projection_span
    if anchor.start != start or anchor.end != start + len(branch.quote):
        return None
    state_start = start + len(branch.quote) + len(" status is ")
    state_span = member.state_anchor.span.projection_span
    if state_span.start != state_start or state_span.end != state_start + len(state.value):
        return None
    if anchor.substring_digest != sha256(branch.quote.encode("utf-8")).hexdigest():
        return None
    return state


def authorize_branch_source(
    member: BootstrapProposalActionStateV3, source_text: str, scopes: RequiredOutcomeScopeSet,
) -> AcceptedActionTransitionReference | None:
    """Bind the original full assertion to the transition's exact source span."""
    match = _matched_assertion(source_text)
    if match is None or member.execution_branch is None:
        return None
    if match["branch"] != member.execution_branch.quote or match["state"] != member.state_id:
        return None
    if member.assertion.span.projection_span.start != match.start("branch"):
        return None
    return scoped_action_transition(member, scopes)


def verify_scoped_action_transition(
    authority: BootstrapNativePlanningConstructionAuthorityV3, member: BootstrapProposalActionStateV3,
) -> tuple[ScopedActionCoordinates, WorkStateStatus] | None:
    """Recheck retained action authority without using provider-local identifiers."""
    if authority.action_policy_fingerprint != BRANCH_ACTION_POLICY_FINGERPRINT:
        return None
    if authority.source_authority_evidence.authority.authority_class != "authenticated_participant":
        return None
    scopes = authority.segment_governance.governance_carrier_artifact.required_outcome_scopes
    coordinates = scoped_action_coordinates(member, scopes)
    transition = scoped_action_transition(member, scopes)
    if coordinates is None or transition is None or authority.action_transition != transition:
        return None
    return coordinates, WorkStateStatus(member.state_id)


def required_action_predecessor(state: WorkStateStatus) -> WorkStateStatus | None:
    return _PREVIOUS[state]


def action_policy_states() -> tuple[WorkStateStatus, ...]:
    return tuple(_PREVIOUS)
