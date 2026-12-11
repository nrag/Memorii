"""Collect source-only Stanza dependency evidence from separately staged assets."""
import argparse
import json
from pathlib import Path

from memorii.core.semantic_ingestion.linguistic_adapters import load_stanza_pipeline, verify_local_assets
from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphLanguagePair

parser = argparse.ArgumentParser()
parser.add_argument("--language", required=True)
parser.add_argument("--asset-root", type=Path, required=True)
parser.add_argument("--config", type=Path, required=True)
parser.add_argument("--input", type=Path, required=True)
args = parser.parse_args()
config = json.loads(args.config.read_text())
pair, = (OpenGraphLanguagePair.model_validate(value) for value in config["language_pairs"]
         if value["language"] == args.language)
manifest = pair.stanza.manifest()
verify_local_assets(manifest=manifest, asset_root=args.asset_root)
model = load_stanza_pipeline(manifest=manifest, asset_root=args.asset_root,
                             language=args.language, package="default_fast")
for raw in args.input.read_text().splitlines():
    row = json.loads(raw)
    if "id" not in row or row["id"][:2] != args.language:
        continue
    document = model(row["text"])
    sentences = []
    for sentence in document.sentences:
        words = [{"id": word.id, "text": word.text, "start": word.start_char, "end": word.end_char,
                  "lemma": word.lemma, "head": word.head, "relation": word.deprel,
                  "pos": word.upos, "features": word.feats} for word in sentence.words]
        sentences.append(words)
    print(json.dumps({"id": row["id"], "text": row["text"], "sentences": sentences}, ensure_ascii=False), flush=True)
