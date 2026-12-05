"""Controlled mention-only event V2 wire; analyzer qualification is tested separately."""

import os
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
from memorii.core.semantic_ingestion.bootstrap_v3_interpreter import BootstrapV3GraphFreeInterpreter
from memorii.core.semantic_ingestion.contracts import (
    BootstrapNormalizedProposalV3,
    BootstrapProposalRunPayloadV3,
    contract_digest,
)
from memorii.core.semantic_ingestion.luna_recovery_dispatch import LunaRecoveryDispatchProgressV3
from memorii.core.semantic_ingestion.nominal_overlay_atomic import decode_nominal_publication
from memorii.core.semantic_ingestion.nominal_overlay_rederivation import reconstruct_nominal_normalization_inputs
from memorii.core.semantic_ingestion.source_event_observation import EventSourceSpan, SourceEventObservation
from memorii.core.semantic_ingestion.source_event_state_overlay import SourceEventStateOverlayV1
from memorii.core.semantic_ingestion.source_event_state_publication_v2 import (
    SourceEventStateOverlayV2,
    SourceEventStatePublicationV2,
    decode_event_state_publication_record_v2,
    decode_event_state_publication_v2,
    encode_event_state_publication_v2,
    event_state_publication_record_v2,
    verify_event_state_publication_v2,
)
from memorii.core.semantic_ingestion.source_event_state_records import SourceObservedEventStateV1, _event_coordinate
from memorii.core.semantic_ingestion.source_normalization_stage import BootstrapV3SourceNormalizationStage
from tests.unit.core.semantic_ingestion.test_source_event_state_publication import retained as retained
from tests.unit.core.semantic_ingestion.test_source_mention_publication import (
    mention_publication as mention_publication,
)


@pytest.fixture
def event_mention_publication(mention_publication, retained):
    original, source, source_record, _mention_overlay, _mention_publication, old_journal = mention_publication
    _, _, _, old_event = retained
    old_payload = original.normalization_request_core.proposal_payload
    prior, = old_payload.normalized_proposals
    mention, = (item for item in prior.mentions if item.mention_quote == "Lina")
    normalized = BootstrapNormalizedProposalV3.create(**{**prior.model_dump(mode="python", exclude={"schema_version", "proposal_digest"}),
        "mentions": (mention,), "operation_members": (), "status": "abstained"})
    closure = {"transport_request_digests": tuple(item.request_digest for item in old_payload.transport_requests),
               "attempt_digests": tuple(item.attempt_digest for item in old_payload.proposal_attempts),
               "normalized_proposal_digests": (normalized.proposal_digest,)}
    payload = BootstrapProposalRunPayloadV3.create(**{**old_payload.model_dump(mode="python", exclude={
        "schema_version", "payload_digest", "attempt_closure_digest", "normalized_proposals"}),
        "normalized_proposals": (normalized,), "attempt_closure_digest": contract_digest(
            b"memorii.semantic-ingestion.bootstrap-proposal-attempt-closure.v3", closure)})
    prior_origin = old_journal.proposal
    assert prior_origin is not None and prior_origin.origin == "stanza"
    journal = LunaRecoveryDispatchProgressV3.model_validate({**old_journal.model_dump(mode="python"),
        "proposal": {**prior_origin.model_dump(mode="python"), "outcome": "mentions", "payload_digest": payload.payload_digest}})
    nominal = decode_nominal_publication(Path(os.environ["MEMORII_TEST_NOMINAL_PUBLICATION"]).read_bytes())
    inputs = reconstruct_nominal_normalization_inputs(source=source, request=original,
        planning_context=nominal.overlay.planning_context, retained_source=source_record, authenticate=lambda *_: True)
    interpreted = BootstrapV3GraphFreeInterpreter().interpret(proposal_payload=payload,
        lane_results=inputs.lane_results, payload_limit_authority=inputs.payload_limit_authority)
    inputs = replace(inputs, proposal_payload=payload, interpretation_bundle=interpreted.bundle,
                     source_alignment=interpreted.alignment)
    request = BootstrapV3SourceNormalizationStage.build_request(inputs)
    prior_state, = old_event.states
    old_observation = prior_state.observation
    start = source.semantic_text.index("Lina")
    observation = SourceEventObservation.create(**{**old_observation.model_dump(mode="python", exclude={
        "schema_version", "observation_digest", "event"}), "event": EventSourceSpan(start=start, end=start + 4, quote="Lina")})
    state = SourceObservedEventStateV1.create(operation_fence_digest=prior_state.operation_fence_digest,
        event_coordinate=_event_coordinate(observation), selection=prior_state.selection, bundle=prior_state.bundle,
        observation=observation, state=prior_state.state)
    evidence = SourceEventStateOverlayV1.create(capability_digest=old_event.capability_digest,
                                               core=request.normalization_request_core, states=(state,))
    overlay = SourceEventStateOverlayV2.create(evidence=evidence, journal=journal)
    publication = SourceEventStatePublicationV2.for_request(request=request, overlay=overlay)
    return request, source, source_record, overlay, publication, journal


def test_event_v2_roundtrip_binds_selected_journal_and_source(event_mention_publication):
    from memorii.core.semantic_ingestion.source_event_state_read import read_source_event_states_v2

    request, source, record, overlay, publication, _ = event_mention_publication
    wire = encode_event_state_publication_v2(publication)
    assert decode_event_state_publication_v2(wire) == publication
    assert decode_event_state_publication_record_v2(event_state_publication_record_v2(publication, timestamp=datetime.now(UTC))) == publication
    assert verify_event_state_publication_v2(publication=publication, request=request, retained_source=source,
        retained_source_record=record, rederive=lambda **_: overlay) == overlay
    decisions = iter((True, True))
    read = read_source_event_states_v2(publication=publication, request=request, retained_source=source,
        retained_source_record=record, rederive=lambda **_: overlay, authorize=lambda *_: next(decisions),
        is_current=lambda: True)
    assert read.status == "ok" and read.states[0].event.quote == "Lina"
    assert read.states[0].roles == overlay.evidence.states[0].observation.roles
    revoked = iter((True, False))
    assert read_source_event_states_v2(publication=publication, request=request, retained_source=source,
        retained_source_record=record, rederive=lambda **_: overlay, authorize=lambda *_: next(revoked),
        is_current=lambda: True).status == "unavailable"
    with pytest.raises(ValueError):
        verify_event_state_publication_v2(publication=publication, request=request, retained_source=source,
            retained_source_record=record, rederive=lambda **_: None)
    with pytest.raises(ValueError):
        decode_event_state_publication_v2(wire + b"x")


def test_event_v2_denies_changed_journal_or_mention(event_mention_publication):
    _, _, _, overlay, _, journal = event_mention_publication
    with pytest.raises(ValueError):
        SourceEventStateOverlayV2.create(evidence=overlay.evidence, journal=journal.model_copy(update={"profile_digest": "0" * 64}))
    state, = overlay.evidence.states
    changed = state.observation.model_copy(update={"event": EventSourceSpan(start=0, end=1, quote="M")})
    with pytest.raises(ValueError):
        SourceEventStateOverlayV2.create(evidence=overlay.evidence.model_copy(update={
            "states": (state.model_copy(update={"observation": changed}),)}), journal=journal)


def test_stage_uses_one_v2_event_publication_for_selected_journal(monkeypatch, event_mention_publication):
    from types import SimpleNamespace

    from memorii.core.semantic_ingestion.contracts import BootstrapSourceNormalizationResultV3

    request, source, _record, overlay, _publication, journal = event_mention_publication
    result = BootstrapSourceNormalizationResultV3.model_construct()
    seen = []
    class Publisher:
        def normalize(self, actual, **kwargs):
            seen.append((actual, kwargs))
            return result
    stage = BootstrapV3SourceNormalizationStage(publisher=Publisher())
    monkeypatch.setattr(stage, "build_request", lambda _: request)
    monkeypatch.setattr("memorii.core.semantic_ingestion.source_event_state_rederivation_v2.build_selected_event_state_overlay_v2",
                        lambda **_: overlay)
    monkeypatch.setattr("memorii.core.semantic_ingestion.source_mention_rederivation.build_selected_mention_overlay",
                        lambda **_: None)
    mention = SimpleNamespace(base_lanes=SimpleNamespace(selection=SimpleNamespace(selection_digest="a" * 64)),
                              selection=SimpleNamespace(selection_digest="b" * 64))
    assert stage.normalize(SimpleNamespace(prepared_source=source), event_state_capability=object(),
        event_state_candidates=(), mention_capability=mention, mention_material=object(), mention_journal=journal) is result
    actual, kwargs = seen[0]
    assert actual == request and isinstance(kwargs["event_state_publication"], SourceEventStatePublicationV2)
    assert kwargs["event_state_publication"].overlay.journal == journal
