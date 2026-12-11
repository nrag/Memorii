"""Offline language-route experiment; this is not a production capability.

The Stanza scores are uncalibrated softmax values and the resource bindings in
the CLI are synthetic. They must never authorize a persisted production run.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from memorii.core.semantic_ingestion.contracts import (
    LanguageCandidate,
    SegmentLanguageResourceBinding,
    SegmentLanguageRoute,
    contract_digest,
)


@dataclass(frozen=True)
class RouteInput:
    source_id: str
    source_text: str
    start: int
    end: int
    declared_language: str | None = None


def route_segment(
    *,
    source: RouteInput,
    candidates: Sequence[LanguageCandidate],
    resources: Mapping[str, SegmentLanguageResourceBinding],
    policy_fingerprint: str,
    router_fingerprint: str,
    minimum_probability_ppm: int,
    minimum_margin_ppm: int,
    code_switch_status: str,
) -> SegmentLanguageRoute:
    """Exercise the existing typed route with explicitly supplied evidence.

    Inputs are experimental: caller-supplied probabilities, switch status, and
    resource bindings are not production authority or calibrated evidence.
    """
    if (
        not source.source_id
        or not 0 <= source.start < source.end <= len(source.source_text)
        or code_switch_status not in {"clear", "mixed", "unknown"}
        or not 0 <= minimum_probability_ppm <= 1_000_000
        or not 0 <= minimum_margin_ppm <= 1_000_000
        or len({candidate.language for candidate in candidates}) != len(candidates)
        or any(candidate.model_fingerprint != router_fingerprint for candidate in candidates)
        or sum(candidate.probability_ppm for candidate in candidates) > 1_000_000
    ):
        raise ValueError("invalid experimental route input")
    if any(key != value.selected_language for key, value in resources.items()):
        raise ValueError("resource language does not match its binding")
    ordered = tuple(sorted(candidates, key=lambda item: (-item.probability_ppm, item.language)))
    source_digest = hashlib.sha256(source.source_text.encode("utf-8")).hexdigest()
    text_digest = hashlib.sha256(source.source_text[source.start : source.end].encode("utf-8")).hexdigest()
    parent_id = "experimental-parent:" + source_digest
    segment_id = "experimental-segment:" + contract_digest(
        b"memorii.experiment.language-segment.v1",
        {"source_id": source.source_id, "source_digest": source_digest, "start": source.start, "end": source.end},
    )
    if code_switch_status != "clear":
        decision = "unresolved_code_switch"
    elif not ordered or ordered[0].probability_ppm < minimum_probability_ppm or (
        len(ordered) > 1 and ordered[0].probability_ppm - ordered[1].probability_ppm < minimum_margin_ppm
    ):
        decision = "uncertain"
    elif source.declared_language is not None and source.declared_language != ordered[0].language:
        decision = "conflict"
    elif ordered[0].language not in resources:
        decision = "missing_resource"
    else:
        decision = "selected"
    selected = ordered[0].language if decision == "selected" else None
    return SegmentLanguageRoute.create(
        source_id=source.source_id,
        source_digest=source_digest,
        segment_id=segment_id,
        parent_projection_segment_id=parent_id,
        segment_text_artifact_id="experimental-text:" + text_digest,
        segment_text_artifact_digest=contract_digest(
            b"memorii.experiment.segment-artifact.v1", {"content_digest": text_digest}
        ),
        segment_text_content_digest=text_digest,
        declared_language=source.declared_language,
        candidates=ordered,
        code_switch_spans=(),
        selected_language=selected,
        decision=decision,
        minimum_probability_ppm=minimum_probability_ppm,
        minimum_margin_ppm=minimum_margin_ppm,
        routing_policy_fingerprint=policy_fingerprint,
        router_manifest_fingerprint=router_fingerprint,
        resource_binding=resources[selected] if selected is not None else None,
    )


def _synthetic_binding(language: str) -> SegmentLanguageResourceBinding:
    digest = hashlib.sha256(("experimental-resource:" + language).encode()).hexdigest()
    return SegmentLanguageResourceBinding.create(
        selected_language=language,
        proposal_capability_fingerprint=digest,
        stanza_analyzer_manifest_digest=digest,
        spacy_analyzer_manifest_digest=digest,
        predicate_event_manifest_digest=digest,
        temporal_resolver_manifest_digest=digest,
    )


def _canonical_tag(tag: str) -> str:
    parts = tag.split("-")
    return "-".join(
        [parts[0].lower()]
        + [part.title() if len(part) == 4 and part.isalpha() else
           part.upper() if len(part) == 2 and part.isalpha() or len(part) == 3 and part.isdigit() else
           part.lower() for part in parts[1:]]
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--pack", action="append", required=True, help="Installed pack tag; repeat as needed")
    parser.add_argument("--text", action="append", required=True, help="Source text; repeat as needed")
    parser.add_argument("--segment-sentences", action="store_true", help="Use existing lossless sentence bounds")
    args = parser.parse_args()
    import stanza
    import torch

    model_path = args.assets / "multilingual/langid/ud.pt"
    model_fingerprint = hashlib.sha256(model_path.read_bytes()).hexdigest()
    policy_fingerprint = hashlib.sha256(b"uncalibrated-diagnostic-policy").hexdigest()
    pipeline = stanza.Pipeline("multilingual", dir=str(args.assets), processors="langid", download_method=None,
                               verbose=False, use_gpu=False)
    processor = pipeline.processors["langid"]
    resources = {_canonical_tag(tag): _synthetic_binding(_canonical_tag(tag)) for tag in args.pack}
    for ordinal, text in enumerate(args.text):
        if args.segment_sentences:
            from memorii.core.semantic_ingestion.source_preparation import (
                BootstrapTextPreparationProducer,
            )

            bounds = BootstrapTextPreparationProducer._safe_ranges(text, 4096)
        else:
            bounds = ((0, len(text)),)
        for start, end in bounds:
            child_text = text[start:end]
            cleaned = processor.clean_text(child_text) if processor._clean_text else child_text
            with torch.inference_mode():
                scores = torch.softmax(processor._model(processor._text_to_tensor([cleaned]))[0], dim=-1)
            scores_and_tags = sorted(
                ((float(score), _canonical_tag(processor._model.idx_to_tag[index]))
                 for index, score in enumerate(scores)),
                key=lambda item: (-item[0], item[1]),
            )
            candidates = tuple(
                LanguageCandidate(language=tag, probability_ppm=int(score * 1_000_000),
                                  model_fingerprint=model_fingerprint)
                for score, tag in scores_and_tags[:3]
            )
            route = route_segment(
                source=RouteInput(source_id=f"experimental-source:{ordinal}", source_text=text, start=start, end=end),
                candidates=candidates, resources=resources, policy_fingerprint=policy_fingerprint,
                router_fingerprint=model_fingerprint, minimum_probability_ppm=950_000, minimum_margin_ppm=200_000,
                code_switch_status="clear",
            )
            print(json.dumps({"diagnostic_only": True, "model_scores_calibrated": False,
                              "resource_bindings": "synthetic", "code_switch_status": "assumed_clear",
                              "source_span": [start, end],
                              "top": [item.model_dump(mode="json") for item in route.candidates],
                              "decision": route.decision, "selected_language": route.selected_language,
                              "source_digest": route.source_digest, "route_digest": route.route_digest},
                             ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
