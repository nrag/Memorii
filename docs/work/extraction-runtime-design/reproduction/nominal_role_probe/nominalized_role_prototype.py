"""Candidate-only nominal-role experiment; never writes semantic memory.

The injected lexical and analyzer evidence must be built from source-only
resources. This prototype deliberately has no product predicate inventory,
language-specific phrase rules, or path to the production graph writer.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import Literal


@dataclass(frozen=True, order=True)
class Span:
    start: int
    end: int

    def contains(self, other: Span) -> bool:
        return self.start <= other.start and other.end <= self.end

    def extract(self, source: str) -> str:
        if not 0 <= self.start < self.end <= len(source):
            raise ValueError("span must address a nonempty part of the source")
        return source[self.start:self.end]


@dataclass(frozen=True)
class LexicalEntry:
    """One source-sense/nominal-role mapping, derived from selected assets."""

    language: str
    source_lemma: str
    source_sense: str
    nominal_label: str
    nominal_sense: str
    nominal_role: Literal["SUBJECT", "OBJECT", "VERB-NOM"]
    alternating_subject_object: bool
    resource_fingerprints: tuple[str, ...]

    def __post_init__(self) -> None:
        if not all((self.language, self.source_lemma, self.source_sense, self.nominal_label,
                    self.nominal_sense, self.resource_fingerprints)):
            raise ValueError("lexical entry is incomplete")
        if len(set(self.resource_fingerprints)) != len(self.resource_fingerprints):
            raise ValueError("lexical resource fingerprints must be distinct")
        if any(len(value) != 64 or any(char not in "0123456789abcdef" for char in value)
               for value in self.resource_fingerprints):
            raise ValueError("lexical resource fingerprints must be SHA-256 hex digests")


@dataclass(frozen=True)
class Lexicon:
    entries: tuple[LexicalEntry, ...]

    def __post_init__(self) -> None:
        if len(set(self.entries)) != len(self.entries):
            raise ValueError("duplicate lexical entries are ambiguous")


@dataclass(frozen=True)
class ParseEvidence:
    source_digest: str
    analyzer_fingerprint: str
    language: str
    predicate: Span
    lemma: str
    subject: Span
    object: Span
    voice: Literal["active", "passive", "unknown"]
    status: Literal["complete", "partial", "failed"]


@dataclass(frozen=True)
class ScopeEvidence:
    source_digest: str
    analyzer_fingerprint: str
    predicate: Span
    status: Literal["asserted", "negated", "reported", "hypothetical", "unknown"]


@dataclass(frozen=True)
class SenseEvidence:
    source_digest: str
    analyzer_fingerprint: str
    predicate: Span
    source_senses: tuple[str, ...]
    nominal_senses: tuple[str, ...]
    complete_alternatives: bool = False


@dataclass(frozen=True)
class SemanticArgument:
    role: str
    span: Span


@dataclass(frozen=True)
class SemanticRoles:
    source_digest: str
    analyzer_fingerprint: str
    predicate: Span
    arguments: tuple[SemanticArgument, ...]
    status: Literal["complete", "partial", "failed"]


@dataclass(frozen=True)
class RelationshipCandidate:
    label: str
    predicate: Span
    subject: Span
    object: Span


@dataclass(frozen=True)
class Decision:
    status: Literal["supported", "rejected", "unresolved"]
    reason: str
    resource_fingerprints: tuple[str, ...] = ()


def assess_nominalized_role(
    *, source: str, candidate: RelationshipCandidate, lexicon: Lexicon,
    parsers: tuple[ParseEvidence, ...], scopes: tuple[ScopeEvidence, ...],
    sense: SenseEvidence, semantic_roles: SemanticRoles,
) -> Decision:
    """Compare a proposed edge to independent evidence; not write authority.

    `supported` means only that the *supplied* evidence is internally
    consistent. It does not certify that a model's sense or scope is accurate.
    Missing, contradictory, alternating or multiply matched data abstains.
    """
    try:
        for span in (candidate.predicate, candidate.subject, candidate.object):
            span.extract(source)
    except ValueError:
        return Decision("rejected", "candidate_span_invalid")
    if not candidate.label.strip() or candidate.subject == candidate.object:
        return Decision("rejected", "candidate_shape_invalid")
    digest = sha256(source.encode("utf-8")).hexdigest()
    if len(parsers) != 2 or len({item.analyzer_fingerprint for item in parsers}) != 2:
        return Decision("unresolved", "two_independent_parsers_required")
    if any(item.source_digest != digest or item.predicate != candidate.predicate
           or item.status != "complete" or item.voice != "active" for item in parsers):
        return Decision("unresolved", "parser_evidence_unavailable")
    primary, corroborating = parsers
    if ((primary.language, primary.lemma.casefold(), primary.subject, primary.object)
            != (corroborating.language, corroborating.lemma.casefold(),
                corroborating.subject, corroborating.object)):
        return Decision("unresolved", "parsers_disagree")
    try:
        for item in parsers:
            for span in (item.predicate, item.subject, item.object):
                span.extract(source)
    except ValueError:
        return Decision("unresolved", "parser_span_invalid")
    if primary.subject == primary.object:
        return Decision("unresolved", "parser_roles_ambiguous")
    scope_by_analyzer = {item.analyzer_fingerprint: item for item in scopes}
    if (len(scopes) != 2 or len(scope_by_analyzer) != 2
            or set(scope_by_analyzer) != {item.analyzer_fingerprint for item in parsers}
            or any(item.source_digest != digest or item.predicate != candidate.predicate for item in scopes)):
        return Decision("unresolved", "scope_evidence_unavailable")
    if any(item.status != "asserted" for item in scopes):
        return Decision("unresolved", "scope_not_asserted")
    if (sense.source_digest != digest or sense.predicate != candidate.predicate
            or not sense.analyzer_fingerprint
            or sense.analyzer_fingerprint in {item.analyzer_fingerprint for item in parsers}
            or not sense.complete_alternatives or not sense.source_senses or not sense.nominal_senses
            or len(set(sense.source_senses)) != len(sense.source_senses)
            or len(set(sense.nominal_senses)) != len(sense.nominal_senses)):
        return Decision("unresolved", "sense_ambiguous")
    if (semantic_roles.source_digest != digest or semantic_roles.predicate != candidate.predicate
            or semantic_roles.status != "complete" or not semantic_roles.analyzer_fingerprint
            or semantic_roles.analyzer_fingerprint in {item.analyzer_fingerprint for item in parsers}):
        return Decision("unresolved", "semantic_roles_unavailable")
    try:
        for argument in semantic_roles.arguments:
            argument.span.extract(source)
    except ValueError:
        return Decision("unresolved", "semantic_role_span_invalid")
    subject_roles = {item.role for item in semantic_roles.arguments if primary.subject.contains(item.span) and item.role}
    object_roles = {item.role for item in semantic_roles.arguments if primary.object.contains(item.span) and item.role}
    if len(subject_roles) != 1 or len(object_roles) != 1 or subject_roles == object_roles:
        return Decision("unresolved", "semantic_roles_ambiguous")
    entries = tuple(item for item in lexicon.entries
                    if item.language == primary.language and item.source_lemma.casefold() == primary.lemma.casefold()
                    and item.source_sense in sense.source_senses
                    and item.nominal_sense in sense.nominal_senses
                    and item.nominal_label.casefold() == candidate.label.casefold())
    expected_pairs = {(source_sense, nominal_sense)
                      for source_sense in sense.source_senses for nominal_sense in sense.nominal_senses}
    if {(item.source_sense, item.nominal_sense) for item in entries} != expected_pairs:
        return Decision("unresolved", "lexical_evidence_unavailable_or_ambiguous")
    if (len({item.nominal_role for item in entries}) != 1
            or len({item.resource_fingerprints for item in entries}) != 1):
        return Decision("unresolved", "lexical_evidence_disagrees")
    role = entries[0].nominal_role
    if any(item.alternating_subject_object for item in entries) or role == "VERB-NOM":
        return Decision("unresolved", "nominal_role_ambiguous")
    nominal = primary.subject if role == "SUBJECT" else primary.object
    other = primary.object if role == "SUBJECT" else primary.subject
    if candidate.subject != other or candidate.object != nominal:
        return Decision("rejected", "relationship_roles_reversed_or_mismatched")
    return Decision("supported", "evidence_agrees", entries[0].resource_fingerprints)
