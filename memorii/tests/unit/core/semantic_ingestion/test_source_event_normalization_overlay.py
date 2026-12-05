"""Codec check with a retained controlled V3 checkpoint, when available."""

import base64
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from memorii.core.semantic_ingestion.contracts import (
    BootstrapNormalizationRequestCoreV3,
    LinguisticAnalysis,
    decode_semantic_contract,
    encode_semantic_contract,
)
from memorii.core.semantic_ingestion.model_prepared_source import decode_model_prepared_source_v3
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.relational_noun_qualification import RawSourceAnalysisV1
from memorii.core.semantic_ingestion.source_event_capability import (
    EventLanguagePack,
    SourceEventCapabilitySelection,
    source_event_component_fingerprint,
)
from memorii.core.semantic_ingestion.source_event_normalization_overlay import (
    SourceEventNormalizationOverlayV1,
    decode_source_event_overlay,
    encode_source_event_overlay,
)
from memorii.core.semantic_ingestion.source_event_observation import (
    EventLanePolicy,
    EventRolePattern,
    EventStatePattern,
    SourceEventSelection,
    observe_source_event,
    qualifies_source_event_relation,
)
from memorii.core.semantic_ingestion.source_event_records import SourceEventFactRecordV1
from memorii.core.semantic_ingestion.source_event_state_overlay import (
    SourceEventStateOverlayV1,
    decode_source_event_state_overlay,
    encode_source_event_state_overlay,
    verify_source_event_state_overlay,
)
from memorii.core.semantic_ingestion.source_event_state_records import (
    SourceObservedEventStateV1,
    build_source_observed_event_state,
    decode_source_observed_event_state,
    encode_source_observed_event_state,
    verify_source_observed_event_state,
)
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet
from tests.unit.core.semantic_ingestion.test_source_event_observation import _fixture
from tests.unit.core.semantic_ingestion.test_source_literal_qualification import _setup


@pytest.mark.skipif(not os.environ.get("MEMORII_REAL_NORMALIZATION_RECORDS"), reason="controlled V3 snapshot unavailable")
def test_event_overlay_preserves_the_retained_v3_preimage(monkeypatch):
    path = Path(os.environ["MEMORII_REAL_NORMALIZATION_RECORDS"])
    with path.open() as stream:
        records = [record["content"] for line in stream for record in json.loads(line)["records"]]
    members = [record["member"] for record in records if "member" in record]
    payloads = [item["canonical_payload"] for item in members
                if item["kind"] == "bootstrap_normalization_request_core"]
    assert payloads
    original = payloads[-1].encode()
    core = decode_semantic_contract(original, BootstrapNormalizationRequestCoreV3)
    overlay = SourceEventNormalizationOverlayV1.create(capability_digest="f" * 64, core=core, records=())
    encoded = encode_source_event_overlay(overlay)
    assert decode_source_event_overlay(encoded) == overlay
    assert encode_semantic_contract(overlay.core) == original
    with pytest.raises(ValueError):
        decode_source_event_overlay(encoded + b" ")

    text = "Lina called Vega."
    words = (("Lina", "PROPN", 1, "nsubj", ()), ("called", "VERB", -1, "root", ()),
             ("Vega", "PROPN", 1, "obj", ()), (".", "PUNCT", 1, "punct", ()))
    source, bundle, selection = _fixture(text, words)
    fact, proposal, _, _ = _setup(predicate="actor", text=text, words=words, anchor="called",
                                   subject="called", obj="Lina")
    observation = observe_source_event(source=source, bundle=bundle, selection=selection)
    assert observation is not None
    record = SourceEventFactRecordV1.create(
        capability_digest=selection.capability_digest, selection=selection, bundle=bundle,
        observation=observation, proposal_digest=proposal.proposal_digest, fact_digest=fact.fact_digest,
    )
    with pytest.raises(ValueError, match="another proposal"):
        SourceEventNormalizationOverlayV1.create(capability_digest="f" * 64, core=core, records=(record,))
    with pytest.raises(ValueError, match="another capability"):
        SourceEventNormalizationOverlayV1.create(capability_digest="e" * 64, core=core, records=(record,))

    # Reconstruct retained literal parser preimages for a structural codec
    # check. The old snapshot did not retain full raw analyzer evidence.
    prepared = next(item for item in records if item.get("prepared_source_codec") == "model_prepared_source.v3")
    source = decode_model_prepared_source_v3(base64.b64decode(prepared["prepared_source_wire"]))
    proposal = core.proposal_payload.normalized_proposals[0]
    fact, = proposal.operation_members
    lanes = {item.lane: item for item in core.lane_results if item.segment_id == proposal.segment_id}
    captures = []
    for lane_name in ("stanza", "spacy"):
        literal = lanes[lane_name].lane_payload.analysis
        values = {name: getattr(literal, name) for name in type(literal).model_fields
                  if name not in {"analysis_digest", "clauses", "status", "diagnostics"}}
        raw = LinguisticAnalysis.create(**values, clauses=(), status="complete", diagnostics=())
        captures.append(RawSourceAnalysisV1.create(lane=lane_name, selection_digest="f" * 64, analysis=raw))
    provenance = proposal.bootstrap_analysis_provenance
    bundle = RawAnalysisBundleV1.create(selection_digest="f" * 64, source_id=provenance.source_id,
        source_digest=provenance.source_digest, preparation_fingerprint=provenance.preparation_fingerprint,
        segment_id=provenance.segment_id, stanza=captures[0], spacy=captures[1])

    def policy(raw, target_dependency):
        return EventLanePolicy(analyzer_manifest_digest=raw.analysis.analyzer_manifest_digest,
            analyzer_fingerprint=raw.analysis.analyzer_fingerprint, event_pos=("VERB",),
            allowed_dependencies=tuple(sorted({arc.relation for arc in raw.analysis.dependencies})),
            forbidden_lemmas=("not",), forbidden_features=(("Polarity", "Neg"),), terminal_punctuation=(".",),
            roles=(EventRolePattern(role="actor", dependencies=("nsubj",)),
                   EventRolePattern(role="target", dependencies=(target_dependency,))))

    selection = SourceEventSelection.create(capability_digest="f" * 64, source_id=provenance.source_id,
        source_digest=provenance.source_digest, preparation_fingerprint=provenance.preparation_fingerprint,
        segment_id=provenance.segment_id, language_route_digest=provenance.bootstrap_route_digest,
        stanza=policy(captures[0], "obj"), spacy=policy(captures[1], "dobj"))
    observation = observe_source_event(source=source, bundle=bundle, selection=selection)
    assert observation is not None and observation.event.quote == "repaired"
    retained_record = SourceEventFactRecordV1.create(capability_digest="f" * 64, selection=selection,
        bundle=bundle, observation=observation, proposal_digest=proposal.proposal_digest, fact_digest=fact.fact_digest)
    retained_overlay = SourceEventNormalizationOverlayV1.create(capability_digest="f" * 64, core=core,
                                                                 records=(retained_record,))
    assert decode_source_event_overlay(encode_source_event_overlay(retained_overlay)) == retained_overlay
    # A structurally retained existing relation is not an event-role fact.
    assert not qualifies_source_event_relation(fact=fact, proposal=proposal, source=source,
                                                bundle=bundle, selection=selection)

    # Controlled pack selection tests the state codec and independent recheck;
    # the legacy checkpoint does not itself contain event-state publication.
    marker = EventStatePattern(state="repair_mentioned", marker_lemmas=("repair",), marker_pos=("VERB",),
                               on_event_head=True)
    stanza_policy = selection.stanza.model_copy(update={"states": (marker,)})
    spacy_policy = selection.spacy.model_copy(update={"states": (marker,)})
    route, = (item.route for item in source.detected_proofs if item.route.segment_id == proposal.segment_id)
    pack = EventLanguagePack(language=route.selected_language, stanza=stanza_policy, spacy=spacy_policy)
    capability = SourceEventCapabilitySelection.create(base_selection_digest="a" * 64,
        component_fingerprint=source_event_component_fingerprint(), language_packs=(pack,))
    selected_bundle = RawAnalysisBundleV1.create(selection_digest=capability.selection_digest,
        source_id=bundle.source_id, source_digest=bundle.source_digest,
        preparation_fingerprint=bundle.preparation_fingerprint, segment_id=bundle.segment_id,
        stanza=RawSourceAnalysisV1.create(lane="stanza", selection_digest=capability.selection_digest,
                                          analysis=captures[0].analysis),
        spacy=RawSourceAnalysisV1.create(lane="spacy", selection_digest=capability.selection_digest,
                                         analysis=captures[1].analysis))
    selected = SourceEventSelection.create(capability_digest=capability.selection_digest,
        source_id=selection.source_id, source_digest=selection.source_digest,
        preparation_fingerprint=selection.preparation_fingerprint, segment_id=selection.segment_id,
        language_route_digest=selection.language_route_digest, stanza=stanza_policy, spacy=spacy_policy)
    state = build_source_observed_event_state(source=source, bundle=selected_bundle, selection=selected,
                                              operation_fence_digest=core.recovery_key.operation_fence_digest)
    assert state is not None and state.state.state == "repair_mentioned"
    assert decode_source_observed_event_state(encode_source_observed_event_state(state)) == state
    lanes = object.__new__(SourceLiteralV3LaneSet)
    lanes._selection = SimpleNamespace(selection_digest="a" * 64)
    lane = SimpleNamespace(stanza_manifest=SimpleNamespace(manifest_digest=stanza_policy.analyzer_manifest_digest,
        analyzer_fingerprint=stanza_policy.analyzer_fingerprint),
        spacy_manifest=SimpleNamespace(manifest_digest=spacy_policy.analyzer_manifest_digest,
                                      analyzer_fingerprint=spacy_policy.analyzer_fingerprint))
    lanes._lanes = {route.selected_language: lane}
    monkeypatch.setattr(lanes, "for_route", lambda _route: lane)
    check = dict(record=state, source=source, expected_operation_fence_digest=core.recovery_key.operation_fence_digest,
                 capability=capability, lanes=lanes, rederived_bundle=selected_bundle, is_current=lambda: True)
    assert verify_source_observed_event_state(**check)
    assert not verify_source_observed_event_state(**{**check, "expected_operation_fence_digest": "e" * 64})
    assert not verify_source_observed_event_state(**{**check, "is_current": lambda: False})
    assert not verify_source_observed_event_state(**{**check, "rederived_bundle": bundle})
    state_overlay = SourceEventStateOverlayV1.create(capability_digest=capability.selection_digest, core=core,
                                                      states=(state,))
    encoded_state = encode_source_event_state_overlay(state_overlay)
    assert decode_source_event_state_overlay(encoded_state) == state_overlay
    verify_overlay = dict(overlay=state_overlay, expected_core=core, source=source, capability=capability, lanes=lanes,
                          rederive_bundle=lambda _selection: selected_bundle, is_current=lambda: True)
    assert verify_source_event_state_overlay(**verify_overlay)
    assert not verify_source_event_state_overlay(**{**verify_overlay, "rederive_bundle": lambda _selection: bundle})
    assert not verify_source_event_state_overlay(**{**verify_overlay, "is_current": lambda: False})
    with pytest.raises(ValueError):
        decode_source_event_state_overlay(encoded_state + b" ")
    with pytest.raises(ValueError, match="repeats"):
        SourceEventStateOverlayV1.create(capability_digest=capability.selection_digest, core=core,
                                         states=(state, state))
    wrong_fence = SourceObservedEventStateV1.create(**{
        **state.model_dump(mode="python", exclude={"schema_version", "record_digest"}),
        "operation_fence_digest": "e" * 64,
    })
    with pytest.raises(ValueError, match="fence"):
        SourceEventStateOverlayV1.create(capability_digest=capability.selection_digest, core=core,
                                         states=(wrong_fence,))
