"""Independent source-only event phrase trial; no provider calls."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import memorii
from memorii.core.memory_evolution.bootstrap_profile import BootstrapProfileReleaseBuilder, BootstrapProfileReleaseVerifier
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import VerifiedBootstrapV3ResourcePolicy
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3RequestMaterializer
from memorii.core.semantic_ingestion.project_assertions_profile import load_project_assertions_bundle
from memorii.core.semantic_ingestion.source_event_capability import EnrolledSourceEventCapability
from memorii.core.semantic_ingestion.source_event_phrase import (
    EventMorphologyStatePatternV1, EventPhraseLanePolicyV1, SourceEventPhrasePolicyV1, observe_source_event_phrase,
)
from memorii.core.semantic_ingestion.source_language_detection import FastTextSourceLanguageDetector
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet
from memorii.core.semantic_ingestion.source_preparation import BootstrapDetectedTextPreparationProducer, make_text_preparation_request
from memorii.integrations.hermes_local_authority import authorize_local_level2
from open_class_evals import _class_source_id, _fixture_observation
from run_extraction_evals import _stage_event_state_profile, _stage_open_profile

if '/site-packages/' not in str(Path(memorii.__file__).resolve()):
    raise RuntimeError('probe must use the installed package')


def describe(raw):
    by_id = {token.token_id: token for token in raw.analysis.tokens}
    return [{'text': by_id[arc.dependent_token_id].surface_text,
             'lemma': by_id[arc.dependent_token_id].lemma,
             'upos': by_id[arc.dependent_token_id].upos,
             'features': [(item.name, item.value) for item in by_id[arc.dependent_token_id].morphological_features],
             'relation': arc.relation,
             'head': None if arc.governor_token_id is None else by_id[arc.governor_token_id].surface_text}
            for arc in raw.analysis.dependencies if not arc.enhanced]


with TemporaryDirectory(prefix='memorii-event-phrase-heldout-') as directory:
    home = Path(directory)
    authorize_local_level2(hermes_home=home)
    selection = _stage_open_profile(config_path=Path('/probe/open-profile.json'), assets=Path('/assets'),
                                    home=home, model='controlled')
    root = home / 'memorii' / 'open-graph-assets'
    detector = FastTextSourceLanguageDetector.from_local_model(
        model_path=root / selection.language_model.relative_path, model_sha256=selection.language_model.sha256,
        expected_fasttext_version=selection.language_runtime_version,
        minimum_probability_ppm=selection.minimum_probability_ppm, minimum_margin_ppm=selection.minimum_margin_ppm)
    resource_policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    lanes = SourceLiteralV3LaneSet(resource_policy=resource_policy, selection=selection,
        installation_id=selection.installation_id, bootstrap_sidecar_digest=selection.bootstrap_sidecar_digest,
        asset_root=root, detector_fingerprint=detector.model_fingerprint)
    event_selection = _stage_event_state_profile(config_path=Path('/probe/event-config.json'), home=home, base_selection=selection)
    event = EnrolledSourceEventCapability(lanes=lanes, selection=event_selection, is_current=lambda: True)
    profile = BootstrapProfileReleaseVerifier.verify(payloads=BootstrapProfileReleaseBuilder.build().payloads)
    producer = BootstrapDetectedTextPreparationProducer(profile=profile, detector=detector, selection=selection, lanes=lanes)
    materializer = CurrentBootstrapV3RequestMaterializer(resource_policy=resource_policy, lanes=lanes)
    for line in Path('/probe/heldout.jsonl').read_text(encoding='utf-8').splitlines():
        row = json.loads(line)
        source_observation = _fixture_observation(source_id=_class_source_id(row['text']), text=row['text'])
        outcome, reason, _ = producer.classify_detected_projection(profile=profile, ingress=None,
            projection=source_observation.semantic_text_projection)
        result = {**row, 'classification': outcome, 'reason': reason, 'actual': None, 'lanes': None}
        if outcome == 'selected_pipeline_pending':
            source = producer(make_text_preparation_request(observation=source_observation,
                policy=profile.artifacts.profile_manifest.preparation_policy))
            material = materializer.materialize(source=source)
            requests = material.runtime_authority.proposal_requests
            if len(requests) != 1:
                result['reason'] = 'expected one prepared segment'
            else:
                captured = event.capture(request=requests[0], material=material)
                if captured is None:
                    result['reason'] = 'selected event route unavailable'
                else:
                    selected, bundle = captured
                    lang = bundle.stanza.analysis.language
                    future = (EventMorphologyStatePatternV1(state='planned', required_features=(('Mood', 'Ind'), ('Tense', 'Fut'))),) if lang == 'es' else ()
                    stanza = EventPhraseLanePolicyV1(phrase_dependencies=('amod','case','compound','det','nmod','obj'),
                        morphology_states=future, max_phrase_tokens=12)
                    spacy = EventPhraseLanePolicyV1(phrase_dependencies=(('amod','case','compound','det','nmod','obj') if lang == 'es' else ('amod','compound','det','dobj','pobj','prep')),
                        morphology_states=future, max_phrase_tokens=12)
                    policy = SourceEventPhrasePolicyV1.create(event_selection_digest=selected.selection_digest, stanza=stanza, spacy=spacy)
                    value = observe_source_event_phrase(source=source, bundle=bundle, selection=selected, policy=policy)
                    result['lanes'] = {'stanza': describe(bundle.stanza), 'spacy': describe(bundle.spacy)}
                    if value is not None:
                        result['actual'] = {'anchor':value.source_observation.event.quote, 'phrase':value.phrase.quote,
                            'roles':sorted([[r.role,r.participant.quote] for r in value.source_observation.roles]),
                            'state':value.state.state if value.state else None, 'marker':value.state.marker.quote if value.state else None}
        expected = None if row['phrase'] is None else {'phrase': row['phrase'], 'roles': sorted(row['roles']),
                                                        'state': row['state'], 'marker': row['marker']}
        actual = result['actual']
        if actual is not None:
            actual = {key: value for key, value in actual.items() if key != 'anchor'}
        result['matches_expected'] = outcome == 'selected_pipeline_pending' and actual == expected
        with Path('/probe/results.jsonl').open('a', encoding='utf-8') as output:
            output.write(json.dumps(result, ensure_ascii=False)+'\n')
        print(json.dumps({'id':row['id'], 'classification':outcome, 'actual':result['actual'],
                          'matches_expected':result['matches_expected']}, ensure_ascii=False), flush=True)
