"""Fixed synthetic controls for the independent support request, outside the world corpus."""

from __future__ import annotations

import json
import os
from dataclasses import asdict

from memorii.core.semantic_ingestion.context_dispatch import ReviewAttempt, ReviewClient
from memorii.core.semantic_ingestion.context_prompts import (
    Verification,
    context_contract,
    parse_verification,
)
from memorii.core.semantic_ingestion.context_review import validate_decisions

from .context_run import attempt_cost
from .discovery_session import implementation_digest

_CONTROLS = (
    ("en", "Miro lent a kayak to Pia.", "Miro", "Pia", "lent_to", 1),
    ("es", "Nela prestó un violín a Enzo.", "Nela", "Enzo", "prestó_a", 2),
)


def _observation(text: str, actor: str, recipient: str, predicate: str, positive: int) -> dict:
    rows = []
    for index in (1, 2):
        subject, target = (actor, recipient) if index == positive else (recipient, actor)
        rows.append({
            "index": index, "subject": subject, "object": target, "subject_occurrence": 1, "object_occurrence": 1,
            "predicate": predicate, "polarity": "positive", "modality": "asserted", "basis": "direct",
            "attribution": None, "interval": {"precision": "unknown", "start": None, "end": None},
            "evidence": text,
        })
    return {"source_text": text, "relationships": rows}


def run_controls(client: ReviewClient) -> dict:
    cases = {}
    code = implementation_digest()
    registration = context_contract("verify").registration_digest
    for language, text, actor, recipient, predicate, positive in _CONTROLS:
        observation = _observation(text, actor, recipient, predicate, positive)
        attempt = ReviewAttempt("verify")

        def bind(raw: str, source: str = text) -> Verification:
            answer = parse_verification(raw)
            validate_decisions(answer, (source, source))
            return answer

        answer = client.request(attempt, observation, bind)
        decisions = {item.index: item.verdict for item in answer.decisions} if answer else {}
        cases[language] = {"positive": decisions.get(positive), "negative": decisions.get(3 - positive),
                           "attempt": asdict(attempt)}
    if code != implementation_digest() or registration != context_contract("verify").registration_digest:
        raise ValueError("Verifier controls changed during execution")
    return {
        "model": client.model, "code": code, "registration": registration, "cases": cases,
        "cost": attempt_cost([case["attempt"] for case in cases.values()]),
        "supported_positives": sum(case["positive"] == "supported" for case in cases.values()),
        "false_support": sum(case["negative"] == "supported" for case in cases.values()),
        "abstentions": sum(case[key] == "insufficient" for case in cases.values() for key in ("positive", "negative")),
        "missing": sum(case[key] is None for case in cases.values() for key in ("positive", "negative")),
    }


if __name__ == "__main__":
    from run_belief_world_evals import DEFAULT_MODEL, _live_key

    model = os.environ.get("MEMORII_EXTRACTION_MODEL") or DEFAULT_MODEL
    pinned = context_contract("verify").registration_digest
    print(json.dumps(run_controls(ReviewClient(
        model, _live_key, lambda: context_contract("verify").registration_digest == pinned,
    )), indent=2))
