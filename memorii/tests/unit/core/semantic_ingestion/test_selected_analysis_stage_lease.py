"""Selected analysis is verified before sealing the renewed atomic request."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import timedelta
from types import SimpleNamespace

from memorii.core.semantic_ingestion.contracts import (
    BootstrapRecoveryClaimV3,
    BootstrapSourceNormalizationResultV3,
    contract_digest,
)
from memorii.core.semantic_ingestion.source_normalization_stage import BootstrapV3SourceNormalizationStage

pytest_plugins = ("tests.unit.core.semantic_ingestion.test_source_mention_publication",)


def test_stage_seals_renewed_claim_after_host_preflight(monkeypatch, mention_publication):
    original, source, _record, overlay, _publication, journal = mention_publication
    first = original.bootstrap_recovery_claim
    fields = first.model_dump(mode="python", exclude={"claim_digest"})
    fields.update(issued_server_time=first.issued_server_time + timedelta(seconds=1),
                  expires_server_time=first.expires_server_time + timedelta(seconds=1),
                  issued_monotonic_tick=first.issued_monotonic_tick + 1,
                  expires_monotonic_tick=first.expires_monotonic_tick + 1,
                  renewal_count=first.renewal_count + 1)
    final = BootstrapRecoveryClaimV3(**fields, claim_digest=contract_digest(
        b"memorii.semantic-ingestion.bootstrap-recovery-claim.v3", fields))
    calls = []
    result = BootstrapSourceNormalizationResultV3.model_construct()

    class Publisher:
        @contextmanager
        def selected_sidecar_preflight(self, request, **sidecars):
            assert request == original
            assert sidecars["mention_publication"].overlay == overlay
            calls.append("preflight")
            yield
            calls.append("released")

        def normalize(self, request, **sidecars):
            calls.append("publish")
            assert request.bootstrap_recovery_claim == final
            assert request.normalization_request_core == original.normalization_request_core
            assert request.request_digest != original.request_digest
            assert sidecars["mention_publication"].request == request
            assert sidecars["mention_publication"].overlay == overlay
            return result

    def finish():
        assert calls == ["preflight"]
        calls.append("renew")
        return final

    stage = BootstrapV3SourceNormalizationStage(publisher=Publisher())
    monkeypatch.setattr(stage, "build_request", lambda _: original)
    monkeypatch.setattr("memorii.core.semantic_ingestion.source_mention_rederivation.build_selected_mention_overlay",
                        lambda **_: overlay)
    capability = SimpleNamespace(base_lanes=SimpleNamespace(selection=SimpleNamespace(selection_digest="a" * 64)),
                                 selection=SimpleNamespace(selection_digest="b" * 64))
    assert stage.normalize(SimpleNamespace(prepared_source=source), mention_capability=capability,
        mention_material=object(), mention_journal=journal, finish_claim=finish) is result
    assert calls == ["preflight", "renew", "publish", "released"]
