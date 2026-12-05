"""Per-clause evidence does not promote a sibling's scope."""
from hashlib import sha256
from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.bootstrap_v3_proposal import normalize_bootstrap_provider_proposal
from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisLaneResultV3,
    BootstrapSpacyLanePayloadV3,
    BootstrapStanzaLanePayloadV3,
    LinguisticAnalysis,
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import CurrentBootstrapV3QuoteAuthority
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.relational_noun_qualification import RawSourceAnalysisV1
from memorii.core.semantic_ingestion.source_clause_evidence import (
    SourceClauseLanePolicyV1,
    SourceClausePackV1,
    decode_source_clause_evidence,
    encode_source_clause_evidence,
    qualify_source_clause,
)
from memorii.core.semantic_ingestion.source_literal_clause_analysis import build_source_literal_clauses
from memorii.core.semantic_ingestion.source_mention_observation import MentionAnalyzerSelection
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)
from tests.unit.core.semantic_ingestion.test_source_literal_clause_analysis import _POLICY, _analysis


def _case(*, sibling_negated=False, target_negated=False, sibling_report=False, reverse=False, spanish=False,
          target_child=False, third=False, third_negated=False, target_third=False, chain=False):
    verb, connector, other = ("reparó", "y", "llamó") if spanish else ("repaired", "and", "called")
    negation = "nunca" if spanish else "never"
    head = f"Lina {negation} {verb} Orion" if target_negated else f"Lina {verb} Orion"
    tail = "Mira said Vega broke" if sibling_report else f"Mira {negation} {other} Vega" if sibling_negated else f"Mira {other} Vega"
    third_text = f"Nora {negation} inspected Lyra" if third_negated else "Nora inspected Lyra"
    text = head + f" {connector} " + tail + (f" {connector} " + third_text if third else "") + "."
    words = [("Lina", "PROPN", 2 if target_negated else 1, "nsubj", ())]
    if target_negated:
        words.append((negation, "ADV", 2, "advmod", ()))
    root = len(words)
    words.append((verb, "VERB", -1, "root", ()))
    words.append(("Orion", "PROPN", root, "obj", ()))
    marker = len(words)
    words.append((connector, "CCONJ", marker + 2 + int(sibling_negated), "cc", ()))
    child = marker + 2 + int(sibling_negated)
    words.append(("Mira", "PROPN", child, "nsubj", ()))
    if sibling_negated:
        words.append((negation, "ADV", child, "advmod", ()))
    words.append(("said" if sibling_report else other, "VERB", root, "conj", ()))
    words.append(("Vega", "PROPN", child, "obj" if not sibling_report else "nsubj", ()))
    if sibling_report:
        words.append(("broke", "VERB", child, "ccomp", ()))
    if third:
        marker = len(words)
        third_head = marker + 2 + int(third_negated)
        words.append((connector, "CCONJ", third_head, "cc", ()))
        words.append(("Nora", "PROPN", third_head, "nsubj", ()))
        if third_negated:
            words.append((negation, "ADV", third_head, "advmod", ()))
        words.append(("inspected", "VERB", child if chain else root, "conj", ()))
        words.append(("Lyra", "PROPN", third_head, "obj", ()))
    words.append((".", "PUNCT", root, "punct", ()))
    source = build_bootstrap_freeform_prepared_source(source_id="source:literal-clause", source_text=text,
                                                       source_digest=sha256(text.encode()).hexdigest())
    resource = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=resource).materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    quotes = CurrentBootstrapV3QuoteAuthority()
    quotes.register(material)
    selected_subject, selected_object, selected_anchor, selected_assertion = (
        ("Nora", "Lyra", "inspected", third_text) if target_third else
        ("Mira", "Vega", other, tail) if target_child else ("Lina", "Orion", verb, head))
    candidate = ProviderSemanticProposal(mentions=(
        ProviderMention(local_id="a", mention_quote=selected_subject, mention_context_quote=selected_assertion),
        ProviderMention(local_id="b", mention_quote=selected_object, mention_context_quote=selected_assertion)),
        facts=(ProviderFact(local_id="f", predicate_id=selected_anchor, subject_entity_ref="b" if reverse else "a",
            object=ProviderEntityObject(entity_ref="a" if reverse else "b"), assertion_quote=selected_assertion,
            predicate_anchor_quote=selected_anchor, polarity="positive", commitment="asserted"),), abstained=False)
    proposal = normalize_bootstrap_provider_proposal(provider=candidate, request=request, originating_attempt_digest="a" * 64,
        resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
        payload_limit_authority=material.runtime_authority.payload_limit_authority)
    first, context = _analysis(text, tuple(words))
    if spanish:
        values = {name: getattr(first, name) for name in type(first).model_fields if name != "analysis_digest"}
        first = LinguisticAnalysis.create(**{**values, "language": "es"})
    values = {name: getattr(first, name) for name in type(first).model_fields if name != "analysis_digest"}
    second = LinguisticAnalysis.create(**{**values, "analyzer_manifest_digest": material.spacy_manifest.manifest_digest,
                                          "analyzer_fingerprint": material.spacy_manifest.analyzer_fingerprint})
    chosen = MentionAnalyzerSelection.create(capability_digest="f" * 64, source_id=source.source_id,
        source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
        segment_id=proposal.segment_id, language_route_digest=proposal.bootstrap_analysis_provenance.bootstrap_route_digest,
        stanza_manifest_digest=first.analyzer_manifest_digest, stanza_fingerprint=first.analyzer_fingerprint,
        spacy_manifest_digest=second.analyzer_manifest_digest, spacy_fingerprint=second.analyzer_fingerprint)
    raw = tuple(RawSourceAnalysisV1.create(lane=name, selection_digest=chosen.capability_digest, analysis=analysis)
                for name, analysis in (("stanza", first), ("spacy", second)))
    bundle = RawAnalysisBundleV1.create(selection_digest=chosen.capability_digest, source_id=source.source_id,
        source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
        segment_id=proposal.segment_id, stanza=raw[0], spacy=raw[1])
    lanes = []
    for name, analysis, payload_type in (("stanza", first, BootstrapStanzaLanePayloadV3),
                                         ("spacy", second, BootstrapSpacyLanePayloadV3)):
        literal = build_source_literal_clauses(analysis=analysis, context=context, source_text=text, policy=_POLICY)
        payload = payload_type.create(analyzer_fingerprint=analysis.analyzer_fingerprint, analysis=literal)
        limits = material.runtime_authority.payload_limit_authority
        lanes.append(BootstrapAnalysisLaneResultV3.create(lane=name, source_id=proposal.source_id,
            source_digest=proposal.source_digest, preparation_fingerprint=proposal.preparation_fingerprint,
            segment_id=proposal.segment_id, lane_payload=payload, payload_limit_policy_digest=limits.policy.policy_digest,
            payload_limit_authority_digest=limits.authority_digest, payload_digest=payload.payload_digest,
            bootstrap_analysis_provenance=proposal.bootstrap_analysis_provenance))
    policy = SourceClauseLanePolicyV1(subject_dependencies=("nsubj",), object_dependencies=("obj",),
        argument_dependencies=("compound", "det"), coordination_dependencies=("conj",),
        coordinator_dependencies=("cc",), coordinator_lemmas=(connector,),
        forbidden_lemmas=("nunca", "si") if spanish else ("if", "never", "not"),
        forbidden_features=(("Mood", "Cnd"), ("Polarity", "Neg"), ("PronType", "Neg")), terminal_punctuation=(".",))
    pack = SourceClausePackV1.create(language="es" if spanish else "en", stanza=policy, spacy=policy)
    return dict(fact=proposal.operation_members[0], proposal=proposal, source=source, lane_results=tuple(lanes),
                selection=chosen, bundle=bundle, pack=pack)


def test_independent_positive_clause_survives_positive_negative_and_reported_siblings():
    for options in ({}, {"sibling_negated": True}, {"sibling_report": True}):
        evidence = qualify_source_clause(**_case(**options))
        assert evidence is not None and decode_source_clause_evidence(encode_source_clause_evidence(evidence)) == evidence
    assert qualify_source_clause(**_case(spanish=True, sibling_negated=True)) is not None


def test_clause_withholds_own_negation_reversed_roles_and_missing_lane():
    assert qualify_source_clause(**_case(target_negated=True)) is None
    assert qualify_source_clause(**_case(reverse=True)) is None
    values = _case()
    assert qualify_source_clause(**{**values, "lane_results": values["lane_results"][:1]}) is None
    changed = values["source"].model_copy(update={"semantic_text": values["source"].semantic_text.replace("Lina", "Mina")})
    assert qualify_source_clause(**{**values, "source": changed}) is None


def test_later_explicit_clause_does_not_inherit_unresolved_parent_negation():
    assert qualify_source_clause(**_case(target_child=True)) is not None
    assert qualify_source_clause(**_case(target_child=True, target_negated=True)) is None
    assert qualify_source_clause(**_case(target_child=True, sibling_negated=True)) is None
    assert qualify_source_clause(**_case(spanish=True, target_child=True)) is not None
    assert qualify_source_clause(**_case(spanish=True, target_child=True, target_negated=True)) is None


def test_explicit_multiple_conjuncts_preserve_scope_without_promoting_uncertain_ancestors():
    assert qualify_source_clause(**_case(third=True, sibling_negated=True)) is not None
    assert qualify_source_clause(**_case(third=True, target_child=True, third_negated=True)) is not None
    assert qualify_source_clause(**_case(third=True, target_third=True, sibling_negated=True)) is not None
    assert qualify_source_clause(**_case(third=True, target_third=True, sibling_negated=True, chain=True)) is None
    assert qualify_source_clause(**_case(third=True, target_third=True, third_negated=True)) is None


def test_selected_stage_builds_only_independently_qualified_clause_overlay(monkeypatch):
    from memorii.core.semantic_ingestion.nominal_planning_context import NominalPlanningContextV1
    from memorii.core.semantic_ingestion.source_clause_capability import (
        EnrolledSourceClauseCapability,
        SourceClauseContextV1,
    )
    from memorii.core.semantic_ingestion.source_clause_overlay import SourceClauseOverlayV1
    from memorii.core.semantic_ingestion.source_normalization_stage import (
        BootstrapV3SourceNormalizationStage,
        build_selected_source_clause_overlay,
    )

    values = _case(sibling_negated=True)
    context = SourceClauseContextV1(selection=values["selection"], bundle=values["bundle"], pack=values["pack"])
    capability = object.__new__(EnrolledSourceClauseCapability)
    capability.selection = SimpleNamespace(selection_digest=values["selection"].capability_digest)
    monkeypatch.setattr(EnrolledSourceClauseCapability, "is_current", lambda _: True)
    core = SimpleNamespace(proposal_payload=SimpleNamespace(normalized_proposals=(values["proposal"],)),
                           lane_results=values["lane_results"])
    request = SimpleNamespace(normalization_request_core=core)
    source = values["source"]
    inputs = SimpleNamespace(prepared_source=source, operation_fence_binding=SimpleNamespace(binding_digest="a" * 64),
        source_authority_evidence=object(), source_interval_evidence=None, policy_bundle=object(),
        planning_policy_authority=object())
    operation = SimpleNamespace(operation_member=values["fact"], normalized_proposal=values["proposal"],
                                planning_construction_authority=object())
    captured = []
    monkeypatch.setattr(BootstrapV3SourceNormalizationStage, "build_request", staticmethod(lambda _: request))
    monkeypatch.setattr("memorii.core.semantic_ingestion.source_normalization_stage._native_reduction_inputs",
                        lambda **kwargs: captured.append(kwargs) or (operation,))
    monkeypatch.setattr(NominalPlanningContextV1, "create", lambda **kwargs: kwargs)
    monkeypatch.setattr(SourceClauseOverlayV1, "create", lambda **kwargs: SimpleNamespace(**kwargs))
    returned, overlay = build_selected_source_clause_overlay(inputs, capability=capability,
                                                              contexts={values["proposal"].segment_id: context})
    assert returned is request and len(overlay.records) == 1
    assert captured[0]["selected_clause_records"][(values["proposal"].proposal_digest,
                                                   values["fact"].fact_digest)] == overlay.records[0]
    assert overlay.raw_bundles == (values["bundle"],)
    _, missing = build_selected_source_clause_overlay(inputs, capability=capability, contexts={})
    assert missing is None
    monkeypatch.setattr(EnrolledSourceClauseCapability, "is_current", lambda _: False)
    with pytest.raises(ValueError, match="current selected raw evidence"):
        build_selected_source_clause_overlay(inputs, capability=capability, contexts={})


def test_rederiver_compares_analyzer_results_to_retained_payload_analyses():
    from memorii.core.semantic_ingestion.source_literal_analyzer_replay import retained_literal_analyzer_analyses

    values = _case()
    rows = values["lane_results"]
    expected = retained_literal_analyzer_analyses(rows)
    assert expected == {(row.segment_id, row.lane): row.lane_payload.analysis for row in rows}
    assert all(expected[(row.segment_id, row.lane)] != row.lane_payload for row in rows)
    with pytest.raises(ValueError, match="repeated"):
        retained_literal_analyzer_analyses((*rows, rows[0]))
