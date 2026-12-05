"""Stanza-native sentence, token, dependency and named-span data."""
from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SyntaxToken:
    id: int
    head: int
    relation: str
    lemma: str
    upos: str
    features: frozenset[str]
    start: int
    end: int

    @property
    def role(self) -> str:
        return self.relation.partition(":")[0]


@dataclass(frozen=True)
class NamedSpan:
    start: int
    end: int
    label: str


@dataclass(frozen=True)
class SyntaxSentence:
    tokens: tuple[SyntaxToken, ...]
    names: tuple[NamedSpan, ...]


SyntaxAnalyzer = Callable[[str, str], Iterable[SyntaxSentence]]


def stanza_document_syntax(document: Any) -> Iterable[SyntaxSentence]:
    """Preserve Stanza's own offsets, open NER tags and dependency output."""
    for sentence in document.sentences:
        words = []
        for token in sentence.tokens:
            for word in token.words:
                start = word.start_char if word.start_char is not None else token.start_char
                end = word.end_char if word.end_char is not None else token.end_char
                if start is None or end is None:
                    raise ValueError("Stanza token has no source offsets")
                words.append(SyntaxToken(
                    word.id, word.head, word.deprel,
                    (word.lemma or word.text).casefold(), word.upos,
                    frozenset((word.feats or "").split("|")), start, end,
                ))
        if words:
            yield SyntaxSentence(tuple(words), tuple(
                NamedSpan(entity.start_char, entity.end_char, entity.type) for entity in sentence.ents
            ))
