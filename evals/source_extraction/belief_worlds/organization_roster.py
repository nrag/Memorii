"""Public eval roster enrollment and bilingual count declarations."""

from datetime import datetime
from hashlib import sha256
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ConversationNumberWord,
    ConversationProofIssuer,
    ConversationProofProfile,
    EvidenceReference,
    EvidenceRule,
    OrganizationAffiliation,
    OrganizationCountForm,
    OrganizationCountMeasure,
    SourceEvidenceForm,
    SourceStatementKind,
)


class _RosterEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    source_id: str
    revision: str
    scope: str
    actor_id: str
    issuer_namespace: str
    organization_id: str
    organization_name: str
    known_at: datetime
    valid_from: datetime


def load_roster_entry(path: Path) -> OrganizationAffiliation:
    raw = path.read_bytes()
    entry = _RosterEntry.model_validate_json(raw)
    return OrganizationAffiliation(
        scope=entry.scope, actor_id=entry.actor_id, issuer_namespace=entry.issuer_namespace,
        organization_id=entry.organization_id, organization_name=entry.organization_name,
        known_at=entry.known_at, valid_from=entry.valid_from,
        evidence=EvidenceReference(
            evidence_id=entry.source_id, scope=entry.scope, source_id=entry.source_id,
            revision=entry.revision, digest=sha256(raw).hexdigest(), source_class="public_organization_roster",
        ),
    )


def _number_words(words: str) -> tuple[ConversationNumberWord, ...]:
    return tuple(ConversationNumberWord(surface=word, amount=amount) for amount, word in enumerate(words.split()))


def roster_claim_forms(scope: str, actor_issuer_namespace: str) -> tuple[SourceEvidenceForm, ...]:
    """Bind first-person roles and literal credentials without enrolling an alias."""
    name = r"[A-Z][A-Za-z'-]{0,29}(?: [A-Z][A-Za-z'-]{0,29}){0,4}"
    tag = r"[A-Z][A-Z0-9]{0,15}(?:-[A-Z0-9]{1,16})+"
    handle = r"[A-Z][A-Za-z0-9-]{0,29}"
    radio = r"My staff badge is {badge} and I'm {handle} on the radio\."
    vendor_badge = r"(?:Yes, that's me, vendor badge|My vendor badge is) {badge}\."

    def group(value: str) -> str:
        return f"(?P<literal>{value})"

    def clause(value: str) -> str:
        return f"(?P<clause>{value})"

    def introduction(role: str) -> str:
        return rf"(?:I'm|I am) {name}, the {name} {role}\."

    def form(kind: SourceStatementKind, source_class: str, pattern: str) -> SourceEvidenceForm:
        return SourceEvidenceForm(scope=scope, language="en", source_classes=(source_class,),
                                  actor_issuer_namespace=actor_issuer_namespace, kind=kind,
                                  modality="asserted", pattern=pattern, match_scope="statement")

    return (
        form("roster_role", "staff", clause(introduction(group("loading lead")))),
        form("badge_claim", "staff", clause(radio.format(badge=group(tag), handle=handle))),
        form("radio_handle_claim", "staff", clause(radio.format(badge=tag, handle=group(handle)))),
        form("badge_claim", "staff", clause(rf"My staff badge is {group(tag)}\.")),
        form("radio_handle_claim", "staff", clause(rf"(?:I'm|I am) {group(handle)} on the radio\.")),
        form("badge_claim", "supplier", clause(vendor_badge.format(badge=group(tag)))),
        form("actor_distinction", "supplier", clause(rf"(?P<literal>{name}'s [A-Z][A-Za-z'-]{{0,29}}) is a different person\.")),
        form("roster_role", "supplier", clause(r"(?:Please send the (?P<literal>invoice questions) to me)\.")),
        form("roster_role", "supplier", clause(r"I handle (?P<literal>invoice questions)\.")),
    )


def staffing_claims(
    scope: str, actor: str, issuer_namespace: str,
) -> tuple[ConversationProofProfile, tuple[ConversationProofIssuer, ...], tuple[EvidenceRule, ...]]:
    year_round = "year_round_staff_count"
    seasonal = "seasonal_harvest_crew_count"
    profile = ConversationProofProfile(organization_counts=(
        OrganizationCountForm(
            language="en", subject="we", cue="have", conjunction="and",
            number_words=_number_words(
                "zero one two three four five six seven eight nine ten eleven twelve "
                "thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty",
            ),
            measures=(
                OrganizationCountMeasure(predicate=year_round, noun_phrase="year-round staff", unit="person"),
                OrganizationCountMeasure(predicate=seasonal, noun_phrase="seasonal crew", unit="person",
                                         seasonal_tail="coming in for harvest"),
            ),
            excluded_context=("example", "pretend", "pretending", "assuming", "suppose", "hypothetical",
                              "draft", "scenario", "quote", "quoted", "said", "reported", "rumor",
                              "fiction", "fictional", "simulation", "simulated", "test", "sample",
                              "demo", "exercise", "correction", "incorrect", "wrong", "retracted",
                              "speaking for", "on behalf of", "update on", "this is for", "only",
                              "solely", "exclusively"),
        ),
        OrganizationCountForm(
            language="es", subject="nosotros", cue="tenemos", conjunction="y",
            number_words=_number_words(
                "cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce "
                "trece catorce quince dieciséis diecisiete dieciocho diecinueve veinte",
            ),
            measures=(
                OrganizationCountMeasure(predicate=year_round, noun_phrase="empleados permanentes", unit="person"),
                OrganizationCountMeasure(predicate=seasonal, noun_phrase="temporeros", unit="person",
                                         seasonal_tail="para la cosecha"),
            ),
            excluded_context=("ejemplo", "supuesto", "supongamos", "imaginemos", "borrador", "simulación",
                              "hipótesis", "cita", "dijo", "rumor", "hipotético", "ficción", "prueba",
                              "muestra", "ejercicio", "demostración", "corrección", "incorrecta",
                              "incorrecto", "errónea", "erróneo", "retractación", "hablando por",
                              "en nombre de", "en nombre del", "en representación de", "en representación del",
                              "actualización sobre", "esto es para",
                              "únicamente", "solo", "solamente", "exclusivamente"),
        ),
    ))
    issuers = tuple(ConversationProofIssuer(
        scope=scope, predicate=predicate, issuer_namespace=issuer_namespace, actors=(actor,), source_classes=("staff",),
    ) for predicate in (year_round, seasonal))
    evidence = tuple(EvidenceRule(scope=scope, key=predicate, source_classes=("staff",), record_actors=(actor,))
                     for predicate in (year_round, seasonal))
    return profile, issuers, evidence
