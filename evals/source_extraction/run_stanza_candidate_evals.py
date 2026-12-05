"""Offline candidate-only evaluation; does not exercise Hermes or Luna."""
import importlib.util
import json
import sys
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

import memorii
from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphStanzaPack
from memorii.core.semantic_ingestion.source_language_detection import FastTextSourceLanguageDetector
from memorii.core.semantic_ingestion.stanza_candidate_extraction import StanzaCandidateExtractor, StanzaCandidatePack

assert 'site-packages' in memorii.__file__, memorii.__file__
assert all(importlib.util.find_spec(name) is None for name in ('spacy', 'transformers', 'wtpsplit'))
root = Path('/assets')
config = json.loads(Path('/config.json').read_text())
packs = [OpenGraphStanzaPack.model_validate(pack) for pack in config['stanza_packs']]
extractor = StanzaCandidateExtractor.from_packs({p.language: StanzaCandidatePack(manifest=p.manifest(), asset_root=root) for p in packs})
detector = FastTextSourceLanguageDetector.from_local_model(model_path=root / config['language_model']['relative_path'], model_sha256=config['language_model']['sha256'], expected_fasttext_version=config['language_runtime_version'], minimum_probability_ppm=config['minimum_probability_ppm'], minimum_margin_ppm=config['minimum_margin_ppm'])
corpus = Path('/labels/labels.jsonl').read_bytes()
assert sha256(corpus).hexdigest() == '37d0ef86000a8cab35d9ca04c2b1895fde3b18020cf03d0bb4d1551a6a94c8f5'
notes = [json.loads(line) for line in corpus.splitlines() if line.strip()]
assert len(notes) == 50
results=[]
with Path('/out/cases.jsonl').open('w') as output:
 for note in notes:
  text=note['text']; gold=note['expected']['entities']; decision=detector.detect(text, available_languages=tuple(p.language for p in packs))
  for entity in gold:
   mention=entity['mention']; assert text[mention['start']:mention['end']] == mention['text']
  predicted=[]; sentence_count=0
  if decision.status == 'selected':
   batch=extractor.extract(text=text,language=decision.language)
   predicted=[asdict(name) for name in batch.names]; sentence_count=len(batch.sentences)
  expected={(e['mention']['start'],e['mention']['end'],e['mention']['text']) for e in gold}
  actual={(e['start'],e['end'],e['quote']) for e in predicted}
  item={'id':note['id'],'labeled_language':note['language'],'detection_status':decision.status,'detected_language':decision.language,'candidates':[{'language':c.language,'probability_ppm':c.probability_ppm} for c in decision.candidates],'extraction_status':'unverified' if decision.status=='selected' else 'not_run','sentence_count':sentence_count,'names':predicted,'expected_entities':gold,'expected_relationships':note['expected'].get('relationships',[]),'matched_span_count':len(expected & actual),'expected_span_count':len(expected),'predicted_span_count':len(actual),'span_exact':actual==expected}
  results.append(item); output.write(json.dumps(item,ensure_ascii=False)+'\n'); output.flush()
  print(f"case {len(results)}/50 {item['id']} {decision.status} {item['matched_span_count']}/{item['expected_span_count']} spans",flush=True)
summary={'evaluation':'experimental_unverified_stanza_candidate_only','corpus_sha256':sha256(corpus).hexdigest(),'count':len(results),'selected':sum(x['detection_status']=='selected' for x in results),'uncertain':sum(x['detection_status']=='uncertain' for x in results),'unsupported':sum(x['detection_status']=='unsupported' for x in results),'matching_exact_source_spans':sum(x['matched_span_count'] for x in results),'expected_source_spans':sum(x['expected_span_count'] for x in results),'predicted_source_spans':sum(x['predicted_span_count'] for x in results),'notes_with_exact_span_set':sum(x['span_exact'] for x in results),'relationship_evaluation':'unavailable: candidate supplies no semantic relationships','event_state_evaluation':'unavailable: candidate supplies no event states','luna_evaluation':'not attempted','hermes_e2e':'not run','installed_package':memorii.__file__}
Path('/out/summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2),flush=True)
