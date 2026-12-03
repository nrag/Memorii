"""Operator-pinned, exact topic proof for the native preference owner."""

from __future__ import annotations

import unicodedata
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from stat import S_ISDIR
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from memorii.core.memory_evolution.admission import source_admission_index_record_id, source_admission_source_digest
from memorii.core.memory_evolution.atomic_store import SemanticIngestionAtomicStore, semantic_event_batch_record_id
from memorii.core.memory_evolution.bootstrap_group_primary import decode_verified_bootstrap_graph_group_commit_primary
from memorii.core.memory_evolution.graph_planning import PlanningCommitValues, materialize_canonical_planning_payload
from memorii.core.memory_evolution.graph_records import EntityRevision, GraphStateSnapshot
from memorii.core.memory_evolution.ingestion_contracts import OperationFenceBinding
from memorii.core.memory_evolution.writer_admission import (
    SemanticWriterAdmissionStore,
    bounded_preplanning_ownership_manifest,
)
from memorii.core.memory_plane import MemoryPlaneService
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.persistence.contracts import RuntimePublicationState
from memorii.core.persistence.runtime_api import RuntimeCommandError
from memorii.core.scoped_context.service import is_structured_claim_projection, record_is_current, source_closure_ids
from memorii.core.semantic_ingestion.catalog_authority import (
    StructuredClaimCatalogBinding,
    StructuredFactReadAuthority,
    structured_grant_state_record_id,
)
from memorii.core.semantic_ingestion.contracts import (
    BootstrapNativeCorrectionEffectV3,
    BootstrapNativeFactEffectV3,
    ClaimAssertion,
)
from memorii.core.semantic_ingestion.structured_fact_read import (
    StructuredFactReadRequest,
    read_structured_facts_from_snapshot,
)
from memorii.core.storage_administration.revoked_identity_view import RefreshingRevokedIdentityView, RevokedIdentityView
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.domain.enums import CommitStatus

if TYPE_CHECKING:
    from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority


class PreferenceTopicSelection(BaseModel):
    """Trusted operator coordinates for a single existing base-catalog assertion."""

    holder_user_id: str = Field(min_length=1, max_length=256)
    canonical_entity_id: str = Field(min_length=1, max_length=256)
    asserted_type: Literal["product_service", "asset", "place"]
    normalized_alias_key: str = Field(min_length=1, max_length=256)
    projection_id: str = Field(pattern=r"^mem:bootstrap-v3:runtime-claim:[^\s]{1,200}$")
    primary_id: str = Field(pattern=r"^semantic_ingestion:bootstrap-graph-v3:group-commit:[0-9a-f]{64}$")

    model_config = ConfigDict(extra="forbid", frozen=True)


@dataclass(frozen=True)
class _TopicDependencies:
    claim_id: str
    entities: frozenset[str]
    sources: frozenset[str]
    records: frozenset[str]
    valid_to: datetime | None

    def meets_suppression(self, view: RevokedIdentityView) -> bool:
        identities = view.identities
        return bool(
            self.claim_id in identities.claims
            or self.entities & identities.entities
            or self.sources & (identities.sources | identities.records)
            or self.records & identities.records
        )


@dataclass(frozen=True)
class _ContentStamp:
    semantic_tip: tuple[str, str]
    records: tuple[tuple[str, str | None], ...]


def _unavailable() -> RuntimeCommandError:
    return RuntimeCommandError("unavailable: pinned preference topic evidence is unavailable")


def _read_stamp(
    administration: StorageAdministrationService, publication: RuntimePublicationState, ids: frozenset[str],
) -> _ContentStamp:
    partition = administration.partition()
    with partition.transaction(write=False) as connection:
        row = partition.read_publication_row(connection)
        if row is None or row["tuple_digest"] != publication.payload_digest() or not partition.uses_raw_memory_payloads(connection):
            raise _unavailable()
        tip = connection.execute(
            "SELECT memory_id, payload_digest FROM memory_current_records "
            "WHERE memory_id BETWEEN ? AND ? ORDER BY memory_id DESC LIMIT 1",
            (semantic_event_batch_record_id(1), semantic_event_batch_record_id(10**20 - 1)),
        ).fetchone()
        if tip is None:
            raise _unavailable()
        coordinates = []
        for memory_id in sorted(ids):
            selected = connection.execute(
                "SELECT payload_digest FROM memory_current_records WHERE memory_id = ?", (memory_id,),
            ).fetchone()
            coordinates.append((memory_id, None if selected is None else selected[0]))
    return _ContentStamp((tip[0], tip[1]), tuple(coordinates))


def _position(publication: RuntimePublicationState) -> tuple[str, str, str, int, str, str]:
    return (
        publication.installation_id, publication.repository_id, publication.data_generation_id,
        publication.eligibility_epoch, publication.trust_registry_digest, publication.vector.ontology_pointer_digest,
    )


def _suppression_position(control: Path) -> tuple[tuple[int, int, int] | None, ...]:
    positions = []
    for name in ("suppressions", "suppressions-archive"):
        try:
            value = (control / name).stat()
        except FileNotFoundError:
            positions.append(None)
            continue
        except OSError as exc:
            raise _unavailable() from exc
        if not S_ISDIR(value.st_mode):
            raise _unavailable()
        positions.append((value.st_ino, value.st_mtime_ns, value.st_ctime_ns))
    return tuple(positions)


@dataclass(frozen=True)
class PinnedNativePreferenceTopic:
    """One verified proof that can be sampled under an existing publication fence.

    The hot path reads only a semantic batch tip, fixed exact record digests and
    current suppression. Graph changes deliberately invalidate the proof. The
    operator can refresh it after a fresh canonical lifecycle check.
    """

    _administration: StorageAdministrationService
    _selector: tuple[str, str, str, str]
    _publication_position: tuple[str, str, str, int, str, str]
    _stamp: _ContentStamp
    _dependencies: _TopicDependencies
    _suppression_stamp: tuple[tuple[int, int, int] | None, ...]
    _live_recovery: LiveRecoveryAuthority | None = None

    def __call__(
        self, *, canonical_entity_id: str, asserted_type: str, normalized_alias_key: str, expected_fact_scope: str,
    ) -> bool:
        if (
            canonical_entity_id, asserted_type, sha256(normalized_alias_key.encode()).hexdigest(), expected_fact_scope,
        ) != self._selector:
            return False
        _, publication = self._administration.current_publication_in_fence()
        if (
            _position(publication) != self._publication_position
            or _read_stamp(self._administration, publication, self._dependencies.records) != self._stamp
            or _suppression_position(self._administration.installation_root / "control") != self._suppression_stamp
            or self._dependencies.valid_to is not None and self._dependencies.valid_to <= datetime.now(UTC)
        ):
            raise _unavailable()
        return True


def _claim_and_mentions(
    primary: CanonicalMemoryRecord, projection: CanonicalMemoryRecord, selection: PreferenceTopicSelection,
) -> tuple[ClaimAssertion, OperationFenceBinding]:
    request, reload = decode_verified_bootstrap_graph_group_commit_primary(primary, require_committed_result=True)
    source = request.operation_fence_binding
    if (
        projection.content.get("transaction_group_id") != request.transaction_group_id
        or projection.content.get("source_id") != source.source_id
        or projection.content.get("source_digest") != source.source_digest
    ):
        raise _unavailable()
    core = reload.persisted_result.core
    accepted = {row.operation_id for row in core.ordered_operation_results if row.final_status == "accepted"}
    receipt = reload.native_projection_publication_receipt
    values = PlanningCommitValues(
        transaction_group_id=request.transaction_group_id, graph_revision_before=core.graph_revision_before,
        graph_revision_after=core.graph_revision_after,
        committed_at=receipt.canonical_event_batch.events[0].timestamp if receipt is not None else primary.timestamp,
    )
    matched = []
    for operation in request.ordered_operation_inputs:
        if operation.operation_id not in accepted:
            continue
        materialization = operation.reduction.effect_materialization
        effect = materialization.accepted_effect
        if isinstance(effect, BootstrapNativeCorrectionEffectV3):
            effect = effect.replacement_effect
        if not isinstance(effect, BootstrapNativeFactEffectV3) or effect.fact.polarity != "positive":
            continue
        for intent in materialization.record_intents:
            if intent.record_kind != "claim_assertion" or intent.record_id != projection.content.get("claim_assertion_id"):
                continue
            claim = materialize_canonical_planning_payload(
                intent.canonical_after_record, commit_values=values,
                authorizing_transaction_group_id=request.transaction_group_id,
            )
            if (
                not isinstance(claim, ClaimAssertion) or claim.claim_identity is None
                or claim.claim_assertion_id != intent.record_id
                or claim.record_digest != projection.content.get("claim_assertion_record_digest")
                or claim.claim_identity.model_dump(mode="json") != projection.content.get("claim_identity")
            ):
                raise _unavailable()
            identity = claim.claim_identity
            if identity.subject_assertion_ref.logical_entity_id_at_assertion == selection.canonical_entity_id:
                mention_digest = effect.fact.subject_mention_digest
            elif (
                identity.object_assertion_ref is not None
                and identity.object_assertion_ref.logical_entity_id_at_assertion == selection.canonical_entity_id
                and effect.fact.object.kind == "entity"
            ):
                mention_digest = effect.fact.object.mention_digest
            else:
                continue
            proposal = operation.reduction.native_compilation.operation_input.normalized_proposal
            for mention in proposal.mentions:
                if (
                    mention.mention_digest == mention_digest and mention.proposed_type is not None
                    and mention.proposed_type.replace("_", "").casefold() == selection.asserted_type.replace("_", "")
                    and " ".join(unicodedata.normalize("NFKC", mention.mention_quote).casefold().split())
                    == selection.normalized_alias_key
                ):
                    matched.append(claim)
    if len(matched) != 1:
        raise _unavailable()
    return matched[0], source


def pin_native_preference_topic(
    administration: StorageAdministrationService, *, selection: PreferenceTopicSelection,
    authority: StructuredFactReadAuthority,
    live_recovery: LiveRecoveryAuthority | None = None,
) -> PinnedNativePreferenceTopic:
    """Prepare a current topic with separately resolved user fact/catalog grants.

    Full graph and structured lifecycle verification from the same installation
    are confined to preparation. No observation text is retained in the proof.
    """
    if authority.fact_grant.fact_scope != f"user:{selection.holder_user_id}" or authority.paired_evaluation_authority is not None:
        raise _unavailable()
    if live_recovery is not None and live_recovery.administration is not administration:
        raise _unavailable()
    with (
        nullcontext() if live_recovery is None else live_recovery.lease(),
        administration.verified_operation_context() as (state, publication),
    ):
        if live_recovery is None:
            administration.require_unregistered_recovery()
        else:
            live_recovery.validate_in_fence(state, publication)
        now = datetime.now(UTC)
        plane = MemoryPlaneService(record_store=administration.memory_plane_store())
        writer = SemanticWriterAdmissionStore(plane, bounded_preplanning_ownership_manifest())
        canonical = SemanticIngestionAtomicStore(plane, writer)
        records = tuple(administration.memory_plane_store().list_records())
        by_id = {record.memory_id: record for record in records}
        projection, primary = by_id.get(selection.projection_id), by_id.get(selection.primary_id)
        if projection is None or primary is None or not is_structured_claim_projection(projection):
            raise _unavailable()
        try:
            claim, source_fence = _claim_and_mentions(primary, projection, selection)
            dependencies = _verified_dependencies(
                claim, projection, primary, source_fence=source_fence, selection=selection, authority=authority,
                records=records, by_id=by_id, graph=canonical.graph_state_snapshot(), now=now,
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise _unavailable() from exc
        control = administration.installation_root / "control"
        suppression_stamp = _suppression_position(control)
        revoked = RefreshingRevokedIdentityView(control).sample_snapshot(records)
        if dependencies.meets_suppression(revoked) or _suppression_position(control) != suppression_stamp:
            raise _unavailable()
        stamp = _read_stamp(administration, publication, dependencies.records)
        selector = (
            selection.canonical_entity_id, selection.asserted_type,
            sha256(selection.normalized_alias_key.encode()).hexdigest(), f"user:{selection.holder_user_id}",
        )
        return PinnedNativePreferenceTopic(
            administration, selector, _position(publication), stamp, dependencies, suppression_stamp, live_recovery,
        )


def _verified_dependencies(
    claim: ClaimAssertion, projection: CanonicalMemoryRecord, primary: CanonicalMemoryRecord, *,
    source_fence: OperationFenceBinding, selection: PreferenceTopicSelection,
    authority: StructuredFactReadAuthority, records: tuple[CanonicalMemoryRecord, ...],
    by_id: dict[str, CanonicalMemoryRecord], graph: GraphStateSnapshot, now: datetime,
) -> _TopicDependencies:
    identity, evidence = claim.claim_identity, claim.source_authority_evidence
    if identity is None or evidence is None:
        raise _unavailable()
    refs = tuple(ref for ref in (identity.subject_assertion_ref, identity.object_assertion_ref) if ref is not None)
    entity_ids = frozenset(ref.logical_entity_id_at_assertion for ref in refs)
    active_revisions = {
        (payload.logical_entity_id, payload.entity_revision_id)
        for item in graph.records if isinstance(payload := item.payload, EntityRevision) and payload.lifecycle == "active"
        and payload.logical_entity_id in entity_ids
    }
    if active_revisions != {(ref.logical_entity_id_at_assertion, ref.entity_revision_id) for ref in refs} or not any(
        isinstance(item.payload, ClaimAssertion) and item.payload.record_digest == claim.record_digest for item in graph.records
    ):
        raise _unavailable()
    source = by_id[evidence.source_id]
    index_id = source_admission_index_record_id(source_fence.delivery_key_digest)
    index = by_id[index_id]
    admission_fence = OperationFenceBinding.model_validate(index.content["operation_fence_binding"])
    binding_id = "semantic_ingestion:structured-claim-catalog:" + claim.claim_assertion_id
    binding = StructuredClaimCatalogBinding.model_validate(by_id[binding_id].content["binding"])
    if (
        binding.catalog_scope.kind != "base" or binding.schema_version != 2 or binding.selected_version_id != "default-catalog-v1"
        or binding.claim_assertion_id != claim.claim_assertion_id or binding.claim_record_digest != claim.record_digest
        or binding.fact_scope != authority.fact_grant.fact_scope or binding.authenticated != authority.authenticated
        or binding.pin_memory_id is None
        or index.source_kind != "semantic_ingestion_admission_index" or index.status is not CommitStatus.COMMITTED
        or admission_fence.delivery_identity != source_fence.delivery_identity
        or admission_fence.source_id != source_fence.source_id or admission_fence.source_digest != source_fence.source_digest
        or evidence.source_id != source_fence.source_id or evidence.source_digest != source_fence.source_digest
        or evidence.authority.governing_principal_id != authority.authenticated.principal_id
        or evidence.source_digest != source_admission_source_digest(source) or source.user_id != selection.holder_user_id
        or source.agent_id != projection.agent_id or source.task_id != projection.task_id or source.user_id != projection.user_id
    ):
        raise _unavailable()
    response = read_structured_facts_from_snapshot(
        records=records, authority=authority, now=now,
        request=StructuredFactReadRequest(
            predicate_id=identity.assertion_key_at_recording.slot.predicate_id,
            subject_entity_id=identity.subject_assertion_ref.logical_entity_id_at_assertion,
        ),
    )
    items = tuple(
        item for item in response.items if item.source_claim_id == claim.claim_assertion_id
        and item.derived_direction == "forward" and item.lifecycle_state == "active"
    )
    if response.status != "ok" or len(items) != 1:
        raise _unavailable()
    source_ids = frozenset({source.memory_id, *source_closure_ids(source, by_id), *source_closure_ids(projection, by_id)})
    current = [projection, *(by_id[source_id] for source_id in source_ids)]
    if any(row.status is not CommitStatus.COMMITTED or not record_is_current(row, now) for row in current):
        raise _unavailable()
    valid_to = min((end for end in (items[0].valid_to, *(row.valid_to for row in current)) if end is not None), default=None)
    if len(source_ids) > 16 or valid_to is not None and valid_to <= now:
        raise _unavailable()
    ids = frozenset({
        primary.memory_id, projection.memory_id, binding_id, binding.pin_memory_id, index_id, *source_ids,
        *(ref.entity_revision_id for ref in refs),
        f"mem:evolution:claim:{claim.claim_assertion_id}",
        structured_grant_state_record_id("fact", authority.fact_grant.grant_id),
        structured_grant_state_record_id("catalog_visibility", authority.catalog_visibility_grant.grant_id),
    })
    return _TopicDependencies(claim.claim_assertion_id, entity_ids, source_ids, ids, valid_to)
