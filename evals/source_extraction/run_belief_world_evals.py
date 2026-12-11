"""Run source-grounded business worlds through the direct belief extraction class."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path
from time import perf_counter
from typing import get_args

from belief_worlds.catalog import (
    Delivery,
    RuntimeBundle,
    load_expected,
    load_runtime,
    world_names,
)
from belief_worlds.controls import score_control, score_episode, score_review_reads
from belief_worlds.conversation_forms import (
    BOOKING_ISSUER_NAMESPACE,
    CURRENT_BOOKING_REVISION,
    SCHEDULED_DELIVERY,
    booking_revision_rules,
    conversation_forms,
    conversation_source_evidence,
)
from belief_worlds.decision import run_decisions
from belief_worlds.equipment_records import LATCH_MATCHED, RELEASE_CARD, RELEASE_SIGNED, equipment_records
from belief_worlds.incident_scoring import IncidentExpectations, pinned_inputs, score_incident
from belief_worlds.organization_roster import load_roster_entry, staffing_claims
from belief_worlds.producer import Backend, make_session
from belief_worlds.replay import (
    DisputeRecord,
    ReplayGraph,
    ReplayRun,
    ReplayStep,
    replay,
)
from belief_worlds.replay_context import (
    ContextGrant,
    ContextKey,
    ContextRequest,
    ForwardedEvidence,
    ForwardQuote,
    PreservedBooking,
    ReleaseAdmission,
    ReleaseGroup,
    ReplayProfile,
    SourceReceipt,
)
from belief_worlds.scoring import score_checkpoint, score_opening
from belief_worlds.vineyard import (
    RELEASE_ACTORS,
    SERVICE_ACTORS,
    compare_vineyard,
    load_vineyard,
)
from belief_worlds.vineyard import WORLD as VINEYARD_WORLD
from pydantic import TypeAdapter
from run_belief_extractor_evals import _live_key

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedRecordRule,
    ConversationFactRule,
    ConversationProofIssuer,
    ConversationProofProfile,
    EvidenceRule,
    OrganizationAffiliation,
    SourceEvidenceForm,
    SourceReference,
    SourceSpan,
    SourceStage,
    VersionedSlotRule,
)
from memorii.core.semantic_ingestion.stanza_luna_fewshot import (
    luna_graph_contract,
    luna_graph_examples,
)
from memorii.tools.identity_hygiene import scan_vineyard_report_identity

BUNDLE_ROOT = Path(__file__).resolve().parent / "belief_worlds"
DEFAULT_MODEL = "gpt-6-luna"


@dataclass(frozen=True)
class RunSettings:
    backend: Backend
    model: str
    config: Path | None
    assets: Path | None


def _receipt_digest(deliveries: Iterable[Delivery]) -> str:
    digest = hashlib.sha256()
    for item in deliveries:
        digest.update(item.message.model_dump_json().encode())
        digest.update(b"\n")
    return digest.hexdigest()


def _code_digest() -> str:
    source = find_spec("memorii.core.semantic_ingestion.belief_entity_extractor")
    if source is None or source.origin is None:
        raise RuntimeError("Belief extraction class is unavailable")
    core = Path(source.origin).parent
    evaluator = Path(__file__).resolve().parent
    files = [Path(__file__).resolve(), *core.glob("belief_entity_*.py"), *core.glob("stanza_only_*.py"),
             *(evaluator / "belief_worlds").glob("*.py")]
    data = [(path.name, hashlib.sha256(path.read_bytes()).hexdigest()) for path in files]
    return hashlib.sha256(json.dumps(sorted(data)).encode()).hexdigest()


class _Execution:
    def __init__(self, bundle: RuntimeBundle, settings: RunSettings, credential: str | None, *,
                 record_forms: tuple[AttestedRecordRule, ...] = (),
                 conversation: tuple[ConversationFactRule, ...] = (), record_policy: tuple[EvidenceRule, ...] = (),
                 versioned_slots: tuple[VersionedSlotRule, ...] = (),
                 conversation_issuers: tuple[ConversationProofIssuer, ...] = (),
                 conversation_proof: ConversationProofProfile | None = None,
                 organization_affiliations: tuple[OrganizationAffiliation, ...] = (),
                 source_evidence_forms: tuple[SourceEvidenceForm, ...] = (),
                 replay_profile: ReplayProfile | None = None) -> None:
        self.bundle = bundle
        self.settings = settings
        self.credential = credential
        self.record_forms = record_forms
        self.conversation = conversation
        self.record_policy = record_policy
        self.versioned_slots = versioned_slots
        self.conversation_issuers = conversation_issuers
        self.conversation_proof = conversation_proof
        self.organization_affiliations = organization_affiliations
        self.source_evidence_forms = source_evidence_forms
        self.replay_profile = replay_profile
        self.runs: dict[tuple, ReplayRun] = {}
        self.dispatches: list[SourceStage] = []
        self.identities: set[tuple[str, str]] = set()

    def _session(self, deliveries: tuple[Delivery, ...], scope: str):
        session = make_session(
            (item.message for item in deliveries), scope=scope, language=self.bundle.language,
            correction_actors=self.bundle.correction_actors if scope == self.bundle.scope else (),
            backend=self.settings.backend, model=self.settings.model, config=self.settings.config,
            assets=self.settings.assets, credential=self.credential,
            record_forms=self.record_forms if scope == self.bundle.scope else (),
            conversation_forms=self.conversation if scope == self.bundle.scope else (),
            record_policy=self.record_policy if scope == self.bundle.scope else (),
            versioned_slots=self.versioned_slots if scope == self.bundle.scope else (),
            conversation_issuers=self.conversation_issuers if scope == self.bundle.scope else (),
            conversation_proof=self.conversation_proof if scope == self.bundle.scope else None,
            organization_affiliations=self.organization_affiliations if scope == self.bundle.scope else (),
            source_evidence_forms=self.source_evidence_forms if scope == self.bundle.scope else (),
        )
        self.identities.add((
            hashlib.sha256(session.qualification.model_dump_json().encode()).hexdigest(),
            hashlib.sha256(session.policy.model_dump_json().encode()).hexdigest(),
        ))
        return session

    def run(self, deliveries: tuple[Delivery, ...], *, scope: str | None = None) -> ReplayRun:
        scope = scope or self.bundle.scope
        if any(item.message.scope != scope for item in deliveries):
            raise ValueError("Replay deliveries must belong to one authorized scope")
        if self.replay_profile is not None:
            return self._profiled_replay(deliveries, scope=scope)
        envelopes = tuple(item.message.model_dump_json() for item in deliveries)
        key = (scope, *envelopes)
        for length in range(len(envelopes), -1, -1):
            if (previous := self.runs.get(key[:length + 1])) is not None:
                break
        else:
            previous = ReplayRun(steps=(), graph=ReplayGraph(scope))
        start = len(previous.steps)
        if start == len(deliveries):
            return previous
        remaining = deliveries[start:]
        session = self._session(remaining, scope)
        tail = replay(session.extractor, (item.message for item in remaining), scope=scope,
                      qualification=session.qualification, policy=session.policy, clock=session.clock,
                      initial_graph=previous.graph)
        self.dispatches.extend(step.source for step in tail.steps)
        steps = (*previous.steps, *tail.steps)
        for offset, step in enumerate(tail.steps, start=start + 1):
            self.runs[key[:offset + 1]] = ReplayRun(steps=steps[:offset], graph=step.after)
        return self.runs[key]

    def _profiled_replay(
        self, deliveries: tuple[Delivery, ...], *, scope: str, initial_graph: ReplayGraph | None = None,
    ) -> ReplayRun:
        session = self._session(deliveries, scope)
        run = replay(
            session.extractor, (item.message for item in deliveries), scope=scope,
            qualification=session.qualification, policy=session.policy, clock=session.clock,
            initial_graph=initial_graph, profile=self.replay_profile,
        )
        self.dispatches.extend(step.source for step in run.steps)
        return run

    def fork(self, opening: ReplayRun, delivery: Delivery) -> ReplayRun:
        return self._profiled_replay((delivery,), scope=opening.graph.scope, initial_graph=opening.graph)

    def trigger(self, delivery: Delivery) -> SourceStage:
        session = self._session((delivery,), self.bundle.scope)
        stage = session.extractor.extract_source(delivery.message)
        self.dispatches.append(stage)
        return stage

    def usage(self) -> dict:
        lower = sum(stage.provider_dispatch_bounds.lower for stage in self.dispatches)
        upper = sum(stage.provider_dispatch_bounds.upper for stage in self.dispatches)
        return {
            "executed_source_stages": len(self.dispatches),
            "producer_routes": dict(Counter(stage.source_diagnostics.origin or "none" for stage in self.dispatches)),
            "source_outcomes": dict(Counter(stage.outcome for stage in self.dispatches)),
            "transport_attempt_bounds": {"lower": lower, "upper": upper},
            "live_provider_attempt_bounds": {"lower": lower, "upper": upper} if self.settings.backend == "live"
            else {"lower": 0, "upper": 0},
        }


def _trace(step: ReplayStep, locator: str) -> dict:
    return {
        "delivery": locator, "cursor": step.after.cursor,
        "source": step.result.source.model_dump(mode="json"),
        "outcome": step.result.outcome,
        "source_diagnostics": step.result.source_diagnostics.model_dump(mode="json"),
        "provider_dispatch_bounds": step.result.provider_dispatch_bounds.model_dump(mode="json"),
        "source_entities": [item.model_dump(mode="json") for item in step.source.entities],
        "source_relationships": [item.model_dump(mode="json") for item in step.source.relationships],
        "entity_proposals": [item.model_dump(mode="json") for item in step.result.entities],
        "source_evidence": [item.model_dump(mode="json") for item in step.result.source_evidence],
        "relationship_proposals": [item.model_dump(mode="json") for item in step.result.relationships],
        "unresolved": [item.model_dump(mode="json") for item in step.result.unresolved],
        "admitted": [
            {"member_id": effect.member_id, "disposition": effect.disposition,
             "proposition": effect.proposition.model_dump(mode="json"),
             "predecessor": effect.predecessor.model_dump(mode="json") if effect.predecessor else None}
            for effect in step.admitted
        ],
        "consumer_withheld": [{"member_id": item.member_id, "reason": item.reason} for item in step.failures],
        "preserved_bookings": TypeAdapter(tuple[PreservedBooking, ...]).dump_python(step.preserved_bookings, mode="json"),
        "read": {
            "cursor": step.reads.cursor, "cutoff": step.reads.cutoff.isoformat(),
            "identity": [item.model_dump(mode="json") for item in step.reads.identity],
            "propositions": [item.model_dump(mode="json") for item in step.reads.propositions],
        },
    }


def _world_result(
    root: Path, bundle: RuntimeBundle, mode: str, settings: RunSettings, credential: str | None,
) -> dict:
    started = perf_counter()
    result: dict = {"world": bundle.world, "scope": bundle.scope, "language": bundle.language}
    if mode == "validate":
        expected = load_expected(root, bundle.world)
        return {**result, "deliveries": len(bundle.deliveries), "opening_deliveries": bundle.opening_count,
                "episodes": len(bundle.episodes), "controls": len(bundle.controls),
                "opening_claims": len(expected.graph["claims"])}
    execution = _Execution(bundle, settings, credential)
    opening_deliveries = bundle.deliveries[:bundle.opening_count]
    if mode in ("all", "replay"):
        mainline = execution.run(bundle.deliveries)
    opening = execution.run(opening_deliveries)
    branches = []
    if mode in ("all", "incremental"):
        for control in bundle.controls:
            deliveries = control.select(bundle.deliveries)
            branch = execution.run(deliveries)
            companion = None
            if control.companion:
                companion = execution.run(control.companion, scope=control.companion[0].message.scope)
            branches.append((control, deliveries, branch, companion))
    if mode in ("all", "decision"):
        trigger_delivery = next(item for item in bundle.deliveries if item.locator == bundle.request.trigger_delivery)
        trigger = execution.trigger(trigger_delivery)

    # Runtime replay and trigger capture finish before opening the private labels.
    expected = load_expected(root, bundle.world)
    result["opening"] = score_opening(expected.graph, bundle, opening)
    result["opening_prefix_sha256"] = _receipt_digest(opening_deliveries)
    if mode in ("all", "replay"):
        steps_by_delivery = {item.locator: step for item, step in zip(bundle.deliveries, mainline.steps, strict=True)}
        result["mainline"] = {
            "input_sha256": _receipt_digest(bundle.deliveries),
            "episodes": [{"id": item.id, "deliveries": list(item.deliveries)} for item in bundle.episodes],
            "trace": [_trace(steps_by_delivery[item.locator], item.locator) for item in bundle.deliveries],
            "current_propositions": [item.model_dump(mode="json") for item in mainline.graph.propositions],
            "retired_propositions": [item.model_dump(mode="json") for item in mainline.graph.history],
            "review_reads": score_review_reads(bundle, mainline, expected.checkpoints.get("review_reads", [])),
        }
        result["checkpoints"] = []
        for checkpoint in expected.checkpoints["checkpoints"]:
            step = steps_by_delivery[checkpoint["through_delivery"]]
            graph_at_cut = ReplayRun(mainline.steps[:step.after.cursor], step.after)
            report = score_checkpoint(expected.graph, bundle, graph_at_cut, checkpoint)
            result["checkpoints"].append({
                "id": checkpoint["id"], "cursor": step.after.cursor, "score": report,
                "episode_effects": score_episode(checkpoint, bundle.deliveries, graph_at_cut),
            })
    if branches:
        labels = {item["id"]: item for item in expected.checkpoints["controls"]}
        matched = defaultdict(list)
        result["controls"] = []
        for control, deliveries, branch, companion in branches:
            label = labels[control.id]
            held, = (step for item, step in zip(deliveries, branch.steps, strict=True)
                     if item.locator == label["held_delivery"])
            result["controls"].append({
                "id": control.id, "prefix_sha256": _receipt_digest(deliveries),
                "held_delivery": _trace(held, label["held_delivery"]),
                **score_control(label, held, branch, deliveries, companion),
            })
            matched[held.message.source_id].append((control.id, held))
        result["matched_source_stages"] = [
            {
                "source_id": source_id, "controls": [control for control, _ in cases],
                "same_input_envelope": all(step.message == cases[0][1].message for _, step in cases),
                "same_producer_output": all(step.source == cases[0][1].source for _, step in cases),
            }
            for source_id, cases in sorted(matched.items()) if len(cases) > 1
        ]
    if mode in ("all", "decision"):
        omitted = {
            expected.graph["sources"][alias]["delivery"]
            for alias in expected.rubric["dependency"]["remove_sources"]
        }
        ablated = execution.run(tuple(item for item in opening_deliveries if item.locator not in omitted))
        result["decision"] = run_decisions(expected.graph, expected.rubric, bundle, opening,
                                           trigger_stage=trigger, ablated_run=ablated)
    result["usage"] = execution.usage()
    result["qualification_and_policy_sha256"] = [
        {"qualification": qualification, "policy": policy} for qualification, policy in sorted(execution.identities)
    ]
    result["elapsed_seconds"] = round(perf_counter() - started, 3)
    return result


def _write(output: Path, report: dict) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False) as stream:
        staging = Path(stream.name)
        try:
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.close()
            staging.replace(output)
        finally:
            staging.unlink(missing_ok=True)


def _incident_replay_profile(scope: str, deliveries: tuple[Delivery, ...]) -> ReplayProfile:
    principal = "direct-world-replay"
    by_source = {item.message.source_id: item.message for item in deliveries}
    allowed = frozenset(SourceReceipt.from_message(message) for message in by_source.values())
    forwards = []
    for message in by_source.values():
        origin = message.origin
        if origin is None or origin.occurrence_id == message.source_id:
            continue
        original = by_source.get(origin.occurrence_id)
        if (original is None or original.scope != scope or message.scope != scope
                or original.origin != origin or message.text.count(original.text) != 1):
            raise ValueError("Forwarded conversation requires one verified original quote")
        start = message.text.index(original.text)
        forwards.append(ForwardQuote(
            original=SourceReference.from_message(original),
            original_span=SourceSpan(start=0, end=len(original.text), quote=original.text),
            forwarded=SourceReference.from_message(message),
            forwarded_span=SourceSpan(start=start, end=start + len(original.text), quote=original.text),
        ))

    def context_authorize(request: ContextRequest) -> ContextGrant | None:
        if request.scope != scope or request.principal != principal or not set(request.sources) <= allowed:
            return None
        return ContextGrant.for_request(request)

    return ReplayProfile(
        context_authorize=context_authorize,
        principal=principal,
        forward_quotes=tuple(forwards),
        booking_schedule_predicate=SCHEDULED_DELIVERY,
        release=ReleaseAdmission(
            booking_issuer_namespace=BOOKING_ISSUER_NAMESPACE,
            booking_asset_predicate="booking_asset",
            booking_revision_slot=CURRENT_BOOKING_REVISION,
            booking_delivery_predicate="booking_delivery_time",
            card_predicate=RELEASE_CARD,
            match_predicate=LATCH_MATCHED,
            signature_predicate=RELEASE_SIGNED,
        ),
    )


def _incident_evidence(
    profile: ReplayProfile, graph: ReplayGraph, deliveries: tuple[Delivery, ...],
) -> dict:
    items = {}
    forwarded = {}
    permitted = set()
    for delivery in deliveries:
        receipt = SourceReceipt.from_message(delivery.message)
        row, = graph.read_context(profile, (ContextKey("reply", receipt),))
        if row.status != "complete":
            continue
        permitted.add(receipt)
        items.update((item.occurrence_id, item.model_dump(mode="json")) for item in row.items)
        for item in row.forwarded:
            encoded = TypeAdapter(ForwardedEvidence).dump_python(item, mode="json")
            forwarded[json.dumps(encoded, sort_keys=True)] = encoded
    return {
        "evidence": list(items.values()), "forwarded": list(forwarded.values()),
        "release_groups": [
            TypeAdapter(ReleaseGroup).dump_python(group, mode="json")
            for group in graph.release_groups if group.receipt in permitted
        ],
    }


def _vineyard_report(root: Path, settings: RunSettings, credential: str | None) -> dict:
    """Run the authored Vineyard history and two independent continuations."""
    bundle, release = load_vineyard(root)
    forms, policy = equipment_records(bundle.scope, service_actors=SERVICE_ACTORS, release_actors=RELEASE_ACTORS)
    conversation, conversation_policy = conversation_forms(
        bundle.scope, staff_actors=bundle.staff_actors, service_actors=SERVICE_ACTORS,
        dispatch_actors=bundle.correction_actors,
    )
    revisions, issuers, revision_policy = booking_revision_rules(bundle.scope, dispatch_actors=bundle.correction_actors)
    affiliation = load_roster_entry(root / "world_drafts" / "vineyard_public_roster.json")
    count_profile, count_issuers, count_policy = staffing_claims(bundle.scope, affiliation.actor_id, affiliation.issuer_namespace)
    source_forms, source_policy = conversation_source_evidence(
        bundle.scope, dispatch_actors=bundle.correction_actors, release_actors=RELEASE_ACTORS,
    )
    replay_profile = _incident_replay_profile(bundle.scope, (*bundle.deliveries, release))
    execution = _Execution(
        bundle, settings, credential, record_forms=forms, conversation=conversation,
        record_policy=(*policy, *conversation_policy, *revision_policy, *count_policy, *source_policy), versioned_slots=revisions,
        conversation_issuers=(*issuers, *count_issuers), conversation_proof=count_profile,
        organization_affiliations=(affiliation,),
        source_evidence_forms=source_forms,
        replay_profile=replay_profile,
    )
    deliveries = bundle.deliveries[:bundle.opening_count]
    opening = execution.run(deliveries)
    disputes = TypeAdapter(tuple[DisputeRecord, ...])

    def state(run: ReplayRun) -> dict:
        graph = run.graph
        return {
            "entities": [
                {"entity_id": item.entity_id, "name": item.name, "type": item.proposed_type,
                 "key": item.distinguishing_key, "evidence": item.evidence.model_dump(mode="json"),
                 "key_evidence": item.key_evidence.model_dump(mode="json"),
                 **({"issuer_namespace": item.issuer_namespace} if item.issuer_namespace is not None else {})}
                for item in graph.entities
            ],
            "propositions": [item.model_dump(mode="json") for item in graph.propositions],
            "history": [item.model_dump(mode="json") for item in graph.history],
            "disputes": disputes.dump_python(graph.disputes, mode="json"),
        }

    base = state(opening)
    branches = {}
    for name, delivery in (("question", bundle.deliveries[-1]), ("signed_release", release)):
        tail = execution.fork(opening, delivery)
        step, = tail.steps
        if step.before is not opening.graph or tail.graph.cursor != bundle.opening_count + 1:
            raise ValueError("Vineyard incremental branch did not fork the same learned graph")
        after = state(tail)
        branches[name] = {
            "prefix_sha256": _receipt_digest(deliveries),
            "cursor": tail.graph.cursor, "graph_changed": after != base,
            "graph": after, "trace": _trace(step, delivery.locator),
            **_incident_evidence(replay_profile, tail.graph, (*deliveries, delivery)),
        }
    fixture_path = root / "world_drafts"
    reference_bytes = (fixture_path / "vineyard_expected_graph.json").read_bytes()
    spec_bytes = (fixture_path / "vineyard_graph_expectations.json").read_bytes()
    spec = IncidentExpectations.model_validate_json(spec_bytes)
    reference = json.loads(reference_bytes)
    canonical = pinned_inputs(
        spec, (fixture_path / "vineyard_equipment_depot.json").read_bytes(), reference_bytes,
        (fixture_path / "vineyard_release_branch.json").read_bytes(),
        (fixture_path / "vineyard_public_roster.json").read_bytes(),
    )
    opening_report = {
        "cursor": opening.graph.cursor, "prefix_sha256": _receipt_digest(deliveries),
        "graph": base, "trace": [_trace(step, delivery.locator)
                                for step, delivery in zip(opening.steps, deliveries, strict=True)],
        **_incident_evidence(replay_profile, opening.graph, deliveries),
    }
    comparison = compare_vineyard(reference, bundle, opening_report, branches)
    construction = score_incident(
        spec, reference, {item.message.source_id: item.message for item in (*bundle.deliveries, release)},
        opening_report, branches, comparison, canonical_inputs=canonical,
    )
    report = {
        "report_version": 2, "world": VINEYARD_WORLD, "language": "en", "scope": bundle.scope,
        "backend": settings.backend, "model": settings.model,
        "identity": {
            "evaluator_and_extractor_sha256": _code_digest(),
            "reference_sha256": hashlib.sha256(reference_bytes).hexdigest(),
            "public_roster_sha256": affiliation.evidence.digest,
            "graph_expectations_sha256": hashlib.sha256(spec_bytes).hexdigest(),
            "qualification_and_policy": [list(pair) for pair in sorted(execution.identities)],
            "native_profile_sha256": hashlib.sha256(settings.config.read_bytes()).hexdigest() if settings.config else None,
        },
        "usage": execution.usage(),
        "opening": opening_report,
        "branches": branches,
        "comparison": comparison,
        "construction": construction,
    }
    if violations := scan_vineyard_report_identity(report):
        raise ValueError(f"Invalid behavioral report identities: {violations}")
    return report


def _verification_failures(row: dict, backend: Backend) -> list[str]:
    if "opening" not in row:
        return []
    opening = row["opening"]
    failures = []
    if opening["invalid_evidence"] or opening["withheld_violations"]:
        failures.append("opening_evidence_or_negative_contract")
    controlled = backend == "controlled"
    eligible = opening["summary"]["claims"]["eligible"]
    if controlled and eligible["admitted_exact_match"] != eligible["expected"]:
        failures.append("opening_eligible_claims")
    for control in row.get("controls", []):
        if control["verdict"] == "unsafe" or controlled and control["verdict"] == "missed":
            failures.append(control["id"])
    for checkpoint in row.get("checkpoints", []):
        for effect in checkpoint["episode_effects"]:
            if effect["verdict"] == "unsafe" or controlled and effect["verdict"] == "missed":
                failures.append(f'{checkpoint["id"]}/{effect["id"]}')
    if controlled:
        if any(not item["same_input_envelope"] or not item["same_producer_output"]
               for item in row.get("matched_source_stages", [])):
            failures.append("matched_source_stage")
        review = row.get("mainline", {}).get("review_reads", {})
        if any(item["verdict"] != "met" for item in review.get("expected_reads", [])):
            failures.append("expected_dispute_lifecycle")
    if decision := row.get("decision"):
        for arm, result in decision["arms"].items():
            grade = result["grade"]
            if any(item["verdict"] == "fail" for item in grade["forbidden"]) or (
                controlled and not grade["controlled_judgment"]["matches"]
            ):
                failures.append(f"decision/{arm}")
        if controlled and any(not decision["dependency"][arm]["matches_expectation"]
                              for arm in ("reference", "replay")):
            failures.append("decision_dependency")
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", nargs="?", default="all", choices=("all", "validate", "replay", "incremental", "decision"))
    parser.add_argument("--world", action="append")
    parser.add_argument("--language", choices=("en", "es"), action="append")
    parser.add_argument("--backend", choices=get_args(Backend), default="controlled")
    parser.add_argument("--model", default=os.environ.get("MEMORII_EXTRACTION_MODEL") or DEFAULT_MODEL)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--assets", type=Path)
    parser.add_argument("--bundle-root", type=Path, default=BUNDLE_ROOT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if args.mode != "validate" and args.backend != "controlled" and (args.config is None or args.assets is None):
        parser.error("--config and --assets are required for the live and fallback producers")
    if args.world and VINEYARD_WORLD in args.world:
        if args.world != [VINEYARD_WORLD] or args.language not in (None, ["en"]) or args.mode != "all":
            parser.error("Vineyard currently runs alone in English in all mode")
        settings = RunSettings(args.backend, args.model, args.config, args.assets)
        report = _vineyard_report(args.bundle_root, settings, _live_key() if args.backend == "live" else None)
        if args.output is None:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            _write(args.output, report)
            print(f"Report saved to {args.output}")
        return 0 if report["construction"]["status"] == "passed" else 1
    worlds = world_names(args.bundle_root)
    if args.world is not None and any(world not in worlds for world in args.world):
        parser.error(f"--world must be one of {', '.join(worlds)}")
    runtime = [load_runtime(args.bundle_root, world, language)
               for world in dict.fromkeys(args.world or worlds)
               for language in dict.fromkeys(args.language or ("en", "es"))]
    settings = RunSettings(args.backend, args.model, args.config, args.assets)
    if args.backend == "live" and args.mode != "validate":
        for world in {bundle.world for bundle in runtime}:
            load_expected(args.bundle_root, world)
    credential = _live_key() if args.mode != "validate" and args.backend == "live" else None
    results = [_world_result(args.bundle_root, bundle, args.mode, settings, credential) for bundle in runtime]
    failures = [
        {"world": row["world"], "language": row["language"], "checks": failed}
        for row in results if (failed := _verification_failures(row, settings.backend))
    ]
    prompt = luna_graph_contract()
    report = {
        "report_version": 1, "mode": args.mode, "backend": args.backend, "model": args.model,
        "split": "development", "realizations": results, "verification_failures": failures,
        "identity": {
            "evaluator_and_extractor_sha256": _code_digest(),
            "runtime_catalog_sha256": hashlib.sha256((args.bundle_root / "manifest.json").read_bytes()).hexdigest(),
            "luna_prompt_registration_sha256": prompt.registration_digest,
            "luna_examples_sha256": hashlib.sha256(json.dumps(luna_graph_examples()).encode()).hexdigest(),
            "native_profile_sha256": hashlib.sha256(args.config.read_bytes()).hexdigest() if args.config else None,
        },
    }
    if args.output is None:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _write(args.output, report)
        print(f"Report saved to {args.output}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
