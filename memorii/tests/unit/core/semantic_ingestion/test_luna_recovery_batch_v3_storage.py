from memorii.core.memory_evolution.atomic_store import _has_resumable_luna_journal
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    RECOVERY_DISPATCH_PROGRESS_FIELD,
    LunaRecoveryDispatchBatchV3,
    LunaRecoveryDispatchProgressV3,
)
from memorii.domain.enums import CommitStatus, MemoryDomain


def test_versioned_mention_batch_preserves_recovery_and_profile_fencing():
    segment = LunaRecoveryDispatchProgressV3(
        profile_digest="a" * 64, request_digest="b" * 64, dispatches=("reserved",),
    )
    batch = LunaRecoveryDispatchBatchV3(
        request_digests=("b" * 64, "c" * 64), segments=(segment,),
    )
    record = CanonicalMemoryRecord(
        memory_id="recovery", domain=MemoryDomain.EXECUTION, text="",
        content={RECOVERY_DISPATCH_PROGRESS_FIELD: batch.model_dump(mode="json")},
        status=CommitStatus.COMMITTED, source_kind="semantic_ingestion_bootstrap_v3_recovery_index",
    )
    assert not _has_resumable_luna_journal(record, profile_digest="a" * 64)
    assert _has_resumable_luna_journal(record, profile_digest="a" * 64, allow_incomplete_batch=True)
    assert not _has_resumable_luna_journal(record, profile_digest="d" * 64, allow_incomplete_batch=True)
