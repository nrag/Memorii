import hashlib
import json
from importlib.metadata import version
from typing import get_args

import pytest

from memorii.core.semantic_ingestion.contracts import ProviderSemanticProposal
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    LunaPrimaryDispatchEvidence,
    LunaRecoveryDispatchProgress,
    is_luna_recovery_dispatch_transition,
)


def _initial() -> LunaRecoveryDispatchProgress:
    return LunaRecoveryDispatchProgress(profile_digest="a" * 64, request_digest="b" * 64)


def _wire(progress: LunaRecoveryDispatchProgress) -> dict[str, object]:
    return progress.model_dump(mode="json")


def test_v1_progress_and_batch_serialization_remain_unchanged():
    from memorii.core.semantic_ingestion.luna_recovery_dispatch import DispatchState, LunaRecoveryDispatchBatch

    def digest_schema(model):
        encoded = json.dumps(model.model_json_schema(), sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(encoded).hexdigest()

    assert hashlib.sha256(_initial().model_dump_json().encode()).hexdigest() == (
        "a527f3db544bb46d5623f5261d74b516ebfba9df491817c0d8fbb96f39283f78"
    )
    assert get_args(DispatchState) == ("reserved", "retryable_failure", "accepted", "abstained", "rejected")
    assert LunaRecoveryDispatchBatch.model_fields["segments"].annotation == tuple[LunaRecoveryDispatchProgress, ...]
    # JSON Schema rendering can vary between supported Pydantic releases.
    if version("pydantic") == "2.14.4":
        assert digest_schema(LunaRecoveryDispatchProgress) == (
            "4c676ea633b1dbd044ec6ca41853d531d1e9a6ae0b35c768c24e408785709722"
        )
        assert digest_schema(LunaRecoveryDispatchBatch) == (
            "5a3df2da10bf3696b138c42a7e0195d977b4260f730d7454f9e97dda6a5190c6"
        )


def test_recovery_requires_three_confirmed_retryable_dispatch_failures() -> None:
    progress = _initial()
    for ordinal in range(1, 4):
        reserved = progress.reserve()
        assert reserved is not None and len(reserved.dispatches) == ordinal
        assert is_luna_recovery_dispatch_transition(_wire(progress), _wire(reserved))
        assert reserved.reserve() is None
        assert not reserved.recovery_permitted
        completed = reserved.complete("retryable_failure")
        assert completed is not None
        assert is_luna_recovery_dispatch_transition(_wire(reserved), _wire(completed))
        assert completed.recovery_permitted == (ordinal == 3)
        progress = completed
    assert progress.reserve() is None


@pytest.mark.parametrize("outcome", ["accepted", "abstained", "rejected"])
def test_terminal_result_closes_recovery(outcome) -> None:
    reserved = _initial().reserve()
    assert reserved is not None
    evidence = None if outcome == "rejected" else LunaPrimaryDispatchEvidence(
        proposal=ProviderSemanticProposal(abstained=outcome == "abstained"),
        artifact_digest="d" * 64,
    )
    terminal = reserved.complete(outcome, primary_evidence=evidence)
    assert terminal is not None and not terminal.recovery_permitted
    assert is_luna_recovery_dispatch_transition(_wire(reserved), _wire(terminal))
    assert terminal.reserve() is None and terminal.complete("retryable_failure") is None


def test_transition_rejects_invented_failure_or_substituted_binding() -> None:
    reserved = _initial().reserve()
    assert reserved is not None
    assert is_luna_recovery_dispatch_transition(None, _wire(reserved))
    assert not is_luna_recovery_dispatch_transition(None, {
        **_wire(reserved), "dispatches": ["retryable_failure"],
    })
    assert not is_luna_recovery_dispatch_transition(_wire(reserved), {
        **_wire(reserved), "profile_digest": "c" * 64, "dispatches": ["retryable_failure"],
    })
    assert not is_luna_recovery_dispatch_transition(_wire(reserved), {
        **_wire(reserved), "request_digest": "c" * 64, "dispatches": ["retryable_failure"],
    })


def test_segment_batch_requires_ordered_independent_permits() -> None:
    from memorii.core.semantic_ingestion.luna_recovery_dispatch import LunaRecoveryDispatchBatch

    first = LunaRecoveryDispatchProgress(profile_digest="a" * 64, request_digest="b" * 64)
    second = LunaRecoveryDispatchProgress(profile_digest="a" * 64, request_digest="c" * 64)
    first_reserved = first.reserve()
    assert first_reserved is not None
    batch = LunaRecoveryDispatchBatch(request_digests=(first.request_digest, second.request_digest), segments=(first_reserved,))
    assert is_luna_recovery_dispatch_transition(None, batch.model_dump(mode="json"))
    assert not batch.resumable_without_egress
    first_failure = first_reserved.complete("retryable_failure")
    assert first_failure is not None
    next_batch = batch.model_copy(update={"segments": (first_failure,)})
    assert is_luna_recovery_dispatch_transition(batch.model_dump(mode="json"), next_batch.model_dump(mode="json"))
    second_reserved = second.reserve()
    assert second_reserved is not None
    premature = next_batch.model_copy(update={"segments": (first_failure, second_reserved)})
    assert not is_luna_recovery_dispatch_transition(next_batch.model_dump(mode="json"), premature.model_dump(mode="json"))
    assert not is_luna_recovery_dispatch_transition(
        batch.model_dump(mode="json"), {"kind": "segment_batch", "request_digests": ["b" * 64, "d" * 64],
                                      "segments": [first_failure.model_dump(mode="json")]},
    )


def test_open_qualification_batch_uses_versioned_progress_and_replays():
    from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
        LunaRecoveryDispatchBatchV2,
        LunaRecoveryDispatchProgressV2,
        parse_luna_dispatch_batch,
    )

    progress = LunaRecoveryDispatchProgressV2(profile_digest="a" * 64, request_digest="b" * 64)
    reserved = progress.reserve()
    assert reserved is not None
    first = LunaRecoveryDispatchBatchV2(request_digests=("b" * 64, "c" * 64), segments=(reserved,))
    assert is_luna_recovery_dispatch_transition(None, _wire(first))
    unavailable = reserved.complete("qualification_unavailable")
    assert unavailable is not None
    second = LunaRecoveryDispatchBatchV2(request_digests=first.request_digests, segments=(unavailable,))
    assert is_luna_recovery_dispatch_transition(_wire(first), _wire(second))
    reopened = parse_luna_dispatch_batch(_wire(second))
    assert isinstance(reopened, LunaRecoveryDispatchBatchV2)
    assert reopened.segments[0].dispatches == ("qualification_unavailable",)
    assert reopened.segments[0].resumable_without_egress
