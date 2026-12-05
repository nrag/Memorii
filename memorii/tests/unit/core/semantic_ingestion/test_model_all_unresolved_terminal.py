"""All-unresolved source outcomes are durable and never graph success."""

from hashlib import sha256
from types import SimpleNamespace

import pytest
from memorii.core.memory_evolution.atomic_store import PreplanningStoreError, SemanticIngestionAtomicStore
from memorii.core.memory_evolution.bootstrap_profile import (
    BootstrapAdmissionPin,
    BootstrapProfileReleaseBuilder,
    BootstrapProfileReleaseVerifier,
)
from memorii.core.memory_evolution.ingestion_contracts import (
    DeliveryIdentity,
    DeliveryPrincipalBinding,
    OperationFenceBinding,
)
from memorii.core.memory_evolution.writer_admission import _is_model_all_unresolved_terminal_write
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.contracts import LanguageCandidate
from memorii.core.semantic_ingestion.model_graph_authority import (
    decode_all_unresolved_terminal,
    encode_all_unresolved_terminal,
)
from memorii.core.semantic_ingestion.model_prepared_source import (
    ModelPartialPreparedSourceV4,
    ModelTextPreparationRequest,
)
from memorii.core.semantic_ingestion.source_language_detection import SourceLanguageDecision
from memorii.domain.enums import CommitStatus, MemoryDomain
from tests.unit.core.semantic_ingestion.test_model_source_preparation import _producer


def test_all_unresolved_is_an_explicit_durable_terminal_without_graph_writes(tmp_path, monkeypatch):
    text = "NonEnglish text."
    _, observation, producer = _producer(tmp_path, monkeypatch, text, [0.001] * len(text))
    monkeypatch.setattr(producer, "_source_language_decision", lambda child: SourceLanguageDecision(
        "unsupported", None, sha256(child.encode()).hexdigest(), "d" * 64,
        (LanguageCandidate(language="fr", probability_ppm=950_000, model_fingerprint="d" * 64),),
    ))
    source = producer.prepare(ModelTextPreparationRequest.create(
        observation=observation, policy=producer.model_preparation_policy,
    ))
    assert isinstance(source, ModelPartialPreparedSourceV4) and not source.segments
    identity = DeliveryIdentity.create(DeliveryPrincipalBinding.create(
        principal_subject_id="p", tenant_partition_id="t", provider_identity="provider:test",
    ), "delivery")
    fence = OperationFenceBinding.create(operation_id="op", source_id=source.source_id,
                                         source_digest=source.source_digest, delivery_identity=identity)
    evidence = observation.bootstrap_language_evidence
    profile = BootstrapProfileReleaseVerifier.verify(payloads=BootstrapProfileReleaseBuilder.build(enabled=True).payloads, enabled=True)
    pin = BootstrapAdmissionPin.create(
        coordinate=profile.coordinate, profile_digest=profile.artifacts.profile_manifest.profile_digest,
        release_evidence_digest="f" * 64, bootstrap_language_evidence_digest=evidence.evidence_digest,
        source_id=source.source_id, source_digest=source.source_digest, operation_fence_binding_digest=fence.binding_digest,
    )
    release = SimpleNamespace(evidence_digest="f" * 64, model_dump=lambda **_: {"fixture": "verified"})
    prepared = CanonicalMemoryRecord(
        memory_id="prepared", domain=MemoryDomain.TRANSCRIPT, text="", content={
            "bootstrap_language_evidence": evidence.model_dump(mode="json"),
            "bootstrap_authority_pin": pin.model_dump(mode="json"),
            "bootstrap_release_evidence": release.model_dump(mode="json"),
        }, status=CommitStatus.COMMITTED, source_kind="semantic_ingestion_prepared_source",
    )
    writer = CanonicalMemoryRecord(memory_id="writer", domain=MemoryDomain.EXECUTION, text="", content={},
                                   status=CommitStatus.COMMITTED, source_kind="fixture_writer")

    class Plane:
        def __init__(self):
            self.records = {"prepared": prepared}
            self.writes = []

        def get_record(self, key):
            return self.records.get(key)

        def conditionally_write_records(self, records, *, preconditions, authorization, transaction_precondition):
            assert len(records) == 1 and len(preconditions) == 5 and authorization == "authorized"
            assert _is_model_all_unresolved_terminal_write(list(records))
            transaction_precondition()
            self.writes.extend(records)
            self.records.update({item.memory_id: item for item in records})

    plane = Plane()
    atomic = object.__new__(SemanticIngestionAtomicStore)
    atomic._memory_plane = plane
    atomic._writers = SimpleNamespace(require_current=lambda _: writer,
                                      _authorize_atomic=lambda *_args, **_kwargs: "authorized")
    atomic._write_capability = object()
    atomic._now = lambda: writer.timestamp
    atomic._current_bootstrap_release_verifier = SimpleNamespace(authorizes_model_partial_source=lambda value: value == source)
    atomic._prepared_source_record_id = lambda *_: "prepared"
    atomic.load_bootstrap_graph_prepared_view = lambda **_: source
    atomic._bootstrap_assertion_is_valid = lambda **_: True
    atomic._current_bootstrap_access_is_valid = lambda **_: True
    atomic._bootstrap_current_precondition = lambda **_: lambda: None
    kwargs = dict(source=source, operation_fence_binding=fence, authorization=SimpleNamespace(delivery_identity=identity),
                  release_evidence=release, release_assertion=object(), writer_binding=object())
    terminal = atomic.publish_model_all_unresolved_terminal(**kwargs)
    assert terminal.status == "unresolved" and terminal.source.unresolved == source.unresolved
    assert decode_all_unresolved_terminal(encode_all_unresolved_terminal(terminal)) == terminal
    assert atomic.publish_model_all_unresolved_terminal(**kwargs) == terminal
    assert atomic.load_model_all_unresolved_terminal(**kwargs) == terminal
    assert len(plane.writes) == 1 and plane.writes[0].source_kind == "semantic_ingestion_model_all_unresolved_terminal"
    atomic._current_bootstrap_access_is_valid = lambda **_: False
    with pytest.raises(PreplanningStoreError, match="authorization is unavailable"):
        atomic.load_model_all_unresolved_terminal(**kwargs)


def test_all_unresolved_capture_bootstrap_terminal_and_jsonl_reopen(tmp_path):
    from datetime import UTC, datetime

    from memorii.core.memory_evolution.bootstrap_profile import BootstrapAuthenticatedLanguageEvidence
    from memorii.core.memory_evolution.ingestion_contracts import AuthenticatedIngressContext
    from memorii.core.memory_evolution.source_admission import DeliveryAuthorizationRequest
    from memorii.core.memory_evolution.writer_admission import (
        SemanticWriterAdmissionStore,
        bounded_preplanning_ownership_manifest,
    )
    from memorii.core.memory_plane.service import MemoryPlaneService
    from memorii.core.memory_plane.store import JsonlMemoryPlaneStore
    from memorii.core.semantic_ingestion.hermes_captured_turn import HermesCapturedTurnSourceOwner
    from memorii.core.semantic_ingestion.model_prepared_source import (
        ModelEmptyLanguageRouteSetV1,
        ModelUnresolvedSourceRange,
    )
    from memorii.core.semantic_ingestion.model_sentence_segmentation import (
        ModelSegmentedSource,
        ModelSentenceSegmenter,
        SentenceSourceRange,
    )
    from tests.fixtures.semantic_ingestion.host_bootstrap_authority import (
        build_test_host_verified_bootstrap_release_evidence,
    )
    from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
        build_bootstrap_freeform_prepared_source,
    )
    from tests.unit.core.semantic_ingestion.test_hermes_captured_turn import _capture_fixture, _ledger
    from tests.unit.core.semantic_ingestion.test_model_sentence_segmentation import _Model, _policy

    path = tmp_path / "durable"
    plane, atomic, _, admission, binding, legacy_policy = _capture_fixture(
        tmp_path, plane=MemoryPlaneService(record_store=JsonlMemoryPlaneStore(path)),
    )
    accepted = admission.accepted
    text = accepted.observation.text
    legacy = build_bootstrap_freeform_prepared_source(
        source_id=accepted.source_id, source_digest=accepted.source_digest, source_text=text,
    )
    projection = legacy.semantic_text_projection
    parent, = projection.segments
    evidence = BootstrapAuthenticatedLanguageEvidence.create(
        source_id=accepted.source_id, source_digest=accepted.source_digest,
        original_text_digest=sha256(text.encode()).hexdigest(),
        delivery_principal_binding_digest=accepted.operation_fence_binding.delivery_principal_binding_digest,
        segment_governance_set_digest="b" * 64,
        governance_carrier_artifact_digest=legacy.governance_carrier_artifact.artifact_digest,
        segment_governance_carriers_digest=legacy.segment_governance_carriers.carrier_set_digest,
        message_admission_carriers_digest=legacy.message_admission_carriers.carrier_set_digest,
        language_declaration=None, language_evidence_kind="missing", language_evidence_trust="missing",
        language_governance_agreement="missing",
    )
    admission = admission.model_copy(update={"accepted": accepted.model_copy(update={
        "observation": accepted.observation.model_copy(update={"bootstrap_language_evidence": evidence}),
    })})
    policy = _policy()
    scores = [0.001] * len(text)
    scores[1] = 0.1
    proof = ModelSentenceSegmenter(policy=policy, model=_Model(scores)).segment(
        projection=projection, parent_segment_id=parent.segment_id,
    )
    assert proof.outcome == "uncertain"
    unresolved = ModelUnresolvedSourceRange(
        parent_segment_id=parent.segment_id, source_range=SentenceSourceRange(
            scalar_start=parent.projection_span.start, scalar_end=parent.projection_span.end,
            byte_start=0, byte_end=len(text.encode()), text_digest=sha256(text.encode()).hexdigest(),
        ), reason="sentence_uncertain", detector_model_fingerprint=None, candidates=(),
    )
    source = ModelPartialPreparedSourceV4.create(
        source_id=legacy.source_id, source_digest=legacy.source_digest, semantic_text=text,
        semantic_text_projection=projection, semantic_context=legacy.semantic_context,
        segment_language_routes=ModelEmptyLanguageRouteSetV1.create(source_id=legacy.source_id,
                                                                       source_digest=legacy.source_digest),
        segment_governance_carriers=legacy.segment_governance_carriers,
        message_admission_carriers=legacy.message_admission_carriers,
        governance_carrier_artifact=legacy.governance_carrier_artifact, sentence_spans=(), segments=(),
        token_spans=(), detected_proofs=(), preparation_policy=policy,
        segmentation=ModelSegmentedSource.create(projection=projection, parents=(proof,)),
        unresolved=(unresolved,), source_selection_digest="5" * 64, detector_fingerprint="6" * 64,
        status="partial", diagnostics=(),
    )
    verifier = SimpleNamespace(assert_current=lambda **_: None, authorizes_detected_route=lambda _: True,
                               authorizes_model_segmentation_policy=lambda p: p == policy,
                               authorizes_model_partial_source=lambda s: s == source)
    atomic._current_bootstrap_release_verifier = verifier
    owner = HermesCapturedTurnSourceOwner(atomic_store=atomic, preparation=SimpleNamespace(prepare=lambda _: source),
                                          policy=policy, writer_binding=lambda: binding)
    ledger = _ledger(admission, legacy_policy).model_copy(update={"preparation_fingerprint": source.preparation_fingerprint})
    assert owner.capture(admission=admission, ledger=ledger) == admission.accepted
    profile = BootstrapProfileReleaseVerifier.verify(payloads=BootstrapProfileReleaseBuilder.build(enabled=True).payloads, enabled=True)
    release = build_test_host_verified_bootstrap_release_evidence(
        profile=profile, external_root_digest="7" * 64, active_lifecycle_snapshot_digest="8" * 64,
        verified_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    fence = accepted.operation_fence_binding
    pin = BootstrapAdmissionPin.create(
        coordinate=profile.coordinate, profile_digest=profile.artifacts.profile_manifest.profile_digest,
        release_evidence_digest=release.evidence_digest, bootstrap_language_evidence_digest=evidence.evidence_digest,
        source_id=source.source_id, source_digest=source.source_digest, operation_fence_binding_digest=fence.binding_digest,
    )
    principal = DeliveryPrincipalBinding.create(principal_subject_id="principal:hermes-user",
                                               tenant_partition_id="tenant:hermes-user", provider_identity="hermes:local")
    authorization = DeliveryAuthorizationRequest(delivery_identity=accepted.delivery_identity, ingress=AuthenticatedIngressContext(
        delivery_principal_binding=principal, required_outcome_scopes=accepted.required_outcome_scopes,
        current_authorized_scopes=accepted.required_outcome_scopes,
    ))
    atomic._bootstrap_assertion_is_valid = lambda **_: True
    atomic._current_bootstrap_access_is_valid = lambda **_: True
    atomic._bootstrap_current_precondition = lambda **_: lambda: None
    assert atomic.publish_bootstrap_prepared_source_if_absent(
        prepared_source=source, authority_pin=pin, release_evidence=release, language_evidence=evidence,
        segment_proofs=(), operation_fence_binding=fence, authorization=authorization, release_assertion=None,
    ) == (source, 1)
    args = dict(source=source, operation_fence_binding=fence, authorization=authorization,
                release_evidence=release, release_assertion=None, writer_binding=binding)
    terminal = atomic.publish_model_all_unresolved_terminal(**args)
    assert terminal.status == "unresolved"
    reopened_plane = MemoryPlaneService(record_store=JsonlMemoryPlaneStore(path))
    reopened = SemanticIngestionAtomicStore(
        reopened_plane, SemanticWriterAdmissionStore(reopened_plane, bounded_preplanning_ownership_manifest()),
        current_bootstrap_release_verifier=verifier,
    )
    reopened._bootstrap_assertion_is_valid = lambda **_: True
    reopened._current_bootstrap_access_is_valid = lambda **_: True
    assert reopened.load_model_all_unresolved_terminal(**args) == terminal
    prepared_id = "semantic_ingestion:prepared_source:" + sha256(source.source_id.encode()).hexdigest()

    def read_prepared(_revision, records):
        snapshot = {item.memory_id: item for item in records}
        return reopened._load_prepared_source_record(
            snapshot[prepared_id], source.source_id, source.source_digest, snapshot_records=snapshot,
        )

    assert reopened_plane.read_snapshot_linearized(read_prepared) == source
    def reject_legacy_source(_revision, records):
        snapshot = {item.memory_id: item for item in records}
        return reopened.reload_admitted_model_all_unresolved(
            operation_fence=fence, source=snapshot[source.source_id], required_scopes=accepted.required_outcome_scopes,
            snapshot=snapshot, verified_profile=profile,
        )

    with pytest.raises(PreplanningStoreError, match="all-unresolved"):
        reopened_plane.read_snapshot_linearized(reject_legacy_source)
    assert not reopened_plane.list_records(source_kind="semantic_ingestion_bootstrap_graph_v3_member")
