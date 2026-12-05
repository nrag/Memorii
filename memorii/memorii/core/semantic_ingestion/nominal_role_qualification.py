"""Opt-in, source-bound nominal role qualification.

This module is not enrolled in any production profile or writer.  Evidence is
untrusted until an enrolled verifier independently replays it from pinned local
assets and retained, source-only analysis; model proposals cannot be verifiers.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, Protocol
from unicodedata import normalize

from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisLaneResultV3,
    BootstrapNormalizedProposalV3,
    BootstrapProposalFactV3,
    PreparedSource,
    SourceSpanReference,
)
from memorii.core.semantic_ingestion.source_literal_qualification import (
    _contains,
    _same_span,
    relation_direction_matches,
    source_relation_evidence,
)

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.model_prepared_source import (
        ModelPartialPreparedSourceV4,
        ModelPreparedSourceV3,
    )


@dataclass(frozen=True)
class NominalReading:
    """One lexical sense pair and its resource-derived grammatical role."""

    source_sense: str
    nominal_sense: str
    role: Literal["subject", "object", "verb", "unknown"]
    alternating: bool


@dataclass(frozen=True)
class SemanticArgumentEvidence:
    role: str
    span: SourceSpanReference


@dataclass(frozen=True)
class NominalRoleEvidence:
    """Retainable result; its fields are claims until independently replayed."""

    source_id: str
    source_digest: str
    preparation_fingerprint: str
    segment_id: str
    predicate_span: SourceSpanReference
    source_lemma: str
    nominal_label: str
    source_senses: tuple[str, ...]
    nominal_senses: tuple[str, ...]
    readings: tuple[NominalReading, ...]
    semantic_arguments: tuple[SemanticArgumentEvidence, ...]
    semantic_analyzer_fingerprint: str
    lexical_resource_fingerprints: tuple[str, ...]


class NominalEvidenceVerifier(Protocol):
    """Recompute evidence from enrolled source-only models and pinned resources.

    Verification must enumerate every applicable source and nominal sense,
    authenticate asset/model identities, and independently reproduce semantic
    role spans. A candidate's own assertion is never verification.
    """

    def verify(
        self, *, evidence: NominalRoleEvidence, source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
        proposal: BootstrapNormalizedProposalV3,
    ) -> bool: ...


@dataclass(frozen=True)
class NominalRoleEnrollment:
    """Host-selected verifier and the exact immutable assets it must replay."""

    verifier: NominalEvidenceVerifier
    semantic_analyzer_fingerprint: str
    lexical_resource_fingerprints: tuple[str, ...]


def qualifies_nominal_role_fact(
    *, fact: BootstrapProposalFactV3, proposal: BootstrapNormalizedProposalV3,
    lane_results: tuple[BootstrapAnalysisLaneResultV3, ...],
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4, evidence: NominalRoleEvidence,
    enrollment: NominalRoleEnrollment | None = None,
) -> bool:
    """Check a nominal relationship using independently replayable evidence.

    No verifier is enrolled by default. A positive result is a qualification
    result, not a persistence operation or a substitute for writer validation.
    """
    if (enrollment is None
            or evidence.semantic_analyzer_fingerprint != enrollment.semantic_analyzer_fingerprint
            or evidence.lexical_resource_fingerprints != enrollment.lexical_resource_fingerprints
            or not enrollment.verifier.verify(evidence=evidence, source=source, proposal=proposal)):
        return False
    if (
        (evidence.source_id, evidence.source_digest, evidence.preparation_fingerprint, evidence.segment_id)
        != (proposal.source_id, proposal.source_digest, proposal.preparation_fingerprint, proposal.segment_id)
        or not _same_span(evidence.predicate_span, fact.predicate_anchor.span)
        or normalize("NFC", evidence.nominal_label).casefold() != normalize("NFC", fact.predicate_id).casefold()
        or not evidence.semantic_analyzer_fingerprint
        or not evidence.lexical_resource_fingerprints
        or len(set(evidence.lexical_resource_fingerprints)) != len(evidence.lexical_resource_fingerprints)
        or any(len(value) != 64 or any(c not in "0123456789abcdef" for c in value)
               for value in evidence.lexical_resource_fingerprints)
    ):
        return False
    syntax = source_relation_evidence(fact=fact, proposal=proposal, lane_results=lane_results, source=source)
    lemma = normalize("NFC", evidence.source_lemma).casefold()
    if syntax is None or not lemma or syntax.predicate_lemmas != (lemma, lemma):
        return False
    if evidence.semantic_analyzer_fingerprint in {
        item.lane_payload.analyzer_fingerprint for item in lane_results if item.lane in {"stanza", "spacy"}
    }:
        return False
    subject_roles = {a.role for a in evidence.semantic_arguments
                     if a.role and _contains(syntax.grammatical_subject, a.span)}
    object_roles = {a.role for a in evidence.semantic_arguments
                    if a.role and _contains(syntax.grammatical_object, a.span)}
    if len(subject_roles) != 1 or len(object_roles) != 1 or subject_roles == object_roles:
        return False
    if (not evidence.source_senses or not evidence.nominal_senses
            or any(not item for item in (*evidence.source_senses, *evidence.nominal_senses))
            or len(set(evidence.source_senses)) != len(evidence.source_senses)
            or len(set(evidence.nominal_senses)) != len(evidence.nominal_senses)):
        return False
    expected = {(s, n) for s in evidence.source_senses for n in evidence.nominal_senses}
    actual = {(r.source_sense, r.nominal_sense) for r in evidence.readings}
    roles = {r.role for r in evidence.readings}
    if (actual != expected or len(evidence.readings) != len(expected)
            or len(roles) != 1 or any(r.alternating for r in evidence.readings)):
        return False
    role, = roles
    if role not in {"subject", "object"}:
        return False
    # Nominal target denotes the named role, so it is the edge object.
    return relation_direction_matches(syntax, reversed_roles=role == "subject")
