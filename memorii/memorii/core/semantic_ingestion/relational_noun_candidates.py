"""Language-pack-defined dependency patterns for unverified relational nouns.

This module proposes generic source spans only; it neither qualifies scope nor
writes facts. Pattern data are selected by a language pack, not product labels.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Literal
from unicodedata import normalize

from memorii.core.memory_evolution.stanza_native_syntax import SyntaxSentence, SyntaxToken


@dataclass(frozen=True)
class DependencyStep:
    direction: Literal["up", "down"]
    relations: frozenset[str]

    def __post_init__(self) -> None:
        if self.direction not in {"up", "down"} or not self.relations or not all(self.relations):
            raise ValueError("dependency step must select a direction and nonempty relations")


@dataclass(frozen=True)
class RelationalNounPattern:
    predicate_upos: frozenset[str]
    subject_path: tuple[DependencyStep, ...]
    object_path: tuple[DependencyStep, ...]
    assertion_path: tuple[DependencyStep, ...]
    assertion_upos: frozenset[str]
    name_component_upos: frozenset[str] = frozenset()
    label_mode: Literal["head", "verb_marker", "verb_argument", "assertion"] = "head"
    type_head_upos: frozenset[str] = frozenset()
    label_end_path: tuple[DependencyStep, ...] = ()
    assertion_scope: Literal["sentence", "prefix_through_roles"] = "sentence"
    continuation_path: tuple[DependencyStep, ...] = ()
    continuation_relations: frozenset[str] = frozenset()
    boundary_relations: frozenset[str] = frozenset()
    boundary_lemmas: frozenset[str] = frozenset()
    continuation_extra_paths: tuple[tuple[DependencyStep, ...], ...] = ()
    following_subject_path: tuple[DependencyStep, ...] = ()
    following_marker_path: tuple[DependencyStep, ...] = ()
    following_marker_upos: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if (not self.predicate_upos or not self.subject_path or not self.object_path
                or not self.assertion_path or not self.assertion_upos
                or any(not pos for pos in self.predicate_upos | self.assertion_upos | self.name_component_upos
                       | self.type_head_upos)
                or self.label_mode not in {"head", "verb_marker", "verb_argument", "assertion"}
                or self.assertion_scope not in {"sentence", "prefix_through_roles"}
                or bool(self.boundary_relations) != bool(self.boundary_lemmas)
                or any(not item for item in self.boundary_relations)
                or any(not item for item in self.continuation_relations)
                or any(not item for item in self.following_marker_upos)
                or any(not path for path in self.continuation_extra_paths)
                or (self.continuation_extra_paths and not self.continuation_path)
                or bool(self.following_subject_path) != bool(self.following_marker_path)
                or bool(self.following_subject_path) != bool(self.following_marker_upos)
                or (self.following_subject_path and not self.continuation_path)
                or any(not item or normalize("NFC", item).casefold() != item for item in self.boundary_lemmas)
                or (self.assertion_scope == "sentence" and
                    (self.continuation_path or self.continuation_relations or self.boundary_relations
                     or self.boundary_lemmas or self.continuation_extra_paths or self.following_subject_path))
                or (self.label_mode == "verb_argument") != bool(self.label_end_path)):
            raise ValueError("relational noun patterns must specify all structural paths")


@dataclass(frozen=True)
class RelationalNounCandidate:
    predicate: str
    predicate_span: tuple[int, int]
    subject_span: tuple[int, int]
    object_span: tuple[int, int]
    assertion_span: tuple[int, int]
    # Hints are unverified source observations, never relation authority.
    subject_type_hint: str | None = field(default=None, compare=False)
    object_type_hint: str | None = field(default=None, compare=False)


def _follow(start: SyntaxToken, path: tuple[DependencyStep, ...], tokens: tuple[SyntaxToken, ...]) -> set[int]:
    current = {start.id}
    by_id = {token.id: token for token in tokens}
    for step in path:
        if step.direction == "down":
            current = {token.id for token in tokens if token.head in current and token.relation in step.relations}
        else:
            current = {by_id[token_id].head for token_id in current
                       if by_id[token_id].relation in step.relations and by_id[token_id].head in by_id}
    return current


def source_argument_name_span(
    *, text: str, sentence: SyntaxSentence, head: SyntaxToken, excluded: frozenset[int],
    name_upos: frozenset[str],
) -> tuple[int, int] | None:
    """Select one source-bound NER or pack-selected proper-name span in a subtree."""
    tokens = sentence.tokens
    subtree = {head.id}
    pending = [head.id]
    while pending:
        parent = pending.pop()
        for child in tokens:
            if child.head == parent and child.id not in excluded and child.id not in subtree:
                subtree.add(child.id)
                pending.append(child.id)
    matches = set()
    for item in sentence.names:
        covered = tuple(part for part in tokens if item.start <= part.start and part.end <= item.end)
        covered_ids = {part.id for part in covered}
        if (covered and covered[0].start == item.start and covered[-1].end == item.end
                and all(part.id in subtree for part in covered)
                and sum(part.head not in covered_ids for part in covered) == 1):
            matches.add((item.start, item.end))
    if len(matches) > 1:
        return None
    proper = sorted((part for part in tokens if part.id in subtree and part.upos in name_upos),
                    key=lambda part: part.start)
    if proper:
        if any(any(not char.isspace() for char in text[first.end:second.start])
               for first, second in zip(proper, proper[1:], strict=False)):
            return next(iter(matches)) if matches else None
        proper_span = (proper[0].start, proper[-1].end)
        if not matches or (proper_span[0] <= next(iter(matches))[0] and next(iter(matches))[1] <= proper_span[1]):
            return proper_span
    if matches:
        return next(iter(matches))
    return head.start, head.end


def relational_noun_candidates(
    *, text: str, sentence: SyntaxSentence, patterns: tuple[RelationalNounPattern, ...],
) -> tuple[RelationalNounCandidate, ...]:
    """Return only unambiguous source spans matching a configured syntax path."""
    tokens = sentence.tokens
    if not tokens or len({token.id for token in tokens}) != len(tokens):
        return ()
    if any(not 0 <= token.start < token.end <= len(text) for token in tokens):
        return ()
    by_id = {token.id: token for token in tokens}
    lexical = tuple(token for token in tokens if token.upos != "PUNCT")
    if not lexical:
        return ()
    sentence_span = (min(t.start for t in lexical), max(t.end for t in lexical))

    def endpoint(token: SyntaxToken, *, excluded: int, name_upos: frozenset[str]) -> tuple[int, int] | None:
        return source_argument_name_span(text=text, sentence=sentence, head=token,
                                         excluded=frozenset({excluded}), name_upos=name_upos)

    result: dict[RelationalNounCandidate, tuple[set[str], set[str]]] = {}
    for pattern in patterns:
        for predicate in tokens:
            if predicate.upos not in pattern.predicate_upos or not predicate.lemma.strip():
                continue
            subject_ids = _follow(predicate, pattern.subject_path, tokens)
            object_ids = _follow(predicate, pattern.object_path, tokens)
            assertion_ids = _follow(predicate, pattern.assertion_path, tokens)
            if (len(subject_ids) != 1 or len(object_ids) != 1 or len(assertion_ids) != 1
                    or by_id[next(iter(assertion_ids))].upos not in pattern.assertion_upos):
                continue
            subject = endpoint(by_id[next(iter(subject_ids))], excluded=predicate.id,
                               name_upos=pattern.name_component_upos)
            obj = endpoint(by_id[next(iter(object_ids))], excluded=predicate.id,
                           name_upos=pattern.name_component_upos)
            if subject is None or obj is None or subject == obj:
                continue
            predicate_span = (predicate.start, predicate.end)
            if pattern.label_mode == "assertion":
                assertion = by_id[next(iter(assertion_ids))]
                if assertion.upos != "VERB":
                    continue
                predicate_span = (assertion.start, assertion.end)
            if pattern.label_mode == "verb_marker":
                assertion = by_id[next(iter(assertion_ids))]
                if (assertion.upos != "VERB" or assertion.end > predicate.start
                        or not text[assertion.end:predicate.start].isspace()):
                    continue
                predicate_span = (assertion.start, predicate.end)
            if pattern.label_mode == "verb_argument":
                assertion = by_id[next(iter(assertion_ids))]
                label_ends = _follow(predicate, pattern.label_end_path, tokens)
                if assertion.upos != "VERB" or len(label_ends) != 1:
                    continue
                label_head = by_id[next(iter(label_ends))]
                if assertion.end > predicate.start or predicate.end > label_head.end:
                    continue
                subtree = {label_head.id}
                pending = [label_head.id]
                while pending:
                    head = pending.pop()
                    for child in tokens:
                        if child.head == head and child.id not in subtree:
                            subtree.add(child.id)
                            pending.append(child.id)
                inside = tuple(token for token in tokens if assertion.start <= token.start and token.end <= label_head.end)
                if (predicate.id not in subtree or assertion.id in subtree
                        or any(token.id not in subtree | {assertion.id} for token in inside)
                        or any(span[0] < label_head.end and assertion.start < span[1] for span in (subject, obj))):
                    continue
                predicate_span = (assertion.start, label_head.end)
            # This is a source-literal relation label. Independent analyzers
            # can assign different lemmas to the same inflected word.
            assertion_anchor = by_id[next(iter(assertion_ids))]
            assertion_span = (sentence_span if pattern.assertion_scope == "sentence" else
                              (sentence_span[0], max(predicate_span[1], subject[1], obj[1], assertion_anchor.end)))
            if assertion_span[1] < sentence_span[1]:
                # A shorter quote is safe only when every omitted word is a
                # separately selected following clause or its coordinator.
                following = _follow(predicate, pattern.continuation_path, tokens) if pattern.continuation_path else set()
                following = {item for item in following if by_id[item].start >= assertion_span[1]}
                if len(following) != 1 or not pattern.continuation_relations:
                    continue
                for path in pattern.continuation_extra_paths:
                    extra = _follow(predicate, path, tokens)
                    if (len(extra) != 1 or any(by_id[item].start < assertion_span[1]
                            or by_id[item].relation not in pattern.continuation_relations for item in extra)):
                        following.clear()
                        break
                    if following & extra:
                        following.clear()
                        break
                    following.update(extra)
                if not following:
                    continue
                descendants = set(following)
                pending = list(following)
                while pending:
                    parent = pending.pop()
                    children = {token.id for token in tokens if token.head == parent and token.id not in descendants}
                    descendants.update(children)
                    pending.extend(children)
                if any(token.start < assertion_span[1] or
                       (token.id not in following and token.relation not in pattern.continuation_relations)
                       for token in lexical if token.id in descendants):
                    continue
                permitted_heads = descendants | {predicate.id, assertion_anchor.id}
                if any(token.id not in descendants and not (
                        token.head in permitted_heads and token.relation in pattern.boundary_relations
                        and normalize("NFC", token.lemma).casefold() in pattern.boundary_lemmas)
                       for token in lexical if token.start >= assertion_span[1]):
                    continue
            candidate = RelationalNounCandidate(text[slice(*predicate_span)].casefold(), predicate_span,
                                                subject, obj, assertion_span)
            hints = result.setdefault(candidate, (set(), set()))
            for head, span, values in ((by_id[next(iter(subject_ids))], subject, hints[0]),
                                       (by_id[next(iter(object_ids))], obj, hints[1])):
                if head.upos in pattern.type_head_upos and (head.start, head.end) != span:
                    values.add(text[head.start:head.end].casefold())
    ordered = sorted(result, key=lambda c: (c.predicate_span, c.subject_span, c.object_span, c.predicate))
    return tuple(replace(candidate,
                         subject_type_hint=next(iter(result[candidate][0])) if len(result[candidate][0]) == 1 else None,
                         object_type_hint=next(iter(result[candidate][1])) if len(result[candidate][1]) == 1 else None)
                 for candidate in ordered)
