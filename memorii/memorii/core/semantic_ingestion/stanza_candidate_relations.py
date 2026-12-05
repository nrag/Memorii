"""Unverified relational-noun candidates from native Stanza syntax and curated hints."""
from __future__ import annotations

import json
import re
from dataclasses import replace
from functools import lru_cache
from importlib.resources import files
from typing import Literal

from memorii.core.memory_evolution.stanza_native_syntax import SyntaxSentence
from memorii.core.semantic_ingestion.relational_noun_candidates import (
    DependencyStep,
    RelationalNounCandidate,
    RelationalNounPattern,
    relational_noun_candidates,
)


def _step(direction: Literal["up", "down"], relation: str) -> DependencyStep:
    return DependencyStep(direction, frozenset({relation}))


# Universal dependency paths for a nominal predicate with two explicit roles.
_PATTERNS = tuple(RelationalNounPattern(
    predicate_upos=frozenset({"NOUN", "ADJ"}), subject_path=subject, object_path=obj,
    assertion_path=assertion, assertion_upos=frozenset({"AUX"}),
    name_component_upos=frozenset({"PROPN"}), type_head_upos=frozenset({"NOUN"}),
) for subject, obj, assertion in (
    ((_step("down", "nmod"),), (_step("up", "nsubj"),),
     (_step("up", "nsubj"), _step("down", "cop"))),
    ((_step("down", "nmod"),), (_step("up", "nsubj"),), (_step("down", "cop"),)),
    ((_step("down", "nmod"),), (_step("down", "nsubj"),), (_step("down", "cop"),)),
    ((_step("down", "obl"),), (_step("down", "nsubj"),), (_step("down", "cop"),)),
))


@lru_cache(maxsize=1)
def _hints() -> dict:
    raw = files("memorii.core.semantic_ingestion").joinpath("resources/stanza_candidate_lexemes.v1.json")
    data = json.loads(raw.read_text("utf-8"))
    if data.get("schema_id") != "memorii.stanza-candidate-lexemes.v1":
        raise ValueError("Stanza candidate vocabulary has an unknown version")
    return data


def suggest_ner_type(raw_label: str) -> str | None:
    """Keep unfamiliar model labels unchanged; known mappings remain suggestions."""
    return _hints()["raw_tag_suggestions"].get(raw_label, raw_label) or None


def _has_single_quoted_span(text: str) -> bool:
    """Recognize paired quotes without treating word-internal apostrophes as quotes."""
    if "‘" in text and "’" in text[text.index("‘") + 1:]:
        return True
    opened = False
    for index, char in enumerate(text):
        if char != "'":
            continue
        previous = text[index - 1] if index else ""
        following = text[index + 1] if index + 1 < len(text) else ""
        if previous and following and (previous.isalnum() or previous == "_") \
                and (following.isalnum() or following == "_"):
            continue
        if not opened and (not previous or not (previous.isalnum() or previous == "_")) and following:
            opened = True
        elif opened and (not following or not (following.isalnum() or following == "_")):
            return True
    return False


def affirmative_scope(*, text: str, language: str, sentence: SyntaxSentence,
                      uncommitted: frozenset[str] = frozenset()) -> SyntaxSentence | None:
    """Retain an affirmative root before a separately negated suffix clause.

    Other modality or ambiguous topology still withholds the whole sentence.
    The returned view keeps original tokens and offsets; callers retain the
    complete Stanza sentence separately as evidence.
    """
    tokens = sentence.tokens
    if not tokens:
        return None
    hints = _hints()["scope_hints"]
    surface = tuple(text[token.start:token.end].casefold() for token in tokens)
    start, end = min(token.start for token in tokens), max(token.end for token in tokens)
    if _has_single_quoted_span(text[start:end]) or any(token.lemma in uncommitted or "Mood=Cnd" in token.features
           or any(char in text[token.start:token.end] for char in '?¿"“”«»') for token in tokens):
        return None
    for kind in ("conditionality", "uncertainty", "attribution"):
        phrases = [tuple(value.casefold().split()) for value in hints.get(kind, {}).get(language, ())]
        if any(surface[index:index + len(phrase)] == phrase for phrase in phrases if phrase
               for index in range(len(surface))):
            return None
        if any(token.lemma.casefold() in {phrase[0] for phrase in phrases if len(phrase) == 1}
               for token in tokens):
            return None
    negative_phrases = [tuple(value.casefold().split())
                        for value in hints.get("negation", {}).get(language, ())]
    negative_words = {phrase[0] for phrase in negative_phrases if len(phrase) == 1}
    negatives = [token for token in tokens if token.lemma.casefold() in negative_words
                 or text[token.start:token.end].casefold() in negative_words
                 or "Polarity=Neg" in token.features]
    if not negatives:
        if any(surface[index:index + len(phrase)] == phrase for phrase in negative_phrases if phrase
               for index in range(len(surface))):
            return None
        return sentence
    by_id = {token.id: token for token in tokens}
    roots = [token for token in tokens if token.head == 0]
    if len(roots) != 1 or len(by_id) != len(tokens):
        return None
    root = roots[0]
    negative_heads: set[int] = set()
    for negative in negatives:
        current = negative
        visited: set[int] = set()
        while current.id not in visited:
            visited.add(current.id)
            if current.relation == "conj":
                if current.head != root.id or current.upos not in {"VERB", "NOUN", "ADJ"}:
                    return None
                negative_heads.add(current.id)
                break
            if current.head not in by_id:
                return None
            current = by_id[current.head]
        else:
            return None
    removed = set(negative_heads)
    queue = list(negative_heads)
    while queue:
        parent = queue.pop()
        children = {token.id for token in tokens if token.head == parent and token.id not in removed}
        removed.update(children)
        queue.extend(children)
    boundary = min(token.start for token in tokens if token.id in removed)
    if any(token.start >= boundary and token.id not in removed and token.upos != "PUNCT" for token in tokens):
        return None
    retained = tuple(token for token in tokens if token.id not in removed and token.end <= boundary)
    if not retained or root.id not in {token.id for token in retained}:
        return None
    start, end = min(token.start for token in retained), max(token.end for token in retained)
    names = tuple(name for name in sentence.names if start <= name.start < name.end <= end)
    return SyntaxSentence(retained, names)


def _entity_hint(hint: str | None, language: str) -> str | None:
    if not hint:
        return None
    matches = {entry["source_id"].casefold() for entry in _hints()["entity_types"]
               if hint.casefold() in (term.casefold() for term in entry["candidate_lexemes"].get(language, []))}
    return next(iter(matches)) if len(matches) == 1 else None


def _native_hint(sentence: SyntaxSentence, span: tuple[int, int]) -> str | None:
    labels = {name.label for name in sentence.names if name.start <= span[0] < span[1] <= name.end and name.label}
    return suggest_ner_type(next(iter(labels))) if len(labels) == 1 else None


def candidates(*, text: str, language: str, sentence: SyntaxSentence) -> tuple[tuple[RelationalNounCandidate, str, str | None, str | None], ...]:
    """Propose open source labels, with only uniquely compatible curated aliases."""
    data = _hints()
    forbidden_phrases = [tuple(phrase.casefold().split())
                         for kind in ("negation", "conditionality", "uncertainty", "attribution")
                         for phrase in data["scope_hints"].get(kind, {}).get(language, [])]
    forbidden = {phrase[0] for phrase in forbidden_phrases if len(phrase) == 1}
    surface = tuple(text[token.start:token.end].casefold() for token in sentence.tokens)
    if any(surface[index:index + len(phrase)] == phrase
           for phrase in forbidden_phrases if phrase for index in range(len(surface))):
        return ()
    if any(token.lemma.casefold() in forbidden or token.features & {"Mood=Cnd", "Polarity=Neg"}
           or any(character in text[token.start:token.end] for character in '?¿"“”«»')
           for token in sentence.tokens):
        return ()
    result = []
    for item in relational_noun_candidates(text=text, sentence=sentence, patterns=_PATTERNS):
        if any(name.start <= item.predicate_span[0] < item.predicate_span[1] <= name.end
               for name in sentence.names):
            continue
        subject = _entity_hint(item.subject_type_hint, language) or _native_hint(sentence, item.subject_span)
        obj = _entity_hint(item.object_type_hint, language) or _native_hint(sentence, item.object_span)
        matches = []
        for row in data["relations"]:
            if item.predicate.casefold() not in {s.casefold() for s in row["candidate_lexemes"].get(language, [])}:
                continue
            left, right = row["direction"].split(" -> ", 1)
            if (subject and obj and re.search(r"\b" + re.escape(subject) + r"\b", left, re.IGNORECASE)
                    and re.search(r"\b" + re.escape(obj) + r"\b", right, re.IGNORECASE)):
                matches.append(row["source_id"])
        if len(matches) > 1:
            continue
        label = data["semantic_suggestions"].get(matches[0], item.predicate) if matches else item.predicate
        if not matches:
            # Source-literal role nouns describe the role holder with respect
            # to the scope. Canonical entries above may specify the reverse.
            item = replace(item, subject_span=item.object_span, object_span=item.subject_span,
                           subject_type_hint=item.object_type_hint, object_type_hint=item.subject_type_hint)
            subject, obj = obj, subject
        result.append((item, label, subject, obj))
    return tuple(result)
