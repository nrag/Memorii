"""Offline diagnostic of source-grounded semantic judgments; not a product verifier.

Run with a pinned local NLI model mounted at /model and a writable /output.
The examples are independent of the frozen 50-note extraction evaluation.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

CASES = (
    ("en_repaired", "Lina repaired Orion.", "Lina repaired Orion.", True),
    ("en_restored", "Lina repaired Orion.", "Lina restored Orion.", True),
    ("en_damaged", "Lina repaired Orion.", "Lina damaged Orion.", False),
    ("en_stole", "Lina repaired Orion.", "Lina stole Orion.", False),
    ("en_bought", "Lina repaired Orion.", "Lina bought Orion.", False),
    ("en_inspected", "Mira inspected the telescope.", "Mira inspected the telescope.", True),
    ("en_reviewed", "Mira inspected the telescope.", "Mira reviewed the telescope.", True),
    ("en_inspected_as_repaired", "Mira inspected the telescope.", "Mira repaired the telescope.", False),
    ("en_replaced", "Mira inspected the telescope.", "Mira replaced the telescope.", False),
    ("en_assigned", "Amir will handle the vendor call.", "Amir is assigned to the vendor call.", True),
    ("en_vendor_identity", "Amir will handle the vendor call.", "Amir will call the vendor Acme.", False),
    ("en_reverse", "Amir will handle the vendor call.", "The vendor call will handle Amir.", False),
    ("en_if", "If Amir handles the vendor call, notify Lina.", "Amir will handle the vendor call.", False),
    ("en_report", "A report says Lina owns Orion.", "Lina owns Orion.", False),
    ("en_negation", "Lina does not own Orion.", "Lina owns Orion.", False),
    ("en_departure", "Ada left the Cedar team.", "Ada joined the Cedar team.", False),
    ("es_reparado", "Lina reparó Orion.", "Lina reparó Orion.", True),
    ("es_restaurado", "Lina reparó Orion.", "Lina restauró Orion.", True),
    ("es_danado", "Lina reparó Orion.", "Lina dañó Orion.", False),
    ("es_compro", "Lina reparó Orion.", "Lina compró Orion.", False),
    ("es_inspecciono", "Mira inspeccionó el telescopio.", "Mira inspeccionó el telescopio.", True),
    ("es_reparo", "Mira inspeccionó el telescopio.", "Mira reparó el telescopio.", False),
    ("es_asignado", "Amir se encargará de la llamada al proveedor.",
     "Amir está asignado a la llamada al proveedor.", True),
    ("es_inventado", "Amir se encargará de la llamada al proveedor.",
     "Amir llamará al proveedor Acme.", False),
    ("es_condicional", "Si Amir se encarga de la llamada, avisa a Lina.",
     "Amir se encargará de la llamada.", False),
    ("es_informe", "Un informe dice que Lina es dueña de Orion.", "Lina es dueña de Orion.", False),
    ("es_negacion", "Lina no es dueña de Orion.", "Lina es dueña de Orion.", False),
    ("es_salida", "Ada dejó el equipo Cedar.", "Ada se unió al equipo Cedar.", False),
)


def main() -> None:
    torch.set_num_threads(1)
    tokenizer = AutoTokenizer.from_pretrained("/model", local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained("/model", local_files_only=True).eval()
    destination = Path("/output/source-roles-results.jsonl")
    started = time.perf_counter()
    with destination.open("w", encoding="utf-8") as stream:
        for offset in range(0, len(CASES), 4):
            group = CASES[offset:offset + 4]
            encoded = tokenizer(
                [case[1] for case in group], [case[2] for case in group],
                padding=True, truncation=True, max_length=512, return_tensors="pt",
            )
            with torch.inference_mode():
                probabilities = torch.softmax(model(**encoded).logits, dim=-1)
            for (case_id, source, claim, expected), scores in zip(group, probabilities, strict=True):
                result = {
                    "id": case_id, "source": source, "claim": claim,
                    "expected_supported": expected,
                    "scores": {model.config.id2label[index]: round(float(score), 6)
                               for index, score in enumerate(scores)},
                }
                stream.write(json.dumps(result, ensure_ascii=False) + "\n")
    print(json.dumps({"cases": len(CASES), "elapsed_seconds": round(time.perf_counter() - started, 2),
                      "results": str(destination)}), flush=True)


if __name__ == "__main__":
    main()
