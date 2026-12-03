"""Bounded current semantic recall for separately authorized native chats."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from memorii.core.harness_state.native_sources import NativeSourceRequest
from memorii.core.memory_evolution.bootstrap_group_primary import (
    BootstrapGroupPrimaryVerificationError,
    VerifiedBootstrapGroupPrimary,
    iter_verified_bootstrap_group_primaries,
)
from memorii.core.memory_evolution.graph_planning import PlanningCommitValues, materialize_canonical_planning_payload
from memorii.core.memory_evolution.ingestion_contracts import canonical_emission_scope
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.persistence.runtime_api import RuntimeCommandError
from memorii.core.scoped_context.service import record_is_current, verify_structured_catalog_projection_for_read
from memorii.core.semantic_ingestion.catalog_authority import (
    StructuredClaimCatalogBinding,
    StructuredGrantState,
    structured_grant_state_record_id,
)
from memorii.core.semantic_ingestion.catalog_capture_pin import PackageIndexedCatalogBundleLocator
from memorii.core.semantic_ingestion.contracts import (
    BootstrapNativeCorrectionEffectV3,
    BootstrapNativeFactEffectV3,
    ClaimAssertion,
)
from memorii.core.semantic_ingestion.structured_fact_read import lifecycle_transitions_from_verified_primaries
from memorii.core.storage_administration.revoked_identity_view import RefreshingRevokedIdentityView
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.domain.enums import CommitStatus, MemoryDomain, MemoryRecordVisibility

if TYPE_CHECKING:
    from memorii.core.harness_state.native_memory_authority import NativeMemoryDeployment

_CLAIM_PROJECTION_PREFIX = "mem:bootstrap-v3:runtime-claim:"
_GROUP_PRIMARY = "semantic_ingestion_bootstrap_graph_v3_group_commit_primary"
_CATALOG_BINDING = "semantic_ingestion_structured_claim_catalog_binding"
_GRANT_STATE = "semantic_ingestion_structured_grant_state"
_SOURCE_KINDS = ("memory_evolution", _GROUP_PRIMARY, _CATALOG_BINDING, _GRANT_STATE, "semantic_ingestion_revocation_directive")
_MAXIMUM_ROWS = 512
_MAXIMUM_SNAPSHOT_BYTES = 12 << 20
_MAXIMUM_FACTS = 8
_SOCKET_RELEASE_WINDOW = timedelta(seconds=2)
_WORD = re.compile(r"[^\W_]+")
_COMMON_QUERY_WORDS = frozenset({"a", "an", "and", "are", "for", "in", "is", "of", "on", "the", "to", "was", "what", "which", "who"})


class NativeMemoryRecallRequest(NativeSourceRequest):
    query: str = Field(min_length=1, max_length=4096)


class NativeCommittedFact(BaseModel):
    claim_id: str = Field(min_length=1, max_length=128)
    predicate_id: str = Field(min_length=1, max_length=128)
    subject: str = Field(min_length=1, max_length=256)
    object: str = Field(min_length=1, max_length=256)
    polarity: Literal["positive", "negative"]

    model_config = ConfigDict(extra="forbid", frozen=True)


class NativeMemoryRecall(BaseModel):
    facts: tuple[NativeCommittedFact, ...] = Field(max_length=_MAXIMUM_FACTS)

    model_config = ConfigDict(extra="forbid", frozen=True)


def _snapshot(administration: StorageAdministrationService) -> tuple[CanonicalMemoryRecord, ...]:
    """Read only a closed inventory under the caller's verified publication fence."""
    records = []
    remaining = _MAXIMUM_SNAPSHOT_BYTES
    partition = administration.partition()
    with partition.transaction(write=False) as connection:
        rows = partition.iter_memory_authority_rows(
            connection, source_kinds=_SOURCE_KINDS, limit=_MAXIMUM_ROWS + 1, row_bytes=_MAXIMUM_SNAPSHOT_BYTES,
        )
        for row in rows:
            body = row[2]
            if len(records) >= _MAXIMUM_ROWS or not isinstance(body, str):
                raise RuntimeCommandError("resource_exhausted: native semantic recall exceeds its snapshot bounds")
            remaining -= len(body.encode("utf-8"))
            if remaining < 0:
                raise RuntimeCommandError("resource_exhausted: native semantic recall exceeds its snapshot bounds")
            record = CanonicalMemoryRecord.model_validate_json(body)
            if record.memory_id != row[0] or record.source_kind != row[1]:
                raise RuntimeCommandError("integrity_error: native semantic recall snapshot is inconsistent")
            records.append(record)
    return tuple(records)


def _committed_labels(
    primaries: tuple[VerifiedBootstrapGroupPrimary, ...],
    candidates: dict[str, CanonicalMemoryRecord],
) -> dict[str, NativeCommittedFact]:
    """Render from accepted fact endpoints in the exact persisted commit closure."""
    labels = {}
    needed_groups = {record.content.get("transaction_group_id") for record in candidates.values()}
    for record, request, reload in primaries:
        if request.transaction_group_id not in needed_groups or reload.persisted_result.core.disposition != "committed":
            continue
        core = reload.persisted_result.core
        accepted = {row.operation_id for row in core.ordered_operation_results if row.final_status == "accepted"}
        receipt = reload.native_projection_publication_receipt
        committed_at = receipt.canonical_event_batch.events[0].timestamp if receipt is not None else record.timestamp
        commit_values = PlanningCommitValues(
            transaction_group_id=request.transaction_group_id, graph_revision_before=core.graph_revision_before,
            graph_revision_after=core.graph_revision_after, committed_at=committed_at,
        )
        for operation in request.ordered_operation_inputs:
            if operation.operation_id not in accepted:
                continue
            materialization = operation.reduction.effect_materialization
            effect = materialization.accepted_effect
            if isinstance(effect, BootstrapNativeCorrectionEffectV3):
                effect = effect.replacement_effect
            if not isinstance(effect, BootstrapNativeFactEffectV3):
                continue
            proposal = operation.reduction.native_compilation.operation_input.normalized_proposal
            mentions = {mention.mention_digest: mention.mention_quote for mention in proposal.mentions}
            fact = effect.fact
            for intent in materialization.record_intents:
                projection = candidates.get(intent.record_id) if intent.record_kind == "claim_assertion" else None
                if projection is None:
                    continue
                claim = materialize_canonical_planning_payload(
                    intent.canonical_after_record, commit_values=commit_values,
                    authorizing_transaction_group_id=request.transaction_group_id,
                )
                if (
                    intent.record_id in labels
                    or not isinstance(claim, ClaimAssertion) or claim.claim_identity is None
                    or claim.claim_assertion_id != intent.record_id
                    or projection.content.get("transaction_group_id") != request.transaction_group_id
                    or projection.content.get("source_id") != request.operation_fence_binding.source_id
                    or projection.content.get("source_digest") != request.operation_fence_binding.source_digest
                    or projection.content.get("claim_assertion_record_digest") != claim.record_digest
                    or claim.claim_identity.model_dump(mode="json") != projection.content.get("claim_identity")
                ):
                    raise RuntimeCommandError("integrity_error: native semantic recall claim provenance is inconsistent")
                value = claim.claim_identity.assertion_key_at_recording.value
                if value.object_kind == "entity" and fact.object.kind == "entity":
                    object_label = mentions[fact.object.mention_digest]
                elif value.canonical_literal_value is not None and fact.object.kind == "literal":
                    object_label = value.canonical_literal_value
                else:
                    raise RuntimeCommandError("integrity_error: native semantic recall claim object is inconsistent")
                labels[intent.record_id] = NativeCommittedFact(
                    claim_id=intent.record_id, predicate_id=fact.predicate_id,
                    subject=mentions[fact.subject_mention_digest], object=object_label,
                    polarity=fact.polarity,
                )
    return labels


def read_native_memory_in_fence(
    administration: StorageAdministrationService, request: NativeMemoryRecallRequest, *,
    deployment: NativeMemoryDeployment,
) -> NativeMemoryRecall:
    """Assemble model data only from current committed claims and current grants."""
    if request.task_id != deployment.task_id:
        raise RuntimeCommandError("denied: native semantic recall scope is unavailable")
    records = _snapshot(administration)
    authority = deployment.structured_read_authority()
    revoked = RefreshingRevokedIdentityView(administration.installation_root / "control").sample_snapshot(records)
    if revoked.is_revoked_task(deployment.task_id):
        raise RuntimeCommandError("denied: native semantic recall scope is unavailable")
    bindings = {}
    grant_states = {}
    for record in records:
        if record.status != CommitStatus.COMMITTED or record.visibility != MemoryRecordVisibility.INTERNAL_CONTROL:
            continue
        if record.source_kind == _CATALOG_BINDING:
            binding = StructuredClaimCatalogBinding.model_validate(record.content["binding"])
            if (
                record.domain != MemoryDomain.SEMANTIC
                or record.memory_id != f"semantic_ingestion:structured-claim-catalog:{binding.claim_assertion_id}"
            ):
                raise RuntimeCommandError("integrity_error: native semantic recall catalog binding is inconsistent")
            if revoked.keeps_record(record):
                bindings[binding.claim_assertion_id] = binding
        elif record.source_kind == _GRANT_STATE:
            state = StructuredGrantState.model_validate(record.content["state"])
            coordinate = (state.grant_kind, state.grant.grant_id)
            if (
                record.domain != MemoryDomain.EXECUTION
                or record.memory_id != structured_grant_state_record_id(*coordinate)
                or coordinate in grant_states
            ):
                raise RuntimeCommandError("integrity_error: native semantic recall grant state is inconsistent")
            if revoked.keeps_record(record):
                grant_states[coordinate] = state
    now = datetime.now(UTC)
    locator = PackageIndexedCatalogBundleLocator()
    candidates = {}
    for record in records:
        if (
            not record.memory_id.startswith(_CLAIM_PROJECTION_PREFIX)
            or record.domain != MemoryDomain.SEMANTIC
            or record.status != CommitStatus.COMMITTED
            or record.visibility != MemoryRecordVisibility.RUNTIME_CONTEXT
            or record.task_id != deployment.task_id
            or record.user_id != deployment.principal
            or record.agent_id != deployment.agent_id
            or not record_is_current(record, now)
            # The permit can serve for two seconds after its initial sample.
            # Exclude near-expiry evidence before materializing immutable bytes.
            or (record.valid_to is not None and record.valid_to <= now + _SOCKET_RELEASE_WINDOW)
            or not revoked.keeps_record(record)
        ):
            continue
        claim_id = record.content.get("claim_assertion_id")
        source_id = record.content.get("source_id")
        if not isinstance(claim_id, str) or not isinstance(source_id, str):
            raise RuntimeCommandError("integrity_error: native semantic recall projection is inconsistent")
        binding = bindings.get(claim_id)
        if (
            binding is None or binding.schema_version != 1 or binding.catalog_digest != deployment.catalog_digest
            or revoked.is_revoked_record(source_id) or revoked.is_revoked_source(source_id)
        ):
            continue
        if verify_structured_catalog_projection_for_read(
            record, bindings=bindings, grant_states=grant_states, pins={}, records=records,
            authority=authority, catalog_bundle_locator=locator,
        ):
            if claim_id in candidates:
                raise RuntimeCommandError("integrity_error: native semantic recall claim identity is ambiguous")
            candidates[claim_id] = record
    if not candidates:
        return NativeMemoryRecall(facts=())
    try:
        with canonical_emission_scope():
            primaries = tuple(iter_verified_bootstrap_group_primaries(records))
    except BootstrapGroupPrimaryVerificationError as exc:
        raise RuntimeCommandError("integrity_error: native semantic recall group primary is inconsistent") from exc
    transitions = lifecycle_transitions_from_verified_primaries(primaries)
    if transitions is None:
        raise RuntimeCommandError("integrity_error: native semantic recall lifecycle is inconsistent")
    for transition in transitions:
        for claim_id in transition.compared_claim_ids:
            candidates.pop(claim_id, None)
    labels = _committed_labels(primaries, candidates)
    if set(labels) != set(candidates):
        raise RuntimeCommandError("integrity_error: native semantic recall label provenance is incomplete")
    query = frozenset(_WORD.findall(request.query.casefold())) - _COMMON_QUERY_WORDS
    ranked = []
    for claim_id, label in labels.items():
        topic = f"{label.subject} {label.predicate_id} {label.object}".casefold()
        matches = len(query.intersection(_WORD.findall(topic)))
        if matches:
            ranked.append((matches, candidates[claim_id].timestamp, claim_id, label))
    ranked.sort(reverse=True)
    return NativeMemoryRecall(facts=tuple(row[-1] for row in ranked[:_MAXIMUM_FACTS]))
