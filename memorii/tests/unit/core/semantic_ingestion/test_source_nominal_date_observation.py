"""Generic noun/date patterns require agreement and whole-source scope."""
from hashlib import sha256
from types import SimpleNamespace

import pytest
from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisLaneResultV3,
    BootstrapProposalEvidenceItemV3,
    BootstrapSpacyLanePayloadV3,
    BootstrapStanzaLanePayloadV3,
    LinguisticAnalysis,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.nominal_role_profile import (
    NominalDependencyStepV1,
    RelationalNounPatternV1,
    RelationalNounScopeV1,
)
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.relational_noun_qualification import RawSourceAnalysisV1
from memorii.core.semantic_ingestion.source_nominal_date_observation import (
    NominalDateLanePolicyV1,
    NominalDatePackV1,
    augment_with_source_nominal_dates,
    decode_nominal_date_evidence,
    encode_nominal_date_evidence,
    observe_source_nominal_dates,
    qualify_source_nominal_date_fact,
    source_nominal_date_proposal,
    verify_source_nominal_date_evidence,
)
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)
from tests.unit.core.semantic_ingestion.test_source_literal_clause_analysis import _analysis


def test_contained_source_name_requires_unique_two_lane_witness_and_selected_wrapper():
    from memorii.core.semantic_ingestion.source_nominal_date_observation import _shared_contained_subject

    def ref(start, end, source="source"):
        return SimpleNamespace(source_id=source, projection_digest="projection", projection_segment_id="segment",
            retained_text_artifact="artifact", projection_span=SimpleNamespace(start=start, end=end))
    def token(start, end, pos):
        return SimpleNamespace(source_span=ref(start, end), upos=pos)
    def mention(start, end, kind, source="source"):
        return SimpleNamespace(source_span=ref(start, end, source), kind=kind)
    def raw(mentions, wrapper_pos="NOUN"):
        return SimpleNamespace(analysis=SimpleNamespace(tokens=(token(0, 7, wrapper_pos), token(8, 14, "PROPN")),
                                                       mentions=tuple(mentions)))
    policy = SimpleNamespace(pattern=SimpleNamespace(type_head_upos=("NOUN",)))
    left = raw([mention(8, 14, "named_entity")])
    right = raw([mention(0, 14, "named_entity"), mention(8, 14, "noun_phrase")])
    def resolve(a=left, b=right, policies=(policy, policy)):
        return _shared_contained_subject(left=(8, 14), right=(0, 14), raws=(a, b), policies=policies)
    assert resolve() == (8, 14)
    assert resolve(b=raw([mention(8, 14, "noun_phrase", source="foreign")])) is None
    assert resolve(b=raw([mention(8, 14, "noun_phrase")], wrapper_pos="DET")) is None
    assert resolve(policies=(policy, SimpleNamespace(pattern=SimpleNamespace(type_head_upos=())))) is None
    ambiguous = raw([mention(8, 14, "named_entity"), mention(9, 14, "named_entity")])
    ambiguous_other = raw([mention(8, 14, "noun_phrase"), mention(9, 14, "noun_phrase")])
    assert resolve(a=ambiguous, b=ambiguous_other) is None
    assert resolve(a=ambiguous) is None


def _case(noun="deadline", *, negative=False, mismatch=False, split_date=False, conditional=False, multiple_dates=False,
          reversed_roles=False, reported=False):
    suffix = (" if uncertain" if conditional else " and 2027-09-20" if multiple_dates
              else " reportedly" if reported else "")
    text = f"The Larkspur project has{' not' if negative else ''} a {noun} of 2027-08-19{suffix}."
    # Zero-based heads, -1 is the root; exercise the UD vs. preposition paths.
    words = [("The", "DET"), ("Larkspur", "PROPN"), ("project", "NOUN"), ("has", "VERB")]
    if negative:
        words.append(("not", "PART"))
    words.extend((("a", "DET"), (noun, "NOUN"), ("of", "ADP")))
    words.extend((("2027", "NUM"), ("-", "SYM"), ("08", "NUM"), ("-", "SYM"), ("19", "NUM"))
                 if split_date else (("2027-08-19", "NUM"),))
    if conditional:
        words.extend((("if", "SCONJ"), ("uncertain", "ADJ")))
    if multiple_dates:
        words.extend((("and", "CCONJ"), ("2027-09-20", "NUM")))
    if reported:
        words.append(("reportedly", "ADV"))
    words.append((".", "PUNCT"))
    n = 5 + int(negative)
    date = n + 2
    stanza = [(2, "det"), (2, "compound"), (3, "nsubj"), (-1, "root")]
    spacy = list(stanza)
    if negative:
        stanza.append((3, "advmod"))
        spacy.append((3, "neg"))
    stanza.extend(((n, "det"), (3, "obj"), (date, "case")))
    spacy.extend(((n, "det"), (3, "dobj"), (n, "prep")))
    stanza.append((n, "nmod"))
    spacy.append((n + 1, "pobj"))
    if split_date:
        stanza.extend(((date, "punct"), (date, "nmod"), (date, "punct"), (date, "nmod")))
        spacy.extend(((date, "punct"), (date, "prep"), (date, "punct"), (date, "prep")))
    if conditional:
        marker = len(stanza)
        stanza.extend(((marker + 1, "mark"), (3, "advcl")))
        spacy.extend(((marker + 1, "mark"), (3, "advcl")))
    if multiple_dates:
        marker = len(stanza)
        stanza.extend(((marker + 1, "cc"), (n, "nmod")))
        spacy.extend(((marker + 1, "cc"), (n + 1, "pobj")))
    if reported:
        stanza.append((3, "advmod"))
        spacy.append((3, "advmod"))
    stanza.append((3, "punct"))
    spacy.append((3, "punct"))
    def analysis(arcs):
        return _analysis(text, tuple((surface, upos, head, relation, ())
                                     for (surface, upos), (head, relation) in zip(words, arcs, strict=True)))[0]
    first, second = analysis(stanza), analysis(spacy)
    source = build_bootstrap_freeform_prepared_source(source_id=first.source_id, source_text=text,
                                                       source_digest=sha256(text.encode()).hexdigest())
    material = CurrentBootstrapV3RequestMaterializer(
        resource_policy=VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())).materialize(source=source)
    second = LinguisticAnalysis.create(**{**second.model_dump(mode="python", exclude={"analysis_digest"}),
        "analyzer_manifest_digest": material.spacy_manifest.manifest_digest,
        "analyzer_fingerprint": material.spacy_manifest.analyzer_fingerprint})
    def step(direction, relation):
        return NominalDependencyStepV1(direction=direction, relations=(relation,))
    def policy(noun_relation, date_path, verb="has", reverse=False):
        owner_path = (step("up", noun_relation), step("down", "nsubj"))
        pattern = RelationalNounPatternV1(predicate_upos=("NOUN",),
            subject_path=date_path if reverse else owner_path, object_path=owner_path if reverse else date_path,
            assertion_path=(step("up", noun_relation),), assertion_upos=("VERB",), name_component_upos=("PROPN",))
        scope = RelationalNounScopeV1(allowed_dependencies=tuple(sorted({"case", "compound", "det", "dobj", "nmod",
            "nsubj", "obj", "pobj", "prep", "punct", "root", "advmod", "neg", "mark", "advcl", "cc"})),
            forbidden_lemmas=("if", "never", "no", "not", "reportedly"),
            forbidden_features=(("Mood", "Cnd"), ("Polarity", "Neg"), ("PronType", "Neg")),
            terminal_punctuation=(".",))
        return NominalDateLanePolicyV1(pattern=pattern, scope=scope, governor_lemmas=(verb,))
    pack = NominalDatePackV1.create(language="en", stanza=policy("obj", (step("down", "nmod"),)),
        spacy=policy("dobj", (step("down", "prep"), step("down", "pobj")),
                     "owns" if mismatch else "has", reverse=reversed_roles))
    raws = tuple(RawSourceAnalysisV1.create(lane=name, selection_digest="f" * 64, analysis=value)
                 for name, value in (("stanza", first), ("spacy", second)))
    bundle = RawAnalysisBundleV1.create(selection_digest="f" * 64, source_id=source.source_id,
        source_digest=source.source_digest, preparation_fingerprint=source.preparation_fingerprint,
        segment_id=first.segment_id, stanza=raws[0], spacy=raws[1])
    return text, source, bundle, pack


@pytest.mark.parametrize("noun", ("deadline", "inspection", "milestone"))
@pytest.mark.parametrize("split_date", (False, True))
def test_independent_paths_identify_unseen_source_noun_and_exact_date(noun, split_date):
    text, source, bundle, pack = _case(noun, split_date=split_date)
    observation, = observe_source_nominal_dates(source=source, bundle=bundle, pack=pack)
    assert text[slice(*observation.subject_span)] == "Larkspur"
    assert text[slice(*observation.predicate_span)] == noun
    assert text[slice(*observation.date_span)] == "2027-08-19"
    assert text[slice(*observation.assertion_span)] == text[:-1]


def test_negation_and_mismatched_governing_senses_are_withheld():
    for options in ({"negative": True}, {"mismatch": True}, {"conditional": True},
                    {"multiple_dates": True}, {"reversed_roles": True}, {"reported": True}):
        _, source, bundle, pack = _case(**options)
        assert not observe_source_nominal_dates(source=source, bundle=bundle, pack=pack)


def test_nominal_date_rejects_substituted_prepared_source():
    text, source, bundle, pack = _case()
    foreign = build_bootstrap_freeform_prepared_source(source_id="source:foreign", source_text=text,
                                                        source_digest=source.source_digest)
    assert not observe_source_nominal_dates(source=foreign, bundle=bundle, pack=pack)


def test_fallback_can_add_a_qualified_candidate_before_an_abstention():
    from tests.unit.core.semantic_ingestion.test_stanza_source_proposals import _extractor

    text, source, bundle, pack = _case(noun="milestone")
    material = CurrentBootstrapV3RequestMaterializer(
        resource_policy=VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())).materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    candidate = _extractor(lambda _text, _language: ()).extract(text=text, language="en")
    assert candidate.proposal.abstained
    augmented = augment_with_source_nominal_dates(request=request, source=source, candidate=candidate,
                                                   context=SimpleNamespace(bundle=bundle, pack=pack))
    fact, = augmented.proposal.facts
    assert not augmented.proposal.abstained and fact.predicate_id == "milestone"
    assert fact.object.kind == "literal" and fact.object.canonical_value == "2027-08-19"
    assert {mention.mention_quote for mention in augmented.proposal.mentions} == {"Larkspur", "2027-08-19"}
    assert not augmented.proposal.action_states


def test_normalized_nominal_date_requires_the_exact_source_and_retained_lanes():
    from memorii.core.semantic_ingestion.bootstrap_v3_proposal import normalize_bootstrap_provider_proposal
    from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import CurrentBootstrapV3QuoteAuthority

    _, source, bundle, pack = _case(noun="milestone", split_date=True)
    observation, = observe_source_nominal_dates(source=source, bundle=bundle, pack=pack)
    candidate = source_nominal_date_proposal(source=source, observation=observation)
    material = CurrentBootstrapV3RequestMaterializer(
        resource_policy=VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())).materialize(source=source)
    request, = material.runtime_authority.proposal_requests
    quotes = CurrentBootstrapV3QuoteAuthority()
    quotes.register(material)
    proposal = normalize_bootstrap_provider_proposal(provider=candidate, request=request,
        originating_attempt_digest="a" * 64, resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
        payload_limit_authority=material.runtime_authority.payload_limit_authority)
    fact, = proposal.operation_members
    assert fact.kind == "fact" and fact.object.kind == "literal"
    date, = (mention for mention in proposal.mentions if mention.mention_quote == observation.date)
    literal = BootstrapProposalEvidenceItemV3.create(span=date.mention_span, quote=date.mention_quote)
    lanes = []
    for name, raw, payload_class in (("stanza", bundle.stanza, BootstrapStanzaLanePayloadV3),
                                     ("spacy", bundle.spacy, BootstrapSpacyLanePayloadV3)):
        payload = payload_class.create(analyzer_fingerprint=raw.analysis.analyzer_fingerprint, analysis=raw.analysis)
        authority = material.runtime_authority.payload_limit_authority
        lanes.append(BootstrapAnalysisLaneResultV3.create(lane=name, source_id=proposal.source_id,
            source_digest=proposal.source_digest, preparation_fingerprint=proposal.preparation_fingerprint,
            segment_id=proposal.segment_id, lane_payload=payload, payload_limit_policy_digest=authority.policy.policy_digest,
            payload_limit_authority_digest=authority.authority_digest, payload_digest=payload.payload_digest,
            bootstrap_analysis_provenance=proposal.bootstrap_analysis_provenance))
    arguments = dict(source=source, bundle=bundle, pack=pack, lane_results=tuple(lanes), proposal=proposal,
                     fact=fact, literal_evidence=literal)
    evidence = qualify_source_nominal_date_fact(**arguments)
    assert evidence is not None and evidence.observation == observation
    assert decode_nominal_date_evidence(encode_nominal_date_evidence(evidence)) == evidence
    assert verify_source_nominal_date_evidence(evidence=evidence, **{k: v for k, v in arguments.items() if k != "literal_evidence"})
    with pytest.raises(ValueError):
        decode_nominal_date_evidence(encode_nominal_date_evidence(evidence) + b" ")
    assert not qualify_source_nominal_date_fact(**{**arguments, "lane_results": tuple(lanes[:1])})
    assert not qualify_source_nominal_date_fact(**{**arguments, "lane_results": (*lanes, lanes[0])})
    assert not qualify_source_nominal_date_fact(**{**arguments, "fact": fact.model_copy(update={"polarity": "negative"})})


def test_selected_nominal_date_stage_retains_only_requalified_inputs(monkeypatch):
    from memorii.core.semantic_ingestion.nominal_planning_context import NominalPlanningContextV1
    from memorii.core.semantic_ingestion.source_nominal_date_capability import (
        EnrolledSourceNominalDateCapability,
        SourceNominalDateContextV1,
    )
    from memorii.core.semantic_ingestion.source_nominal_date_publication import SourceNominalDateOverlayV1
    from memorii.core.semantic_ingestion.source_normalization_stage import (
        BootstrapV3SourceNormalizationStage,
        build_selected_source_nominal_date_overlay,
    )
    from tests.unit.core.semantic_ingestion.test_source_clause_evidence import _case as clause_case

    values = clause_case()
    capability = object.__new__(EnrolledSourceNominalDateCapability)
    capability.selection = SimpleNamespace(selection_digest="f" * 64)
    monkeypatch.setattr(EnrolledSourceNominalDateCapability, "is_current", lambda _: True)
    chosen = SimpleNamespace(capability_digest="f" * 64)
    context = SourceNominalDateContextV1(selection=chosen, bundle=values["bundle"], pack=object())
    record = SimpleNamespace(proposal_digest=values["proposal"].proposal_digest,
        fact_digest=values["fact"].fact_digest, observation=SimpleNamespace(segment_id=values["proposal"].segment_id))
    monkeypatch.setattr(SourceNominalDateContextV1, "qualify", lambda *args, **kwargs: record)
    # Supply a typed literal operation; qualification is tested separately above.
    from memorii.core.memory_evolution.models import ClaimValueType
    from memorii.core.semantic_ingestion.contracts import (
        BootstrapProposalFactV3,
        BootstrapProposalLiteralObjectV3,
        BootstrapProposalTypedLiteralV3,
    )

    original = values["fact"]
    literal = BootstrapProposalLiteralObjectV3.create(value=BootstrapProposalTypedLiteralV3.create(
        literal_type=ClaimValueType.DATE, canonical_value="2027-08-19", unit=None))
    body = original.model_dump(mode="python", exclude={"schema_version", "kind", "fact_digest"})
    fact = BootstrapProposalFactV3.create(**{**body, "object": literal})
    proposal = values["proposal"].model_copy(update={"operation_members": (fact,)})
    record.fact_digest = fact.fact_digest
    core = SimpleNamespace(proposal_payload=SimpleNamespace(normalized_proposals=(proposal,)),
                           lane_results=values["lane_results"])
    request = SimpleNamespace(normalization_request_core=core)
    inputs = SimpleNamespace(prepared_source=values["source"], operation_fence_binding=SimpleNamespace(binding_digest="a" * 64),
        source_authority_evidence=object(), source_interval_evidence=None, policy_bundle=object(), planning_policy_authority=object())
    operation = SimpleNamespace(operation_member=fact, normalized_proposal=proposal, planning_construction_authority=object())
    captured = []
    monkeypatch.setattr(BootstrapV3SourceNormalizationStage, "build_request", staticmethod(lambda _: request))
    monkeypatch.setattr("memorii.core.semantic_ingestion.source_normalization_stage._native_reduction_inputs",
                        lambda **kwargs: captured.append(kwargs) or (operation,))
    monkeypatch.setattr(NominalPlanningContextV1, "create", lambda **kwargs: kwargs)
    monkeypatch.setattr(SourceNominalDateOverlayV1, "create", lambda **kwargs: SimpleNamespace(**kwargs))
    returned, overlay = build_selected_source_nominal_date_overlay(inputs, capability=capability,
                                                                     contexts={proposal.segment_id: context})
    assert returned is request and overlay.records == (record,)
    assert captured[0]["selected_nominal_date_records"][(proposal.proposal_digest, fact.fact_digest)] == record
    assert overlay.raw_bundles == (values["bundle"],)
