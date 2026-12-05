"""Real admission/control storage retains one source-bound candidate journal."""

from datetime import UTC, datetime, timedelta

from memorii.core.memory_evolution.admission import (
    SourceAdmissionAccepted,
    source_admission_record_content_digest,
)
from memorii.core.memory_evolution.atomic_store import SemanticIngestionAtomicStore
from memorii.core.memory_evolution.ingestion_contracts import OperationFenceBinding
from memorii.core.memory_evolution.record_projection import source_observation_from_record
from memorii.core.memory_evolution.writer_admission import (
    SemanticWriterAdmissionStore,
    _is_activated_stanza_only_write,
    bounded_preplanning_ownership_manifest,
)
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.store import JsonlMemoryPlaneStore
from memorii.core.semantic_ingestion.contracts import (
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.luna_project_assertion_transport import ProjectAssertionDispatchResult
from memorii.core.semantic_ingestion.luna_recovery_dispatch import LunaRecoveryDispatchProgressV2
from memorii.core.semantic_ingestion.stanza_only_publication import (
    StanzaOnlyPublicationV1,
    decode_stanza_only_publication_record,
    stanza_only_publication_record,
    validates_stanza_only_write,
)
from memorii.core.semantic_ingestion.stanza_only_runtime import StanzaOnlyRequestV1, StanzaOnlyRuntime
from memorii.core.semantic_ingestion.stanza_only_store import StanzaOnlyJournal
from tests.unit.core.semantic_ingestion.test_bootstrap_v3_recovery_reopen import (
    _host_ingress,
    _service,
    _sync,
    _v3_normalization_host_builder,
)
from tests.unit.core.semantic_ingestion.test_semantic_atomic_store import _handoff
from tests.unit.core.semantic_ingestion.test_stanza_only_runtime import _extractor


def test_claim_fenced_journal_publishes_candidate_and_replays_without_dispatch(tmp_path):
    now = datetime(2026, 1, 1, tzinfo=UTC)
    plane = MemoryPlaneService(record_store=JsonlMemoryPlaneStore(tmp_path / "journal.jsonl"))
    admission, fence = _handoff(plane)
    writers = SemanticWriterAdmissionStore(plane, bounded_preplanning_ownership_manifest(), now_provider=lambda: now)
    binding = writers.commit_binding(writers.create_initial_evidence_only(admission_id="writer-admission",
        writer_implementation_fingerprint="writer-fingerprint", graph_schema_fingerprint="schema-fingerprint"))
    store = SemanticIngestionAtomicStore(plane, writers, now_provider=lambda: now)
    store._publish_preplanning(admission=admission, writer_binding=binding)
    control = store.acquire_lease(operation_fence=fence, writer_binding=binding, execution_token="test",
                                  duration=timedelta(minutes=1))
    source = plane.get_record(fence.source_id)
    assert source is not None and control.lease is not None
    text = source.text
    request = StanzaOnlyRequestV1.for_source(source_id=source.memory_id, source_digest=fence.source_digest,
        source_text=text, language="en", selection_digest="a" * 64)
    allowed = True
    journal = StanzaOnlyJournal(atomic_store=store, admission=admission, request=request,
        writer_binding=control.writer_binding, active_lease=lambda: control.lease,
        is_authorized=lambda: allowed, verify_stanza=lambda _candidate, _text: False)
    assert journal.read() == (True, None)
    progress = LunaRecoveryDispatchProgressV2(profile_digest="a" * 64, request_digest=request.request_digest).reserve()
    assert progress is not None
    publication = StanzaOnlyPublicationV1.create(operation_fence=fence, operation_lease=store.lease_binding(control),
                                                  request=request, progress=progress, candidate=None)
    pending = stanza_only_publication_record(publication=publication, source=source)
    snapshot = plane.read_snapshot_linearized(lambda _revision, records: records)
    assert validates_stanza_only_write(records=(pending,), current=snapshot, now=store._now(),
                                       writer_binding=control.writer_binding)
    proposal = ProviderSemanticProposal(mentions=(
        ProviderMention(local_id="first", mention_quote="source", mention_context_quote=text),),
        facts=(ProviderFact(local_id="fact", predicate_id="responsible for", subject_entity_ref="first",
            object=ProviderEntityObject(entity_ref="first"), assertion_quote=text, predicate_anchor_quote="source",
            polarity="positive", commitment="asserted"),), abstained=False)
    calls = []
    def dispatch(_request, *, source_text, permit):
        assert source_text == text and permit()
        calls.append(1)
        return ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=proposal, response_bytes=b"ok")
    runtime = StanzaOnlyRuntime(extractor=_extractor([]), manifests={"en": ("c" * 64, "b" * 64)},
        selection_digest="a" * 64, is_authorized=lambda _request: allowed, dispatch=dispatch)
    first = runtime.extract(request=request, source_text=text, journal=journal)
    assert first is not None and first.candidate is not None
    assert journal.publish(first.candidate)
    record = plane.get_record(f"semantic_ingestion:stanza-only:{fence.binding_digest}")
    assert record is not None
    saved = decode_stanza_only_publication_record(record)
    assert saved.candidate == first.candidate and saved.candidate.semantic_status == "unverified"
    assert runtime.extract(request=request, source_text=text, journal=journal, allow_dispatch=False) == first
    assert calls == [1]
    allowed = False
    assert journal.read() == (False, None) and not journal.publish(first.candidate)


def test_activated_writer_accepts_only_admitted_live_journal_permit(tmp_path):
    builder, _ = _v3_normalization_host_builder()
    service = _service(storage=tmp_path / "activated.jsonl", builder=builder)
    _sync(service)
    plane, store, writers = service._memory_plane, service._semantic_atomic_store, service._semantic_writer_admission
    now = store._now()
    binding = service._provider_ingestion._current_writer_binding()
    index, = plane.list_records(source_kind="semantic_ingestion_admission_index")
    fence = OperationFenceBinding.model_validate(index.content["operation_fence_binding"])
    source = plane.get_record(fence.source_id)
    ingress = service._resolve_ingress(_host_ingress())
    assert source is not None and ingress is not None
    admission = SourceAdmissionAccepted(source_id=fence.source_id, source_digest=fence.source_digest,
        delivery_identity=fence.delivery_identity, required_outcome_scopes=ingress.required_outcome_scopes,
        admission_index_digest=source_admission_record_content_digest(index), operation_fence_binding=fence,
        observation=source_observation_from_record(source))
    store._publish_preplanning(admission=admission, writer_binding=binding)
    control = store.acquire_lease(operation_fence=fence, writer_binding=binding, execution_token="test",
                                  duration=timedelta(minutes=1))
    assert source is not None and control.lease is not None
    request = StanzaOnlyRequestV1.for_source(source_id=fence.source_id, source_digest=fence.source_digest,
        source_text=source.text, language="en", selection_digest="a" * 64)
    progress = LunaRecoveryDispatchProgressV2(profile_digest=request.selection_digest,
                                               request_digest=request.request_digest).reserve()
    assert progress is not None
    publication = StanzaOnlyPublicationV1.create(operation_fence=fence, operation_lease=store.lease_binding(control),
                                                  request=request, progress=progress, candidate=None)
    record = stanza_only_publication_record(publication=publication, source=source)
    snapshot = plane.read_snapshot_linearized(lambda _revision, records: records)
    assert _is_activated_stanza_only_write([record], snapshot, admissions=writers, now=now)
    assert not _is_activated_stanza_only_write([record], snapshot, admissions=writers,
                                               now=now + timedelta(minutes=2))
    without_index = tuple(item for item in snapshot if item.source_kind != "semantic_ingestion_admission_index")
    assert not _is_activated_stanza_only_write([record], without_index, admissions=writers, now=now)
