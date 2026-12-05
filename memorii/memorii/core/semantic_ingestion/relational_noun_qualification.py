"""Independent, source-bound checks for an enrolled relational-noun pattern.

This opt-in capability consumes retained *raw* complete parser analyses. It
is not wired to production graph publication. Incomplete literal-clause
analyses cannot stand in for the raw records.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import Literal
from unicodedata import category, name, normalize

from pydantic import Field

from memorii.core.memory_evolution.source_graph_parser import NamedSpan, SyntaxSentence, SyntaxToken
from memorii.core.semantic_ingestion.contracts import LinguisticAnalysis, _ContentAddressedContract
from memorii.core.semantic_ingestion.relational_noun_candidates import (
    RelationalNounCandidate,
    RelationalNounPattern,
    _follow,
    relational_noun_candidates,
)


class RawSourceAnalysisV1(_ContentAddressedContract):
    """Original source-only parser result, retained before clause interpretation."""
    schema_version: Literal[1]
    lane: Literal["stanza", "spacy"]
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    analysis: LinguisticAnalysis
    evidence_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.raw-source-analysis.v1"
    _digest_field = "evidence_digest"

    @classmethod
    def create(cls, **values: object) -> RawSourceAnalysisV1:
        return super().create(schema_version=1, **values)


@dataclass(frozen=True)
class RelationalScopePolicy:
    """Per-pack permitted syntax and negative/uncertain morphology."""
    allowed_dependencies: frozenset[str]
    forbidden_lemmas: frozenset[str]
    forbidden_features: frozenset[tuple[str, str]]
    terminal_punctuation: frozenset[str]

    def __post_init__(self) -> None:
        if (not self.allowed_dependencies or not self.forbidden_lemmas or not self.forbidden_features
                or any(not dep for dep in self.allowed_dependencies)
                or any(not lemma or normalize("NFC", lemma).casefold() != lemma for lemma in self.forbidden_lemmas)
                or any(not key or not value for key, value in self.forbidden_features)):
            raise ValueError("scope policy requires canonical dependency and negative-scope pack data")
        if any(not mark or any(char.isalnum() or char in "\"'`" or category(char) in {"Pi", "Pf"}
                               or "QUESTION MARK" in name(char, "") for char in mark)
               for mark in self.terminal_punctuation):
            raise ValueError("invalid terminal punctuation policy")


@dataclass(frozen=True)
class RelationalNounLanePolicy:
    analyzer_manifest_digest: str
    analyzer_fingerprint: str
    patterns: tuple[RelationalNounPattern, ...]
    scope: RelationalScopePolicy


@dataclass(frozen=True)
class RelationalNounSelection:
    selection_digest: str
    source_id: str
    source_digest: str
    preparation_fingerprint: str
    segment_id: str
    language_route_digest: str
    stanza: RelationalNounLanePolicy
    spacy: RelationalNounLanePolicy


def _candidate_set(
    *, raw: RawSourceAnalysisV1, text: str, selection: RelationalNounSelection,
    lane: Literal["stanza", "spacy"], policy: RelationalNounLanePolicy, segment_start: int, segment_end: int,
) -> tuple[RelationalNounCandidate, ...]:
    analysis = raw.analysis
    if (raw.lane != lane or raw.selection_digest != selection.selection_digest or analysis.status != "complete"
            or (analysis.source_id, analysis.source_digest, analysis.preparation_fingerprint, analysis.segment_id,
                analysis.segment_language_route_digest, analysis.analyzer_manifest_digest, analysis.analyzer_fingerprint)
            != (selection.source_id, selection.source_digest, selection.preparation_fingerprint, selection.segment_id,
                selection.language_route_digest, policy.analyzer_manifest_digest, policy.analyzer_fingerprint)):
        return ()
    tokens = analysis.tokens
    if not tokens or len({t.sentence_index for t in tokens}) != 1 or any(t.syntactic_word_index is None for t in tokens):
        return ()
    arcs = tuple(arc for arc in analysis.dependencies if not arc.enhanced)
    if (len(arcs) != len(tokens) or len({a.dependent_token_id for a in arcs}) != len(tokens)
            or sum(a.governor_token_id is None for a in arcs) != 1
            or any(a.relation not in policy.scope.allowed_dependencies for a in arcs)):
        return ()
    by_id = {token.token_id: index + 1 for index, token in enumerate(tokens)}
    arc_by_id = {arc.dependent_token_id: arc for arc in arcs}
    projection_digest = tokens[0].source_span.projection_digest
    text_digest = sha256(text.encode("utf-8")).hexdigest()
    for token in tokens:
        seen = set()
        cursor = token.token_id
        while cursor is not None:
            if cursor in seen or cursor not in arc_by_id:
                return ()
            seen.add(cursor)
            cursor = arc_by_id[cursor].governor_token_id
    converted = []
    previous_end = segment_start
    for token in tokens:
        span = token.source_span
        start, end = span.projection_span.start, span.projection_span.end
        if (not segment_start <= start < end <= segment_end or start < previous_end
                or any(not char.isspace() for char in text[previous_end:start])
                or text[start:end] != token.surface_text
                or sha256(token.surface_text.encode()).hexdigest() != span.projection_span.substring_digest
                or span.source_id != selection.source_id or span.projection_digest != projection_digest
                or span.projection_span.artifact.content_digest != text_digest
                or span.projection_span.artifact.unicode_scalar_length != len(text)
                or token.upos == "PUNCT" and token.surface_text not in policy.scope.terminal_punctuation):
            return ()
        previous_end = end
        arc = arc_by_id[token.token_id]
        head = 0 if arc.governor_token_id is None else by_id.get(arc.governor_token_id, 0)
        converted.append(SyntaxToken(by_id[token.token_id], head, arc.relation,
                                     token.lemma, token.upos, frozenset(), start, end))
    if any(not char.isspace() for char in text[previous_end:segment_end]):
        return ()
    names = tuple(NamedSpan(m.source_span.projection_span.start, m.source_span.projection_span.end,
                            m.entity_label or "") for m in analysis.mentions if m.kind == "named_entity")
    sentence = SyntaxSentence(tuple(converted), names)
    forbidden = {index + 1 for index, token in enumerate(tokens)
                 if normalize("NFC", token.lemma).casefold() in policy.scope.forbidden_lemmas
                 or any((feature.name, feature.value) in policy.scope.forbidden_features
                        for feature in token.morphological_features)}
    found: set[RelationalNounCandidate] = set()
    for pattern in policy.patterns:
        for candidate in relational_noun_candidates(text=text, sentence=sentence, patterns=(pattern,)):
            if not forbidden or _forbidden_only_in_following_clause(
                    candidate=candidate, pattern=pattern, tokens=sentence.tokens, forbidden=forbidden):
                found.add(candidate)
    return tuple(sorted(found, key=lambda item: (item.predicate_span, item.subject_span, item.object_span)))


def _forbidden_only_in_following_clause(*, candidate: RelationalNounCandidate, pattern: RelationalNounPattern,
    tokens: tuple[SyntaxToken, ...], forbidden: set[int],
) -> bool:
    """Require a separately selected later subject and marker in this lane."""
    if not pattern.following_subject_path or not pattern.following_marker_path:
        return False
    predicates = tuple(token for token in tokens
                       if (token.start, token.end) == candidate.predicate_span)
    if len(predicates) != 1:
        return False
    predicate = predicates[0]
    roots = _follow(predicate, pattern.continuation_path, tokens)
    if len(roots) != 1:
        return False
    for path in pattern.continuation_extra_paths:
        extra = _follow(predicate, path, tokens)
        if len(extra) != 1 or roots & extra:
            return False
        roots.update(extra)
    descendants = set(roots)
    pending = list(roots)
    while pending:
        parent = pending.pop()
        children = {token.id for token in tokens if token.head == parent and token.id not in descendants}
        descendants.update(children)
        pending.extend(children)
    by_id = {token.id: token for token in tokens}
    subjects = _follow(predicate, pattern.following_subject_path, tokens)
    markers = _follow(predicate, pattern.following_marker_path, tokens)
    if (len(subjects) != 1 or len(markers) != 1 or subjects & markers
            or not subjects | markers <= descendants
            or any(by_id[item].upos not in pattern.following_marker_upos for item in markers)):
        return False
    return (forbidden <= descendants
            and all(by_id[item].start >= candidate.assertion_span[1] for item in forbidden | subjects | markers))


def source_relational_noun_candidates(
    *, text: str, segment_start: int, segment_end: int,
    raw_lanes: tuple[RawSourceAnalysisV1, ...], selection: RelationalNounSelection,
) -> tuple[RelationalNounCandidate, ...]:
    """Return only matching candidates from both selected raw source lanes."""
    if (not 0 <= segment_start < segment_end <= len(text) or len(raw_lanes) != 2
            or selection.stanza.analyzer_fingerprint == selection.spacy.analyzer_fingerprint):
        return ()
    lanes = {lane.lane: lane for lane in raw_lanes}
    if set(lanes) != {"stanza", "spacy"}:
        return ()
    stanza = _candidate_set(raw=lanes["stanza"], text=text, selection=selection, lane="stanza",
                            policy=selection.stanza, segment_start=segment_start, segment_end=segment_end)
    spacy = set(_candidate_set(raw=lanes["spacy"], text=text, selection=selection, lane="spacy",
                               policy=selection.spacy, segment_start=segment_start, segment_end=segment_end))
    return tuple(candidate for candidate in stanza if candidate in spacy)


def qualifies_relational_noun_candidate(
    *, candidate: RelationalNounCandidate, text: str, segment_start: int, segment_end: int,
    raw_lanes: tuple[RawSourceAnalysisV1, ...], selection: RelationalNounSelection,
) -> bool:
    """Require two selected raw source analyses to agree on labels and spans."""
    return candidate in source_relational_noun_candidates(text=text, segment_start=segment_start,
        segment_end=segment_end, raw_lanes=raw_lanes, selection=selection)
