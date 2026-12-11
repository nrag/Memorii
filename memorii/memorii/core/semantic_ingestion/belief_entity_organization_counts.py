"""Bind closed first-person organization counts to asserted source clauses."""

from __future__ import annotations

import re
from typing import NamedTuple

from memorii.core.memory_evolution.stanza_native_syntax import SyntaxSentence, SyntaxToken
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    BeliefPolicy,
    OrganizationAffiliation,
    OrganizationCountForm,
    OrganizationCountMeasure,
    SourceMessage,
    SourceSpan,
)
from memorii.core.semantic_ingestion.stanza_candidate_relations import affirmative_scope
from memorii.core.semantic_ingestion.stanza_graph_candidates import uncommitted_cues

_DIGIT_COUNT = re.compile(r"0|[1-9][0-9]{0,8}")
_WORD = re.compile(r"\S+")
_QUOTE_OR_QUESTION = re.compile(r"""[!?¿¡"'“”‘’«»]""")


class OrganizationCountBinding(NamedTuple):
    assertion: SourceSpan
    subject: SourceSpan
    cue: SourceSpan
    value: SourceSpan
    unit: SourceSpan
    amount: int
    measure: OrganizationCountMeasure


def organization_affiliation(
    message: SourceMessage, policy: BeliefPolicy, issuer_namespace: str,
) -> OrganizationAffiliation | None:
    # A collision anywhere among current enrollments leaves "we" unresolved.
    # A grant for only one issuer does not resolve the pronoun by itself.
    matches = tuple(
        item for item in policy.organization_affiliations
        if item.actor_id == message.actor_id and item.is_known_at(message.scope, message.observed_at)
    )
    if len(matches) != 1 or matches[0].issuer_namespace != issuer_namespace:
        return None
    return matches[0]


def _span(text: str, offset: int, start: int, end: int) -> SourceSpan:
    return SourceSpan(start=offset + start, end=offset + end, quote=text[start:end])


def bind_organization_counts(
    message: SourceMessage, form: OrganizationCountForm, assertion: SourceSpan,
) -> tuple[OrganizationCountBinding, ...]:
    if (form.language != message.language or assertion.end > len(message.text)
            or message.text[assertion.start:assertion.end] != assertion.quote
            or _QUOTE_OR_QUESTION.search(message.text)):
        return ()
    before = message.text[:assertion.start]
    # A later sentence can correct or qualify an otherwise literal count.
    # This proof covers a closing assertion with a neutral lead-in.
    if (message.text[assertion.end:].strip()
            or before.strip() and (not before[-1].isspace() or not before.rstrip().endswith("."))):
        return ()
    context = tuple(piece.casefold() for piece in re.findall(r"\w+", before))
    for exclusion in form.excluded_context:
        phrase = tuple(exclusion.casefold().split())
        if any(context[index:index + len(phrase)] == phrase for index in range(len(context) - len(phrase) + 1)):
            return ()
    count_frame = form.subject.casefold(), form.cue.casefold()
    declared_words = {word.surface.casefold(): word.amount for word in form.number_words}
    if any((subject, cue) == count_frame and (amount.isdecimal() or amount in declared_words)
           for subject, cue, amount in zip(context, context[1:], context[2:], strict=False)):
        return ()
    body = assertion.quote.removesuffix(".")
    words = tuple(_WORD.finditer(body))
    if (len(words) < 4 or (words[0][0].casefold(), words[1][0].casefold())
            != (form.subject.casefold(), form.cue.casefold())):
        return ()
    subject = _span(body, assertion.start, *words[0].span())
    cue = _span(body, assertion.start, *words[1].span())
    separators = tuple(index for index, word in enumerate(words[2:], start=2)
                       if word[0].casefold() == form.conjunction.casefold())
    bindings = []
    for start, stop in zip((2, *(index + 1 for index in separators)), (*separators, len(words)), strict=True):
        if stop < start + 2:
            return ()
        numeral, *tail = words[start:stop]
        amount = int(numeral[0]) if _DIGIT_COUNT.fullmatch(numeral[0]) else declared_words.get(numeral[0].casefold())
        words_after_number = tuple(word[0].casefold() for word in tail)
        candidates = tuple(measure for measure in form.measures if words_after_number == tuple(
            f"{measure.noun_phrase} {measure.seasonal_tail or ''}".casefold().split(),
        ))
        if amount is None or len(candidates) != 1:
            return ()
        measure = candidates[0]
        last_unit_word = tail[len(measure.noun_phrase.split()) - 1]
        bindings.append(OrganizationCountBinding(
            assertion, subject, cue, _span(body, assertion.start, *numeral.span()),
            _span(body, assertion.start, tail[0].start(), last_unit_word.end()), amount, measure,
        ))
    if len({binding.measure.predicate for binding in bindings}) != len(bindings):
        return ()
    return tuple(bindings)


def _contains(span: SourceSpan, token: SyntaxToken) -> bool:
    return span.start <= token.start < token.end <= span.end


def _with_span(span: SourceSpan, token: SyntaxToken) -> bool:
    return (span.start, span.end) == (token.start, token.end)


def _reaches_head(token: SyntaxToken, tokens: dict[int, SyntaxToken], head: SyntaxToken, unit: SourceSpan) -> bool:
    visited = {token.id}
    while (parent := tokens.get(token.head)) is not None and parent.id not in visited and _contains(unit, parent):
        if parent.id == head.id:
            return True
        visited.add(parent.id)
        token = parent
    return False


def organization_counts_are_asserted(
    message: SourceMessage, sentence: SyntaxSentence, bindings: tuple[OrganizationCountBinding, ...],
) -> bool:
    if not bindings or message.language is None:
        return False
    tokens = {token.id: token for token in sentence.tokens}
    roots = tuple(token for token in sentence.tokens if token.head == 0)
    excluded = uncommitted_cues(message.language)
    if (len(tokens) != len(sentence.tokens) or len(roots) != 1 or not excluded
            or affirmative_scope(text=message.text, language=message.language, sentence=sentence,
                                 uncommitted=excluded) != sentence):
        return False
    root = roots[0]
    common = bindings[0]
    if (not _with_span(common.cue, root) or root.upos != "VERB"
            or not {"VerbForm=Fin", "Tense=Pres", "Mood=Ind"} <= root.features
            or ("Person=2" in root.features or "Person=3" in root.features or "Number=Sing" in root.features)
            or not any(_with_span(common.subject, token) and token.role == "nsubj" and token.head == root.id
                       and token.upos == "PRON" and {"Person=1", "Number=Plur"} <= token.features
                       for token in sentence.tokens)):
        return False
    head_ids = {root.id}
    for index, bound in enumerate(bindings):
        # UD can place a count on an adjectival compound component. Both that
        # attachment and the entire path to the counted noun must stay in-unit.
        heads = tuple(token for token in sentence.tokens if _contains(bound.unit, token)
                      and token.role == ("conj" if index else "obj") and token.head in head_ids)
        values = tuple(token for token in sentence.tokens if _with_span(bound.value, token)
                       and token.role == "nummod" and "NumType=Card" in token.features)
        if len(heads) != 1 or len(values) != 1 or not _reaches_head(values[0], tokens, heads[0], bound.unit):
            return False
        head_ids.add(heads[0].id)
    return True
