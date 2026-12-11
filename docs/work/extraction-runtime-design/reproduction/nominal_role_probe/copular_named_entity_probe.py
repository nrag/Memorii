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
def pat(subject,obj,assertion):return RelationalNounPattern(frozenset({'NOUN'}),subject,obj,assertion,frozenset({'AUX'}),frozenset({'PROPN'}))
policies={
 ('en','stanza'):pat((D('nmod'),),(U('nsubj'),),(U('nsubj'),D('cop'))),
 ('en','spacy'):pat((D('prep'),D('pobj')),(U('nsubj'),D('attr')),(U('nsubj'),)),
 ('es','stanza'):pat((D('nmod'),),(D('nsubj'),),(D('cop'),)),
 ('es','spacy'):pat((D('nmod'),),(U('nsubj'),),(U('nsubj'),D('cop'))),
}
scope=RelationalScopePolicy(frozenset({'det','nsubj','case','nmod','cop','root','punct','prep','pobj','attr','advmod','neg','compound','flat'}),frozenset({'not','no'}),frozenset({('Polarity','Neg'),('PronType','Neg'),('Mood','Cnd')}),frozenset({'.'}))
for lang,text,noun in [('en','The curator of Saffron Quay project is Tessa Park.','curator')]:
    pair,=tuple(OpenGraphLanguagePair.model_validate(v) for v in config['language_pairs'] if v['language']==lang); assets=Path('/assets')
    lanes=SourceLiteralV3Lanes(resource_policy=policy,language=lang,stanza_pack=SourceLiteralAnalyzerPack(pair.stanza.manifest(),assets,pair.stanza_structure.policy()),spacy_pack=SourceLiteralAnalyzerPack(pair.spacy.manifest(),assets,pair.spacy_structure.policy(),model_path=pair.spacy.model_path))
    maker=fixture.build_bootstrap_freeform_prepared_source
    if lang=='es':
        definition=inspect.getsource(maker).replace('declared_language="en"','declared_language="es"')
        namespace={};exec(definition,fixture.__dict__,namespace);maker=namespace[maker.__name__]
    source=maker(source_id='source:'+lang,source_text=text,source_digest=sha256(text.encode()).hexdigest())
    material=CurrentBootstrapV3RequestMaterializer(resource_policy=policy,lanes=lanes).materialize(source=source);req,=material.runtime_authority.proposal_requests
    raws=[]
    for kind in ('stanza','spacy'):
        literal,raw=getattr(lanes,kind+'_with_raw')(material.linguistic_request(req,kind),selection_digest='f'*64)
        raws.append(raw)
    a,b=(r.analysis for r in raws)
    selection=RelationalNounSelection('f'*64,a.source_id,a.source_digest,a.preparation_fingerprint,a.segment_id,a.segment_language_route_digest,
        RelationalNounLanePolicy(a.analyzer_manifest_digest,a.analyzer_fingerprint,(policies[(lang,'stanza')],),scope),
        RelationalNounLanePolicy(b.analyzer_manifest_digest,b.analyzer_fingerprint,(policies[(lang,'spacy')],),scope))
    def span(word):i=text.index(word);return i,i+len(word)
    candidate=RelationalNounCandidate(noun,span(noun),span('Saffron Quay'),span('Tessa Park'),(0,len(text.rstrip('.'))))
    result=qualifies_relational_noun_candidate(candidate=candidate,text=text,segment_start=0,segment_end=len(text),raw_lanes=tuple(raws),selection=selection)
    print(json.dumps({'lang':lang,'text':text,'qualified':result,'raw_status':[r.analysis.status for r in raws], 'mentions': [[{'kind':m.kind,'text':text[m.source_span.projection_span.start:m.source_span.projection_span.end]} for m in r.analysis.mentions] for r in raws], 'trees': [[{'text':t.surface_text, 'lemma':t.lemma, 'upos':t.upos, 'dep':next(a.relation for a in r.analysis.dependencies if a.dependent_token_id==t.token_id and not a.enhanced)} for t in r.analysis.tokens] for r in raws]},ensure_ascii=False),flush=True)
