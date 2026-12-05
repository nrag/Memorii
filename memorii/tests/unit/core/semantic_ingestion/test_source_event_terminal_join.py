"""An event publication must belong to the exact finalized normalization."""

from types import SimpleNamespace

import pytest

from memorii.core.semantic_ingestion.source_event_state_read import event_state_terminal_joins


@pytest.mark.parametrize("altered", [None, "key", "request", "result", "terminal_replay", "identity_replay", "preparation", "fence"])
def test_terminal_join_rejects_a_substituted_event_publication(altered):
    request = SimpleNamespace(source_normalization_request="normalization-request",
        source_normalization_result="normalization-result", bootstrap_recovery_key=SimpleNamespace(preparation_fingerprint="prep"))
    publication = SimpleNamespace(request=request, recovery_key_digest="key",
                                  operation_fence_binding=SimpleNamespace(binding_digest="fence"))
    replay = SimpleNamespace(recovery_key_digest="key", source_normalization_request="normalization-request",
                             source_normalization_result="normalization-result", replay_digest="replay")
    identity = SimpleNamespace(normalization_replay_digest="replay", preparation_fingerprint="prep",
                               operation_fence_binding_digest="fence")
    canonical = SimpleNamespace(normalization_replay_digest="replay")
    terminal = SimpleNamespace(final_write_identity=identity, canonical_source_result=canonical)
    if altered == "key":
        replay.recovery_key_digest = "other"
    if altered == "request":
        replay.source_normalization_request = "other"
    if altered == "result":
        replay.source_normalization_result = "other"
    if altered == "terminal_replay":
        canonical.normalization_replay_digest = "other"
    if altered == "identity_replay":
        identity.normalization_replay_digest = "other"
    if altered == "preparation":
        identity.preparation_fingerprint = "other"
    if altered == "fence":
        identity.operation_fence_binding_digest = "other"
    assert event_state_terminal_joins(publication=publication, terminal=terminal, replay=replay) == (altered is None)
