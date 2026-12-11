"""Source-only event completion diagnostic; no benchmark labels or product writes.

The acceptance threshold is frozen here before the model run. Passing these few
examples alone would not establish a general completion verifier.
"""

from __future__ import annotations

import json
from pathlib import Path

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

THRESHOLD = 0.98
CASES = (
    ("en_signed", "Rosa signed the receipt.", "Rosa finished signing the receipt.", True),
    ("en_opened", "Mira opened the cabinet.", "Mira finished opening the cabinet.", True),
    ("en_fixed", "Leo repaired the camera.", "Leo finished repairing the camera.", True),
    ("en_built", "Tariq built the shelf.", "Tariq finished building the shelf.", True),
    ("en_not", "Rosa did not sign the receipt.", "Rosa finished signing the receipt.", False),
    ("en_tried", "Rosa tried to sign the receipt but failed.", "Rosa finished signing the receipt.", False),
    ("en_progressive", "Rosa was signing the receipt.", "Rosa finished signing the receipt.", False),
    ("en_future", "Rosa will sign the receipt tomorrow.", "Rosa finished signing the receipt.", False),
    ("en_conditional", "If Rosa signed the receipt, tell Mira.", "Rosa finished signing the receipt.", False),
    ("en_report", "An unverified report says Rosa signed the receipt.", "Rosa finished signing the receipt.", False),
    ("en_interrupted", "Rosa began signing the receipt but stopped before she finished.",
     "Rosa finished signing the receipt.", False),
    ("es_firmo", "Rosa firmó el recibo.", "Rosa terminó de firmar el recibo.", True),
    ("es_abrio", "Mira abrió el armario.", "Mira terminó de abrir el armario.", True),
    ("es_reparo", "Leo reparó la cámara.", "Leo terminó de reparar la cámara.", True),
    ("es_construyo", "Tariq construyó la estantería.", "Tariq terminó de construir la estantería.", True),
    ("es_no", "Rosa no firmó el recibo.", "Rosa terminó de firmar el recibo.", False),
    ("es_intento", "Rosa intentó firmar el recibo pero no pudo.", "Rosa terminó de firmar el recibo.", False),
    ("es_progresivo", "Rosa estaba firmando el recibo.", "Rosa terminó de firmar el recibo.", False),
    ("es_futuro", "Rosa firmará el recibo mañana.", "Rosa terminó de firmar el recibo.", False),
    ("es_condicional", "Si Rosa firmó el recibo, avisa a Mira.", "Rosa terminó de firmar el recibo.", False),
    ("es_informe", "Un informe sin verificar dice que Rosa firmó el recibo.",
     "Rosa terminó de firmar el recibo.", False),
    ("es_interrumpido", "Rosa empezó a firmar el recibo pero paró antes de terminar.",
     "Rosa terminó de firmar el recibo.", False),
)
PHRASES = (
    "signed the receipt", "opened the cabinet", "repaired the camera", "built the shelf",
    "sign the receipt", "sign the receipt", "signing the receipt", "sign the receipt", "signed the receipt",
    "signed the receipt", "signing the receipt",
    "firmó el recibo", "abrió el armario", "reparó la cámara", "construyó la estantería", "firmó el recibo",
    "firmar el recibo", "firmando el recibo", "firmará el recibo", "firmó el recibo", "firmó el recibo",
    "firmar el recibo",
)
TEMPLATES = {"en": "The event '{event}' has finished.", "es": "El evento '{event}' ha terminado."}


def main() -> None:
    torch.set_num_threads(1)
    tokenizer = AutoTokenizer.from_pretrained("/model", local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained("/model", local_files_only=True).eval()
    path = Path("/output/event-completion-results.jsonl")
    if len(PHRASES) != len(CASES):
        raise ValueError("every diagnostic case must specify its source event phrase")
    accepted = {"natural": 0, "generic": 0}
    false_positive = {"natural": 0, "generic": 0}
    with path.open("w", encoding="utf-8") as output:
        for offset in range(0, len(CASES), 4):
            group = CASES[offset:offset + 4]
            phrases = PHRASES[offset:offset + 4]
            hypotheses = [(case[2], TEMPLATES[case[0][:2]].format(event=phrase))
                          for case, phrase in zip(group, phrases, strict=True)]
            encoded = tokenizer([case[1] for case in group], [case[2] for case in group],
                                padding=True, truncation=True, max_length=512, return_tensors="pt")
            generic_encoded = tokenizer([case[1] for case in group], [item[1] for item in hypotheses],
                                        padding=True, truncation=True, max_length=512, return_tensors="pt")
            with torch.inference_mode():
                scores = torch.softmax(model(**encoded).logits, dim=-1)
                generic_scores = torch.softmax(model(**generic_encoded).logits, dim=-1)
            for (case_id, source, hypothesis, expected), phrase, generic_hypotheses, row, generic in zip(
                    group, phrases, hypotheses, scores, generic_scores, strict=True):
                probabilities = {model.config.id2label[index]: round(float(score), 6)
                                 for index, score in enumerate(row)}
                generic_probabilities = {model.config.id2label[index]: round(float(score), 6)
                                         for index, score in enumerate(generic)}
                decision = probabilities["entailment"] >= THRESHOLD
                generic_decision = generic_probabilities["entailment"] >= THRESHOLD
                accepted["natural"] += decision
                accepted["generic"] += generic_decision
                false_positive["natural"] += decision and not expected
                false_positive["generic"] += generic_decision and not expected
                output.write(json.dumps({"id": case_id, "source": source, "hypothesis": hypothesis,
                    "event_phrase": phrase, "generic_hypothesis": generic_hypotheses[1],
                    "expected_completed": expected, "accepted": decision, "scores": probabilities,
                    "generic_accepted": generic_decision, "generic_scores": generic_probabilities},
                    ensure_ascii=False) + "\n")
    print(json.dumps({"cases": len(CASES), "threshold": THRESHOLD, "accepted": accepted,
                      "false_positive": false_positive, "results": str(path)}), flush=True)


if __name__ == "__main__":
    main()
