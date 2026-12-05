"""Slow qualification retains its dispatch reservation under the same claim."""

from datetime import timedelta
from hashlib import sha256
from threading import Event, RLock, current_thread

from memorii.core.semantic_ingestion.contracts import BootstrapRecoveryUnavailableV3, ProviderSemanticProposal
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.luna_project_assertion_transport import ProjectAssertionDispatchResult
from memorii.core.semantic_ingestion.luna_stanza_recovery import LunaStanzaProjectAssertionRecovery
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.semantic_ingestion.source_normalization_execution import _ClaimLunaDispatchJournal
from memorii.core.semantic_ingestion.source_normalization_lease import SelectedAnalysisLease
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)
from tests.unit.core.semantic_ingestion.test_bootstrap_v3_recovery_reopen import (
    _pending_claim,
    _pending_claim_service,
    _probe_from_service,
)
from tests.unit.core.semantic_ingestion.test_luna_stanza_recovery import _Journal


def test_slow_dispatch_qualification_renews_same_claim_and_dispatches_once(tmp_path):
    service, repository = _pending_claim_service(tmp_path)
    original = _pending_claim(service)
    current = original
    clock = original.issued_server_time
    tick = original.issued_monotonic_tick
    lock = RLock()
    past_original_expiry = Event()

    def snapshot():
        with lock:
            return current

    def now():
        claim = snapshot()
        return min(claim.expires_server_time,
                   claim.control_snapshot.control_record.operation_lease_binding.lease_expires_at) - timedelta(milliseconds=30)

    def renew():
        nonlocal current, clock, tick
        with lock:
            clock += timedelta(seconds=25)
            tick += 25
            result = repository.renew_or_abort(claim=current, server_time=clock, monotonic_tick=tick)
            if result.kind != "renewed":
                return False
            current = result.claim
            if clock > original.expires_server_time:
                past_original_expiry.set()
            return True

    def active():
        return snapshot() if renew() else None

    journal = _ClaimLunaDispatchJournal(repository, active, lock)
    text = "Lina repaired Orion."
    source = build_bootstrap_freeform_prepared_source(source_id="source:dispatch-lease", source_text=text,
                                                       source_digest=sha256(text.encode()).hexdigest())
    material = CurrentBootstrapV3RequestMaterializer(
        resource_policy=VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    ).materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    dispatches = []

    def dispatch(_request, *, permit):
        assert permit()
        dispatches.append("luna")
        assert past_original_expiry.wait(5)
        with lock:
            denied = repository.probe(probe=_probe_from_service(service), server_time=clock, monotonic_tick=tick)
        assert isinstance(denied, BootstrapRecoveryUnavailableV3) and denied.reason == "foreign_live_claim"
        return ProjectAssertionDispatchResult("abstained", dispatched=True,
            proposal=ProviderSemanticProposal(abstained=True), response_bytes=b"{}")

    controller = LunaStanzaProjectAssertionRecovery(profile_digest="a" * 64, analyzer_manifest_digest="b" * 64,
        request_is_authorized=lambda _: True, dispatch=dispatch, recover=lambda _: None)
    with SelectedAnalysisLease(current=snapshot, renew=renew, now=now) as lease:
        result = controller.propose(request=request, journal=journal)
        assert result is not None and result.origin == "luna"
        assert lease.finish() is not None
    assert dispatches == ["luna"]
    assert repository.read_luna_dispatches(claim=original) == (False, None)
    resumed = controller.propose(request=request, journal=journal, allow_dispatch=False)
    assert resumed is not None and resumed.origin == "luna"
    assert dispatches == ["luna"]


def test_lost_renewal_keeps_reservation_and_never_redispatches(tmp_path):
    service, repository = _pending_claim_service(tmp_path)
    claim = _pending_claim(service)
    reserved, lost = Event(), Event()
    lock = RLock()

    def now():
        return min(claim.expires_server_time,
                   claim.control_snapshot.control_record.operation_lease_binding.lease_expires_at) - timedelta(milliseconds=30)

    def renew():
        if current_thread().name == "memorii-selected-analysis-lease":
            assert reserved.wait(5)
            lost.set()
            return False
        return not lost.is_set()

    journal = _ClaimLunaDispatchJournal(repository, lambda: claim if renew() else None, lock)
    text = "Lina repaired Orion."
    source = build_bootstrap_freeform_prepared_source(source_id="source:dispatch-lost", source_text=text,
                                                       source_digest=sha256(text.encode()).hexdigest())
    material = CurrentBootstrapV3RequestMaterializer(
        resource_policy=VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    ).materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    dispatches = []

    def dispatch(_request, *, permit):
        assert permit()
        dispatches.append("luna")
        reserved.set()
        assert lost.wait(5)
        return ProjectAssertionDispatchResult("abstained", dispatched=True,
            proposal=ProviderSemanticProposal(abstained=True), response_bytes=b"{}")

    controller = LunaStanzaProjectAssertionRecovery(profile_digest="a" * 64, analyzer_manifest_digest="b" * 64,
        request_is_authorized=lambda _: True, dispatch=dispatch, recover=lambda _: None)
    with SelectedAnalysisLease(current=lambda: claim, renew=renew, now=now) as lease:
        assert controller.propose(request=request, journal=journal) is None
        assert lease.finish() is None
    readable, retained = repository.read_luna_dispatches(claim=claim)
    assert readable and retained["dispatches"] == ["reserved"]
    recovered = controller.propose(request=request, journal=_Journal(retained), allow_dispatch=False)
    assert recovered is not None and recovered.origin == "source_only"
    assert dispatches == ["luna"]
