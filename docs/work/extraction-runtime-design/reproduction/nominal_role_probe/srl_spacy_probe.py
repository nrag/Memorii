"""Emit independently source-derived parser heads and lemmas for the SRL probe."""
import json
from pathlib import Path

import spacy

models = {language: spacy.load(f"/assets/spacy/{language}") for language in ("en", "es")}
for raw in Path("/data/results.jsonl").read_text().splitlines():
    row = json.loads(raw)
    if "id" not in row or row["id"].startswith("fr_"):
        continue
    language = row["id"][:2]
    document = models[language](row["text"])
    tokens = [{"text": token.text, "start": token.idx, "end": token.idx + len(token.text),
               "lemma": token.lemma_, "dep": token.dep_, "pos": token.pos_, "head": token.head.i}
              for token in document]
    print(json.dumps({"id": row["id"], "text": row["text"], "tokens": tokens}, ensure_ascii=False), flush=True)
