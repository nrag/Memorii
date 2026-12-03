from __future__ import annotations

from pathlib import Path

import pytest
from memorii.core.memory_evolution.historical_checkpoint_membership import (
    MAX_HISTORICAL_CHECKPOINTS,
    HistoricalCheckpointMembership,
    HistoricalCheckpointSignature,
)
from memorii.core.persistence.key_owner import RUNTIME_CHECKPOINT_SIGNATURE_PURPOSE, LocalSigningKeyOwner
from memorii.core.storage_administration.historical_semantic_receipt import (
    MAX_HISTORICAL_SEMANTIC_RECEIPT_BYTES,
    HistoricalSemanticArchiveBinding,
    HistoricalSemanticReceiptIssuer,
    HistoricalSemanticReplayBinding,
    authenticate_historical_semantic_receipt,
    decode_historical_semantic_receipt,
    issue_historical_semantic_receipt,
)
from memorii.core.storage_administration.recovery_authority import RecoveryAuthorityError
from pydantic import ValidationError


@pytest.fixture
def receipt_inputs(tmp_path: Path) -> tuple[
    HistoricalSemanticArchiveBinding, HistoricalSemanticReplayBinding, HistoricalSemanticReceiptIssuer, LocalSigningKeyOwner,
]:
    signer = LocalSigningKeyOwner(tmp_path / "historical-verifier")
    signer.create_key("historical-verifier")
    issuer = HistoricalSemanticReceiptIssuer(
        installation_id="installation", repository_id="installation:default-partition", custody_id="independent-custody",
        enrollment_revision=1, signer_key_id="historical-verifier",
        public_key_hex=signer.public_key_bytes("historical-verifier").hex(),
    )
    archive = HistoricalSemanticArchiveBinding(
        installation_id=issuer.installation_id, repository_id=issuer.repository_id,
        archive_manifest_digest="0" * 64, publication_digest="1" * 64, publication_signer_fingerprint="2" * 64,
        generation_id="archived-generation", materialization_digest="3" * 64,
    )
    replay = HistoricalSemanticReplayBinding(
        writer_admission_digest="4" * 64, activation_digest="5" * 64, observation_head_digest="6" * 64,
        checkpoint_lifecycle_digest="7" * 64, checkpoint_key_id="historical-checkpoint-key",
        checkpoint_key_fingerprint="8" * 64, registry_history_digest="9" * 64,
        graph_state_digest="a" * 64, replay_inventory_digest="b" * 64,
    )
    return archive, replay, issuer, signer


def test_receipt_round_trips_with_only_public_verifier_enrollment(receipt_inputs) -> None:
    archive, replay, issuer, signer = receipt_inputs
    receipt = issue_historical_semantic_receipt(archive=archive, replay=replay, issuer=issuer, signer=signer)
    decoded = decode_historical_semantic_receipt(receipt.model_dump_json().encode())
    assert decoded.digest() == receipt.digest()
    assert authenticate_historical_semantic_receipt(decoded, expected_archive=archive, issuer=issuer) == replay


def test_receipt_rejects_edited_archive_replay_and_wrong_signature_purpose(receipt_inputs) -> None:
    archive, replay, issuer, signer = receipt_inputs
    receipt = issue_historical_semantic_receipt(archive=archive, replay=replay, issuer=issuer, signer=signer)
    different_archive = archive.model_copy(update={"publication_digest": "c" * 64})
    with pytest.raises(RecoveryAuthorityError, match="another archive"):
        authenticate_historical_semantic_receipt(receipt, expected_archive=different_archive, issuer=issuer)
    modified = receipt.model_copy(update={"replay": replay.model_copy(update={"replay_inventory_digest": "d" * 64})})
    with pytest.raises(RecoveryAuthorityError, match="signature is invalid"):
        authenticate_historical_semantic_receipt(modified, expected_archive=archive, issuer=issuer)
    signature = signer.sign(issuer.signer_key_id, RUNTIME_CHECKPOINT_SIGNATURE_PURPOSE, receipt.unsigned_digest())
    with pytest.raises(RecoveryAuthorityError, match="signature is invalid"):
        authenticate_historical_semantic_receipt(receipt.model_copy(update={"signature": signature}), expected_archive=archive, issuer=issuer)


def test_receipt_denies_wrong_enrollment_and_publication_signer(receipt_inputs) -> None:
    archive, replay, issuer, signer = receipt_inputs
    receipt = issue_historical_semantic_receipt(archive=archive, replay=replay, issuer=issuer, signer=signer)
    for replacement in (
        {"enrollment_revision": 2}, {"custody_id": "different-custody"}, {"public_key_hex": "f" * 64},
    ):
        with pytest.raises(RecoveryAuthorityError, match="issuer is not enrolled"):
            authenticate_historical_semantic_receipt(receipt, expected_archive=archive, issuer=issuer.model_copy(update=replacement))
    with pytest.raises(RecoveryAuthorityError, match="another archive scope"):
        authenticate_historical_semantic_receipt(
            receipt, expected_archive=archive, issuer=issuer.model_copy(update={"repository_id": "another-repository"}),
        )
    with pytest.raises(RecoveryAuthorityError, match="key differs from its enrollment"):
        issue_historical_semantic_receipt(
            archive=archive, replay=replay, issuer=issuer.model_copy(update={"public_key_hex": "f" * 64}), signer=signer,
        )
    same_signer = archive.model_copy(update={"publication_signer_fingerprint": signer.public_key_fingerprint(issuer.signer_key_id)})
    with pytest.raises(RecoveryAuthorityError, match="separate from the publication signer"):
        issue_historical_semantic_receipt(archive=same_signer, replay=replay, issuer=issuer, signer=signer)


def test_receipt_decode_refuses_duplicate_unknown_and_oversize_fields(receipt_inputs) -> None:
    archive, replay, issuer, signer = receipt_inputs
    receipt = issue_historical_semantic_receipt(archive=archive, replay=replay, issuer=issuer, signer=signer)
    encoded = receipt.model_dump_json().encode()
    for candidate in (
        encoded.replace(b'"archive":', b'"protocol_version":1,"archive":'),
        encoded.replace(b'"protocol_version":1', b'"protocol_version":true'),
        encoded.replace(b'"protocol_version":1', b'"protocol_version":1.0'),
        encoded.replace(b'"archive":', b'"unexpected":1,"archive":'),
        encoded.replace(b'"graph_state_digest":"', b'"graph_state_digest":"invalid-'),
        b"\xff",
    ):
        with pytest.raises(RecoveryAuthorityError, match="receipt is malformed"):
            decode_historical_semantic_receipt(candidate)
    with pytest.raises(RecoveryAuthorityError, match="byte bound"):
        decode_historical_semantic_receipt(b" " * (MAX_HISTORICAL_SEMANTIC_RECEIPT_BYTES + 1))


def test_receipt_authenticates_bounded_checkpoint_membership(receipt_inputs) -> None:
    archive, replay, issuer, signer = receipt_inputs
    entries = tuple(
        HistoricalCheckpointSignature(checkpoint_digest=f"{number:064x}", signature="c" * 64)
        for number in range(MAX_HISTORICAL_CHECKPOINTS)
    )
    membership = HistoricalCheckpointMembership(
        key_id=replay.checkpoint_key_id,
        key_fingerprint=replay.checkpoint_key_fingerprint,
        lifecycle_digest=replay.checkpoint_lifecycle_digest,
        entries=entries,
    )
    replay = replay.model_copy(update={"checkpoint_membership_digest": membership.digest()})
    receipt = issue_historical_semantic_receipt(
        archive=archive, replay=replay, issuer=issuer, signer=signer, checkpoint_membership=membership,
    )
    encoded = receipt.model_dump_json().encode()
    assert len(encoded) < MAX_HISTORICAL_SEMANTIC_RECEIPT_BYTES
    decoded = decode_historical_semantic_receipt(encoded)
    assert decoded.protocol_version == 2
    assert decoded.checkpoint_membership == membership
    assert authenticate_historical_semantic_receipt(decoded, expected_archive=archive, issuer=issuer) == replay
    with pytest.raises(RecoveryAuthorityError, match="receipt is malformed"):
        decode_historical_semantic_receipt(
            encoded.replace(b'"signature":"' + b'c' * 64 + b'"', b'"signature":"' + b'd' * 64 + b'"', 1),
        )
    with pytest.raises(ValidationError, match="unique and ordered"):
        HistoricalCheckpointMembership.model_validate(membership.model_copy(update={"entries": entries[::-1]}))
    with pytest.raises(ValidationError, match="1024"):
        HistoricalCheckpointMembership.model_validate(
            membership.model_copy(update={"entries": (*entries, entries[-1])}),
        )
