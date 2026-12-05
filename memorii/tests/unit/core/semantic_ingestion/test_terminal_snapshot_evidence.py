"""A protected outcome release retains its exact terminal evidence closure."""

import pytest
from memorii.core.memory_evolution.atomic_store import (
    PreplanningStoreError,
    _decode_bootstrap_graph_terminal_execution_manifest,
)
from memorii.core.memory_evolution.ingestion_contracts import OperationFenceBinding
from memorii.core.provider.models import ProviderOperation
from memorii.core.semantic_ingestion.bootstrap_graph_host import BootstrapGraphHostBundleBuilder
from memorii.core.semantic_ingestion.contracts import (
    BootstrapGraphPlanAtomicMemberV3,
    BootstrapGraphTerminalReloadV3,
    encode_bootstrap_graph_atomic_member_payload_v3,
)
from tests.fixtures.semantic_ingestion.bootstrap_graph_v3_fixture import DeterministicBootstrapGraphAuthorityProviderV3
from tests.unit.core.semantic_ingestion.bootstrap_graph_production_roots_support import (
    graph_fact_proposal,
    provider_service,
)
from tests.unit.core.semantic_ingestion.test_semantic_provider_composition import (
    TEST_NOW,
    DeterministicTestHostBootstrapMaterialVerifier,
    _built_in_local_capability,
    _host_ingress,
    _v3_normalization_host_builder,
)


def test_verified_terminal_snapshot_returns_exact_members_and_group_primary(monkeypatch):
    normalization, _ = _v3_normalization_host_builder(proposal=graph_fact_proposal())
    service = provider_service(
        now_provider=lambda: TEST_NOW, host_bootstrap_capability=_built_in_local_capability(),
        host_bootstrap_material_verifier=DeterministicTestHostBootstrapMaterialVerifier(),
        source_normalization_host_bundle_builder=normalization,
        bootstrap_graph_host_bundle_builder=BootstrapGraphHostBundleBuilder(
            authority_provider=DeterministicBootstrapGraphAuthorityProviderV3(successful_calls=[]),
        ),
    )
    service.sync_event(operation=ProviderOperation.CHAT_USER_TURN, content="Atlas owner is Bob.",
                       operation_id="terminal-snapshot-proof", task_id="task:one", user_id="user:alice",
                       authenticated_host_ingress=_host_ingress())
    _, records = service._memory_plane.read_snapshot()
    snapshot = {record.memory_id: record for record in records}
    locator, = (record for record in records if record.source_kind == "semantic_ingestion_bootstrap_graph_v3_terminal_locator"
                and "handoff_digest" in record.content)
    terminal = BootstrapGraphTerminalReloadV3.model_validate(locator.content["reload"], strict=False)
    control, = (record for record in records if record.source_kind == "semantic_ingestion_preplanning_control"
                and record.content.get("control", {}).get("state") == "terminal")
    fence = OperationFenceBinding.model_validate(control.content["control"]["operation_fence"])
    monkeypatch.setattr(service._memory_plane, "get_record", lambda _: (_ for _ in ()).throw(AssertionError("live read")))
    evidence = service._semantic_atomic_store.admitted_source_terminal_evidence_records(
        operation_fence=fence, terminal=terminal, snapshot=snapshot,
    )
    kinds = {record.source_kind for record in evidence}
    assert {"semantic_ingestion_bootstrap_graph_v3_terminal_locator", "semantic_ingestion_bootstrap_graph_v3_manifest",
            "semantic_ingestion_bootstrap_graph_v3_terminal_control", "semantic_ingestion_bootstrap_graph_v3_terminal_identity",
            "semantic_ingestion_bootstrap_graph_v3_member", "semantic_ingestion_bootstrap_graph_v3_group_commit_primary"} <= kinds
    manifest_record, = (record for record in evidence if record.source_kind == "semantic_ingestion_bootstrap_graph_v3_manifest")
    members = tuple(BootstrapGraphPlanAtomicMemberV3.model_validate(item, strict=False)
                    for item in manifest_record.content["members"])
    execution_member, = (item for item in members if item.kind == "ingestion_execution_manifest")
    execution = _decode_bootstrap_graph_terminal_execution_manifest(execution_member.canonical_payload)
    native_wire = encode_bootstrap_graph_atomic_member_payload_v3(kind="ingestion_execution_manifest", artifact=execution)
    assert _decode_bootstrap_graph_terminal_execution_manifest(native_wire) == execution
    member = next(record for record in evidence if record.source_kind == "semantic_ingestion_bootstrap_graph_v3_member")
    incomplete = {key: value for key, value in snapshot.items() if key != member.memory_id}
    with pytest.raises(PreplanningStoreError):
        service._semantic_atomic_store.admitted_source_terminal_evidence_records(
            operation_fence=fence, terminal=terminal, snapshot=incomplete,
        )
