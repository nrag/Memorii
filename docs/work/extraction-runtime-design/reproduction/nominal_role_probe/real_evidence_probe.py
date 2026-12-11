"""Candidate-only real-model evidence probe for an open nominal relation.

The input SRL results were produced from source text alone. The gold-like
candidate in this experiment is supplied only *after* all models run. The
result is not persisted to Memorii and is not write authority.
"""
from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from memorii.core.semantic_ingestion.bootstrap_v3_proposal import normalize_bootstrap_provider_proposal
from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisLaneResultV3, BootstrapSpacyLanePayloadV3, BootstrapStanzaLanePayloadV3,
    ProviderEntityObject, ProviderFact, ProviderMention, ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import CurrentBootstrapV3QuoteAuthority
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphLanguagePair
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.semantic_ingestion.source_literal_qualification import qualifies_open_source_literal_fact
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralAnalyzerPack, SourceLiteralV3Lanes
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import build_bootstrap_freeform_prepared_source

from multilingual_probe import data
from nominal_lexicon_loader import LanguageIndex, ResourceFile, load_nominalized_role_entries
from nominalized_role_prototype import (
    ParseEvidence, RelationshipCandidate, ScopeEvidence, SemanticArgument, SemanticRoles,
    SenseEvidence, Span, assess_nominalized_role,
)


def coordinates(span):
    projection = span.projection_span
    return Span(projection.start, projection.end)


def make_lane(name, analysis, proposal, authority):
    payload_class = BootstrapStanzaLanePayloadV3 if name == "stanza" else BootstrapSpacyLanePayloadV3
    payload = payload_class.create(analyzer_fingerprint=analysis.analyzer_fingerprint, analysis=analysis)
    return BootstrapAnalysisLaneResultV3.create(
        lane=name, source_id=proposal.source_id, source_digest=proposal.source_digest,
        preparation_fingerprint=proposal.preparation_fingerprint, segment_id=proposal.segment_id,
        lane_payload=payload, payload_limit_policy_digest=authority.policy.policy_digest,
        payload_limit_authority_digest=authority.authority_digest, payload_digest=payload.payload_digest,
        bootstrap_analysis_provenance=proposal.bootstrap_analysis_provenance,
    )


def main():
    assets, lex, out = Path("/assets"), Path("/lex"), Path("/out")
    config = json.loads(Path("/opt/profile.json").read_text())
    pair, = (OpenGraphLanguagePair.model_validate(value) for value in config["language_pairs"]
             if value["language"] == "en")
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    lanes = SourceLiteralV3Lanes(
        resource_policy=policy, language="en",
        stanza_pack=SourceLiteralAnalyzerPack(pair.stanza.manifest(), assets, pair.stanza_structure.policy()),
        spacy_pack=SourceLiteralAnalyzerPack(pair.spacy.manifest(), assets, pair.spacy_structure.policy(),
                                            model_path=pair.spacy.model_path),
    )
    wn = ResourceFile(lex / "wordnet.zip", "cbda5ea6eef7f36a97a43d4a75f85e07fccbb4f23657d27b4ccbc93e2646ab59")
    omw = ResourceFile(lex / "omw-1.4.zip", "3b941e664852f3297b6040236626065796a2aaf7d7f9eec8779a3beaa1096c2d")
    nomlex = ResourceFile(lex / "NOMLEX-plus-clean.1.0", "1abb611d3e78f046b9601181d38b7214618cb1b38e6b024bdfffe4057575f224")
    language = LanguageIndex(language="en", kind="wordnet_direct")
    lexical = load_nominalized_role_entries(wordnet=wn, omw=omw, nomlex=nomlex,
                                           source_pack=language, target_pack=language,
                                           source_lemma="own", nominal_label="owner")
    with ZipFile(wn.verified()) as corpus:
        synsets = data("wordnet/data.noun", corpus) | data("wordnet/data.verb", corpus)
    source_senses = tuple(sorted(key[1] for key, value in synsets.items() if key[0] == "v" and "own" in value["words"]))
    nominal_senses = tuple(sorted(key[1] for key, value in synsets.items() if key[0] == "n" and "owner" in value["words"]))
    all_srl = tuple(map(json.loads, Path("/srl/results-heldout.jsonl").read_text().splitlines()))
    model = all_srl[0]
    role_rows = {row["id"]: row for row in all_srl[1:]}
    results = []
    for case_id, text, anchor in (
        ("en_owns", "Lina owns Orion.", "owns"),
        ("en_owns_negated", "Lina does not own Orion.", "own"),
        ("en_owns_reported", "According to a report, Lina owns Orion.", "owns"),
    ):
        digest = sha256(text.encode()).hexdigest()
        source = build_bootstrap_freeform_prepared_source(source_id="source:" + case_id, source_text=text,
                                                          source_digest=digest)
        material = CurrentBootstrapV3RequestMaterializer(resource_policy=policy, lanes=lanes).materialize(source=source)
        request, = material.runtime_authority.proposal_requests
        quotes = CurrentBootstrapV3QuoteAuthority()
        quotes.register(material)
        candidate = ProviderSemanticProposal(
            mentions=(ProviderMention(local_id="first", mention_quote="Lina", mention_context_quote=text),
                      ProviderMention(local_id="second", mention_quote="Orion", mention_context_quote=text)),
            facts=(ProviderFact(local_id="source-fact", predicate_id=anchor, subject_entity_ref="first",
                                object=ProviderEntityObject(entity_ref="second"), assertion_quote=text,
                                predicate_anchor_quote=anchor, polarity="positive", commitment="asserted"),),
            abstained=False,
        )
        proposal = normalize_bootstrap_provider_proposal(
            provider=candidate, request=request, originating_attempt_digest="a" * 64, resolve_quote=quotes.resolve,
            projection_quote_verifier=quotes, payload_limit_authority=material.runtime_authority.payload_limit_authority,
        )
        lane_values = tuple(make_lane(name, getattr(lanes, name)(material.linguistic_request(request, name)),
                                      proposal, material.runtime_authority.payload_limit_authority)
                            for name in ("stanza", "spacy"))
        # Exercise actual typed serialization roundtrip, not a Memorii graph write.
        lane_values = tuple(BootstrapAnalysisLaneResultV3.model_validate_json(lane.model_dump_json())
                            for lane in lane_values)
        fact, = proposal.operation_members
        literal_ok = qualifies_open_source_literal_fact(fact=fact, proposal=proposal, lane_results=lane_values,
                                                       source=source)
        anchors = coordinates(fact.predicate_anchor.span)
        mentions = {item.mention_quote: coordinates(item.mention_span) for item in proposal.mentions}
        role = role_rows[case_id]
        if role["text"] != text:
            raise ValueError("source-only role evidence does not match the input")
        root_tokens = [item for item in role["tokens"] if item["tag"] == "r0:root"]
        role_anchor = (Span(min(item["start"] for item in root_tokens), max(item["end"] for item in root_tokens))
                       if root_tokens else None)
        actual_srl = SemanticRoles(source_digest=digest, analyzer_fingerprint=model["weights_sha256"],
                                   predicate=anchors,
                                   status="complete" if role_anchor == anchors else "partial",
                                   arguments=tuple(SemanticArgument(role=item["tag"],
                                                                    span=Span(item["start"], item["end"]))
                                                   for item in role["tokens"] if ":arg" in item["tag"]))
        summary = {"case": case_id, "source": text, "literal_scope_and_roles_verified": literal_ok,
                   "lane_statuses": [lane.lane_payload.analysis.status for lane in lane_values],
                   "srl_predicate_anchor_exact": role_anchor == anchors,
                   "srl_roles": [{"role": item.role, "span": [item.span.start, item.span.end]}
                                 for item in actual_srl.arguments],
                   "source_senses": source_senses, "nominal_senses": nominal_senses,
                   "origin": "actual parser and SRL outputs, candidate supplied after models ran",
                   "decision": "unresolved_scope", "reversed_decision": "not_assessed"}
        if literal_ok:
            parses = []
            for lane in lane_values:
                analysis = lane.lane_payload.analysis
                clause, = analysis.clauses
                tokens = {token.token_id: token for token in analysis.tokens}
                arguments = {item.grammatical_role: item for item in clause.arguments}
                parses.append(ParseEvidence(
                    source_digest=digest, analyzer_fingerprint=analysis.analyzer_fingerprint, language="en",
                    predicate=anchors, lemma=tokens[clause.predicate_head_token_id].lemma,
                    subject=coordinates(arguments["subject"].source_span),
                    object=coordinates(arguments["object"].source_span), voice=clause.voice, status=analysis.status,
                ))
            scopes = tuple(ScopeEvidence(source_digest=digest, analyzer_fingerprint=item.analyzer_fingerprint,
                                         predicate=anchors, status="asserted") for item in parses)
            senses = SenseEvidence(source_digest=digest, analyzer_fingerprint=wn.sha256, predicate=anchors,
                                   source_senses=source_senses, nominal_senses=nominal_senses,
                                   complete_alternatives=True)
            edge = RelationshipCandidate(label="owner", predicate=anchors, subject=mentions["Orion"],
                                         object=mentions["Lina"])
            kwargs = dict(source=text, lexicon=lexical, parsers=tuple(parses), scopes=scopes,
                          sense=senses, semantic_roles=actual_srl)
            decision = assess_nominalized_role(candidate=edge, **kwargs)
            reverse = assess_nominalized_role(candidate=RelationshipCandidate(
                label=edge.label, predicate=edge.predicate, subject=edge.object, object=edge.subject), **kwargs)
            summary.update(decision=decision.status + ":" + decision.reason,
                           reversed_decision=reverse.status + ":" + reverse.reason)
        out.joinpath(case_id + "-lanes.json").write_text(json.dumps([
            json.loads(lane.model_dump_json()) for lane in lane_values], ensure_ascii=False, indent=2) + "\n")
        results.append(summary)
        print(json.dumps(summary, ensure_ascii=False), flush=True)
    out.joinpath("real-evidence-results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
