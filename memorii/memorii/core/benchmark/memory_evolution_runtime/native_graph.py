"""Project a protected native observation cohort into the benchmark graph format."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime
from hashlib import sha256

from memorii.core.memory_evolution.action_policy import verify_scoped_action_transition
from memorii.core.memory_evolution.admission import is_protected_admission_record, source_admission_source_digest
from memorii.core.memory_evolution.atomic_store import DetachedSemanticObservationAuthority
from memorii.core.memory_evolution.directory_source import (
    VerifiedOwnershipSource,
    ownership_assertion_spans,
    read_ownership_source,
)
from memorii.core.memory_evolution.governed_entity_statements import governed_entity_statements
from memorii.core.memory_evolution.graph_observation_public_contracts import GraphObservationPage
from memorii.core.memory_evolution.graph_observation_records import ObservedActionRevision
from memorii.core.memory_evolution.graph_observation_streams import (
    ActionRevisionStreamRecord,
    AliasRevisionStreamRecord,
    CitationStreamRecord,
    ClaimAssertionStreamRecord,
    EntityRevisionStreamRecord,
    GraphObservationStreamRecord,
    RelationStreamRecord,
    SourceIntroductionStreamRecord,
    TemporalClaimProjectionStreamRecord,
    TrustClaimProjectionStreamRecord,
)
from memorii.core.memory_evolution.graph_records import AliasRevision, CitationRecord, EntityRevision, RelationRevision
from memorii.core.memory_evolution.models import (
    MemoryGraphEdge,
    MemoryGraphEdgeType,
    MemoryGraphNode,
    MemoryGraphNodeType,
    MemoryGraphSnapshot,
    MemoryScope,
    RecordLifecycleState,
)
from memorii.core.memory_evolution.scoped_alias_reservation import SCOPED_EXTERNAL_OWNERSHIP_ALIAS_NAMESPACE
from memorii.core.memory_evolution.semantic_state import SemanticClaimSlotKey, TemporalProjectionRecord
from memorii.core.memory_evolution.time_contracts import TimeInterval
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.contracts import (
    ActionRevision,
    BootstrapNativeActionStateEffectV3,
    ClaimAssertion,
    SourceSpanReference,
    VerbatimTextArtifactMappingProof,
)

_ENTITY_TYPES: dict[str, str] = {"ProjectId": "project", "ServiceId": "service", "PersonName": "person"}
_PREDICATES: dict[str, str] = {"project_owner": "owner", "service_owner": "owner"}
_ENTITY_RELATIONS = {"split_from": MemoryGraphEdgeType.SPLIT_FROM}


def native_graph_snapshot(
    *,
    pages: Sequence[GraphObservationPage],
    authority: DetachedSemanticObservationAuthority,
    reference_time: datetime,
) -> MemoryGraphSnapshot:
    """Translate records returned by the protected observer using their retained sources.

    The protected observer authorizes and releases these records. Source-only
    admissions and reports require their own audit evidence.
    """
    if reference_time.utcoffset() is None:
        raise ValueError("native benchmark graph requires an aware reference time")
    stream = _complete_stream(pages, authority)
    return _NativeGraph(authority, stream, reference_time).project(pages[0])


def _complete_stream(
    pages: Sequence[GraphObservationPage],
    authority: DetachedSemanticObservationAuthority,
) -> tuple[GraphObservationStreamRecord, ...]:
    if not pages:
        raise ValueError("native benchmark graph requires a complete authorized cohort")
    first = pages[0]
    if (
        first.graph_revision != authority.graph.graph_revision
        or first.observation_revision != authority.observation.head.observation_revision
        or first.memory_plane_write_revision != authority.write_revision
    ):
        raise ValueError("native benchmark graph uses a different write snapshot")
    stream: list[GraphObservationStreamRecord] = []
    for index, page in enumerate(pages):
        if (
            page.cohort != first.cohort
            or page.snapshot_token != first.snapshot_token
            or page.graph_revision != first.graph_revision
            or page.observation_revision != first.observation_revision
            or page.memory_plane_write_revision != first.memory_plane_write_revision
            or (page.view, page.valid_at, page.system_as_of) != (first.view, first.valid_at, first.system_as_of)
            or (page.page_policy_revision, page.page_policy_digest) != (first.page_policy_revision, first.page_policy_digest)
            or page.observation_schema_fingerprint != first.observation_schema_fingerprint
            or page.total_page_size != first.total_page_size
            or page.stream_start_position != len(stream)
            or page.stream_end_position != len(stream) + len(page.records)
            or (page.next_cursor is None) != (index == len(pages) - 1)
        ):
            raise ValueError("native benchmark graph pages do not form one authorized stream")
        stream.extend(page.records)
    expected = {
        (record.record_kind, record.primary_key)
        for record in (*first.cohort.changed_record_keys, *first.cohort.boundary_record_keys)
    }
    actual = [(record.record_kind, record.primary_key) for record in stream]
    if actual != sorted(expected):
        raise ValueError("native benchmark graph stream does not cover the authorized cohort")
    return tuple(stream)


class _NativeGraph:
    def __init__(
        self,
        authority: DetachedSemanticObservationAuthority,
        stream: tuple[GraphObservationStreamRecord, ...],
        reference_time: datetime,
    ) -> None:
        self._stream = stream
        self._reference_time = reference_time
        self._groups = authority.group_requests
        self._records = {record.memory_id: record for record in authority.records}
        self._native = {(record.payload_record_kind, record.record_id): record.payload for record in authority.graph.records}
        self._nodes: dict[str, MemoryGraphNode] = {}
        self._edges: list[MemoryGraphEdge] = []
        self._mentions: dict[str, list[tuple[str, str]]] = defaultdict(list)
        self._citations = {
            row.payload.citation_id: row.payload for row in stream if isinstance(row, CitationStreamRecord)
        }

    def project(self, page: GraphObservationPage) -> MemoryGraphSnapshot:
        for row in self._stream:
            if isinstance(row, SourceIntroductionStreamRecord):
                item = row.payload
                label = _quote(self._source(item.source_id, item.source_digest), item.mention_span)
                self._mentions[item.entity.entity_revision_id].append((item.source_id, label))
        for row in self._stream:
            if isinstance(row, EntityRevisionStreamRecord):
                self._entity(row)
        for row in self._stream:
            if isinstance(row, AliasRevisionStreamRecord):
                self._alias(row)
            elif isinstance(row, ClaimAssertionStreamRecord):
                self._claim(row)
            elif isinstance(row, ActionRevisionStreamRecord):
                self._action(row)
        structural_claim_ids: set[str] = set()
        for row in self._stream:
            if isinstance(row, RelationStreamRecord):
                structural_claim_ids.update(self._relation(row))
        # The native split relation records its exact supporting assertion
        # separately. The benchmark graph represents the operation as one
        # directed edge and keeps its source references on that edge.
        for claim_id in structural_claim_ids:
            self._nodes.pop(claim_id)
        self._supersession_edges()
        return MemoryGraphSnapshot(
            snapshot_id=page.cohort.cohort_digest,
            generated_at=page.system_as_of,
            nodes=sorted(self._nodes.values(), key=lambda item: item.node_id),
            edges=sorted(
                (edge for edge in self._edges
                 if edge.source_node_id not in structural_claim_ids and edge.target_node_id not in structural_claim_ids),
                key=lambda item: item.edge_id,
            ),
        )

    def _source(self, source_id: str, digest: str | None = None) -> CanonicalMemoryRecord:
        record = self._records.get(source_id)
        if (
            record is None
            or not is_protected_admission_record(record, record_id=source_id, source_kind="semantic_ingestion_source")
            or (digest is not None and source_admission_source_digest(record) != digest)
        ):
            raise ValueError("native benchmark graph source provenance is unavailable")
        return record

    def _scope(self, sources: tuple[str, ...]) -> str:
        scopes = {_scope_key(self._source(source_id)) for source_id in sources}
        if len(scopes) != 1:
            raise ValueError("native benchmark graph does not establish one retained scope")
        return scopes.pop()

    def _node(
        self,
        *,
        key: str,
        kind: MemoryGraphNodeType,
        label: str,
        canonical_id: str,
        lifecycle: RecordLifecycleState,
        source_ids: tuple[str, ...] = (),
        properties: dict[str, str] | None = None,
    ) -> MemoryGraphNode:
        return self._nodes.setdefault(key, MemoryGraphNode(
            node_id=key,
            node_type=kind,
            label=label,
            canonical_id=canonical_id,
            lifecycle_state=lifecycle,
            confidence=0.0,
            source_record_ids=list(source_ids),
            payload_ref=canonical_id,
            properties=properties or {},
            created_at=self._reference_time,
            updated_at=self._reference_time,
        ))

    def _edge(
        self, edge_type: MemoryGraphEdgeType, source: str, target: str, *,
        evidence: tuple[str, ...] = (), edge_id: str | None = None, properties: dict[str, str] | None = None,
    ) -> None:
        if source not in self._nodes or target not in self._nodes:
            raise ValueError("native benchmark graph endpoint is outside the authorized cohort")
        self._edges.append(MemoryGraphEdge(
            edge_id=edge_id or f"{edge_type}:{source}:{target}",
            edge_type=edge_type,
            source_node_id=source,
            target_node_id=target,
            lifecycle_state=RecordLifecycleState.ACTIVE,
            confidence=0.0,
            source_record_ids=list(evidence),
            properties=properties or {},
            created_at=self._reference_time,
            updated_at=self._reference_time,
        ))

    def _entity(self, row: EntityRevisionStreamRecord) -> None:
        item = row.payload
        retained = self._native.get(("entity_revision", row.primary_key))
        if (
            not isinstance(retained, EntityRevision)
            or retained.logical_entity_id != item.logical_entity_id
            or retained.lifecycle != item.lifecycle_state
            or (retained.operation_id,) != item.operation_ids
        ):
            raise ValueError("native benchmark graph entity differs from its retained revision")
        mentions = self._mentions[row.primary_key]
        verified_sources = tuple(sorted({source_id for source_id, _ in mentions} | set(item.source_ids)))
        primary_labels = [label for source_id, label in mentions if source_id in item.source_ids]
        labels = primary_labels or [label for _, label in mentions]
        # A native revision may be a referenced boundary with no independently
        # released source mention. Its opaque ID is the only available label.
        label = min(labels, key=lambda value: (-len(value), _normalized(value), value), default=item.logical_entity_id)
        entity_type = item.canonical_type
        normalized_type = _ENTITY_TYPES.get(entity_type or "") or (entity_type or "unknown").casefold()
        self._node(
            key=row.primary_key, kind=MemoryGraphNodeType.ENTITY, label=label,
            canonical_id=item.logical_entity_id,
            lifecycle=RecordLifecycleState.ACTIVE if item.lifecycle_state == "active" else RecordLifecycleState.ARCHIVED,
            source_ids=verified_sources,
            properties={
                "normalized_name": _normalized(label),
                "entity_type": normalized_type,
                "scope_key": self._scope(verified_sources),
            },
        )

    def _alias(self, row: AliasRevisionStreamRecord) -> None:
        item = row.payload
        if item.alias_namespace == SCOPED_EXTERNAL_OWNERSHIP_ALIAS_NAMESPACE:
            return
        retained = self._native.get(("alias_revision", row.primary_key))
        if (
            not isinstance(retained, AliasRevision)
            or retained.alias_namespace != item.alias_namespace
            or retained.normalized_alias_key != item.normalized_alias_key
            or retained.entity_revision_id != item.entity.entity_revision_id
            or retained.logical_entity_id != item.entity.logical_entity_id
            or tuple(span.evidence_digest for span in retained.source_evidence) != item.binding_evidence_ids
            or {span.source_id for span in retained.source_evidence} - set(item.source_ids)
        ):
            raise ValueError("native benchmark graph alias lacks exact retained evidence")
        for span in retained.source_evidence:
            source = self._source(span.source_id)
            if span.end > len(source.text) or _normalized(source.text[span.start:span.end]) != item.normalized_alias_key:
                raise ValueError("native benchmark graph alias differs from its retained source")
        entity = self._nodes.get(item.entity.entity_revision_id)
        if entity is None:
            raise ValueError("native benchmark graph alias target is outside the authorized cohort")
        aliases = sorted(set(filter(None, entity.properties.get("aliases", "").split("|"))) | {item.normalized_alias_key})
        entity.properties["aliases"] = "|".join(aliases)
        self._node(
            key=row.primary_key, kind=MemoryGraphNodeType.REFERENCE_ENTITY, label=item.normalized_alias_key,
            canonical_id=row.primary_key, lifecycle=RecordLifecycleState.ACTIVE, source_ids=item.source_ids,
        )
        self._edge(
            MemoryGraphEdgeType.ALIAS_OF, item.entity.entity_revision_id, row.primary_key,
            evidence=item.source_ids,
        )

    def _add_provenance(self, key: str, source_ids: tuple[str, ...]) -> None:
        for source_id in source_ids:
            source = self._source(source_id)
            node_key = f"source:{source_id}"
            self._node(
                key=node_key, kind=MemoryGraphNodeType.SOURCE_OBSERVATION, label=source_id,
                canonical_id=source_id, lifecycle=RecordLifecycleState.ACTIVE, source_ids=(source_id,),
                properties={"source_kind": source.source_kind},
            )
            self._edge(MemoryGraphEdgeType.OBSERVED_IN, key, node_key, evidence=(source_id,))

    def _claim(self, row: ClaimAssertionStreamRecord) -> None:
        item = row.payload
        retained = self._native.get(("claim_assertion", row.primary_key))
        if not isinstance(retained, ClaimAssertion) or retained.claim_identity is None or retained.source_authority_evidence is None:
            raise ValueError("native benchmark graph claim lacks retained typed authority")
        identity = retained.claim_identity
        authority = retained.source_authority_evidence
        slot = identity.assertion_key_at_recording.slot
        value = identity.assertion_key_at_recording.value
        object_ref = item.object_assertion_ref
        if (
            item.assertion_key_at_recording != identity.assertion_key_at_recording
            or item.predicate_id != slot.predicate_id
            or item.scope_identity != slot.scope_identity
            or item.subject_assertion_ref.entity.entity_revision_id != identity.subject_assertion_ref.entity_revision_id
            or (object_ref.entity.entity_revision_id if object_ref is not None else None)
            != (identity.object_assertion_ref.entity_revision_id if identity.object_assertion_ref is not None else None)
            or (item.literal_value.canonical_value if item.literal_value is not None else None) != value.canonical_literal_value
            or (item.literal_value.literal_type if item.literal_value is not None else None) != value.literal_type
            or item.valid_interval != retained.valid_interval
            or item.temporal_decision_binding != retained.temporal_decision_binding
            or item.operation_ids != (retained.operation_id,)
            or item.source_ids != (authority.source_id,)
            or item.source_authority_class != authority.authority.authority_class
        ):
            raise ValueError("native benchmark graph claim differs from its retained assertion")
        self._verify_citations(row.primary_key, "claim_assertion", item.citation_ids, item.source_ids)
        lifecycle, valid = self._claim_lifecycle(row)
        scope = self._scope(item.source_ids)
        predicate = _PREDICATES.get(item.predicate_id) or item.predicate_id
        subject_id = item.subject_assertion_ref.entity.entity_revision_id
        self._node(
            key=row.primary_key, kind=MemoryGraphNodeType.CLAIM, label=predicate,
            canonical_id=row.primary_key, lifecycle=lifecycle, source_ids=item.source_ids,
            properties={
                "claim_id": row.primary_key,
                "predicate_id": predicate,
                "subject_entity_id": item.subject_assertion_ref.entity.logical_entity_id,
                "scope_key": scope,
                "valid_from": valid.start.isoformat() if valid is not None else "",
                "valid_to": valid.end.isoformat() if valid is not None and valid.end is not None else "",
            },
        )
        self._edge(MemoryGraphEdgeType.HAS_SUBJECT, row.primary_key, subject_id)
        if item.object_assertion_ref is not None:
            object_id = item.object_assertion_ref.entity.entity_revision_id
            self._edge(MemoryGraphEdgeType.HAS_OBJECT, row.primary_key, object_id)
            if item.predicate_id in _PREDICATES:
                self._ownership_roles(item.predicate_id, authority.source_id, subject_id, object_id)
        elif item.literal_value is not None:
            literal = item.literal_value.canonical_value
            node_key = f"literal:{item.literal_value.literal_digest}"
            self._node(
                key=node_key, kind=MemoryGraphNodeType.LITERAL, label=literal,
                canonical_id=item.literal_value.literal_digest, lifecycle=RecordLifecycleState.ACTIVE,
                properties={"value": literal, "normalized_value": _normalized(literal)},
            )
            self._edge(MemoryGraphEdgeType.HAS_LITERAL_OBJECT, row.primary_key, node_key)
        else:
            raise ValueError("native benchmark graph claim has no released object")
        self._node(
            key=f"scope:{item.scope_identity}", kind=MemoryGraphNodeType.SCOPE, label=scope,
            canonical_id=item.scope_identity, lifecycle=RecordLifecycleState.ACTIVE, properties={"scope_key": scope},
        )
        self._edge(MemoryGraphEdgeType.HAS_SCOPE, row.primary_key, f"scope:{item.scope_identity}")
        self._add_provenance(row.primary_key, item.source_ids)

    def _ownership_roles(self, predicate: str, source_id: str, subject_id: str, object_id: str) -> None:
        source = self._source(source_id)
        proof = read_ownership_source(source)
        if proof is None:
            return
        source_text = VerifiedOwnershipSource(proof, source.text)
        subject_type = proof.subject.subject.kind
        if predicate == "project_owner" and subject_type == "project":
            spans = ownership_assertion_spans(source_text)
            if spans is None:
                raise ValueError("native benchmark graph owner lacks its exact project role")
            start, end = spans.owner
            owner = source.text[start:end]
        elif predicate == "service_owner" and subject_type == "service":
            owners = tuple(
                statement.object_text for statement in governed_entity_statements(source_text)
                if statement.predicate_id == "service_owner"
            )
            if len(owners) != 1:
                raise ValueError("native benchmark graph owner lacks its exact service role")
            owner, = owners
        else:
            raise ValueError("native benchmark graph ownership role disagrees with its authenticated subject")

        for entity_id, title, entity_type in (
            (subject_id, proof.subject.quote, subject_type), (object_id, owner, "person"),
        ):
            node = self._nodes[entity_id]
            if (
                _normalized(node.label) != _normalized(title)
                and (source_id, title) not in self._mentions[entity_id]
            ) or node.properties["entity_type"] not in {"unknown", entity_type}:
                raise ValueError("native benchmark graph ownership role disagrees with its retained entity")
            # A verified owner role can establish the display type before a
            # separate TypeEvidence record exists at this scope.
            node.properties["entity_type"] = entity_type
            node.source_record_ids = sorted(set(node.source_record_ids) | {source_id})

    def _verify_citations(self, key: str, kind: str, citation_ids: tuple[str, ...], sources: tuple[str, ...]) -> None:
        citation_sources: set[str] = set()
        for citation_id in citation_ids:
            observed = self._citations.get(citation_id)
            retained = self._native.get(("citation", citation_id))
            if (
                observed is None or observed.cited_record_id != key or observed.cited_record_kind != kind
                or not isinstance(retained, CitationRecord) or retained.cited_record_id != key
            ):
                raise ValueError("native benchmark graph citation does not bind its retained record")
            _quote(self._source(observed.source_id, observed.source_digest), observed.source_span)
            citation_sources.add(observed.source_id)
        if not citation_sources or citation_sources != set(sources):
            raise ValueError("native benchmark graph lacks exact citation source coverage")

    def _claim_lifecycle(
        self, row: ClaimAssertionStreamRecord,
    ) -> tuple[RecordLifecycleState, TimeInterval | None]:
        item = row.payload
        slot = item.assertion_key_at_recording.slot
        temporal = [
            entry.payload.projection for entry in self._stream
            if isinstance(entry, TemporalClaimProjectionStreamRecord)
            and entry.payload.projection.claim_slot_key == slot
        ]
        projections = temporal or [
            entry.payload.projection for entry in self._stream
            if isinstance(entry, TrustClaimProjectionStreamRecord) and entry.payload.projection.claim_slot_key == slot
        ]
        winning = {
            (interval.start, interval.end): interval
            for projection in projections
            if projection.outcome == "pass" and row.primary_key in projection.selected_assertion_ids
            and (interval := projection.valid_interval) is not None
        }
        intervals = _unite_intervals(tuple(winning.values()))
        at = self._reference_time
        current = next((interval for interval in intervals if interval.start <= at and (interval.end is None or at < interval.end)), None)
        if current is not None:
            return RecordLifecycleState.ACTIVE, current
        prior = [interval for interval in intervals if interval.end is not None and interval.end <= at]
        if prior:
            interval = prior[-1]
            successor = any(
                projection.selected_assertion_ids and row.primary_key not in projection.selected_assertion_ids
                and projection.valid_interval is not None
                and projection.valid_interval.start == interval.end
                for projection in projections
            )
            return (RecordLifecycleState.SUPERSEDED if successor else RecordLifecycleState.EXPIRED), interval
        if any(
            projection.outcome == "pass" and row.primary_key in projection.selected_assertion_ids
            and projection.valid_interval is None
            for projection in projections
        ):
            return RecordLifecycleState.ACTIVE, item.valid_interval
        return RecordLifecycleState.UNKNOWN, item.valid_interval

    def _action(self, row: ActionRevisionStreamRecord) -> None:
        item = row.payload
        retained = self._native.get(("action_revision", row.primary_key))
        if (
            not isinstance(retained, ActionRevision)
            or item.valid_interval != retained.valid_interval
            or item.temporal_decision_binding != retained.temporal_decision_binding
        ):
            raise ValueError("native benchmark graph action differs from its retained revision")
        target_ids = tuple(sorted({
            entity.entity_revision_id for binding in item.role_bindings
            if binding.endpoint_kind == "object" for entity in binding.entities
        }))
        branch_label = self._action_branch_label(row, retained) if not target_ids else None
        if not target_ids and (branch_label is None or item.execution_branch_id is None):
            raise ValueError("native benchmark graph action has no released target or branch")
        if any(target not in self._nodes for target in target_ids):
            raise ValueError("native benchmark graph action target is outside the authorized cohort")
        citation_ids = tuple(
            key for key, citation in self._citations.items()
            if citation.cited_record_id == row.primary_key and citation.cited_record_kind == "action_revision"
        )
        self._verify_citations(row.primary_key, "action_revision", citation_ids, item.source_ids)
        superseded = any(
            isinstance(other, ActionRevisionStreamRecord)
            and other.payload.logical_action_id == item.logical_action_id
            and other.payload.execution_branch_id == item.execution_branch_id
            and _action_time(item) < _action_time(other.payload) <= self._reference_time
            for other in self._stream
        )
        target_keys = [self._nodes[target].canonical_id or target for target in target_ids]
        properties = {
            "action_id": row.primary_key,
            "action_type": "action_state",
            "execution_status": item.action_state,
            "scope_key": self._scope(item.source_ids),
            "target_entity_ids": "|".join(target_keys),
        }
        if branch_label is not None and item.execution_branch_id is not None:
            properties.update(
                execution_branch_id=item.execution_branch_id,
                execution_branch_label=branch_label,
                target_entity_ids=item.execution_branch_id,
            )
            # The audit format represents a named branch as a task endpoint.
            # Its ID and label come from the native action branch commitment.
            branch = self._node(
                key=item.execution_branch_id, kind=MemoryGraphNodeType.ENTITY, label=branch_label,
                canonical_id=item.execution_branch_id, lifecycle=RecordLifecycleState.ACTIVE,
                properties={
                    "entity_type": "task", "normalized_name": _normalized(branch_label),
                    "scope_key": properties["scope_key"], "native_reference": "execution_branch_id",
                },
            )
            if branch.label != branch_label or branch.properties.get("scope_key") != properties["scope_key"]:
                raise ValueError("native benchmark graph branch has competing retained identities")
            branch.source_record_ids = sorted(set(branch.source_record_ids) | set(item.source_ids))
        self._node(
            key=row.primary_key, kind=MemoryGraphNodeType.ACTION, label=item.action_state,
            canonical_id=row.primary_key, source_ids=item.source_ids,
            lifecycle=RecordLifecycleState.SUPERSEDED if superseded else RecordLifecycleState.ACTIVE,
            properties=properties,
        )
        for target in target_ids:
            self._edge(MemoryGraphEdgeType.HAS_OBJECT, row.primary_key, target)
        if branch_label is not None and item.execution_branch_id is not None:
            self._edge(
                MemoryGraphEdgeType.HAS_OBJECT, row.primary_key, item.execution_branch_id,
                properties={"native_reference": "execution_branch_id"},
            )
        self._add_provenance(row.primary_key, item.source_ids)

    def _action_branch_label(self, row: ActionRevisionStreamRecord, retained: ActionRevision) -> str | None:
        item = row.payload
        operations = [
            operation for group in self._groups if group.operation_fence_binding.source_id in item.source_ids
            for operation in group.ordered_operation_inputs if operation.operation_id == retained.operation_id
        ]
        if len(operations) != 1:
            return None
        reduction = operations[0].reduction
        effect = reduction.effect_materialization.accepted_effect
        construction = reduction.native_compilation.operation_input.planning_construction_authority
        if not isinstance(effect, BootstrapNativeActionStateEffectV3) or construction is None:
            return None
        branch = effect.action_state.execution_branch
        verified = verify_scoped_action_transition(construction, effect.action_state)
        if branch is None or verified is None:
            return None
        coordinate, state = verified
        if (
            coordinate.branch_id != item.execution_branch_id
            or coordinate.action_id != item.logical_action_id
            or coordinate.revision_id(state) != row.primary_key
            or state.value != item.action_state
        ):
            raise ValueError("native benchmark graph action branch differs from its retained authority")
        quote = _quote(self._source(branch.span.source_id, construction.source_digest), branch.span)
        if quote != branch.quote:
            raise ValueError("native benchmark graph action branch differs from its retained source")
        return quote

    def _relation(self, row: RelationStreamRecord) -> tuple[str, ...]:
        item = row.payload
        edge_type = _ENTITY_RELATIONS.get(item.predicate_id)
        if edge_type is None:
            # Ordinary assertion topology comes from its claim.
            return ()
        retained = self._native.get(("relation_revision", row.primary_key))
        if (
            not isinstance(retained, RelationRevision)
            or item.predicate_id != retained.predicate_id
            or item.subject.entity_revision_id != retained.subject_entity_revision_id
            or item.object_entity is None or item.object_entity.entity_revision_id != retained.object_entity_revision_id
        ):
            raise ValueError("native benchmark graph relation differs from its retained revision")
        if len(item.supporting_claim_assertion_ids) != 1:
            raise ValueError("native benchmark graph relation lacks its released support")
        claim_id = item.supporting_claim_assertion_ids[0]
        supporting = self._nodes.get(claim_id)
        subject_id = item.subject.entity_revision_id
        object_id = item.object_entity.entity_revision_id
        endpoints = {
            (edge.edge_type, edge.target_node_id)
            for edge in self._edges if edge.source_node_id == claim_id
            and edge.edge_type in {MemoryGraphEdgeType.HAS_SUBJECT, MemoryGraphEdgeType.HAS_OBJECT}
        }
        if (
            supporting is None or supporting.node_type != MemoryGraphNodeType.CLAIM
            or endpoints != {(MemoryGraphEdgeType.HAS_SUBJECT, subject_id), (MemoryGraphEdgeType.HAS_OBJECT, object_id)}
            or supporting.properties.get("predicate_id") != item.predicate_id
            or set(supporting.source_record_ids) != set(item.source_ids)
        ):
            raise ValueError("native benchmark graph relation support differs from its directed record")
        self._edge(
            edge_type, subject_id, object_id,
            evidence=item.source_ids, edge_id=row.primary_key,
        )
        return (claim_id,)

    def _supersession_edges(self) -> None:
        by_slot: dict[SemanticClaimSlotKey, list[TemporalProjectionRecord]] = defaultdict(list)
        for row in self._stream:
            if not isinstance(row, TemporalClaimProjectionStreamRecord):
                continue
            record = row.payload.projection
            if (
                record.claim_slot_key is not None and record.valid_interval is not None
                and record.outcome == "pass" and len(record.selected_assertion_ids) == 1
            ):
                by_slot[record.claim_slot_key].append(record)
        emitted: set[tuple[str, str]] = set()
        conflicts: set[frozenset[str]] = set()
        for windows in by_slot.values():
            starts = defaultdict(list)
            for record in windows:
                assert record.valid_interval is not None
                starts[record.valid_interval.start].append(record)
            for former in windows:
                assert former.valid_interval is not None
                handoff = former.valid_interval.end
                if handoff is None or handoff > self._reference_time:
                    continue
                next_windows = starts[handoff]
                if len(next_windows) != 1:
                    continue
                current = next_windows[0]
                older_id, = former.selected_assertion_ids
                newer_id, = current.selected_assertion_ids
                pair = newer_id, older_id
                if newer_id == older_id or newer_id not in self._nodes or older_id not in self._nodes or pair in emitted:
                    continue
                claims = (self._native.get(("claim_assertion", claim_id)) for claim_id in pair)
                if not all(
                    isinstance(claim, ClaimAssertion) and claim.claim_identity is not None
                    and claim.claim_identity.predicate_state_rule.conflict_behavior == "compete_within_slot"
                    for claim in claims
                ):
                    continue
                newer = self._nodes[newer_id]
                self._edge(
                    MemoryGraphEdgeType.SUPERSEDES, newer_id, older_id,
                    evidence=tuple(newer.source_record_ids),
                    properties={
                        "predecessor_projection_id": former.projection_id,
                        "successor_projection_id": current.projection_id,
                    },
                )
                emitted.add(pair)
                sides = frozenset(pair)
                if sides not in conflicts:
                    evidence = _handoff_conflict_sources(current, newer, self._nodes[older_id], handoff)
                    if evidence is not None:
                        for source, target in (pair, (older_id, newer_id)):
                            self._edge(
                                MemoryGraphEdgeType.CONFLICTS_WITH, source, target,
                                evidence=evidence, properties={"competition_projection_id": current.projection_id},
                            )
                        conflicts.add(sides)


def _handoff_conflict_sources(
    projection: TemporalProjectionRecord, newer: MemoryGraphNode, older: MemoryGraphNode, at: datetime,
) -> tuple[str, ...] | None:
    evidence_by_id = {item.candidate_id: item for item in projection.evidence}
    winner = evidence_by_id.get(newer.node_id)
    retained = evidence_by_id.get(older.node_id)
    if (
        winner is None or retained is None
        or winner.authority_relation != "winner" or retained.authority_relation != "retained_noncurrent"
        or winner.source_id is None or winner.source_id not in newer.source_record_ids
        or retained.source_id is None or retained.source_id not in older.source_record_ids
        or winner.assertion_key is None or retained.assertion_key is None
        or winner.assertion_key.value == retained.assertion_key.value
    ):
        return None
    # Retained candidates also include expired assertions. The original
    # intervals must both cover the handoff to prove incompatible values.
    for interval in (winner.valid_interval, retained.valid_interval):
        if interval is None or interval.start > at or (interval.end is not None and interval.end <= at):
            return None
    return tuple(sorted({winner.source_id, retained.source_id}))


def _unite_intervals(intervals: Sequence[TimeInterval]) -> list[TimeInterval]:
    combined: list[TimeInterval] = []
    for interval in sorted(intervals, key=lambda value: value.start):
        tail = combined[-1] if combined else None
        if tail is None or (tail.end is not None and tail.end < interval.start):
            combined.append(interval)
        else:
            end = max(tail.end, interval.end) if tail.end is not None and interval.end is not None else None
            combined[-1] = TimeInterval(start=tail.start, end=end)
    return combined


def _action_time(item: ObservedActionRevision) -> datetime:
    return item.valid_interval.start if item.valid_interval is not None else item.system_interval.start


def _quote(source: CanonicalMemoryRecord, span: SourceSpanReference) -> str:
    proof = span.text_mapping_proof
    if (
        source.memory_id != span.source_id
        or sha256(source.text.encode("utf-8")).hexdigest() != span.retained_text_artifact.content_digest
        or not isinstance(proof, VerbatimTextArtifactMappingProof)
    ):
        raise ValueError("native benchmark graph cannot verify an exact retained quote")
    start = proof.retained_span.start + span.projection_span.start - proof.projection_span.start
    end = start + span.projection_span.end - span.projection_span.start
    quote = source.text[start:end]
    if not 0 <= start < end <= len(source.text) or sha256(quote.encode("utf-8")).hexdigest() != span.projection_span.substring_digest:
        raise ValueError("native benchmark graph quote differs from its retained source")
    return quote


def _scope_key(source: CanonicalMemoryRecord) -> str:
    proof = read_ownership_source(source)
    if proof is not None:
        if source.task_id != proof.subject.subject.task_id:
            raise ValueError("native benchmark graph source has conflicting task scopes")
        return source.task_id or "global"
    return MemoryScope(task_id=source.task_id, session_id=source.session_id, user_id=source.user_id).scope_key


def _normalized(value: str) -> str:
    return " ".join(value.casefold().split())
