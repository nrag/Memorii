"""Compare the Luna stages independently and replay a checked mention catalogue."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal

from luna_workflow_stages import (
    STAGE_VARIANTS,
    AssertionInput,
    LunaAssertionTransport,
    LunaMentionTransport,
    StageTrace,
    StageVariant,
    VerifiedMention,
    rebind_assertion_input,
)
from pydantic import BaseModel, ConfigDict, Field
from stanza_runtime_class_evals import (
    ScoredGraph,
    candidate_graph,
    graph_scores,
    labeled_graph,
    score_graphs,
    scored_graph_exact,
)

from memorii.core.semantic_ingestion.contracts import ProviderSemanticProposal
from memorii.core.semantic_ingestion.luna_project_assertion_transport import ProjectAssertionDispatchOutcome
from memorii.core.semantic_ingestion.open_graph_proposals import OpenGraphRejectedMember
from memorii.core.semantic_ingestion.openai_responses_project_assertions import OpenAIResponsesSdkFactory
from memorii.core.semantic_ingestion.stanza_only_candidate import StanzaOnlyCandidateV1, create_stanza_only_candidate
from memorii.core.semantic_ingestion.stanza_only_runtime import StanzaOnlyRequestV1

ISOLATION_WORKFLOWS = ("compare-mentions", "compare-assertions")
_EVALUATION = "direct_luna_stage_isolation"
_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


def _text_digest(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()


def _json_digest(value: object) -> str:
    return _text_digest(json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True))


class _ReportFields(BaseModel):
    # The capsule binds the replay fields. Other fields carry scoring diagnostics.
    model_config = ConfigDict(frozen=True, strict=True, extra="ignore")


class IsolationIdentity(_ReportFields):
    mode: Literal["controlled", "live"]
    model: str
    corpus_sha256: _Digest
    complete: bool
    selection_digest: _Digest
    selected_notes_sha256: _Digest


def isolation_identity(
    notes: Sequence[dict], *, corpus_digest: str, complete: bool, model: str, mode: Literal["controlled", "live"],
) -> IsolationIdentity:
    selected_notes_digest = _json_digest([(note["id"], note["language"], _text_digest(note["text"])) for note in notes])
    return IsolationIdentity(
        mode=mode, model=model, corpus_sha256=corpus_digest, complete=complete, selected_notes_sha256=selected_notes_digest,
        selection_digest=_json_digest((_EVALUATION, mode, model, corpus_digest, selected_notes_digest)),
    )


class _MentionFingerprint(_ReportFields):
    schema_name: Literal["memorii_luna_mentions"]
    system_prompt_sha256: _Digest
    output_schema_sha256: _Digest
    demonstration_messages_sha256: _Digest


class _MentionArm(_ReportFields):
    transport_outcome: ProjectAssertionDispatchOutcome
    transport_rejections: int = Field(ge=0)
    binding_rejections: int = Field(ge=0)
    catalogue: list[VerifiedMention] = Field(max_length=64)


class _MentionNote(_ReportFields):
    id: str
    language: str
    source_sha256: _Digest
    reference: _MentionArm
    candidate: _MentionArm


class _MentionReport(IsolationIdentity):
    evaluation: Literal["direct_luna_stage_isolation"]
    workflow: Literal["compare-mentions"]
    prompt_assets: dict[StageVariant, dict[Literal["mentions"], _MentionFingerprint]]
    cases: list[_MentionNote]

    def content_digest(self) -> str:
        return _json_digest(self.model_dump(mode="json"))


class _Capsule(_ReportFields):
    schema_version: Literal[1]
    content_sha256: _Digest


@dataclass(frozen=True)
class ReplayNote:
    mention_arm: _MentionArm
    assertion_input: AssertionInput | None
    catalogue_candidate: StanzaOnlyCandidateV1 | None

    def describe_input(self) -> dict:
        return {
            "source_outcome": self.mention_arm.transport_outcome,
            "mention_count": len(self.mention_arm.catalogue),
            "transport_rejections": self.mention_arm.transport_rejections,
            "binding_rejections": self.mention_arm.binding_rejections,
            "payload_sha256": _text_digest(self.assertion_input.payload) if self.assertion_input is not None else None,
        }


@dataclass(frozen=True)
class AssertionReplay:
    variant: StageVariant
    report_sha256: str
    capsule_sha256: str
    mention_prompt: _MentionFingerprint
    notes: tuple[ReplayNote, ...]


def _request(note: dict, identity: IsolationIdentity) -> StanzaOnlyRequestV1:
    source = note["text"]
    return StanzaOnlyRequestV1.for_source(
        source_id=note["id"], source_digest=_text_digest(source), source_text=source,
        language=note["language"], selection_digest=identity.selection_digest,
    )


def _bind(
    request: StanzaOnlyRequestV1, source: str, proposal: ProviderSemanticProposal,
) -> StanzaOnlyCandidateV1:
    return create_stanza_only_candidate(
        source_id=request.source_id, source_digest=request.source_digest, source_text=source,
        source_start=0, source_end=len(source), language=request.language, selection_digest=request.selection_digest,
        origin="luna", proposal=proposal,
    )


def load_assertion_replay(
    path: Path, notes: Sequence[dict], identity: IsolationIdentity, variant: StageVariant,
) -> AssertionReplay:
    """Validate the whole selected catalogue before any note can be sent."""
    raw = path.read_bytes()
    report_data = json.loads(raw)
    report = _MentionReport.model_validate(report_data)
    capsule = _Capsule.model_validate(report_data.get("catalogue_capsule"))
    if IsolationIdentity.model_validate(report_data) != identity or len(report.cases) != len(notes):
        raise ValueError("mention report does not match this mode, model, corpus, and note selection")
    if capsule.content_sha256 != report.content_digest():
        raise ValueError("mention report content does not match its catalogue capsule digest")
    if set(report.prompt_assets) != set(STAGE_VARIANTS) or any(
        set(assets) != {"mentions"} for assets in report.prompt_assets.values()
    ):
        raise ValueError("mention report must identify both mention prompts")

    replay = []
    for note, saved in zip(notes, report.cases, strict=True):
        request = _request(note, identity)
        source = note["text"]
        if (saved.id, saved.language, saved.source_sha256) != (request.source_id, request.language, request.source_digest):
            raise ValueError(f"mention report source identity differs for {request.source_id}")
        arm = saved.reference if variant == "reference" else saved.candidate
        if bool(arm.catalogue) != (arm.transport_outcome == "accepted"):
            raise ValueError(f"mention report catalogue and outcome disagree for {request.source_id}")
        if not arm.catalogue:
            replay.append(ReplayNote(arm, None, None))
            continue
        try:
            assertion_input = rebind_assertion_input(source, tuple(arm.catalogue))
            candidate = _bind(request, source, assertion_input.proposal)
            if candidate.rejected_members:
                raise ValueError("the source binder rejected replayed mentions")
        except ValueError as error:
            raise ValueError(f"invalid mention catalogue for {request.source_id}: {error}") from error
        replay.append(ReplayNote(arm, assertion_input, candidate))

    return AssertionReplay(variant, sha256(raw).hexdigest(), capsule.content_sha256,
                           report.prompt_assets[variant]["mentions"], tuple(replay))


def rejected_mention_evidence(
    rejected_members: tuple[OpenGraphRejectedMember, ...], response_bytes: bytes | None, source: str,
) -> list[dict]:
    """Expose the source evidence for rejected mentions in closed-corpus reports."""
    rejected = {item.local_id for item in rejected_members if item.kind == "mention"}
    if not rejected or response_bytes is None:
        return []
    details = []
    for mention in json.loads(response_bytes)["entities"]:
        local_id = f"entity:{mention['id']}"
        if local_id in rejected:
            quote = mention["quote"]
            details.append({"local_id": local_id, "quote": quote, "requested_occurrence": mention["occurrence"],
                            "source_occurrences": source.count(quote)})
    return details


def _diagnostics(
    trace: StageTrace[ProjectAssertionDispatchOutcome | Literal["skipped"]],
    rejected: tuple[OpenGraphRejectedMember, ...], candidate: StanzaOnlyCandidateV1 | None,
) -> dict:
    binding_rejections = list(candidate.rejected_members) if candidate is not None else []
    return {
        "transport_outcome": trace.outcome, "provider_attempts": trace.provider_attempts,
        "elapsed_ms": round(trace.elapsed_ms, 3), "transport_rejected_members": [asdict(item) for item in rejected],
        "binding_rejected_members": binding_rejections, "transport_rejections": len(rejected),
        "binding_rejections": len(binding_rejections),
    }


def _mention_case(note: dict, request: StanzaOnlyRequestV1, transport: LunaMentionTransport) -> dict:
    source = note["text"]
    result = transport(request, source_text=source, permit=lambda: True)
    candidate = _bind(request, source, result.proposal) if result.proposal is not None else None
    bound_ids = {item.local_id for item in candidate.proposal.mentions} if candidate is not None else set()
    catalogue = [item.model_dump() for item in result.mentions if f"entity:{item.id}" in bound_ids]
    trace = result.trace
    if not catalogue and trace.outcome == "accepted":
        trace = replace(trace, outcome="rejected")

    expected = labeled_graph(note["expected"])
    actual = candidate_graph(candidate)
    counts = score_graphs(ScoredGraph(expected.entities, set(), set()), actual)
    expected_spans = {(start, end) for _, start, end in expected.entities}
    actual_spans = {(start, end) for _, start, end in actual.entities}
    duplicate_mentions = len(catalogue) - len(actual.entities)
    diagnostics = _diagnostics(trace, result.rejected_members, candidate)
    return {
        **diagnostics, **counts, "catalogue": catalogue, "catalogue_available": bool(catalogue),
        "rejected_mention_evidence": rejected_mention_evidence(result.rejected_members, result.response_bytes, source),
        "expected_mention_spans": len(expected_spans), "proposed_mention_spans": len(actual_spans),
        "matched_mention_spans": len(expected_spans & actual_spans),
        "extra_mention_spans": len(actual_spans - expected_spans),
        "extra_entities": counts["proposed_entities"] - counts["matched_entities"],
        "duplicate_mentions": duplicate_mentions,
        "scored_mentions_exact": (
            trace.outcome in ("accepted", "abstained") and not duplicate_mentions and not result.rejected_members
            and not diagnostics["binding_rejected_members"] and scored_graph_exact(counts)
        ),
    }


def _assertion_case(
    note: dict, request: StanzaOnlyRequestV1, transport: LunaAssertionTransport, replay: ReplayNote,
) -> dict:
    assertion_input = replay.assertion_input
    candidate = replay.catalogue_candidate
    if assertion_input is None:
        diagnostics = _diagnostics(StageTrace("assertions", "skipped", 0, 0.0), (), None)
    else:
        result = transport(request, assertion_input=assertion_input, permit=lambda: True)
        if result.trace.outcome == "accepted":
            candidate = _bind(request, note["text"], result.proposal)
        diagnostics = _diagnostics(result.trace, result.rejected_members, candidate)

    expected = labeled_graph(note["expected"])
    spans = {(item.start, item.end) for item in assertion_input.mentions} if assertion_input is not None else set()
    eligible_edges = sum(
        edge[1:3] in spans and edge[3:5] in spans and (edge[7] is None or edge[7:9] in spans)
        for edge in expected.edges
    )
    counts = graph_scores(note, candidate)
    eligible_states = sum(state[:2] in spans for state in expected.states)
    actual_edges = candidate_graph(candidate).edges
    expected_directed = {edge[:9] for edge in expected.edges}
    actual_directed = {edge[:9] for edge in actual_edges}
    exact_directed = {edge[:9] for edge in expected.edges & actual_edges}
    clean = (diagnostics["transport_outcome"] == "accepted" and not diagnostics["transport_rejected_members"]
             and not diagnostics["binding_rejected_members"])
    upstream_clean = not (replay.mention_arm.transport_rejections or replay.mention_arm.binding_rejections)
    assertion_counts = {**counts, "expected_entities": 0, "proposed_entities": 0, "matched_entities": 0}
    return {
        **diagnostics, **counts, "catalogue_available": assertion_input is not None,
        "eligible_expected_edges": eligible_edges, "eligible_expected_event_states": eligible_states,
        "extra_directed_edges": len(actual_directed - expected_directed),
        "matched_directed_edges_without_exact_citation": len((expected_directed & actual_directed) - exact_directed),
        "extra_event_states": counts["proposed_event_states"] - counts["matched_event_states"],
        "upstream_transport_rejections": replay.mention_arm.transport_rejections,
        "upstream_binding_rejections": replay.mention_arm.binding_rejections,
        "scored_graph_exact": upstream_clean and clean and scored_graph_exact(counts),
        "scored_assertions_exact": clean and scored_graph_exact(assertion_counts),
        "candidate": candidate.model_dump(mode="json") if candidate is not None else None,
    }


def _tally(groups: dict[str, Counter], language: str, case: dict) -> None:
    metrics = {
        f"{key}_notes" if isinstance(value, bool) else key: int(value) if isinstance(value, bool) else value
        for key, value in case.items()
        if isinstance(value, (int, float))
    }
    metrics.update({"notes": 1, f"outcome_{case['transport_outcome']}": 1})
    for group in ("all", language):
        groups[group].update(metrics)


def compare_stages(
    notes: Sequence[dict], *, identity: IsolationIdentity, sdk_factory: OpenAIResponsesSdkFactory | None,
    credential_resolver: Callable[[], str | None], replay: AssertionReplay | None,
) -> dict:
    """Run a reference/candidate pair for exactly one stage of each evaluated note."""
    def authorized(request: StanzaOnlyRequestV1) -> bool:
        return request.selection_digest == identity.selection_digest

    transport_type = LunaMentionTransport if replay is None else LunaAssertionTransport
    transports = {
        variant: transport_type(variant=variant, model=identity.model, is_authorized=authorized,
                                credential_resolver=credential_resolver, sdk_factory=sdk_factory)
        for variant in STAGE_VARIANTS
    }
    totals = {variant: {language: Counter() for language in ("all", "en", "es")} for variant in STAGE_VARIANTS}
    cases = []
    for index, note in enumerate(notes):
        request = _request(note, identity)
        case = {"id": request.source_id, "language": request.language, "source_sha256": request.source_digest}
        replay_note = replay.notes[index] if replay is not None else None
        if replay_note is not None:
            case["catalogue_input"] = replay_note.describe_input()
        for variant, transport in transports.items():
            if isinstance(transport, LunaMentionTransport):
                arm = _mention_case(note, request, transport)
            else:
                if replay_note is None:
                    raise ValueError("assertion comparison requires a verified mention catalogue")
                arm = _assertion_case(note, request, transport, replay_note)
            _tally(totals[variant], request.language, arm)
            case[variant] = arm
        cases.append(case)

    scores = {
        variant: {
            group: {metric: round(counts[metric], 3) if metric == "elapsed_ms" else counts[metric]
                    for metric in groups["all"]}
            for group, counts in groups.items()
        }
        for variant, groups in totals.items()
    }
    report = {
        **identity.model_dump(), "evaluation": _EVALUATION,
        "workflow": "compare-mentions" if replay is None else "compare-assertions", "execution_order": list(STAGE_VARIANTS),
        "prompt_assets": {variant: transport.prompt_fingerprints() for variant, transport in transports.items()},
        "scores": scores, "cases": cases,
    }
    if replay is None:
        capsule = _Capsule(schema_version=1, content_sha256=_MentionReport.model_validate(report).content_digest())
        report["catalogue_capsule"] = capsule.model_dump()
    else:
        report["catalogue_input"] = {
            "variant": replay.variant, "mention_report_sha256": replay.report_sha256,
            "capsule_sha256": replay.capsule_sha256, "mention_prompt": replay.mention_prompt.model_dump(),
        }
    return report
