"""Determine suppression coverage at an authenticated replacement watermark."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Literal

from memorii.core.memory_evolution.graph_records import CitationRecord, ClaimProjection, ReferenceDispositionRecord
from memorii.core.memory_evolution.models import ClaimState, EntityLinkState
from memorii.core.memory_evolution.reference_integrity import extract_reference_edges
from memorii.core.memory_evolution.semantic_state import AcceptedClaimIdentity
from memorii.core.memory_plane.store import record_digest
from memorii.core.semantic_ingestion.contracts import contract_digest
from memorii.domain.enums import CommitStatus

if TYPE_CHECKING:
    from memorii.core.memory_evolution.observation_recovery import ObservationRecoveryBoundary
    from memorii.core.memory_plane.models import CanonicalMemoryRecord
    from memorii.core.semantic_ingestion.event_replay import SemanticReplayState
    from memorii.core.storage_administration.suppression_journal import SuppressionRecord


def archived_suppression_coverage(
    *, suppression: SuppressionRecord, graph_state: SemanticReplayState,
    records: tuple[CanonicalMemoryRecord, ...],
) -> Literal["present", "absent", "unresolved"]:
    """Use exact graph identities and canonical rows to classify the sealed closure."""
    claims = {item.coordinate_id for item in suppression.suppressed if item.coordinate_kind == "claim"}
    entities = {item.coordinate_id for item in suppression.suppressed if item.coordinate_kind == "entity"}
    sources = {item.coordinate_id for item in suppression.suppressed if item.coordinate_kind == "source"}
    named_records = {item.coordinate_id for item in suppression.suppressed if item.coordinate_kind == "record"}
    unresolved = any(
        item.coordinate_kind not in ("claim", "entity", "record")
        or (item.coordinate_kind == "record" and item.record_kind not in ("claim_state", "entity_link"))
        for item in suppression.suppressed
    )
    target_record_ids = claims | named_records
    for row in graph_state.materialized_records:
        value = row.record
        if (
            row.record_id in target_record_ids
            or row.source_id in sources
            or (isinstance(value, ClaimProjection) and value.claim_assertion_id in claims)
            or (isinstance(value, CitationRecord) and value.cited_record_id in target_record_ids)
            or (isinstance(value, ReferenceDispositionRecord) and value.target_record_id in target_record_ids)
            or any(target.kind == "logical_entity" and target.target_id in entities
                   for _, target in extract_reference_edges(value))
        ):
            return "present"
    possible_record_targets = target_record_ids | entities | sources
    for row in records:
        if row.memory_id in possible_record_targets:
            return "present"
        if row.status is not CommitStatus.COMMITTED:
            continue
        kind = row.content.get("memory_evolution_kind")
        if (
            (row.memory_id.startswith("mem:evolution:claim:") and kind != "claim_state")
            or (row.memory_id.startswith("mem:evolution:entity-link:") and kind != "entity_link")
        ):
            unresolved = True
        try:
            if kind == "claim_state":
                claim = ClaimState.model_validate(row.content["claim_state"])
                if (
                    claim.claim_id in claims or claim.claim_key.subject_entity_id in entities
                    or any(span.source_id in sources for span in claim.evidence_spans)
                ):
                    return "present"
            elif kind == "entity_link":
                link = EntityLinkState.model_validate(row.content["entity_link"])
                if link.canonical_entity_id in entities:
                    return "present"
            elif row.memory_id.startswith("mem:bootstrap-v3:runtime-claim:") or (
                row.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
            ):
                claim_id, source_id = row.content.get("claim_assertion_id"), row.content.get("source_id")
                if not isinstance(claim_id, str) or not isinstance(source_id, str):
                    raise ValueError("runtime claim projection lacks its identity")
                identity = AcceptedClaimIdentity.model_validate_json(json.dumps(row.content["claim_identity"]), strict=True)
                key = identity.assertion_key_at_recording
                if (
                    claim_id in claims or source_id in sources or key.slot.subject_logical_entity_id in entities
                    or key.value.object_logical_entity_id in entities
                ):
                    return "present"
        except (KeyError, TypeError, ValueError):
            unresolved = True
    if unresolved or not (claims or entities):
        return "unresolved"
    return "absent"


def recovery_suppression_absence_digest(
    *, suppression: SuppressionRecord, boundary: ObservationRecoveryBoundary,
    graph_state: SemanticReplayState, records: tuple[CanonicalMemoryRecord, ...],
    reference_ledger_digest: str,
) -> str:
    """Commit the exact archive, reviewed closure, and inspected semantic inventory."""
    if archived_suppression_coverage(suppression=suppression, graph_state=graph_state, records=records) != "absent":
        raise ValueError("suppression absence is unsupported at the selected archive")
    return contract_digest(
        b"memorii.observation-ledger.recovery-suppression-absence.v1",
        (
            boundary.activation_digest(), suppression.suppression_id, suppression.closure_digest,
            suppression.suppressed, graph_state.state_digest, reference_ledger_digest,
            tuple(sorted((row.memory_id, record_digest(row)) for row in records)),
        ),
    )
