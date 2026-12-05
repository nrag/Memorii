"""A long source analysis retains its existing fenced writer, or aborts."""

from __future__ import annotations

from datetime import timedelta
from threading import Event, Lock

from memorii.core.semantic_ingestion.contracts import BootstrapRecoveryUnavailableV3
from memorii.core.semantic_ingestion.source_normalization_lease import SelectedAnalysisLease
from tests.unit.core.semantic_ingestion.test_bootstrap_v3_recovery_reopen import (
    _pending_claim,
    _pending_claim_service,
    _probe_from_service,
)


def test_analysis_renews_past_original_expiry_and_fences_competing_writer(tmp_path):
    service, repository = _pending_claim_service(tmp_path)
    original = _pending_claim(service)
    current = original
    tick = original.issued_monotonic_tick
    server_time = original.issued_server_time
    lock = Lock()
    renewed_twice = Event()

    def snapshot():
        with lock:
            return current

    def now():
        claim = snapshot()
        return min(claim.expires_server_time,
                   claim.control_snapshot.control_record.operation_lease_binding.lease_expires_at) - timedelta(milliseconds=30)

    def renew():
        nonlocal current, tick, server_time
        with lock:
            # Advancing the trusted clock emulates slow model work without
            # spending minutes in the test. Each renewal remains in bounds.
            server_time += timedelta(seconds=25)
            tick += 25
            result = repository.renew_or_abort(claim=current, server_time=server_time, monotonic_tick=tick)
            if result.kind != "renewed":
                return False
            current = result.claim
            if server_time > original.expires_server_time:
                renewed_twice.set()
            return True

    with SelectedAnalysisLease(current=snapshot, renew=renew, now=now) as lease:
        assert renewed_twice.wait(5), "background fenced renewal did not advance"
        with lock:
            denial = repository.probe(probe=_probe_from_service(service), server_time=server_time,
                                      monotonic_tick=tick)
        assert isinstance(denial, BootstrapRecoveryUnavailableV3)
        assert denial.reason == "foreign_live_claim"
        final = lease.finish()
        assert final is not None
        assert final.claim_nonce == original.claim_nonce
        assert final.claim_digest != original.claim_digest
        assert final.issued_server_time > original.expires_server_time


def test_lost_renewal_aborts_before_final_claim(tmp_path):
    service, _ = _pending_claim_service(tmp_path)
    claim = _pending_claim(service)
    attempted = Event()

    def rejected():
        attempted.set()
        return False

    def near_expiry():
        return min(claim.expires_server_time,
                   claim.control_snapshot.control_record.operation_lease_binding.lease_expires_at) - timedelta(milliseconds=30)

    with SelectedAnalysisLease(current=lambda: claim, renew=rejected, now=near_expiry) as lease:
        assert attempted.wait(5)
        assert lease.finish() is None
