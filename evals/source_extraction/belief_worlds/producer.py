"""Local producer wiring for stateful direct-class world evaluations."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Literal

from belief_extractor_eval_fixture import MANIFESTS, rule_pack
from belief_extractor_eval_notes import entity, envelope, nested_relation, relation
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ActionRule,
    AttestedRecordRule,
    BeliefPolicy,
    BusinessEvidenceProfile,
    ConversationFactRule,
    ConversationProofIssuer,
    ConversationProofProfile,
    EvidenceRule,
    FactRule,
    OrganizationAffiliation,
    QualificationPack,
    SourceEgressPermit,
    SourceEvidenceForm,
    SourceMessage,
    VersionedSlotRule,
)
from memorii.core.semantic_ingestion.belief_entity_extractor import (
    BeliefAwareEntityExtractor,
)
from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphStanzaPack
from memorii.core.semantic_ingestion.stanza_candidate_extraction import (
    StanzaCandidateExtractor,
    StanzaCandidatePack,
)
from run_belief_extractor_evals import _controlled_failure_sdk, _live_key

if TYPE_CHECKING:
    from belief_worlds.discovery_session import DiscoverySession
    from memorii.core.semantic_ingestion.belief_entity_meaning import MeaningProbe

Backend = Literal["controlled", "live", "fallback"]

# Keep roles with planned work out of the admitted-policy list, matching
# the previously reviewed qualification-only path in the opening graphs.
_POLICY_PREDICATES = (
    "task_lead", "schedule", "scheduled_occurrence", "action_state",
    "performed_by", "work_target", "has_worked_on",
)


def clock() -> datetime:
    return datetime.now(UTC)


class ClauseProducer:
    """Exercise real binding and qualification with a deliberately narrow, source-only SDK."""

    def __init__(self, pack: QualificationPack) -> None:
        self.facts = tuple((item, re.compile(item.pattern)) for item in pack.facts)
        self.actions = tuple((item, re.compile(item.pattern)) for item in pack.actions)

    def render(self, text: str) -> dict:
        entities: dict[tuple[int, int], int] = {}
        mentions: list[dict] = []
        facts: list[dict] = []
        corrections: list[dict] = []
        actions: list[dict] = []

        def mention(found: re.Match[str], group: str, kind: str, offset: int) -> int:
            quote = found[group]
            start = offset + found.start(group)
            occurrence = 1 + sum(m.start() < start for m in re.finditer(re.escape(quote), text))
            coordinate = (start, len(quote))
            if coordinate not in entities:
                ordinal = len(entities) + 1
                entities[coordinate] = ordinal
                mentions.append(entity(ordinal, quote, kind, occurrence=occurrence))
            return entities[coordinate]

        def add_fact(rule: FactRule, found: re.Match[str], clause: str, offset: int) -> None:
            subject_kind = "event" if rule.time_rule == "date_value" else (
                "task" if rule.slot_anchor == "subject" else "person"
            )
            target_kind = "time_expression" if rule.time_rule == "date_value" else (
                "person" if rule.slot_anchor == "subject" else "task"
            )
            subject = mention(found, rule.subject_group, subject_kind, offset)
            target = mention(found, rule.object_group, target_kind, offset)
            cue = found[rule.anchor_group] if rule.anchor_group else clause
            if rule.correction and rule.replaced_group:
                old = mention(found, rule.replaced_group, "person", offset)
                ordinal = len(corrections) + 1
                corrections.append({
                    "id": f"correction:{ordinal}", "assertion_quote": clause, "anchor_quote": cue,
                    "corrected": nested_relation(f"before:{ordinal}", rule.predicate, old, target, clause, cue),
                    "replacement": nested_relation(f"after:{ordinal}", rule.predicate, subject, target, clause, cue),
                })
                return
            attribution = (
                mention(found, rule.attribution_group, "person", offset) if rule.attribution_group else None
            )
            facts.append(relation(rule.predicate, subject, target, clause, cue, polarity=rule.polarity,
                                  commitment=rule.modality, attribution=attribution))

        def add_action(rule: ActionRule, found: re.Match[str], clause: str, offset: int) -> None:
            if not (rule.state_group and rule.target_key_group and rule.date_group):
                raise ValueError("The controlled action needs bound role and calendar anchors")
            mention(found, rule.action_group, "event", offset)
            actor = mention(found, rule.performer_group, "person", offset)
            target = mention(found, rule.target_group, "equipment", offset)
            mention(found, rule.date_group, "time_expression", offset)
            ordinal = len(actions) + 1
            target_quote = clause[found.start(rule.target_group):found.end(rule.target_key_group)]
            actions.append({
                "id": f"work:{ordinal}", "logical_action_id": f"occurrence:{ordinal}",
                "action_anchor_quote": found[rule.action_group], "assertion_quote": clause,
                "state_label": rule.state, "state_anchor_quote": found[rule.state_group],
                "roles": [
                    {"label": rule.performer_role, "endpoint_kind": "actor", "mention_ids": [str(actor)],
                     "grounding_quotes": [found[rule.performer_group]]},
                    {"label": rule.target_role, "endpoint_kind": "object", "mention_ids": [str(target)],
                     "grounding_quotes": [target_quote]},
                ],
                "temporal_quotes": [found[rule.date_group]],
            })

        # This SDK fixture does not segment arbitrary prose. A complete
        # declared clause or a leading sentence in a mixed note is enough.
        for segment in re.finditer(r"[^\n.!?]+(?:[.!?]|(?=\n|$))", text):
            clause = segment.group().strip()
            if not clause:
                continue
            offset = segment.start() + len(segment.group()) - len(segment.group().lstrip())
            for rule, pattern in self.facts:
                if rule.time_rule != "date_effective" and (found := pattern.fullmatch(clause)):
                    add_fact(rule, found, clause, offset)
            for rule, pattern in self.actions:
                if found := pattern.fullmatch(clause):
                    add_action(rule, found, clause, offset)
        return envelope(mentions, facts, actions=actions, corrections=corrections)

    def sdk(self, **_):
        def complete(**request):
            text = request["input"][-1]["content"][0]["text"]
            return SimpleNamespace(
                status="completed", model=request["model"], output=[],
                output_text=json.dumps(self.render(text), ensure_ascii=False),
            )

        return SimpleNamespace(responses=SimpleNamespace(create=complete))


@dataclass(frozen=True)
class ExtractorSession:
    extractor: BeliefAwareEntityExtractor
    qualification: QualificationPack
    policy: BeliefPolicy
    clock: Callable[[], datetime]
    native_manifest: tuple[str, str, str] | None = None


@lru_cache(maxsize=8)
def _local_analyzer(config: bytes, assets: Path, language: str):
    packs = [OpenGraphStanzaPack.model_validate(row) for row in json.loads(config)["stanza_packs"]]
    selected = [pack.manifest() for pack in packs if pack.language == language]
    if len(selected) != 1:
        raise ValueError(f"The Stanza config must declare exactly one pack for {language}")
    manifest, = selected
    analyzer = StanzaCandidateExtractor.from_packs({
        language: StanzaCandidatePack(manifest=manifest, asset_root=assets),
    })
    contract = manifest.contract()
    return analyzer, {language: (contract.manifest_digest, contract.analyzer_fingerprint)}


def make_session(
    messages: Iterable[SourceMessage], *, scope: str, language: str,
    correction_actors: tuple[str, ...], backend: Backend, model: str,
    config: Path | None = None, assets: Path | None = None, credential: str | None = None,
    record_forms: tuple[AttestedRecordRule, ...] = (),
    conversation_forms: tuple[ConversationFactRule, ...] = (),
    record_policy: tuple[EvidenceRule, ...] = (),
    conversation_proof: ConversationProofProfile | None = None,
    conversation_issuers: tuple[ConversationProofIssuer, ...] = (),
    organization_affiliations: tuple[OrganizationAffiliation, ...] = (),
    versioned_slots: tuple[VersionedSlotRule, ...] = (),
    source_evidence_forms: tuple[SourceEvidenceForm, ...] = (),
    business_profile: BusinessEvidenceProfile | None = None,
    probe: MeaningProbe | None = None,
    discovery: DiscoverySession | None = None,
) -> ExtractorSession:
    if discovery is not None and (probe is not None or (discovery.mode != "observe" and backend != "live")):
        raise ValueError("The discovery profile requires a compatible direct producer")
    allowed: dict[tuple[str, str], SourceMessage] = {}
    for message in messages:
        key = message.source_id, message.revision
        if message.scope != scope or message.language != language:
            raise ValueError("The producer session requires a single authorized scope and language")
        if allowed.setdefault(key, message) != message:
            raise ValueError("The producer session saw two envelopes for the same source revision")
    qualification = rule_pack(language)
    if (record_forms or conversation_forms or conversation_proof is not None or versioned_slots
            or source_evidence_forms or business_profile is not None):
        qualification = QualificationPack(
            facts=qualification.facts, actions=qualification.actions, records=record_forms, conversation=conversation_forms,
            conversation_proof=conversation_proof,
            versioned_slots=versioned_slots,
            source_evidence_forms=source_evidence_forms,
            business_profile=business_profile,
        )
    policy = BeliefPolicy(
        policy_id="world-qualification", rules=tuple(
            EvidenceRule(scope=scope, key=label, source_classes=("staff",),
                         correction_actors=correction_actors if label == "task_lead" else ())
            for label in _POLICY_PREDICATES
        ) + record_policy,
        conversation_issuers=conversation_issuers, organization_affiliations=organization_affiliations,
    )

    def authorized(message: SourceMessage) -> bool:
        return allowed.get((message.source_id, message.revision)) == message

    def permit(message: SourceMessage, model_name: str) -> SourceEgressPermit | None:
        if not authorized(message) or model_name != model:
            return None
        return SourceEgressPermit(
            source_id=message.source_id, revision=message.revision, digest=message.digest,
            scope=scope, model=model, expires_at=clock() + timedelta(minutes=1),
        )

    native_manifest = None
    controlled_without_assets = backend == "controlled" and (business_profile is None or config is None and assets is None)
    if controlled_without_assets:
        manifests = {language: MANIFESTS[language]}
        analyzer = StanzaCandidateExtractor(lambda _text, _language: (), fingerprints={
            language: MANIFESTS[language][1],
        })
        config_bytes = b"controlled-source-clauses"
    else:
        if config is None or assets is None:
            raise ValueError("Native analysis requires both --config and --assets")
        config_bytes = config.read_bytes()
        analyzer, manifests = _local_analyzer(config_bytes, assets.resolve(strict=True), language)
        native_manifest = (sha256(config_bytes).hexdigest(), *manifests[language])
    if backend == "controlled":
        sdk = ClauseProducer(qualification).sdk
        private_key = "controlled-key"
    elif backend == "fallback":
        sdk = _controlled_failure_sdk
        private_key = "controlled-fallback-key"
    else:
        sdk = None
        private_key = credential or _live_key()
    selection = sha256(config_bytes + b"\0" + model.encode()).hexdigest()
    profile = discovery.bind(selection, model, authorized) if discovery is not None else None
    extractor = BeliefAwareEntityExtractor(
        extractor=analyzer, manifests=manifests,
        selection_digest=profile.selection if profile is not None else selection, discovery=profile,
        model=model, credential_resolver=lambda: private_key, sdk_factory=sdk,
        processing_is_authorized=authorized, current_egress_permit=permit,
        qualification=qualification, policy=policy, clock=clock,
        capture=probe.capture if probe is not None else None,
    )
    return ExtractorSession(extractor, qualification, policy, clock, native_manifest)
