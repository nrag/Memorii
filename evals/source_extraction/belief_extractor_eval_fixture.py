"""Controlled SDK, language rules, and authorized read-only graph for direct evals."""

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from types import SimpleNamespace

from memorii.core.memory_evolution.source_graph_parser import NamedSpan, SyntaxSentence, SyntaxToken
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ActionRule,
    AttestedOrigin,
    BeliefPolicy,
    EntityReference,
    EvidenceReference,
    EvidenceRule,
    FactRule,
    GraphSnapshot,
    IdentityCoverage,
    IdentityMatch,
    IdentityRead,
    PriorAssessment,
    PropositionCoverage,
    PropositionRead,
    QualificationPack,
    SourceEgressPermit,
    SourceMessage,
    SourceSpan,
    TypeBelief,
)
from memorii.core.semantic_ingestion.stanza_candidate_extraction import StanzaCandidateExtractor

NOW = datetime(2027, 5, 17, 10, tzinfo=UTC)
SCOPE = "workspace:calibration"
SELECTION = "1" * 64
MANIFESTS = {"en": ("2" * 64, "3" * 64), "es": ("4" * 64, "5" * 64)}
STAFF = "person:inez"
OLD_STAFF = "person:nerea"
REPORTER = "person:samira"
TASK = "task:calibration"
EVENT = "event:inspection"
ASSET = "asset:kiln"
ORIGIN = AttestedOrigin(origin_id="origin:field-desk", occurrence_id="observation:001")
PRIOR_ORIGIN = AttestedOrigin(origin_id="origin:service-desk", occurrence_id="observation:prior")


def _named(group):
    return rf"(?P<{group}>[^\W\d_]+(?:[ -][^\W\d_]+)*)"


def _key(group):
    return rf"(?P<{group}>[A-Z]-[0-9]+)"


def rule_pack(language):
    """Small host-authored clause grammar independent of note names and values."""
    lead, old, reporter = (_named(name) for name in ("lead", "old", "reporter"))
    staff_id, old_id, reporter_id, task = (_key(key) for key in ("staff_id", "old_id", "reporter_id", "task"))
    event, event_id = _named("event"), _key("event_id")
    target, target_id = _named("target"), _key("target_id")
    day = r"(?P<day>[0-9]{4}-[0-9]{2}-[0-9]{2})"
    if language == "en":
        staff = rf"{lead} \(staff {staff_id}\)"
        direct = rf"{staff} is the (?P<cue>lead) on task {task}\.?"
        denial = rf"{staff} is not the (?P<cue>lead) on task {task}\.?"
        inverse = rf"Task {task} has {staff} as its (?P<cue>lead)\.?"
        reported = rf"{reporter} \(staff {reporter_id}\) reports that {direct}"
        correction = rf"Correction: {staff} (?P<cue>replaces) {old} \(staff {old_id}\) as lead on task {task}\.?"
        schedule = rf"The {event} \(job {event_id}\) is (?P<cue>scheduled for) {day}\.?"
        work = rf"{staff} (?P<state>{{verb}}) the {event} \(job {event_id}\) on the {target} {target_id} on {day}\.?"
        verbs = "completed", "will perform"
    else:
        staff = rf"{lead} \(personal {staff_id}\)"
        direct = rf"{staff} (?P<cue>lidera) la tarea {task}\.?"
        denial = rf"{staff} no (?P<cue>lidera) la tarea {task}\.?"
        inverse = rf"La tarea {task} tiene a {staff} como (?P<cue>líder)\.?"
        reported = rf"{reporter} \(personal {reporter_id}\) informa que {direct}"
        correction = rf"Corrección: {staff} (?P<cue>sustituye) a {old} \(personal {old_id}\) como líder de la tarea {task}\.?"
        schedule = rf"La {event} \(trabajo {event_id}\) está (?P<cue>prevista para) {day}\.?"
        work = rf"{staff} (?P<state>{{verb}}) la {event} \(trabajo {event_id}\) sobre el {target} {target_id} el {day}\.?"
        verbs = "completó", "realizará"

    def lead_rule(pattern, **fields):
        return FactRule(
            language=language, pattern=pattern, predicate="leads", subject_group="lead",
            object_group="task", time_rule="current", slot="task_lead", slot_anchor="object",
            subject_key_group="staff_id", object_key_group="task", anchor_group="cue", **fields,
        )

    return QualificationPack(
        facts=(
            lead_rule(direct), lead_rule(denial, polarity="negative"),
            lead_rule(reported, modality="reported", attribution_group="reporter", attribution_key_group="reporter_id"),
            lead_rule(correction, correction=True, replaced_group="old", replaced_key_group="old_id"),
            FactRule(
                language=language, pattern=inverse, predicate="has_lead", subject_group="task",
                object_group="lead", time_rule="current", slot="task_lead", slot_anchor="subject",
                subject_key_group="task", object_key_group="staff_id", anchor_group="cue",
            ),
            FactRule(
                language=language, pattern=schedule, predicate="scheduled_for", subject_group="event",
                object_group="day", time_rule="date_value", date_group="day", slot="schedule",
                subject_key_group="event_id", anchor_group="cue",
            ),
            FactRule(
                language=language, pattern=schedule, predicate="scheduled_occurrence", subject_group="event",
                object_group="day", time_rule="date_effective", date_group="day",
                subject_key_group="event_id", anchor_group="cue",
            ),
        ),
        actions=tuple(
            ActionRule(
                language=language, pattern=work.replace("{verb}", verb), state=state,
                action_group="event", performer_group="lead", target_group="target", date_group="day",
                state_group="state", action_key_group="event_id", performer_key_group="staff_id", target_key_group="target_id",
            )
            for verb, state in zip(verbs, ("completed", "planned"), strict=True)
        ),
    )


def message(note, text=None, *, source_id="note:new", actor="user:coordinator", origin=ORIGIN):
    text = note.lead if text is None else text
    return SourceMessage(
        source_id=source_id, revision="revision:0", digest=sha256(text.encode()).hexdigest(),
        text=text, observed_at=NOW, scope=SCOPE, language=note.language,
        actor_id=actor, source_class="staff", origin=origin,
    )


def evidence(evidence_id, *, source_id="note:prior", actor="user:desk", origin=PRIOR_ORIGIN, source_class="staff"):
    quote = "The service log recorded this observation."
    return EvidenceReference(
        evidence_id=evidence_id, scope=SCOPE, source_id=source_id, revision="revision:0",
        source_class=source_class, actor_id=actor, origin=origin,
        span=SourceSpan(start=0, end=len(quote), quote=quote),
    )


def ref(entity_id):
    return EntityReference(kind="canonical", entity_id=entity_id)


@dataclass
class ControlledTransport:
    responses: list
    named_span: str | None = None
    empty_analyzer: bool = False
    credentials: bool = True
    authorized: bool = True
    revoke_after: int | None = None
    permit_mismatch: str | None = None
    events: list = field(default_factory=list)

    def sdk(self, **request):
        assert request["api_key"] == "controlled-key" and request["max_retries"] == 0
        return SimpleNamespace(responses=SimpleNamespace(create=self.create))

    def create(self, **request):
        text = request["input"][-1]["content"][0]["text"]
        self.events.append(("sdk", text))
        output = self.responses.pop(0)
        if isinstance(output, dict):
            return SimpleNamespace(status="completed", model="controlled", output=[], output_text=json.dumps(output))
        if output == "malformed":
            return SimpleNamespace(status="completed", model="controlled", output=[], output_text="{\"bad\":true}")
        return SimpleNamespace(status=output)

    def processing_permitted(self, source):
        return self.authorized and source.scope == SCOPE

    def permit(self, source, model):
        self.events.append(("permit", source.source_id))
        if self.revoke_after is not None:
            requests = sum(event == "sdk" for event, _ in self.events)
            if requests >= self.revoke_after:
                return None
        return SourceEgressPermit(
            source_id=source.source_id, revision=source.revision,
            digest="0" * 64 if self.permit_mismatch == "digest" else source.digest,
            scope=source.scope, model="different-model" if self.permit_mismatch == "model" else model,
            expires_at=NOW + timedelta(minutes=1),
        )

    def analyze(self, text, language):
        self.events.append(("stanza", language))
        if self.empty_analyzer:
            return ()
        assert self.named_span is not None
        offset = text.index(self.named_span)
        end = offset + len(self.named_span)
        token = SyntaxToken(1, 0, "root", self.named_span, "PROPN", frozenset(), offset, end)
        return (SyntaxSentence((token,), (NamedSpan(offset, end, "PERSON"),)),)


def class_under_test(note, *responses, clock=lambda: NOW, **control_options):
    from memorii.core.semantic_ingestion.belief_entity_extractor import BeliefAwareEntityExtractor

    control = ControlledTransport(list(responses), named_span=note.person, **control_options)
    policy = BeliefPolicy(
        policy_id="calibration-trial",
        rules=tuple(
            EvidenceRule(scope=SCOPE, key=key, source_classes=("staff",), correction_actors=("user:coordinator",))
            for key in (
                "task_lead", "schedule", "scheduled_occurrence", "action_state", "performed_by", "work_target",
                "has_worked_on",
            )
        ),
    )
    extractor = BeliefAwareEntityExtractor(
        extractor=StanzaCandidateExtractor(control.analyze, fingerprints={k: v[1] for k, v in MANIFESTS.items()}),
        manifests=MANIFESTS, selection_digest=SELECTION,
        model="controlled", credential_resolver=lambda: "controlled-key" if control.credentials else None,
        sdk_factory=control.sdk, processing_is_authorized=control.processing_permitted,
        current_egress_permit=control.permit, qualification=rule_pack(note.language), policy=policy, clock=clock,
    )
    return extractor, control


class GraphFixture:
    def __init__(self, *, identities=None, propositions=None, reply_scope=SCOPE, reply_token="snapshot:73"):
        self.calls = []
        self.identities = identities
        self.propositions = propositions
        self.reply_scope = reply_scope
        self.reply_token = reply_token

    def open_snapshot(self, *, scope, as_of):
        assert scope == SCOPE and as_of == NOW
        self.calls.append(("open", scope))
        return GraphSnapshot(scope=scope, token="snapshot:73", expires_at=NOW + timedelta(minutes=1))

    def resolve_entities(self, *, snapshot, keys):
        assert snapshot.token == "snapshot:73"
        self.calls.append(("entities", keys))
        if self.identities is None:
            rows = []
            for key in keys:
                identity = {"E-28": STAFF, "E-17": OLD_STAFF, "E-52": REPORTER, "T-14": TASK, "K-8": EVENT, "K-3": ASSET}.get(key.distinguishing_key)
                match = () if identity is None else (identity_match(identity, key.distinguishing_key),)
                rows.append(IdentityCoverage(key=key, status="complete", matches=match))
        else:
            rows = [row for key in keys if (row := self.identities(key)) is not None]
        return IdentityRead(scope=snapshot.scope, token=snapshot.token, rows=tuple(rows))

    def read_propositions(self, *, snapshot, keys):
        assert snapshot.token == "snapshot:73"
        self.calls.append(("propositions", keys))
        if self.propositions is None:
            rows = [PropositionCoverage(key=key, status="complete") for key in keys]
        else:
            rows = [row for key in keys if (row := self.propositions(key)) is not None]
        return PropositionRead(scope=self.reply_scope, token=self.reply_token, rows=tuple(rows))


def identity_match(entity_id, external_key, *, known_type=None, formal_name=None):
    kind = "identifier" if formal_name is None else "alias"
    return IdentityMatch(
        entity_id=entity_id, scope=SCOPE, matched_identifier=external_key if formal_name is None else formal_name,
        match_kind=kind, verified=True, disambiguator=external_key if formal_name else None,
        identity_evidence=(evidence(f"identity:{entity_id}"),),
        existence=PriorAssessment(status="supported", evidence=(evidence(f"exists:{entity_id}"),)),
        types=() if known_type is None else (
            TypeBelief(label=known_type, assessment=PriorAssessment(
                status="supported", evidence=(evidence(f"type:{entity_id}"),),
            )),
        ),
    )
