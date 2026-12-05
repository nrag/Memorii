"""Durable V3 recovery proof through the ordinary provider composition root."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import timedelta

import pytest
from memorii.core.memory_evolution.ingestion_contracts import encode_typed_value
from memorii.core.memory_evolution.writer_admission import SemanticWriterAdmissionError
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.memory_plane.store import (
    JsonlMemoryPlaneStore,
    MemoryPlanePrecondition,
    MemoryPlaneWriteAuthorization,
    RecordDigestPrecondition,
)
from memorii.core.provider.models import ProviderOperation
from memorii.core.provider.service import ProviderMemoryService
from memorii.core.semantic_ingestion.contracts import (
    BootstrapRecoveryClaimedV3,
    BootstrapRecoveryClaimV3,
    BootstrapRecoveryKeyV3,
    BootstrapRecoveryProbeV3,
    BootstrapRecoveryUnavailableV3,
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderSemanticProposal,
    contract_digest,
)
from memorii.core.semantic_ingestion.luna_recovery_dispatch import LunaRecoveryDispatchProgress
from tests.unit.core.semantic_ingestion.test_semantic_provider_composition import (
    TEST_NOW,
    DeterministicTestHostBootstrapMaterialVerifier,
    _built_in_local_capability,
    _deterministic_graph_bundle_builder,
    _host_ingress,
    _v3_normalization_host_builder,
)


def _atlas_owner_proposal() -> ProviderSemanticProposal:
    """The complete V3 proposal required for Found/consumed recovery cases."""
    return ProviderSemanticProposal(
        mentions=(
            ProviderMention(
                local_id="atlas",
                mention_quote="Atlas",
                mention_context_quote="Atlas owner is Bob.",
            ),
            ProviderMention(
                local_id="bob",
                mention_quote="Bob",
                mention_context_quote="Atlas owner is Bob.",
            ),
        ),
        facts=(
            ProviderFact(
                local_id="owner",
                predicate_id="owner_is",
                subject_entity_ref="atlas",
                object=ProviderEntityObject(entity_ref="bob"),
                assertion_quote="Atlas owner is Bob.",
                predicate_anchor_quote="owner",
                polarity="positive",
                commitment="asserted",
            ),
        ),
        abstained=False,
    )


def _service(*, storage, builder) -> ProviderMemoryService:
    return ProviderMemoryService._from_scenario_test_host(
        memory_plane=MemoryPlaneService(record_store=JsonlMemoryPlaneStore(storage)),
        now_provider=lambda: TEST_NOW,
        host_bootstrap_capability=_built_in_local_capability(scenario_test=True),
        host_bootstrap_material_verifier=DeterministicTestHostBootstrapMaterialVerifier(),
        source_normalization_host_bundle_builder=builder,
        bootstrap_graph_host_bundle_builder=_deterministic_graph_bundle_builder(),
    )


def _sync(
    service: ProviderMemoryService,
    *,
    operation_id: str = "bootstrap-v3-jsonl-lost-ack",
    task_id: str = "task:one",
):
    return service.sync_event(
        operation=ProviderOperation.CHAT_USER_TURN,
        content="Atlas owner is Bob.",
        operation_id=operation_id,
        task_id=task_id,
        user_id="user:alice",
        authenticated_host_ingress=_host_ingress(),
    )


class _NoBootstrapDerivationAuthority:
    """Leave a real issued claim pending without invoking a derived lane."""

    def build(self, *, invocation, handoff, recovery_claim):
        del invocation, handoff, recovery_claim
        return None


class _RecordingBootstrapDerivationAuthority:
    """Records the store-issued claim while delegating normal production work."""

    def __init__(self, delegate) -> None:
        self._delegate = delegate
        self.claims: list[BootstrapRecoveryClaimV3] = []

    def bind_publication_lease_lookup(self, lookup) -> None:
        self._delegate.bind_publication_lease_lookup(lookup)

    def build(self, *, invocation, handoff, recovery_claim):
        self.claims.append(recovery_claim)
        return self._delegate.build(
            invocation=invocation, handoff=handoff, recovery_claim=recovery_claim
        )


def _probe_from_service(service: ProviderMemoryService) -> BootstrapRecoveryProbeV3:
    marker = service._memory_plane.list_records(
        source_kind="semantic_ingestion_bootstrap_handoff_marker"
    )[0].content["marker"]
    runtime = service._provider_ingestion._semantic_runtime
    assert runtime is not None and runtime.prepared_source_repository is not None
    prepared = runtime.prepared_source_repository.load(
        source_id=marker["source_id"], source_digest=marker["source_digest"]
    )
    assert prepared is not None
    key_body = {
        "source_id": prepared.source_id,
        "source_digest": prepared.source_digest,
        "preparation_fingerprint": prepared.preparation_fingerprint,
        "operation_id": marker["operation_fence_binding"]["operation_id"],
        "operation_fence_digest": marker["operation_fence_binding"]["binding_digest"],
        "bootstrap_profile_manifest_digest": marker["release_evidence_digest"],
        "handoff_request_digest": marker["handoff_request_digest"],
    }
    key = BootstrapRecoveryKeyV3(
        **key_body,
        recovery_key_digest=contract_digest(
            b"memorii.semantic-ingestion.bootstrap-recovery-key.v3", key_body
        ),
    )
    probe_body = {
        "recovery_key": key,
        "handoff_marker_digest": marker["marker_digest"],
        "expected_predecessor_operation_generation": marker[
            "expected_predecessor_operation_generation"
        ],
        "expected_predecessor_artifact_generation": marker[
            "expected_predecessor_artifact_generation"
        ],
        "expected_predecessor_control_digest": marker[
            "expected_predecessor_control_digest"
        ],
    }
    return BootstrapRecoveryProbeV3(
        **probe_body,
        probe_digest=contract_digest(
            b"memorii.semantic-ingestion.bootstrap-recovery-probe.v3", probe_body
        ),
    )


def _pending_claim_service(
    tmp_path, *, recovery_lease_duration: timedelta | None = None,
) -> tuple[ProviderMemoryService, object]:
    builder, calls = _v3_normalization_host_builder()
    service = _service(
        storage=tmp_path / "pending-claim",
        builder=replace(builder, authority_provider=_NoBootstrapDerivationAuthority()),
    )
    if recovery_lease_duration is not None:
        service._semantic_atomic_store._bootstrap_recovery_operation_lease_duration = (
            recovery_lease_duration
        )
    result = _sync(service)
    assert result.blocked_reasons["semantic_ingestion"] == "source_alignment_authority_unavailable"
    assert calls == {"proposal": 0, "stanza": 0, "spacy": 0, "predicate": 0, "temporal": 0}
    runtime = service._provider_ingestion._semantic_runtime
    assert runtime is not None and runtime.source_normalization_host_bundle is not None
    return service, runtime.source_normalization_host_bundle.recovery_repository


def _pending_claim(service: ProviderMemoryService) -> BootstrapRecoveryClaimV3:
    content = service._memory_plane.list_records(
        source_kind="semantic_ingestion_bootstrap_v3_recovery_index"
    )[0].content
    return BootstrapRecoveryClaimV3.model_validate_json(
        json.dumps({name: content[name] for name in BootstrapRecoveryClaimV3.model_fields})
    )


def test_jsonl_live_claim_denies_second_probe_and_stale_renewal(tmp_path) -> None:
    """A pending claimant fences a fresh JSONL handle until it expires."""
    first, repository = _pending_claim_service(tmp_path)
    claim = _pending_claim(first)
    probe = _probe_from_service(first)

    denied = repository.probe(probe=probe, server_time=TEST_NOW, monotonic_tick=1)
    assert isinstance(denied, BootstrapRecoveryUnavailableV3)
    assert denied.reason == "foreign_live_claim"

    renewed = repository.renew_or_abort(
        claim=claim, server_time=TEST_NOW, monotonic_tick=2
    )
    assert renewed.kind == "renewed"
    stale = repository.renew_or_abort(
        claim=claim, server_time=TEST_NOW, monotonic_tick=3
    )
    assert stale.kind == "aborted"
    assert stale.reason == "foreign"

    stale_probe_body = probe.model_dump(mode="python", exclude={"probe_digest"})
    stale_probe_body["handoff_marker_digest"] = "0" * 64
    stale_probe = BootstrapRecoveryProbeV3(
        **stale_probe_body,
        probe_digest=contract_digest(
            b"memorii.semantic-ingestion.bootstrap-recovery-probe.v3", stale_probe_body
        ),
    )
    stale_fence = repository.probe(
        probe=stale_probe, server_time=TEST_NOW, monotonic_tick=3
    )
    assert isinstance(stale_fence, BootstrapRecoveryUnavailableV3)
    assert stale_fence.reason == "stale_predecessor"


def test_luna_dispatch_journal_uses_the_existing_claimed_recovery_index(tmp_path) -> None:
    service, repository = _pending_claim_service(tmp_path)
    claim = _pending_claim(service)
    profile_digest, request_digest = "a" * 64, "b" * 64
    progress = LunaRecoveryDispatchProgress(profile_digest=profile_digest, request_digest=request_digest)
    assert repository.read_luna_dispatches(claim=claim) == (True, None)
    previous = None
    for _ in range(3):
        reserved = progress.reserve()
        assert reserved is not None
        wire_reserved = reserved.model_dump(mode="json")
        assert repository.advance_luna_dispatches(claim=claim, expected=previous, updated=wire_reserved)
        assert not repository.begin_provider_attempt(claim=claim)
        assert not repository.advance_luna_dispatches(claim=claim, expected=previous, updated=wire_reserved)
        assert repository.read_luna_dispatches(claim=claim) == (True, wire_reserved)
        completed = reserved.complete("retryable_failure")
        assert completed is not None
        previous = completed.model_dump(mode="json")
        assert repository.advance_luna_dispatches(claim=claim, expected=wire_reserved, updated=previous)
        progress = completed
    assert progress.recovery_permitted
    assert repository.read_luna_dispatches(claim=claim) == (True, previous)
    assert not repository.advance_luna_dispatches(
        claim=claim, expected=previous,
        updated={"profile_digest": profile_digest, "request_digest": request_digest, "dispatches": ["reserved"]},
    )


def test_multi_segment_journal_cas_enforces_one_ordered_budget(tmp_path) -> None:
    from memorii.core.semantic_ingestion.luna_recovery_dispatch import LunaRecoveryDispatchBatch

    service, repository = _pending_claim_service(tmp_path)
    claim = _pending_claim(service)
    first = LunaRecoveryDispatchProgress(profile_digest="a" * 64, request_digest="b" * 64)
    second = LunaRecoveryDispatchProgress(profile_digest="a" * 64, request_digest="c" * 64)
    reserved = first.reserve()
    assert reserved is not None
    batch = LunaRecoveryDispatchBatch(request_digests=(first.request_digest, second.request_digest), segments=(reserved,))
    initial = batch.model_dump(mode="json")
    assert repository.advance_luna_dispatches(claim=claim, expected=None, updated=initial)
    assert repository.read_luna_dispatches(claim=claim) == (True, initial)
    assert not repository.begin_provider_attempt(claim=claim)
    assert not service._semantic_atomic_store.can_resume_bootstrap_luna_dispatches(
        recovery_key_digest=claim.recovery_key_digest, profile_digest="a" * 64,
    )
    assert service._semantic_atomic_store.can_resume_bootstrap_luna_dispatches(
        recovery_key_digest=claim.recovery_key_digest, profile_digest="a" * 64, allow_incomplete_batch=True,
    )
    assert not service._semantic_atomic_store.can_resume_bootstrap_luna_dispatches(
        recovery_key_digest=claim.recovery_key_digest, profile_digest="d" * 64, allow_incomplete_batch=True,
    )
    completed = reserved.complete("retryable_failure")
    assert completed is not None
    updated = batch.model_copy(update={"segments": (completed,)}).model_dump(mode="json")
    assert repository.advance_luna_dispatches(claim=claim, expected=initial, updated=updated)
    assert not repository.advance_luna_dispatches(claim=claim, expected=initial, updated=updated)
    second_reservation = second.reserve()
    assert second_reservation is not None
    premature = batch.model_copy(update={"segments": (completed, second_reservation)}).model_dump(mode="json")
    assert not repository.advance_luna_dispatches(claim=claim, expected=updated, updated=premature)
    assert repository.read_luna_dispatches(claim=claim) == (True, updated)


@pytest.mark.parametrize("authorized", [True, False])
def test_expired_luna_claim_recovery_requires_same_live_profile(tmp_path, monkeypatch, authorized) -> None:
    service, repository = _pending_claim_service(tmp_path, recovery_lease_duration=timedelta(minutes=2))
    claim = _pending_claim(service)
    profile_digest = "a" * 64
    reserved = LunaRecoveryDispatchProgress(profile_digest=profile_digest, request_digest="b" * 64).reserve()
    assert reserved is not None
    saved = reserved.model_dump(mode="json")
    assert repository.advance_luna_dispatches(claim=claim, expected=None, updated=saved)
    store = service._semantic_atomic_store
    store.bind_luna_recovery_authority(
        profile_digest=profile_digest if authorized else "c" * 64, is_current=lambda: True,
    )
    expires = claim.control_snapshot.control_record.operation_lease_binding.lease_expires_at
    monkeypatch.setattr(store, "_now", lambda: expires)
    result = repository.probe(probe=_probe_from_service(service), server_time=expires, monotonic_tick=180)
    if not authorized:
        assert isinstance(result, BootstrapRecoveryUnavailableV3) and result.reason == "lease_unavailable"
        return
    assert isinstance(result, BootstrapRecoveryClaimedV3)
    assert result.claim.claim_nonce != claim.claim_nonce
    assert repository.read_luna_dispatches(claim=result.claim) == (True, saved)


@pytest.mark.parametrize("race", ["operation_digest", "expired_claim"])
def test_luna_dispatch_cas_checks_the_same_live_operation_and_lease(tmp_path, monkeypatch, race) -> None:
    service, repository = _pending_claim_service(tmp_path)
    claim = _pending_claim(service)
    reserved = LunaRecoveryDispatchProgress(profile_digest="a" * 64, request_digest="b" * 64).reserve()
    assert reserved is not None
    original = service._memory_plane.conditionally_write_records
    calls = 0
    server_time = TEST_NOW
    monkeypatch.setattr(repository._atomic_store, "_now", lambda: server_time)

    def race_at_write(records, *, preconditions, authorization):
        nonlocal calls, server_time
        calls += 1
        recovery_guard, operation_guard = preconditions
        assert isinstance(operation_guard, RecordDigestPrecondition)
        assert operation_guard.memory_id != recovery_guard.memory_id
        if race == "operation_digest":
            replaced = RecordDigestPrecondition(memory_id=operation_guard.memory_id, expected_digest="0" * 64)
            return original(records, preconditions=(recovery_guard, replaced), authorization=authorization)
        server_time = claim.expires_server_time
        try:
            return original(records, preconditions=preconditions, authorization=authorization)
        finally:
            server_time = TEST_NOW

    monkeypatch.setattr(service._memory_plane, "conditionally_write_records", race_at_write)
    assert not repository.advance_luna_dispatches(claim=claim, expected=None, updated=reserved.model_dump(mode="json"))
    assert calls == 1
    assert repository.read_luna_dispatches(claim=claim) == (True, None)


def test_recovery_renewal_rejects_a_control_substituted_from_another_operation(
    tmp_path, monkeypatch
) -> None:
    """A renewal cannot pair one claim with another operation's control."""
    service, repository = _pending_claim_service(tmp_path)
    claim = _pending_claim(service)
    _sync(service, operation_id="bootstrap-v3-other-operation", task_id="task:two")
    foreign_control = next(
        record
        for record in service._memory_plane.list_records(
            source_kind="semantic_ingestion_preplanning_control"
        )
        if record.content["control"]["operation_fence"]["operation_id"]
        == "bootstrap-v3-other-operation"
    )

    captured_records: tuple[CanonicalMemoryRecord, ...] | None = None
    captured_preconditions: tuple[MemoryPlanePrecondition, ...] | None = None
    captured_authorization: MemoryPlaneWriteAuthorization | None = None
    original = service._memory_plane.conditionally_write_records

    class _RenewalCaptured(Exception):
        pass

    def capture_renewal(
        records: tuple[CanonicalMemoryRecord, ...],
        *,
        preconditions: tuple[MemoryPlanePrecondition, ...] = (),
        authorization: MemoryPlaneWriteAuthorization | None = None,
    ) -> int:
        nonlocal captured_records, captured_preconditions, captured_authorization
        if (
            len(records) == 2
            and records[1].source_kind
            == "semantic_ingestion_bootstrap_v3_recovery_index"
        ):
            captured_records = records
            captured_preconditions = preconditions
            captured_authorization = authorization
            raise _RenewalCaptured
        return original(
            records, preconditions=preconditions, authorization=authorization
        )

    monkeypatch.setattr(
        service._memory_plane, "conditionally_write_records", capture_renewal
    )
    with pytest.raises(_RenewalCaptured):
        repository.renew_or_abort(
            claim=claim, server_time=TEST_NOW, monotonic_tick=2
        )

    assert captured_records is not None
    assert captured_preconditions is not None
    before = service._memory_plane.read_write_snapshot()
    with pytest.raises(SemanticWriterAdmissionError):
        original(
            (foreign_control, captured_records[1]),
            preconditions=captured_preconditions,
            authorization=captured_authorization,
        )
    assert service._memory_plane.read_write_snapshot() == before


def test_jsonl_expired_claim_reclaims_ready_control_with_a_new_nonce(tmp_path) -> None:
    """Expiry reclaims the existing ready control; it never replays handoff."""
    service, repository = _pending_claim_service(tmp_path)
    first = _pending_claim(service)
    probe = _probe_from_service(service)

    exact_expiry = repository.probe(
        probe=probe,
        server_time=first.expires_server_time,
        monotonic_tick=first.expires_monotonic_tick,
    )
    assert isinstance(exact_expiry, BootstrapRecoveryClaimedV3)
    second = exact_expiry.claim
    assert second.claim_nonce != first.claim_nonce
    assert second.claim_digest != first.claim_digest
    assert second.renewal_count == 0
    assert second.control_snapshot == first.control_snapshot

    before_expiry = repository.probe(
        probe=probe,
        server_time=second.expires_server_time - timedelta(microseconds=1),
        monotonic_tick=second.expires_monotonic_tick - 1,
    )
    assert isinstance(before_expiry, BootstrapRecoveryUnavailableV3)
    assert before_expiry.reason == "foreign_live_claim"


def test_fifteen_minute_recovery_lease_expires_before_a_new_claim_is_issued(tmp_path) -> None:
    """The local fifteen-minute recovery window fails closed at its exact expiry."""
    service, repository = _pending_claim_service(
        tmp_path, recovery_lease_duration=timedelta(minutes=15),
    )
    first = _pending_claim(service)
    probe = _probe_from_service(service)

    assert first.control_snapshot.control_record.operation_lease_binding.lease_expires_at == (
        TEST_NOW + timedelta(minutes=15)
    )
    before_expiry = repository.probe(
        probe=probe,
        server_time=first.expires_server_time - timedelta(microseconds=1),
        monotonic_tick=first.expires_monotonic_tick - 1,
    )
    assert isinstance(before_expiry, BootstrapRecoveryUnavailableV3)
    assert before_expiry.reason == "foreign_live_claim"

    exact_expiry = repository.probe(
        probe=probe,
        server_time=first.expires_server_time,
        monotonic_tick=first.expires_monotonic_tick,
    )
    assert isinstance(exact_expiry, BootstrapRecoveryClaimedV3)
    assert exact_expiry.claim.claim_nonce != first.claim_nonce


def test_jsonl_crash_before_publish_cas_keeps_only_the_live_claim(tmp_path) -> None:
    """A stop after probe cannot fabricate a Found recovery outcome."""
    service, repository = _pending_claim_service(tmp_path)
    claim = _pending_claim(service)

    assert repository.reload_found(recovery_key_digest=claim.recovery_key_digest) is None
    state = service._memory_plane.list_records(
        source_kind="semantic_ingestion_bootstrap_v3_recovery_index"
    )[0].content
    assert state["state"] == "claimed"
    assert state["claim_digest"] == claim.claim_digest


def test_jsonl_consumed_claim_cannot_renew_after_found(tmp_path) -> None:
    """The claim consumed by generation-three publication has no replay path."""
    builder, calls = _v3_normalization_host_builder(proposal=_atlas_owner_proposal())
    recording_authority = _RecordingBootstrapDerivationAuthority(builder.authority_provider)
    service = _service(
        storage=tmp_path / "consumed-claim",
        builder=replace(builder, authority_provider=recording_authority),
    )

    _sync(service)
    assert calls == {"proposal": 1, "stanza": 1, "spacy": 1, "predicate": 1, "temporal": 1}
    assert len(recording_authority.claims) == 1
    runtime = service._provider_ingestion._semantic_runtime
    assert runtime is not None and runtime.source_normalization_host_bundle is not None
    replay = runtime.source_normalization_host_bundle.recovery_repository.renew_or_abort(
        claim=recording_authority.claims[0], server_time=TEST_NOW, monotonic_tick=2
    )
    assert replay.kind == "aborted"
    assert replay.reason == "consumed"


def test_jsonl_fresh_provider_reopens_v3_found_without_reinvoking_any_lane(tmp_path) -> None:
    """A lost acknowledgement reuses byte-identical V3 and terminal closures."""
    first_builder, first_calls = _v3_normalization_host_builder(
        proposal=_atlas_owner_proposal()
    )
    first = _service(storage=tmp_path / "plane", builder=first_builder)
    first_result = _sync(first)
    assert first_calls == {
        "proposal": 1,
        "stanza": 1,
        "spacy": 1,
        "predicate": 1,
        "temporal": 1,
    }
    recovery_records = first._memory_plane.list_records(
        source_kind="semantic_ingestion_bootstrap_v3_recovery_index"
    )
    assert len(recovery_records) == 1
    found_bytes = encode_typed_value(recovery_records[0].content)
    control = first._memory_plane.list_records(
        source_kind="semantic_ingestion_preplanning_control"
    )[0].content["control"]

    # A new store handle and service instance simulate process loss after the
    # first commit but before its caller receives the acknowledgement.
    second_builder, second_calls = _v3_normalization_host_builder(
        proposal=_atlas_owner_proposal()
    )
    second = _service(storage=tmp_path / "plane", builder=second_builder)
    second_result = _sync(second)

    assert second_calls == {
        "proposal": 0,
        "stanza": 0,
        "spacy": 0,
        "predicate": 0,
        "temporal": 0,
    }
    assert second_result.blocked_reasons == first_result.blocked_reasons
    reopened_recovery = second._memory_plane.list_records(
        source_kind="semantic_ingestion_bootstrap_v3_recovery_index"
    )
    assert len(reopened_recovery) == 1
    assert encode_typed_value(reopened_recovery[0].content) == found_bytes
    first_members = tuple(
        record.model_dump(mode="python")
        for record in first._memory_plane.list_records(
            source_kind="semantic_ingestion_generation_member"
        )
    )
    second_members = tuple(
        record.model_dump(mode="python")
        for record in second._memory_plane.list_records(
            source_kind="semantic_ingestion_generation_member"
        )
    )
    assert second_members == first_members
    assert control["state"] == "terminal"
