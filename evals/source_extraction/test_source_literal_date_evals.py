"""The evaluation date path enrolls explicit production V2 role packs."""
import json
from types import SimpleNamespace

import pytest
from run_extraction_evals import _proposal_edges, _stage_source_literal_date_profile


def test_date_eval_uses_typed_selected_packs(tmp_path, monkeypatch):
    from memorii.integrations import hermes_local_authority

    policy = {"subject_dependencies": ["nsubj"], "date_dependencies": ["obl"],
        "subtree_dependencies": ["case"], "allowed_dependencies": ["case", "nsubj", "obl", "root"],
        "forbidden_lemmas": ["if", "not"],
        "forbidden_features": [["Mood", "Cnd"], ["Polarity", "Neg"], ["PronType", "Neg"]],
        "terminal_punctuation": ["."]}
    config = tmp_path / "date.json"
    config.write_text(json.dumps({"language_packs": [{"language": "xx", "stanza": policy, "spacy": policy}]}))
    monkeypatch.setattr(hermes_local_authority, "select_local_source_literal_date_capability", lambda **kw: kw)
    result = _stage_source_literal_date_profile(config_path=config, home=tmp_path)
    pack, = result["language_packs"]
    assert pack.language == "xx" and pack.stanza.date_dependencies == ("obl",)
    config.write_text(json.dumps({"language_packs": [{"language": "xx", "stanza": policy}]}))
    with pytest.raises(ValueError, match="requires language"):
        _stage_source_literal_date_profile(config_path=config, home=tmp_path)


def test_class_scores_only_independently_qualified_exact_date_span():
    from memorii.core.semantic_ingestion.source_literal_date_role import (
        qualify_source_literal_date_role,
    )
    from open_class_evals import _qualified_date_entities
    from tests.unit.core.semantic_ingestion.test_source_literal_date_role import _case

    case = _case()
    record = qualify_source_literal_date_role(**case)
    assert record is not None
    payload = SimpleNamespace(normalized_proposals=(case["proposal"],))
    unscored = []
    assert not _proposal_edges(payload, unscored_literals=unscored)
    assert unscored[0]["reason"] == "literal_source_span_unbound"
    key = (case["proposal"].proposal_digest, case["fact"].fact_digest)
    edges = _proposal_edges(payload, unscored_literals=[], qualified_date_records={key: record})
    edge, = edges
    assert (edge.object.text, edge.object.start, edge.object.end) == ("2027-12-04", 15, 25)
    assert _qualified_date_entities({key: record}) == {("time_expression", edge.object)}
    assert _qualified_date_entities({}) == set()
    with pytest.raises(ValueError, match="does not match"):
        _proposal_edges(payload, unscored_literals=[], qualified_date_records={key:
            record.model_copy(update={"fact_digest": "0" * 64})})


def test_class_date_join_runs_selected_production_qualifier(monkeypatch):
    from memorii.core.semantic_ingestion import bootstrap_v3_evidence
    from memorii.core.semantic_ingestion.source_literal_date_role import (
        qualify_source_literal_date_role,
    )
    from open_class_evals import _qualified_date_records
    from tests.unit.core.semantic_ingestion.test_source_literal_date_role import _case

    case = _case()
    record = qualify_source_literal_date_role(**case)
    calls = []
    context = SimpleNamespace(qualify=lambda **values: calls.append(values) or record)
    capability = SimpleNamespace(capture=lambda **_: context, is_current=lambda: True)
    monkeypatch.setattr(bootstrap_v3_evidence, "BootstrapV3EvidenceProducer", lambda **_: SimpleNamespace(
        produce=lambda **_: case["lane_results"]))
    material = SimpleNamespace(source=case["source"], linguistic_request=object(), predicate_request=object(),
        temporal_request=object(), runtime_authority=SimpleNamespace(payload_limit_authority=object()))
    lanes = SimpleNamespace(stanza=object(), spacy=object(), predicate=object(), temporal=object())
    result = _qualified_date_records(capability=capability, request=object(), material=material,
                                     lanes=lanes, proposal=case["proposal"])
    assert result == {(case["proposal"].proposal_digest, case["fact"].fact_digest): record}
    assert len(calls) == 1 and calls[0]["lane_results"] == case["lane_results"]
    capability.capture = lambda **_: None
    assert _qualified_date_records(capability=capability, request=object(), material=material,
                                   lanes=lanes, proposal=case["proposal"]) == {}


def test_class_scores_both_date_evidence_types_and_rejects_foreign_evidence():
    from memorii.core.semantic_ingestion.bootstrap_v3_proposal import normalize_bootstrap_provider_proposal
    from memorii.core.semantic_ingestion.contracts import BootstrapProposalEvidenceItemV3
    from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import CurrentBootstrapV3QuoteAuthority
    from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
    from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
    from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
    from memorii.core.semantic_ingestion.source_literal_date_role import qualify_source_literal_date_role
    from memorii.core.semantic_ingestion.source_nominal_date_observation import (
        NominalDateEvidenceV1, observe_source_nominal_dates, source_nominal_date_proposal,
    )
    from tests.unit.core.semantic_ingestion.test_source_literal_date_role import _case as literal_case
    from tests.unit.core.semantic_ingestion.test_source_nominal_date_observation import _case as nominal_case

    direct = literal_case()
    direct_record = qualify_source_literal_date_role(**direct)
    assert direct_record is not None
    _, source, bundle, pack = nominal_case(noun="milestone", split_date=True)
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
    date, = (item for item in proposal.mentions if item.mention_quote == observation.date)
    literal = BootstrapProposalEvidenceItemV3.create(span=date.mention_span, quote=date.mention_quote)
    record = NominalDateEvidenceV1.create(proposal_digest=proposal.proposal_digest, fact_digest=fact.fact_digest,
                                          observation=observation, literal_evidence=literal)
    direct_key = (direct["proposal"].proposal_digest, direct["fact"].fact_digest)
    nominal_key = (proposal.proposal_digest, fact.fact_digest)
    payload = SimpleNamespace(normalized_proposals=(direct["proposal"], proposal))
    records = {direct_key: direct_record, nominal_key: record}
    edges = _proposal_edges(payload, unscored_literals=[], qualified_date_records=records)
    assert {edge.object.text for edge in edges} == {"2027-12-04", "2027-08-19"}
    foreign_values = observation.model_dump(exclude={"schema_version", "observation_digest"})
    foreign_values["source_id"] = "foreign"
    foreign = type(observation).create(**foreign_values)
    bad_record = NominalDateEvidenceV1.create(proposal_digest=proposal.proposal_digest, fact_digest=fact.fact_digest,
                                              observation=foreign, literal_evidence=literal)
    with pytest.raises(ValueError):
        _proposal_edges(payload, unscored_literals=[], qualified_date_records={**records, nominal_key: bad_record})
    wrong_literal = BootstrapProposalEvidenceItemV3.create(span=literal.span, quote="2027-08-20")
    bad_literal_record = NominalDateEvidenceV1.create(proposal_digest=proposal.proposal_digest,
        fact_digest=fact.fact_digest, observation=observation, literal_evidence=wrong_literal)
    with pytest.raises(ValueError, match="does not match"):
        _proposal_edges(payload, unscored_literals=[], qualified_date_records={**records, nominal_key: bad_literal_record})
    foreign_literal = BootstrapProposalEvidenceItemV3.create(span=direct_record.literal_evidence.span,
                                                            quote=literal.quote)
    foreign_literal_record = NominalDateEvidenceV1.create(proposal_digest=proposal.proposal_digest,
        fact_digest=fact.fact_digest, observation=observation, literal_evidence=foreign_literal)
    with pytest.raises(ValueError, match="does not match"):
        _proposal_edges(payload, unscored_literals=[], qualified_date_records={**records, nominal_key: foreign_literal_record})
    with pytest.raises(ValueError, match="does not match"):
        _proposal_edges(payload, unscored_literals=[], qualified_date_records={**records, nominal_key:
            record.model_copy(update={"fact_digest": "0" * 64})})
