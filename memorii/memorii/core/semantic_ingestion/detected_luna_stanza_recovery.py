"""Per-route analyzer binding for the three-attempt Luna recovery controller."""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from memorii.core.semantic_ingestion.contracts import BootstrapSemanticProposalRequestV3, contract_digest
from memorii.core.semantic_ingestion.luna_project_assertion_transport import ProjectAssertionDispatchResult
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    LunaRecoveryDispatchProgressV2,
    LunaRecoveryDispatchProgressV3,
)
from memorii.core.semantic_ingestion.luna_stanza_recovery import (
    LunaDispatchJournal,
    LunaSingleDispatch,
    LunaStanzaProjectAssertionRecovery,
    LunaStanzaRecoveryResult,
    StanzaRecoveryCandidate,
)
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet


def detected_recovery_profile_digest(*, base: str, mention: str | None = None,
                                     nominal: str | None = None, syntax: str | None = None,
                                     literal_date: str | None = None, source_clause: str | None = None,
                                     event_fact: str | None = None, nominal_date: str | None = None) -> str:
    """Bind every selected proposal-affecting capability without changing legacy profiles."""
    for digest in (base, mention, nominal, syntax, literal_date, source_clause, event_fact, nominal_date):
        if digest is not None and (len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest)):
            raise ValueError("recovery selection digest is invalid")
    if syntax is not None and mention is None:
        raise ValueError("syntax recovery requires selected mentions")
    if nominal_date is not None:
        return contract_digest(b"memorii.semantic-ingestion.detected-selected-recovery-profile.v5",
                               (base, mention, nominal, syntax, literal_date, source_clause, event_fact, nominal_date))
    if event_fact is not None:
        return contract_digest(b"memorii.semantic-ingestion.detected-selected-recovery-profile.v4",
                               (base, mention, nominal, syntax, literal_date, source_clause, event_fact))
    if source_clause is not None:
        return contract_digest(b"memorii.semantic-ingestion.detected-selected-recovery-profile.v3",
                               (base, mention, nominal, syntax, literal_date, source_clause))
    if nominal is not None or syntax is not None or literal_date is not None:
        return contract_digest(b"memorii.semantic-ingestion.detected-selected-recovery-profile.v2",
                               (base, mention, nominal, syntax, literal_date))
    if mention is not None:
        return contract_digest(b"memorii.semantic-ingestion.detected-mention-recovery-profile.v1", (base, mention))
    return base


def classify_open_luna_dispatch(
    result: ProjectAssertionDispatchResult, *, qualification: Literal["qualified", "rejected", "unavailable"] | None = None,
) -> ProjectAssertionDispatchResult:
    """Retry only confirmed validation failures, never unknown or denied calls."""
    if result.retryable_validation_rejection:
        return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
    if result.outcome == "accepted":
        if qualification is None:
            raise ValueError("accepted open proposal requires a semantic qualification result")
        if qualification == "unavailable":
            return ProjectAssertionDispatchResult("unavailable", dispatched=True)
        if qualification == "rejected":
            return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
        if qualification != "qualified":
            raise ValueError("unknown open proposal qualification result")
    return result


class DetectedLunaStanzaRecovery:
    """Apply the existing durable attempt protocol using each route's own pack."""

    def __init__(
        self, *, lanes: SourceLiteralV3LaneSet,
        request_is_authorized: Callable[[BootstrapSemanticProposalRequestV3], bool],
        dispatch: LunaSingleDispatch,
        recover: Callable[[BootstrapSemanticProposalRequestV3, str], StanzaRecoveryCandidate | None],
        enable_mention_only: bool = False,
        mention_selection_digest: str | None = None,
        nominal_selection_digest: str | None = None,
        syntax_selection_digest: str | None = None,
        literal_date_selection_digest: str | None = None,
        source_clause_selection_digest: str | None = None,
        event_fact_selection_digest: str | None = None,
        nominal_date_selection_digest: str | None = None,
    ) -> None:
        if (enable_mention_only != (mention_selection_digest is not None)
                or mention_selection_digest is not None and (len(mention_selection_digest) != 64
                    or any(value not in "0123456789abcdef" for value in mention_selection_digest))):
            raise ValueError("mention recovery requires its explicitly selected capability")
        self._lanes = lanes
        self._authorized = request_is_authorized
        self._dispatch = dispatch
        self._recover = recover
        self._enable_mention_only = enable_mention_only
        self.profile_digest = detected_recovery_profile_digest(base=lanes.selection.selection_digest,
            mention=mention_selection_digest, nominal=nominal_selection_digest, syntax=syntax_selection_digest,
            literal_date=literal_date_selection_digest, source_clause=source_clause_selection_digest,
            event_fact=event_fact_selection_digest, nominal_date=nominal_date_selection_digest)

    def propose(
        self, *, request: BootstrapSemanticProposalRequestV3, journal: LunaDispatchJournal,
        allow_dispatch: bool = True,
    ) -> LunaStanzaRecoveryResult | None:
        if not self._authorized(request):
            return None
        route = request.segment.bootstrap_projection.bootstrap_route
        try:
            lane = self._lanes.for_route(route)
        except ValueError:
            return None
        manifest = lane.stanza_manifest.manifest_digest
        controller = LunaStanzaProjectAssertionRecovery(
            profile_digest=self.profile_digest,
            analyzer_manifest_digest=manifest,
            request_is_authorized=self._authorized,
            dispatch=self._dispatch,
            recover=lambda current: self._recover(current, manifest),
            progress_type=LunaRecoveryDispatchProgressV3 if self._enable_mention_only else LunaRecoveryDispatchProgressV2,
        )
        return controller.propose(request=request, journal=journal, allow_dispatch=allow_dispatch)
