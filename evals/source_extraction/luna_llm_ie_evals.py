"""Compare Luna's draft and llm-ie revision through the existing graph scorer."""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

from luna_entity_typing import typing_contract
from luna_few_shot import candidate_examples
from luna_persona_baseline import persona_baseline
from memorii.core.prompts.render import PromptRenderer
from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
    _completed_output,
)
from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
    OpenAIResponsesSdkError,
)
from memorii.core.semantic_ingestion.stanza_luna_fewshot_adapter import (
    fewshot_graph_candidate,
)
from memorii.core.semantic_ingestion.stanza_only_candidate import (
    create_stanza_only_candidate,
)
from pydantic import ValidationError
from stanza_runtime_class_evals import graph_scores, load_corpus, scored_graph_exact

_DEFAULT_CORPUS = Path(__file__).with_name("few-shot-holdout-v1") / "labels.jsonl"
_REVIEW_PROMPT = (
    "Review the preceding graph against the original observation. Correct unsupported or incorrectly bound "
    "entities, relationships, and action states. Add any source-supported mentions and linked assertions "
    "that were missed. Preserve distinctions of polarity, attribution, uncertainty, timing, and state. "
    "Use exact contiguous source evidence and preserve the original output schema. Return the complete "
    "revised graph."
)


def _digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


class ReviewDispatchFailure(RuntimeError):
    """The provider did not return a usable response for this phase."""


class ResponsesReviewEngine:
    """Provide llm-ie's chat interface while retaining the production request envelope."""

    def __init__(self, *, create: Callable, sdk_error: type[Exception], model: str, source: str,
                 system: str, examples: tuple, schema: dict):
        self._create = create
        self._sdk_error = sdk_error
        self._model = model
        self._source = source
        self._system = system
        self._examples = examples
        self._schema = schema
        self.phases = []

    def chat(self, messages, verbose=False, messages_logger=None):
        del verbose, messages_logger
        phase = "draft" if not self.phases else "revision"
        if len(self.phases) >= 2 or len(messages) != (2 if phase == "draft" else 4):
            raise ValueError("llm-ie sent an unexpected number of messages")
        if messages[0] != {"role": "system", "content": self._system} or messages[1] != {
            "role": "user", "content": self._source,
        }:
            raise ValueError("llm-ie changed the selected system prompt or source note")
        if phase == "revision" and (messages[2] != {"role": "assistant", "content": self.phases[0]["response"]}
                                    or messages[3] != {"role": "user", "content": _REVIEW_PROMPT}):
            raise ValueError("llm-ie changed the draft or review instruction")
        request_messages = [messages[0], *self._examples,
                            {"role": "user", "content": [{"type": "input_text", "text": self._source}]}]
        if phase == "revision":
            request_messages.extend((messages[2], {"role": "user", "content": [
                {"type": "input_text", "text": _REVIEW_PROMPT}]}))
        record = {"phase": phase, "attempts": 1, "response": None, "outcome": "failed", "elapsed_ms": 0.0}
        self.phases.append(record)
        start = perf_counter()
        try:
            response = self._create(
                model=self._model, input=request_messages,
                text={"format": {"type": "json_schema", "name": "memorii_open_graph", "strict": True,
                                 "schema": self._schema}}, store=False, background=False,
                service_tier="default", reasoning={"effort": "none"}, max_output_tokens=1000,
            )
        except self._sdk_error as error:
            record["outcome"] = "provider_error"
            raise ReviewDispatchFailure("provider dispatch failed") from error
        finally:
            record["elapsed_ms"] = round((perf_counter() - start) * 1000, 3)
        output = _completed_output(response)
        if output is None or getattr(response, "model", None) != self._model:
            record["outcome"] = "rejected_response"
            raise ReviewDispatchFailure("provider response was incomplete, refused, or from a different model")
        record["response"], _ = output
        record["outcome"] = "completed"
        return {"response": record["response"]}


def _score_phase(note, phase, selection_digest):
    candidate = None
    upstream = []
    outcome = "not_attempted" if phase is None else phase["outcome"]
    raw = None if phase is None else phase["response"]
    if raw is not None:
        try:
            proposal, upstream = fewshot_graph_candidate(raw, source=note["text"])
        except (ValueError, TypeError, ValidationError):
            outcome = "invalid_output"
        else:
            source_digest = sha256(note["text"].encode("utf-8")).hexdigest()
            candidate = create_stanza_only_candidate(
                source_id=note["id"], source_digest=source_digest, source_text=note["text"],
                source_start=0, source_end=len(note["text"]), language=note["language"],
                selection_digest=selection_digest, origin="luna", proposal=proposal,
            )
            outcome = "abstained" if proposal.abstained else "accepted"
    counts = graph_scores(note, candidate)
    binding = list(candidate.rejected_members) if candidate is not None else []
    exact = (candidate is not None and not upstream and not binding and scored_graph_exact(counts))
    return {"outcome": outcome, "provider_attempts": 0 if phase is None else phase["attempts"],
            "elapsed_ms": 0.0 if phase is None else phase["elapsed_ms"], "response": raw,
            "response_sha256": None if raw is None else sha256(raw.encode("utf-8")).hexdigest(),
            "transport_rejected_members": [asdict(member) for member in upstream],
            "binding_rejected_members": binding, "scored_graph_exact": exact,
            "candidate": None if candidate is None else candidate.model_dump(mode="json"), **counts}


def evaluate(notes, *, create, sdk_error, model, selection_digest, system, examples, schema, extractor_type):
    totals = {arm: {group: Counter() for group in ("all", "en", "es")} for arm in ("draft", "revision")}
    paired = {group: Counter() for group in ("all", "en", "es")}
    cases = []
    for note in notes:
        engine = ResponsesReviewEngine(create=create, sdk_error=sdk_error, model=model, source=note["text"],
                                       system=system, examples=examples, schema=schema)
        extractor = extractor_type(inference_engine=engine, prompt_template="{{source}}", review_mode="revision",
                                   review_prompt=_REVIEW_PROMPT, system_prompt=system)
        try:
            units = extractor.extract(note["text"])
        except ReviewDispatchFailure:
            units = None
        if units is not None and (len(units) != 1 or units[0].text != note["text"] or units[0].start != 0
                                  or units[0].end != len(note["text"]) or len(engine.phases) != 2
                                  or units[0].status != "success"
                                  or units[0].gen_text != engine.phases[1]["response"]):
            raise ValueError("llm-ie did not return one complete revised whole-document unit")
        scores = {arm: _score_phase(note, engine.phases[index] if len(engine.phases) > index else None,
                                   selection_digest) for index, arm in enumerate(("draft", "revision"))}
        first, second = scores["draft"]["scored_graph_exact"], scores["revision"]["scored_graph_exact"]
        result = "both_pass" if first and second else "revision_only" if second else "draft_only" if first else "neither"
        for group in ("all", note["language"]):
            paired[group][result] += 1
            for arm in ("draft", "revision"):
                row = scores[arm]
                counts = totals[arm][group]
                counts["notes"] += 1
                counts["provider_attempts"] += row["provider_attempts"]
                counts["elapsed_ms"] += row["elapsed_ms"]
                counts["scored_graph_exact_notes"] += int(row["scored_graph_exact"])
                for field in ("expected_entities", "proposed_entities", "matched_entities", "expected_edges",
                              "proposed_edges", "matched_directed_edges", "matched_exact_citations", "matched_covering_citations",
                              "expected_event_states", "proposed_event_states", "matched_event_states"):
                    counts[field] += row[field]
        cases.append({"id": note["id"], "language": note["language"], "paired_result": result, **scores})
        print(f"{len(cases)}/{len(notes)} {note['id']} draft={scores['draft']['outcome']} "
              f"revision={scores['revision']['outcome']}", flush=True)
    return {"scores": {arm: {group: dict(values) for group, values in groups.items()} for arm, groups in totals.items()},
            "paired_exact_graphs": {group: dict(values) for group, values in paired.items()}, "cases": cases}


def main(argv: Sequence[str] | None = None, *, sdk_factory=None, credential_resolver=None, extractor_type=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=_DEFAULT_CORPUS)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--model", default=os.environ.get("MEMORII_EXTRACTION_MODEL", "gpt-6-luna"))
    args = parser.parse_args(argv)
    run_mode = "controlled" if sdk_factory is not None or extractor_type is not None else "live"
    if args.output.exists():
        parser.error("output already exists")
    notes, corpus_digest = load_corpus(args.corpus)
    if args.limit is not None and not 1 <= args.limit <= len(notes):
        parser.error(f"--limit must be between 1 and {len(notes)}")
    selected = notes[:args.limit]
    if extractor_type is None:
        if version("llm-ie") != "1.4.3":
            parser.error("llm-ie 1.4.3 is required")
        from llm_ie.extractors import BasicReviewFrameExtractor

        extractor_type = BasicReviewFrameExtractor
    baseline, prior_examples = persona_baseline()
    contract = typing_contract(baseline)
    examples = candidate_examples(prior_examples)
    rendered = PromptRenderer().render(contract=contract, variables={"source_text": selected[0]["text"]})
    identity = {"prompt_registration_digest": contract.registration_digest,
                "system_prompt_sha256": sha256(rendered.system.encode("utf-8")).hexdigest(),
                "output_schema_sha256": _digest(rendered.expected_output_schema),
                "demonstration_messages_sha256": _digest(examples),
                "review_prompt_sha256": sha256(_REVIEW_PROMPT.encode("utf-8")).hexdigest()}
    selection = _digest({"model": args.model, "corpus_sha256": corpus_digest, **identity})
    credential_resolver = credential_resolver or (lambda: os.environ.get("OPENAI_API_KEY"))
    api_key = credential_resolver()
    if not api_key:
        parser.error("Set OPENAI_API_KEY privately in your shell")
    if sdk_factory is None:
        from openai import OpenAI, OpenAIError

        sdk = OpenAI(api_key=api_key, base_url="https://api.openai.com/v1", timeout=10.0, max_retries=0)
        sdk_error = OpenAIError
    else:
        sdk = sdk_factory(api_key=api_key, timeout=10.0, max_retries=0)
        sdk_error = OpenAIResponsesSdkError
    with args.output.open("x", encoding="utf-8") as stream:
        result = evaluate(selected, create=sdk.responses.create, sdk_error=sdk_error, model=args.model,
                          selection_digest=selection, system=rendered.system, examples=examples,
                          schema=rendered.expected_output_schema, extractor_type=extractor_type)
        report = {"evaluation": "llm_ie_review", "mode": run_mode, "llm_ie_version": "1.4.3", "model": args.model,
                  "extractor_type": f"{extractor_type.__module__}.{extractor_type.__qualname__}",
                  "corpus_sha256": corpus_digest, "complete": len(selected) == len(notes),
                  "selected_notes_sha256": _digest([(note["id"], note["language"]) for note in selected]),
                  "selection_digest": selection, "prompt_assets": identity, "review_prompt": _REVIEW_PROMPT,
                  "limitations": ["unverified candidates", "one draft and one review call per successful note"],
                  **result}
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(f"Report saved to {args.output}")


if __name__ == "__main__":
    main()
