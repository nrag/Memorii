"""Source-only diagnostic for a Spanish semantic-role token classifier."""
from __future__ import annotations

import json
import os
import time
from hashlib import sha256
from pathlib import Path

os.environ["TOKENIZERS_PARALLELISM"] = "false"
import torch
from transformers import AutoModelForTokenClassification, AutoTokenizer

torch.set_num_threads(1)
root = Path("/data/model")
start = time.perf_counter()
tokenizer = AutoTokenizer.from_pretrained(root, local_files_only=True, use_fast=True)
model = AutoModelForTokenClassification.from_pretrained(root, local_files_only=True)
model.eval()
load_seconds = time.perf_counter() - start
print(json.dumps({"model": "mbruton/spa_XLM-R", "revision": "ff17fbe8678687a1f80f8f89bbd13acf3fb6830c",
                  "weights_sha256": sha256((root / "pytorch_model.bin").read_bytes()).hexdigest(),
                  "load_seconds": round(load_seconds, 3), "torch": torch.__version__}), flush=True)
examples = [
    ("es_operate", "El equipo Beacon opera el servicio Northwind."),
    ("es_operate_negated", "El equipo Beacon no opera el servicio Northwind."),
    ("es_operate_reported", "Según un informe, el equipo Beacon opera el servicio Northwind."),
    ("es_passive", "El servicio Northwind es operado por el equipo Beacon."),
    ("es_owns", "Lina posee Orion."),
    ("es_repairs", "Lina repara Orion."),
    ("es_inspects", "Lina inspecciona Orion."),
    ("es_join", "Ada se unió al equipo Cedar."),
    ("es_leave", "Ada dejó el equipo Cedar."),
    ("es_reverse", "Orion emplea a Lina."),
    ("es_negated", "Lina no repara Orion."),
    ("es_reported", "Según un informe, Lina repara Orion."),
    ("en_operate", "The Beacon team operates the Northwind service."),
    ("en_passive", "The Northwind service is operated by the Beacon team."),
    ("en_owns", "Lina owns Orion."),
    ("en_owns_negated", "Lina does not own Orion."),
    ("en_owns_reported", "According to a report, Lina owns Orion."),
    ("en_employ", "Orion employs Lina."),
    ("en_chronicle", "Lina chronicled Orion."),
    ("en_repair", "Lina repairs Orion."),
    ("en_inspect", "Lina inspects Orion."),
    ("fr_repair", "Lina répare Orion."),
]
for case, text in examples:
    before = time.perf_counter()
    inputs = tokenizer(text, return_tensors="pt", return_offsets_mapping=True, truncation=True)
    offsets = inputs.pop("offset_mapping")[0].tolist()
    with torch.inference_mode():
        probabilities = model(**inputs).logits.softmax(dim=-1)[0]
    values, indices = probabilities.max(dim=-1)
    tokens = []
    for (begin, end), label, confidence in zip(offsets, indices.tolist(), values.tolist(), strict=True):
        if begin == end:
            continue
        tokens.append({"text": text[begin:end], "start": begin, "end": end,
                       "tag": model.config.id2label[label], "score": round(confidence, 5)})
    print(json.dumps({"id": case, "text": text, "tokens": tokens,
                      "seconds": round(time.perf_counter() - before, 3)}, ensure_ascii=False), flush=True)
