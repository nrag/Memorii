"""Source-local noun phrases for the read-only Stanza fallback."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import replace
from itertools import pairwise

from memorii.core.memory_evolution.stanza_native_syntax import NamedSpan, SyntaxSentence, SyntaxToken
from memorii.core.semantic_ingestion.contracts import ProviderMention
from memorii.core.semantic_ingestion.stanza_candidate_extraction import StanzaCandidateBatch

_DASHES = {"-", "\u2010", "\u2011"}


def _adjacent(gap: str) -> bool:
    return gap.isspace() and "\n" not in gap and "\r" not in gap


def _phrase(
    text: str, head: SyntaxToken, children: dict[int, list[SyntaxToken]], names: tuple[NamedSpan, ...],
) -> list[SyntaxToken]:
    """Collect the lexical core, stopping at clauses, possessors and coordination."""
    parts = {head.id: head}
    pending = [head]
    while pending:
        parent = pending.pop()
        for child in children.get(parent.id, ()):
            # A measure can itself modify a noun. Keep the whole modifier,
            # without absorbing a quantity that counts the head itself.
            modifier_unit = parent != head and (
                child.role == "nummod" or child.relation == "nmod:unmarked"
            )
            if child.id in parts or (child.role not in {"compound", "amod", "flat"} and not modifier_unit):
                continue
            if child.role == "flat" and parent == head:
                # A trailing identifier already names this referent.
                return []
            if child.upos not in {"ADJ", "NOUN", "NUM", "PROPN", "VERB"}:
                continue
            if child.upos == "VERB" and (child.role != "amod" or "VerbForm=Fin" in child.features):
                continue
            parts[child.id] = child
            pending.append(child)
    words = sorted(parts.values(), key=lambda word: word.start)
    # A nested chain beginning with a name can swallow an entire clause.
    # Keep its head separate from independently recognized arguments.
    for name in names:
        if name.start == words[0].start and name.end < head.start:
            tail = [word for word in words if word.start >= name.end]
            if len(tail) > 1 and words[0].head != head.id:
                words = [head]
            elif len(tail) > 1 and words[0].upos == "PROPN" and head.role in {"nmod", "appos"}:
                words = tail
    if len(words) > 2 and words[0].role == "amod" and words[1].upos == "PROPN":
        words = words[1:]
    if words[0].start and text[words[0].start - 1] in _DASHES:
        return []
    for left, right in pairwise(words):
        gap = text[left.end:right.start]
        if gap not in _DASHES and not _adjacent(gap):
            return []
    return words


def _referential(head: SyntaxToken, parent: SyntaxToken | None, children: dict[int, list[SyntaxToken]]) -> bool:
    """Require support for an unmodified noun beyond its part of speech."""
    dependents = children.get(head.id, ())
    if head.role == "conj" or any(
        (t.role == "conj" and t.upos == "NOUN") or t.relation == "nmod:poss" for t in dependents
    ):
        return True
    if parent is None or parent.upos != "VERB":
        return False
    paired = any(t.id != head.id and t.role in {"nsubj", "obj", "iobj"} and t.upos in {"PROPN", "NOUN"}
                 for t in children[parent.id])
    if head.role in {"obj", "iobj"}:
        # An indefinite object alone can be part of a light-verb expression.
        return paired or not any(t.role == "det" and ("PronType=Ind" in t.features or "Definite=Ind" in t.features)
                                 for t in dependents)
    if head.role == "nsubj":
        return paired and any("Definite=Def" in t.features for t in dependents)
    return head.role == "obl" and any(
        "Definite=Def" in t.features or (paired and t.role == "case") for t in dependents
    )


def _phrase_start(
    text: str, words: list[SyntaxToken], head: SyntaxToken, children: dict[int, list[SyntaxToken]],
) -> int:
    first = words[0].start
    for child in children.get(head.id, ()):
        if child.role == "det" and "PronType=Dem" in child.features and _adjacent(text[child.end:first]):
            return child.start
        if child.relation != "nmod:poss":
            continue
        if child.upos == "PRON" and len(words) == 1 and _adjacent(text[child.end:first]):
            return child.start
        # Keep an attached identifier as part of a compound description.
        if len(words) > 1 and words[0].upos == "NOUN" and child.upos in {"PROPN", "NOUN"}:
            modifiers = children.get(child.id, ())
            for number in modifiers:
                if not (number.role == "flat" and number.upos == "NUM" and text[child.end:number.start] in _DASHES):
                    continue
                if any(t.role == "case" and t.upos == "PART" and t.start == number.end
                       and _adjacent(text[t.end:first]) for t in modifiers):
                    return child.start
    return first


def _nominals(text: str, sentence: SyntaxSentence) -> Iterator[tuple[int, int, str | None]]:
    by_id = {token.id: token for token in sentence.tokens}
    children: dict[int, list[SyntaxToken]] = defaultdict(list)
    for token in sentence.tokens:
        children[token.head].append(token)
    for head in sentence.tokens:
        parent = by_id.get(head.head)
        # A personal reference is local to the utterance. It supplies
        # neither an identity nor an assertion about the speaker.
        if head.upos in {"PRON", "DET"}:
            main_argument = (parent is not None and parent.role == "root" and parent.upos in {"VERB", "NOUN"}
                             and head.role in {"nsubj", "obj", "iobj"})
            possessor = "Poss=Yes" in head.features and parent is not None and parent.upos == "NOUN"
            speaker = "Person=1" in head.features and (head.role == "root" or main_argument or possessor)
            copular_subject = (head.role == "nsubj" and "PronType=Prs" in head.features and parent is not None
                               and parent.role == "root" and parent.upos != "PROPN"
                               and any(t.role == "cop" for t in children[parent.id]))
            if speaker or copular_subject:
                yield head.start, head.end, None
            continue
        if head.upos != "NOUN" or head.role not in {
            "nsubj", "obj", "iobj", "obl", "nmod", "conj", "root", "appos",
        } or head.relation.endswith(":unmarked") or not head.lemma.isalpha():
            continue
        dependents = children.get(head.id, ())
        if parent and parent.upos == "NUM":
            continue
        if any(t.role == "nummod" or t.upos == "SYM" for t in dependents):
            continue
        if any(name.start <= head.start and head.end <= name.end for name in sentence.names):
            continue
        words = _phrase(text, head, children, sentence.names)
        if not words or (len(words) == 1 and not _referential(head, parent, children)):
            continue
        yield _phrase_start(text, words, head, children), words[-1].end, head.lemma.casefold()


def with_nominal_mentions(batch: StanzaCandidateBatch, text: str) -> StanzaCandidateBatch:
    """Supplement named mentions before binding. Leave all operations untouched."""
    proposal = batch.proposal
    mentions = {item.local_id: item for item in proposal.mentions}
    for sentence in batch.sentences:
        if not sentence.tokens:
            continue
        start = min(t.start for t in sentence.tokens)
        end = max(t.end for t in sentence.tokens)
        for first, last, hint in _nominals(text, sentence):
            key = f"mention:{first}:{last}"
            if key not in mentions:
                mentions[key] = ProviderMention(
                    local_id=key, mention_quote=text[first:last],
                    mention_context_quote=text[start:end], proposed_type=hint,
                )
    return replace(batch, proposal=proposal.model_copy(update={"mentions": tuple(mentions.values())}))
