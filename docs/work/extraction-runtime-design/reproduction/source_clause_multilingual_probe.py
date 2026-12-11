import inspect,json
from hashlib import sha256
from pathlib import Path
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphLanguagePair
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralAnalyzerPack, SourceLiteralV3Lanes
from memorii.core.semantic_ingestion.relational_noun_candidates import DependencyStep, RelationalNounCandidate, RelationalNounPattern
from memorii.core.semantic_ingestion.relational_noun_qualification import RelationalNounLanePolicy,RelationalNounSelection,RelationalScopePolicy,qualifies_relational_noun_candidate
import tests.fixtures.semantic_ingestion.source_normalization_fixture_builder as fixture

config=json.loads(Path('/opt/profile.json').read_text());policy=VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
D=lambda relation:DependencyStep('down',frozenset({relation}))
U=lambda relation:DependencyStep('up',frozenset({relation}))
def pat(subject,obj,assertion):return RelationalNounPattern(frozenset({'NOUN'}),subject,obj,assertion,frozenset({'AUX'}))
policies={
 ('en','stanza'):pat((D('nmod'),),(U('nsubj'),),(U('nsubj'),D('cop'))),
 ('en','spacy'):pat((D('prep'),D('pobj')),(U('nsubj'),D('attr')),(U('nsubj'),)),
 ('es','stanza'):pat((D('nmod'),),(D('nsubj'),),(D('cop'),)),
 ('es','spacy'):pat((D('nmod'),),(U('nsubj'),),(U('nsubj'),D('cop'))),
}
scope=RelationalScopePolicy(frozenset({'det','nsubj','case','nmod','cop','root','punct','prep','pobj','attr','advmod','neg','compound','flat'}),frozenset({'not','no'}),frozenset({('Polarity','Neg'),('PronType','Neg'),('Mood','Cnd')}),frozenset({'.'}))
from tempfile import TemporaryDirectory
from open_class_evals import _fixture_observation, _class_source_id
from run_extraction_evals import _stage_open_profile
from memorii.integrations.hermes_local_authority import authorize_local_level2
from memorii.core.memory_evolution.bootstrap_profile import BootstrapProfileReleaseBuilder, BootstrapProfileReleaseVerifier
from memorii.core.semantic_ingestion.source_language_detection import FastTextSourceLanguageDetector
from memorii.core.semantic_ingestion.source_preparation import BootstrapDetectedTextPreparationProducer, make_text_preparation_request
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet

with TemporaryDirectory() as directory:
    home=Path(directory);authorize_local_level2(hermes_home=home)
    selection=_stage_open_profile(config_path=Path('/opt/profile.json'),assets=Path('/assets'),home=home,model='controlled')
    asset_root=home/'memorii'/'open-graph-assets'
    detector=FastTextSourceLanguageDetector.from_local_model(model_path=asset_root/selection.language_model.relative_path, model_sha256=selection.language_model.sha256,expected_fasttext_version=selection.language_runtime_version,minimum_probability_ppm=selection.minimum_probability_ppm,minimum_margin_ppm=selection.minimum_margin_ppm)
    lanes=SourceLiteralV3LaneSet(resource_policy=policy,selection=selection,installation_id=selection.installation_id,bootstrap_sidecar_digest=selection.bootstrap_sidecar_digest,asset_root=asset_root,detector_fingerprint=detector.model_fingerprint)
    profile=BootstrapProfileReleaseVerifier.verify(payloads=BootstrapProfileReleaseBuilder.build().payloads)
    producer=BootstrapDetectedTextPreparationProducer(profile=profile,detector=detector,selection=selection,lanes=lanes)
    from memorii.core.semantic_ingestion.source_clause_evidence import SourceClauseLanePolicyV1, SourceClausePackV1, qualify_source_clause
    from memorii.core.semantic_ingestion.contracts import BootstrapAnalysisLaneResultV3, BootstrapSpacyLanePayloadV3, BootstrapStanzaLanePayloadV3, ProviderSemanticProposal, ProviderMention, ProviderFact, ProviderEntityObject
    from memorii.core.semantic_ingestion.bootstrap_v3_proposal import normalize_bootstrap_provider_proposal
    from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import CurrentBootstrapV3QuoteAuthority
    from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
    from memorii.core.semantic_ingestion.source_mention_observation import MentionAnalyzerSelection
    p = SourceClauseLanePolicyV1(subject_dependencies=('nsubj',),object_dependencies=('dobj','obj'), argument_dependencies=('compound','det','flat'),coordination_dependencies=('conj',),coordinator_dependencies=('cc',),coordinator_lemmas=('and',),forbidden_lemmas=('if','never','no','not'),forbidden_features=(('Mood','Cnd'),('Polarity','Neg'),('PronType','Neg')),terminal_punctuation=('.',))
    pack=SourceClausePackV1.create(language='en',stanza=p,spacy=p)
    es_policy = SourceClauseLanePolicyV1(subject_dependencies=('nsubj',),object_dependencies=('obj',), argument_dependencies=('amod','case','det','flat'),coordination_dependencies=('conj',),coordinator_dependencies=('cc',),coordinator_lemmas=('y',),forbidden_lemmas=('no','nunca','si'),forbidden_features=(('Mood','Cnd'),('Polarity','Neg'),('PronType','Neg')),terminal_punctuation=('.',))
    es_pack=SourceClausePackV1.create(language='es',stanza=es_policy,spacy=es_policy)
    for text, assertion, expected, anchor, selected_pack in (
        ('Lina reparó Orion y Mira nunca llamó Vega.','Lina reparó Orion',True,'reparó',es_pack),
    ):
        observation=_fixture_observation(source_id=_class_source_id(text),text=text)
        source=producer(make_text_preparation_request(observation=observation,policy=profile.artifacts.profile_manifest.preparation_policy))
        material=CurrentBootstrapV3RequestMaterializer(resource_policy=policy,lanes=lanes).materialize(source=source)
        request,=material.runtime_authority.proposal_requests
        quotes=CurrentBootstrapV3QuoteAuthority();quotes.register(material)
        candidate=ProviderSemanticProposal(mentions=(ProviderMention(local_id='p',mention_quote='Lina',mention_context_quote=assertion),ProviderMention(local_id='o',mention_quote='Orion',mention_context_quote=assertion)),facts=(ProviderFact(local_id='f',predicate_id=anchor,subject_entity_ref='p',object=ProviderEntityObject(entity_ref='o'),assertion_quote=assertion,predicate_anchor_quote=anchor,polarity='positive',commitment='asserted'),),abstained=False)
        proposal=normalize_bootstrap_provider_proposal(provider=candidate,request=request,originating_attempt_digest='a'*64,resolve_quote=quotes.resolve,projection_quote_verifier=quotes,payload_limit_authority=material.runtime_authority.payload_limit_authority)
        fact,=proposal.operation_members
        raws=[]; rows=[]
        for lane_name,payload_type in (('stanza',BootstrapStanzaLanePayloadV3),('spacy',BootstrapSpacyLanePayloadV3)):
            literal,raw=getattr(lanes,lane_name+'_with_raw')(material.linguistic_request(request,lane_name),selection_digest='f'*64)
            payload=payload_type.create(analyzer_fingerprint=literal.analyzer_fingerprint,analysis=literal)
            limits=material.runtime_authority.payload_limit_authority
            rows.append(BootstrapAnalysisLaneResultV3.create(lane=lane_name,source_id=proposal.source_id,source_digest=proposal.source_digest,preparation_fingerprint=proposal.preparation_fingerprint,segment_id=proposal.segment_id,lane_payload=payload,payload_limit_policy_digest=limits.policy.policy_digest,payload_limit_authority_digest=limits.authority_digest,payload_digest=payload.payload_digest,bootstrap_analysis_provenance=proposal.bootstrap_analysis_provenance))
            raws.append(raw)
        bundle=RawAnalysisBundleV1.create(selection_digest='f'*64,source_id=source.source_id,source_digest=source.source_digest,preparation_fingerprint=source.preparation_fingerprint,segment_id=request.segment.segment_id,stanza=raws[0],spacy=raws[1])
        a,b=[raw.analysis for raw in raws]
        chosen=MentionAnalyzerSelection.create(capability_digest='f'*64,source_id=source.source_id,source_digest=source.source_digest,preparation_fingerprint=source.preparation_fingerprint,segment_id=request.segment.segment_id,language_route_digest=a.segment_language_route_digest,stanza_manifest_digest=a.analyzer_manifest_digest,stanza_fingerprint=a.analyzer_fingerprint,spacy_manifest_digest=b.analyzer_manifest_digest,spacy_fingerprint=b.analyzer_fingerprint)
        evidence=qualify_source_clause(fact=fact,proposal=proposal,lane_results=tuple(rows),source=source,selection=chosen,bundle=bundle,pack=selected_pack)
        descriptions=[]
        for raw in raws:
            aa=raw.analysis; by={t.token_id:t.surface_text for t in aa.tokens}
            descriptions.append([{'token':by[arc.dependent_token_id],'head':by.get(arc.governor_token_id),'relation':arc.relation} for arc in aa.dependencies if not arc.enhanced])
        print(json.dumps({'text':text,'expected_qualified':expected,'qualified':evidence is not None,'lanes':descriptions}),flush=True)
