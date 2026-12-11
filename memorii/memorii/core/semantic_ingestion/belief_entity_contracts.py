"""In-process contracts for the read-only belief-aware extractor."""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from hashlib import sha256
from typing import Annotated, Literal, Protocol, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationInfo,
    ValidatorFunctionWrapHandler,
    field_validator,
    model_validator,
)

from memorii.core.semantic_ingestion.luna_project_assertion_transport import ProjectAssertionDispatchOutcome

_Label = Annotated[str, Field(min_length=1)]
_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_SCALAR_DATE_ADAPTERS = {"date": TypeAdapter(date), "datetime": TypeAdapter(datetime)}
Polarity = Literal["positive", "negative"]
Modality = Literal["asserted", "believed", "reported", "quoted", "questioned", "instructed", "hypothetical"]
Basis = Literal["direct", "attributed", "inferred"]
BeliefStatus = Literal["supported", "disputed", "insufficient"]
CoverageStatus = Literal["complete", "incomplete", "unavailable"]
Outcome = Literal["unavailable", "source_only", "partial", "complete"]
SlotAnchor = Literal["subject", "object"]


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, revalidate_instances="always")


def _aware(value: datetime) -> bool:
    return value.utcoffset() is not None


class AttestedOrigin(_Contract):
    origin_id: _Label
    occurrence_id: _Label
    actor_id: _Label | None = None
    source_class: _Label | None = None


class SourceMessage(_Contract):
    source_id: _Label
    revision: _Label
    digest: _Digest
    text: str
    observed_at: datetime
    scope: _Label
    language: _Label | None = None
    timezone: _Label | None = None
    actor_id: _Label | None = None
    source_class: _Label | None = None
    origin: AttestedOrigin | None = None

    @model_validator(mode="after")
    def _observation_time(self) -> Self:
        if not _aware(self.observed_at):
            raise ValueError("observation time must include its offset")
        return self


class SourceReference(_Contract):
    source_id: _Label
    revision: _Label
    digest: _Digest
    scope: _Label
    observed_at: datetime
    language: _Label | None = None
    timezone: _Label | None = None
    actor_id: _Label | None = None
    origin: AttestedOrigin | None = None

    @classmethod
    def from_message(cls, message: SourceMessage) -> Self:
        return cls(source_id=message.source_id, revision=message.revision, digest=message.digest,
                   scope=message.scope, observed_at=message.observed_at, language=message.language,
                   timezone=message.timezone, actor_id=message.actor_id, origin=message.origin)


class SourceEgressPermit(_Contract):
    source_id: _Label
    revision: _Label
    digest: _Digest
    scope: _Label
    model: _Label
    expires_at: datetime

    def applies(self, message: SourceMessage, model: str, now: datetime) -> bool:
        return (self.source_id, self.revision, self.digest, self.scope, self.model) == (
            message.source_id, message.revision, message.digest, message.scope, model,
        ) and _aware(self.expires_at) and _aware(now) and now < self.expires_at


class SourceSpan(_Contract):
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    quote: _Label

    @model_validator(mode="after")
    def _coordinates(self) -> Self:
        if self.end - self.start != len(self.quote):
            raise ValueError("source coordinates must match code-point length")
        return self


class EffectiveInterval(_Contract):
    precision: Literal["unknown", "timestamp", "calendar_day"]
    start: datetime | date | None = None
    end: datetime | date | None = None

    @model_validator(mode="after")
    def _interval(self) -> Self:
        if self.precision == "unknown":
            if self.start is not None or self.end is not None:
                raise ValueError("unknown interval cannot carry temporal bounds")
        elif self.precision == "timestamp":
            if (not isinstance(self.start, datetime) or not _aware(self.start)
                    or self.end is not None and (not isinstance(self.end, datetime)
                                                or not _aware(self.end) or self.end <= self.start)):
                raise ValueError("timestamp interval requires ordered, offset-aware bounds")
        elif (type(self.start) is not date or type(self.end) is not date
              or self.end - self.start != timedelta(days=1)):
            raise ValueError("calendar-day interval must cover exactly one date")
        return self

    @classmethod
    def unknown(cls) -> Self:
        return cls(precision="unknown")

    @classmethod
    def current(cls, observed_at: datetime) -> Self:
        return cls(precision="timestamp", start=observed_at)

    @classmethod
    def calendar_day(cls, day: date) -> Self:
        return cls(precision="calendar_day", start=day, end=day + timedelta(days=1))

    def overlaps(self, other: EffectiveInterval) -> bool:
        return (self.precision == other.precision and self.start is not None and other.start is not None
                and (self.end is None or other.start < self.end)
                and (other.end is None or self.start < other.end))

    def includes_timestamp(self, instant: datetime) -> bool:
        return (isinstance(self.start, datetime) and self.start <= instant
                and (self.end is None or isinstance(self.end, datetime) and instant < self.end))


class EntityReference(_Contract):
    kind: Literal["canonical", "local"]
    entity_id: _Label


class CountedInteger(_Contract):
    amount: int = Field(ge=0)
    unit: _Label


class VersionedDatetime(_Contract):
    revision: int = Field(ge=1, le=999_999_999)
    value: datetime

    @field_validator("value", mode="wrap")
    @classmethod
    def _typed_datetime(cls, value: object, handler: ValidatorFunctionWrapHandler, info: ValidationInfo) -> datetime:
        if info.mode == "json" and isinstance(value, str):
            return _SCALAR_DATE_ADAPTERS["datetime"].validate_json(json.dumps(value), strict=True)
        return handler(value)

    @model_validator(mode="after")
    def _offset(self) -> Self:
        if not _aware(self.value):
            raise ValueError("a versioned time needs its offset")
        return self


class ScalarValue(_Contract):
    kind: Literal["date", "datetime", "label", "integer", "versioned_datetime"]
    value: date | datetime | _Label | CountedInteger | VersionedDatetime

    @field_validator("value", mode="wrap")
    @classmethod
    def _typed_scalar(cls, value: object, handler: ValidatorFunctionWrapHandler,
                      info: ValidationInfo) -> date | datetime | str | CountedInteger | VersionedDatetime:
        if (info.mode == "json" and isinstance(value, str)
                and (adapter := _SCALAR_DATE_ADAPTERS.get(info.data.get("kind"))) is not None):
            return adapter.validate_json(json.dumps(value), strict=True)
        return handler(value)

    @model_validator(mode="after")
    def _value_type(self) -> Self:
        if (self.kind == "date" and type(self.value) is not date
                or self.kind == "datetime" and (not isinstance(self.value, datetime) or not _aware(self.value))
                or self.kind == "label" and not isinstance(self.value, str)
                or self.kind == "integer" and not isinstance(self.value, CountedInteger)
                or self.kind == "versioned_datetime" and not isinstance(self.value, VersionedDatetime)):
            raise ValueError("scalar kind must match its value")
        return self


Endpoint = EntityReference | ScalarValue


class EvidenceReference(_Contract):
    evidence_id: _Label
    scope: _Label
    source_id: _Label
    revision: _Label
    digest: _Digest | None = None
    source_class: _Label | None = None
    actor_id: _Label | None = None
    origin: AttestedOrigin | None = None
    span: SourceSpan | None = None
    basis: Basis = "direct"
    stance: Literal["supporting", "opposing", "contextual"] = "supporting"


class PriorAssessment(_Contract):
    status: BeliefStatus
    evidence: tuple[EvidenceReference, ...] = ()


class TypeBelief(_Contract):
    label: _Label
    assessment: PriorAssessment


class GraphSnapshot(_Contract):
    scope: _Label
    token: _Label
    expires_at: datetime

    @model_validator(mode="after")
    def _expiry(self) -> Self:
        if not _aware(self.expires_at):
            raise ValueError("graph expiry must include its offset")
        return self


class EntityLookupKey(_Contract):
    name: _Label
    distinguishing_key: _Label | None = None
    proposed_type: _Label | None = None
    issuer_namespace: _Label | None = None


class IdentityMatch(_Contract):
    entity_id: _Label
    scope: _Label
    matched_identifier: _Label
    match_kind: Literal["identifier", "alias"]
    verified: bool
    disambiguator: _Label | None = None
    identity_evidence: tuple[EvidenceReference, ...] = ()
    existence: PriorAssessment | None = None
    types: tuple[TypeBelief, ...] = ()
    issuer_namespace: _Label | None = None


class IdentityCoverage(_Contract):
    key: EntityLookupKey
    status: CoverageStatus
    matches: tuple[IdentityMatch, ...] = ()


class IdentityRead(_Contract):
    scope: _Label
    token: _Label
    rows: tuple[IdentityCoverage, ...]


class PropositionKey(_Contract):
    anchor_id: _Label
    predicate: _Label | None = None
    slot: _Label | None = None
    value: Endpoint | None = None
    interval: EffectiveInterval = Field(default_factory=EffectiveInterval.unknown)

    @model_validator(mode="after")
    def _comparison(self) -> Self:
        if (self.predicate is None) == (self.slot is None) or self.slot is not None and self.value is not None:
            raise ValueError("comparison needs an exact predicate or a value-independent slot")
        if isinstance(self.value, EntityReference) and self.value.kind == "local":
            raise ValueError("prospective local values cannot appear in graph keys")
        return self


class PriorProposition(_Contract):
    proposition_id: _Label
    version_id: _Label
    scope: _Label
    subject_id: _Label
    predicate: _Label
    object: Endpoint
    polarity: Polarity
    interval: EffectiveInterval
    lifecycle: Literal["active", "superseded", "invalidated", "expired", "retracted"] = "active"
    status: BeliefStatus = "supported"
    evidence: tuple[EvidenceReference, ...] = ()
    slot: _Label | None = None
    slot_anchor_id: _Label | None = None
    slot_value: Endpoint | None = None
    modality: Modality = "asserted"
    lifecycle_start: datetime | None = None
    lifecycle_end: datetime | None = None

    @model_validator(mode="after")
    def _binding(self) -> Self:
        slot_fields = (self.slot, self.slot_anchor_id, self.slot_value)
        if any(field is not None for field in slot_fields) and any(field is None for field in slot_fields):
            raise ValueError("prior slot needs its qualified anchor and value")
        endpoints = (self.object, self.slot_value)
        if any(isinstance(item, EntityReference) and item.kind == "local" for item in endpoints):
            raise ValueError("prior propositions require canonical graph entities")
        if (self.lifecycle_start is not None and not _aware(self.lifecycle_start)
                or self.lifecycle_end is not None and not _aware(self.lifecycle_end)
                or self.lifecycle_start is not None and self.lifecycle_end is not None
                and self.lifecycle_end <= self.lifecycle_start):
            raise ValueError("prior proposition lifecycle requires valid offset-aware bounds")
        return self

    def applicable(self, at: datetime) -> bool:
        return (self.lifecycle == "active" and (self.lifecycle_start is None or self.lifecycle_start <= at)
                and (self.lifecycle_end is None or at < self.lifecycle_end))


class PropositionCoverage(_Contract):
    key: PropositionKey
    status: CoverageStatus
    propositions: tuple[PriorProposition, ...] = ()


class PropositionRead(_Contract):
    scope: _Label
    token: _Label
    rows: tuple[PropositionCoverage, ...]


class EntityBeliefReader(Protocol):
    def open_snapshot(self, *, scope: str, as_of: datetime) -> GraphSnapshot: ...

    def resolve_entities(self, *, snapshot: GraphSnapshot, keys: tuple[EntityLookupKey, ...]) -> IdentityRead: ...

    def read_propositions(self, *, snapshot: GraphSnapshot, keys: tuple[PropositionKey, ...]) -> PropositionRead: ...


class EvidenceRule(_Contract):
    scope: _Label
    key: _Label
    source_classes: tuple[_Label, ...]
    correction_actors: tuple[_Label, ...] = ()
    record_actors: tuple[_Label, ...] = ()

    def allows_record(self, evidence: EvidenceReference) -> bool:
        if not self.record_actors:
            return True
        origin = evidence.origin
        return bool(
            evidence.scope == self.scope and evidence.basis == "direct"
            and evidence.source_class in self.source_classes and evidence.actor_id in self.record_actors
            and origin is not None and origin.occurrence_id == evidence.source_id
            and origin.actor_id == evidence.actor_id and origin.source_class == evidence.source_class
        )


class ConversationProofIssuer(_Contract):
    """Caller-enrolled issuer for an independently verified conversation predicate."""

    scope: _Label
    predicate: _Label
    issuer_namespace: _Label
    source_classes: tuple[_Label, ...] = Field(min_length=1)
    actors: tuple[_Label, ...] = Field(min_length=1)


class OrganizationAffiliation(_Contract):
    """A trusted host roster record for a speaker's scoped organization."""

    scope: _Label
    actor_id: _Label
    issuer_namespace: _Label
    organization_id: _Label
    organization_name: _Label
    evidence: EvidenceReference
    known_at: datetime
    valid_from: datetime
    valid_until: datetime | None = None

    @model_validator(mode="after")
    def _enrollment(self) -> Self:
        if (not _aware(self.known_at) or not _aware(self.valid_from)
                or self.valid_until is not None
                and (not _aware(self.valid_until) or self.valid_until <= self.valid_from)):
            raise ValueError("organization affiliation requires an offset-aware effective window")
        if (self.evidence.scope != self.scope or self.evidence.digest is None
                or self.evidence.basis != "direct" or self.evidence.stance != "supporting"):
            raise ValueError("organization affiliation requires direct evidence in its own scope")
        return self

    def is_known_at(self, scope: str, at: datetime) -> bool:
        return (scope == self.scope and self.known_at <= at and self.valid_from <= at
                and (self.valid_until is None or at < self.valid_until))


class BeliefPolicy(_Contract):
    policy_id: _Label
    rules: tuple[EvidenceRule, ...]
    conversation_issuers: tuple[ConversationProofIssuer, ...] = ()
    organization_affiliations: tuple[OrganizationAffiliation, ...] = ()

    @model_validator(mode="after")
    def _rules(self) -> Self:
        if len({(item.scope, item.key) for item in self.rules}) != len(self.rules):
            raise ValueError("evidence rule is ambiguous in this scope")
        enrolled = [(item.scope, item.predicate, actor, source_class) for item in self.conversation_issuers
                    for actor in item.actors for source_class in item.source_classes]
        if len(set(enrolled)) != len(enrolled):
            raise ValueError("conversation proof issuer is ambiguous in this scope")
        return self

    def for_key(self, scope: str, key: str) -> EvidenceRule | None:
        return next((rule for rule in self.rules if (rule.scope, rule.key) == (scope, key)), None)


class FactRule(_Contract):
    language: _Label
    pattern: _Label
    predicate: _Label
    subject_group: _Label
    object_group: _Label
    polarity: Polarity = "positive"
    modality: Modality = "asserted"
    time_rule: Literal["unknown", "current", "date_value", "date_effective"] = "unknown"
    date_group: _Label | None = None
    slot: _Label | None = None
    slot_anchor: SlotAnchor = "subject"
    correction: bool = False
    replaced_group: _Label | None = None
    subject_key_group: _Label | None = None
    object_key_group: _Label | None = None
    replaced_key_group: _Label | None = None
    attribution_group: _Label | None = None
    attribution_key_group: _Label | None = None
    anchor_group: _Label | None = None
    date_value_is_current: bool = True

    @model_validator(mode="after")
    def _named_groups(self) -> Self:
        _validate_groups(self.pattern, self.subject_group, self.object_group, self.date_group,
                         self.replaced_group, self.subject_key_group, self.object_key_group,
                         self.replaced_key_group, self.attribution_group, self.attribution_key_group, self.anchor_group)
        if (self.time_rule in {"date_value", "date_effective"}) != (self.date_group is not None):
            raise ValueError("declared date roles require a named date capture")
        if self.correction != (self.replaced_group is not None):
            raise ValueError("correction rules require a named replacement target")
        if self.time_rule == "date_value" and self.slot_anchor == "object":
            raise ValueError("a typed date cannot anchor a comparison slot")
        return self


class ActionRule(_Contract):
    language: _Label
    pattern: _Label
    state: _Label
    action_group: _Label
    performer_group: _Label
    target_group: _Label
    performer_role: _Label = "performer"
    target_role: _Label = "work_target"
    date_group: _Label | None = None
    performer_key_group: _Label | None = None
    target_key_group: _Label | None = None
    action_key_group: _Label | None = None
    state_group: _Label | None = None

    @model_validator(mode="after")
    def _named_groups(self) -> Self:
        _validate_groups(self.pattern, self.action_group, self.performer_group, self.target_group,
                         self.date_group, self.performer_key_group, self.target_key_group,
                         self.action_key_group, self.state_group)
        if self.performer_role == self.target_role:
            raise ValueError("action role names must distinguish actor and target")
        return self


def _validate_groups(pattern: str, *groups: str | None) -> None:
    try:
        group_names = re.compile(pattern).groupindex
    except re.error as error:
        raise ValueError("invalid source qualification pattern") from error
    if any(group is not None and group not in group_names for group in groups):
        raise ValueError("source rule references a named group absent from its pattern")


class AttestedRecordRule(_Contract):
    """An independently enrolled whole-document form with two stable endpoint keys."""

    language: _Label
    source_class: _Label
    pattern: _Label
    predicate: _Label
    subject_group: _Label
    object_group: _Label
    subject_type: _Label
    object_type: _Label

    @model_validator(mode="after")
    def _named_groups(self) -> Self:
        _validate_groups(self.pattern, self.subject_group, self.object_group)
        if self.subject_group == self.object_group:
            raise ValueError("an attested record requires two distinct endpoint groups")
        return self


class ConversationFactRule(_Contract):
    """A source-authorized, whole-statement form with an explicit subject key."""

    language: Literal["en"]
    pattern: _Label
    predicate: _Label
    subject_group: _Label
    value_group: _Label
    subject_type: _Label
    value_kind: Literal["label", "delivery_datetime"] = "label"
    date_group: _Label | None = None

    @model_validator(mode="after")
    def _named_groups(self) -> Self:
        _validate_groups(self.pattern, self.subject_group, self.value_group, self.date_group)
        groups = (self.subject_group, self.value_group)
        if self.date_group is not None:
            groups += (self.date_group,)
        if len(groups) != len(set(groups)):
            raise ValueError("conversation fact captures must be distinct")
        if (self.value_kind == "delivery_datetime") != (self.date_group is not None):
            raise ValueError("delivery datetime requires independently captured date and time")
        return self


class ConversationLiteralForm(_Contract):
    surface: _Label
    normalized: _Label


class ConversationProofForm(_Contract):
    """Declare exact surface forms independently of caller issuer authority."""

    language: _Label
    kind: Literal["attribute", "measurement", "denial"]
    predicate: _Label
    subject_type: _Label
    cue_tokens: tuple[_Label, ...] = Field(min_length=1)
    values: tuple[ConversationLiteralForm, ...] = ()
    units: tuple[ConversationLiteralForm, ...] = ()
    negator: _Label | None = None

    @model_validator(mode="after")
    def _form(self) -> Self:
        if (bool(self.values) == bool(self.units) or self.kind == "attribute" and not self.values
                or self.kind == "measurement" and not self.units):
            raise ValueError("a conversation form needs one compatible value contract")
        if (self.kind == "denial") != (self.negator is not None):
            raise ValueError("an explicit scoped negator is required for a denial")
        if any(not token.isalpha() for token in self.cue_tokens) or self.negator is not None and (
            not self.negator.isalpha()
            or sum(token.casefold() == self.negator.casefold() for token in self.cue_tokens) != 1
        ):
            raise ValueError("a conversation cue requires exact words and one declared negator")
        literals = self.values or self.units
        if (len({item.surface.casefold() for item in literals}) != len(literals)
                or any(not all(word.isalpha() for word in item.surface.split(" ")) for item in literals)):
            raise ValueError("conversation literals must be distinct, exact word sequences")
        return self


class ConversationNumberWord(_Contract):
    surface: _Label
    amount: int = Field(ge=0, le=999_999_999)


class OrganizationCountMeasure(_Contract):
    predicate: _Label
    noun_phrase: _Label
    unit: _Label
    seasonal_tail: _Label | None = None


class OrganizationCountForm(_Contract):
    """A closed first-person plural measurement construction for one locale."""

    language: _Label
    subject: _Label
    cue: _Label
    conjunction: _Label
    number_words: tuple[ConversationNumberWord, ...] = ()
    measures: tuple[OrganizationCountMeasure, ...] = Field(min_length=1)
    excluded_context: tuple[_Label, ...] = ()

    @model_validator(mode="after")
    def _surface(self) -> Self:
        quantities = [word.surface.casefold() for word in self.number_words]
        nouns = [measure.noun_phrase.casefold() for measure in self.measures]
        markers = [self.subject, self.cue, self.conjunction, *quantities]
        tails = [measure.seasonal_tail for measure in self.measures if measure.seasonal_tail]
        phrases = (*nouns, *tails, *self.excluded_context)
        if (len(quantities) != len(set(quantities)) or len(nouns) != len(set(nouns))
                or len({measure.predicate for measure in self.measures}) != len(self.measures)
                or any(not word.isalpha() for word in markers)
                or any(not all(part.isalpha() for word in phrase.split(" ") for part in word.split("-"))
                       for phrase in phrases)):
            raise ValueError("organization counts require distinct, declared lexical roles")
        return self


class ConversationProofProfile(_Contract):
    version: Literal["conversation-proof-v1"] = "conversation-proof-v1"
    forms: tuple[ConversationProofForm, ...] = ()
    organization_counts: tuple[OrganizationCountForm, ...] = ()

    @model_validator(mode="after")
    def _forms(self) -> Self:
        organization_cues = {(form.language, form.subject.casefold(), form.cue.casefold())
                             for form in self.organization_counts}
        if (not (self.forms or self.organization_counts) or len(organization_cues) != len(self.organization_counts)
                or {form.predicate for form in self.forms} & {
                    measure.predicate for form in self.organization_counts for measure in form.measures
                }):
            raise ValueError("conversation profile needs unambiguous proof forms")
        surfaces = [(form.language, tuple(word.casefold() for word in form.cue_tokens), bool(form.units),
                     value.surface.casefold()) for form in self.forms for value in (form.values or form.units)]
        if len(set(surfaces)) != len(surfaces):
            raise ValueError("an exact conversation form may have only one meaning")
        negators = {(form.language, form.negator.casefold()) for form in self.forms if form.negator is not None}
        if any((form.language, token.casefold()) in negators for form in self.forms if form.kind != "denial"
               for token in form.cue_tokens):
            raise ValueError("an affirmative cue cannot contain a declared negator")
        return self

    def digest(self) -> str:
        return sha256(self.model_dump_json().encode("utf-8")).hexdigest()


class VersionedSlotRule(_Contract):
    """Declare exact, enrolled record roles for a subject-anchored time slot."""

    language: _Label
    source_class: _Label
    pattern: _Label
    predicate: _Label
    slot: _Label
    subject_type: _Label
    subject_group: _Label
    revision_group: _Label
    date_group: _Label
    value_group: _Label
    previous_revision_group: _Label | None = None
    previous_value_group: _Label | None = None
    previous_date_group: _Label | None = None

    @model_validator(mode="after")
    def _fields(self) -> Self:
        groups = (self.subject_group, self.revision_group, self.date_group, self.value_group,
                  self.previous_revision_group, self.previous_value_group, self.previous_date_group)
        _validate_groups(self.pattern, *groups)
        spans = tuple(group for group in groups if group is not None)
        if (len(set(spans)) != len(spans)
                or (self.previous_revision_group is None) != (self.previous_value_group is None)
                or self.previous_date_group is not None and self.previous_revision_group is None):
            raise ValueError("a versioned slot needs distinct roles and a complete predecessor")
        return self


class QualificationPack(_Contract):
    facts: tuple[FactRule, ...] = ()
    actions: tuple[ActionRule, ...] = ()
    records: tuple[AttestedRecordRule, ...] = ()
    conversation: tuple[ConversationFactRule, ...] = ()
    conversation_proof: ConversationProofProfile | None = None
    versioned_slots: tuple[VersionedSlotRule, ...] = ()

    @model_validator(mode="after")
    def _slot_ownership(self) -> Self:
        slots: dict[str, str] = {}
        predicates: dict[str, str] = {}
        for rule in self.versioned_slots:
            if (slots.setdefault(rule.slot, rule.predicate) != rule.predicate
                    or predicates.setdefault(rule.predicate, rule.slot) != rule.slot):
                raise ValueError("a versioned slot needs exactly one predicate")
        if any(rule.slot in slots or rule.predicate in predicates for rule in self.facts):
            raise ValueError("versioned slots cannot share another rule's slot or predicate")
        return self


class UnresolvedItem(_Contract):
    member_id: _Label | None = None
    span: SourceSpan | None = None
    reason: _Label
    candidates: tuple[EntityReference, ...] = ()


class ProviderDispatchBounds(_Contract):
    lower: int = Field(ge=0)
    upper: int = Field(ge=0)


class DispatchDiagnostic(_Contract):
    ordinal: int = Field(gt=0)
    outcome: ProjectAssertionDispatchOutcome
    dispatched: bool


class MemberDiagnostic(_Contract):
    member_id: _Label
    stage: Literal["transport", "binding", "qualification"]
    disposition: Literal["qualified", "unverified", "rejected"]
    reason: _Label


class SourceDiagnostics(_Contract):
    origin: Literal["luna", "stanza", "source_only"] | None = None
    reason: _Label | None = None
    dispatches: tuple[DispatchDiagnostic, ...] = ()
    members: tuple[MemberDiagnostic, ...] = ()
    fallback_attempted: bool = False
    local_proof_analysis: Literal["available", "unavailable"] | None = None


class SourceEntity(_Contract):
    member_id: _Label
    span: SourceSpan
    proposed_type: _Label | None = None
    distinguishing_key: _Label | None = None
    literal: ScalarValue | None = None
    issuer_namespace: _Label | None = None


class ConversationProof(_Contract):
    """The trusted source stage's exact witness for one qualified effect."""

    envelope_digest: _Digest
    profile_digest: _Digest
    selection_digest: _Digest
    analyzer_fingerprint: _Digest
    predicate: _Label
    issuer_namespace: _Label
    identifier: _Label
    assertion: SourceSpan
    subject: SourceSpan
    cue: SourceSpan
    value: SourceSpan
    unit: SourceSpan | None = None
    negator: SourceSpan | None = None
    normalized: ScalarValue
    polarity: Polarity
    interval: EffectiveInterval
    affiliation: OrganizationAffiliation | None = None


class VersionedSlotProof(_Contract):
    """Exact declaration and source spans to recheck before updating a slot."""

    envelope_digest: _Digest
    rule_digest: _Digest
    selection_digest: _Digest
    issuer_namespace: _Label
    revision: SourceSpan
    date: SourceSpan
    value: SourceSpan
    previous_revision: SourceSpan | None = None
    previous_date: SourceSpan | None = None
    previous_value: SourceSpan | None = None
    predecessor: VersionedDatetime | None = None


class SourceRelationship(_Contract):
    member_id: _Label
    span: SourceSpan
    subject_member_id: _Label
    predicate: _Label
    object: _Label | ScalarValue
    qualifiers: tuple[SourceSpan, ...] = ()
    interval: EffectiveInterval = Field(default_factory=EffectiveInterval.unknown)
    polarity: Polarity = "positive"
    modality: Modality = "asserted"
    basis: Basis = "direct"
    qualification: Literal["qualified", "unverified", "rejected"]
    reason: _Label
    slot: _Label | None = None
    slot_anchor: SlotAnchor = "subject"
    corrects_member_id: _Label | None = None
    correction: bool = False
    withdrawal: bool = False
    attributed_to_member_id: _Label | None = None
    occurrence: _Label | None = None
    conversation_proof: ConversationProof | None = None
    versioned_slot_proof: VersionedSlotProof | None = None


class SourceStage(_Contract):
    message: SourceMessage
    entities: tuple[SourceEntity, ...] = ()
    relationships: tuple[SourceRelationship, ...] = ()
    unresolved: tuple[UnresolvedItem, ...] = ()
    outcome: Outcome
    source_diagnostics: SourceDiagnostics
    provider_dispatch_bounds: ProviderDispatchBounds


class ReadContext(_Contract):
    scope: _Label
    status: CoverageStatus
    snapshot: GraphSnapshot | None = None
    reason: _Label | None = None


class EntityProposal(_Contract):
    member_id: _Label
    span: SourceSpan
    proposed_type: _Label | None
    reference: EntityReference | None
    identity: Literal["linked", "new_referent", "unresolved"]
    existence: PriorAssessment
    type_assessment: PriorAssessment
    identity_evidence: tuple[EvidenceReference, ...] = ()
    evidence: tuple[EvidenceReference, ...] = ()
    disposition: Literal["link", "create", "unresolved"]
    literal: ScalarValue | None = None
    issuer_namespace: _Label | None = None


class ResolvedRelationship(_Contract):
    source: SourceRelationship
    subject: EntityReference
    object: Endpoint
    comparison_key: PropositionKey | None = None
    comparison_status: CoverageStatus
    prior: tuple[PriorProposition, ...] = ()
    comparison_reason: _Label | None = None
    endpoints_qualified: bool = False
    corrects: Endpoint | None = None
    attributed_to: EntityReference | None = None
    attribution_span: SourceSpan | None = None


class ResolvedStage(_Contract):
    source: SourceStage
    read_context: ReadContext
    entities: tuple[EntityProposal, ...] = ()
    relationships: tuple[ResolvedRelationship, ...] = ()
    unresolved: tuple[UnresolvedItem, ...] = ()
    inference_premises: tuple[PropositionCoverage, ...] = ()


class BeliefAssessment(_Contract):
    prior_status: BeliefStatus | None = None
    projected_status: BeliefStatus
    supporting: tuple[EvidenceReference, ...] = ()
    opposing: tuple[EvidenceReference, ...] = ()
    contextual: tuple[EvidenceReference, ...] = ()
    independent_support: int = Field(default=0, ge=0)
    independent_oppose: int = Field(default=0, ge=0)
    reason: _Label | None = None


class PropositionVersion(_Contract):
    proposition_id: _Label
    version_id: _Label


class InferenceCitation(_Contract):
    rule: Literal["completed_occurrence_work_target"] = "completed_occurrence_work_target"
    premise_ids: tuple[_Label, _Label, _Label]
    evidence: tuple[EvidenceReference, ...]


class RelationshipProposal(_Contract):
    member_id: _Label
    span: SourceSpan
    subject: EntityReference
    predicate: _Label
    object: Endpoint
    qualifiers: tuple[SourceSpan, ...]
    interval: EffectiveInterval
    polarity: Polarity
    modality: Modality
    basis: Basis
    qualification: Literal["qualified", "unverified", "rejected"]
    evidence: tuple[EvidenceReference, ...]
    assessment: BeliefAssessment
    disposition: Literal["add", "attach_evidence", "correct", "review"]
    compared: tuple[PropositionVersion, ...] = ()
    attachment_target: PropositionVersion | None = None
    correction_target: PropositionVersion | None = None
    inference: InferenceCitation | None = None
    attributed_to: EntityReference | None = None
    attribution_span: SourceSpan | None = None
    conversation_proof: ConversationProof | None = None
    versioned_slot_proof: VersionedSlotProof | None = None

    @model_validator(mode="after")
    def _attachment_binding(self) -> Self:
        if (self.disposition == "attach_evidence") != (self.attachment_target is not None):
            raise ValueError("attachment disposition requires exactly one versioned target")
        if self.attachment_target is not None and self.attachment_target not in self.compared:
            raise ValueError("attachment target must be among compared versions")
        return self


class ExtractionResult(_Contract):
    source: SourceReference
    read_context: ReadContext
    extractor_policy: _Label
    entities: tuple[EntityProposal, ...] = ()
    relationships: tuple[RelationshipProposal, ...] = ()
    unresolved: tuple[UnresolvedItem, ...] = ()
    outcome: Outcome
    source_diagnostics: SourceDiagnostics
    provider_dispatch_bounds: ProviderDispatchBounds
