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
