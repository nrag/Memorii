"""Source-local Stanza views for a direct extraction trial. No business vocabulary."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from itertools import groupby

from memorii.core.memory_evolution.stanza_native_syntax import (
    SyntaxSentence,
    SyntaxToken,
)
from memorii.core.semantic_ingestion.belief_entity_contracts import SourceMessage
from memorii.core.semantic_ingestion.relationship_guidance import _paths
from memorii.core.semantic_ingestion.situation_extraction import SituationExtractor

from .diagnostic_requests import DirectDiagnostic, Result

ARMS = ("control", "E7", "E8", "E9")


@dataclass(frozen=True)
class SentenceHints:
    words: tuple[str, ...]
    frames: tuple[str, ...]
    scopes: tuple[str, ...]

    def for_arm(self, arm: str) -> dict[str, list[str]]:
        if arm not in ARMS[1:]:
            raise ValueError("Unknown annotation view")
        return {"words": list(self.words) if arm != "E8" else [],
                "frames": list(self.frames) if arm != "E7" else [],
                "scopes": list(self.scopes) if arm == "E9" else []}


def _ranges(ids: list[int]) -> list[tuple[int, int]]:
    # A discontinuous dependency subtree must never absorb the intervening text.
    runs = []
    for _, group in groupby(enumerate(ids), lambda pair: pair[1] - pair[0]):
        run = [identifier for _, identifier in group]
        runs.append((run[0], run[-1]))
    return runs


def _sentence(text: str, sentence: SyntaxSentence) -> SentenceHints:
    paths = _paths(sentence, len(text))
    tokens = sentence.tokens
    by_id = {w.id: w for w in tokens}
    if sum(w.head == 0 for w in tokens) != 1:
        raise ValueError("A dependency tree needs one root")

    def surface(first: int, last: int) -> str:
        return json.dumps(text[by_id[first].start:by_id[last].end], ensure_ascii=False)

    def word(w: SyntaxToken) -> str:
        features = " ".join(sorted(w.features - {""}))
        return f"{w.id}@{w.start}:{w.end} {surface(w.id, w.id)} {w.upos} {w.head}:{w.relation} {features}".rstrip()

    # Preserve native UD roles, including subtypes and repeated arguments. No SVO
    # word-order assumption, role translation or completion of implicit arguments.
    children: dict[int, list[SyntaxToken]] = defaultdict(list)
    for w in tokens:
        children[w.head].append(w)
    heads = [w for w in tokens if not w.head or (w.upos in ("VERB", "AUX") and children[w.id])]
    anchors = {w.id for w in heads}
    members: dict[int, list[int]] = defaultdict(list)
    branches: dict[int, list[int]] = defaultdict(list)
    for w in tokens:
        path = paths[w.id]
        anchor = next(node for node in reversed(path) if node in anchors)
        members[anchor].append(w.id)
        if w.id != anchor:
            branches[path[path.index(anchor) + 1]].append(w.id)

    frames, scopes = [], []
    for head in heads:
        parts = [f"{head.id}={surface(head.id, head.id)}"]
        for dep in children[head.id]:
            # A subordinate predicate has a separate frame. Refer to its head only.
            phrase = " + ".join(surface(i, j) for i, j in _ranges(branches.get(dep.id, [dep.id])))
            parts.append(f"{dep.relation} {dep.id}={phrase}")
        frames.append(" | ".join(parts))
        ids = members[head.id]
        ranges = ",".join(str(i) if i == j else f"{i}-{j}" for i, j in _ranges(ids))
        cues = []
        for i in ids:
            w = by_id[i]
            features = sorted(f for f in w.features if f.startswith(("Polarity=", "Mood=", "Voice=")))
            if features or w.upos == "AUX":
                cues.append(f"{i}={surface(i, i)} {' '.join(features)}".rstrip())
        scopes.append(" | ".join([f"head {head.id} covers {ranges}", *cues]))
    return SentenceHints(tuple(map(word, tokens)), tuple(frames), tuple(scopes))


def annotate(text: str, sentences: tuple[SyntaxSentence, ...]) -> tuple[SentenceHints, ...]:
    if not sentences:
        raise ValueError("No parser output")
    end = 0
    hints = []
    for sentence in sentences:
        hints.append(_sentence(text, sentence))
        for index, w in enumerate(sentence.tokens, 1):
            # Stanza can give multiple words from a multiword token the same range.
            shared = index > 1 and (w.start, w.end) == (
                sentence.tokens[index - 2].start, sentence.tokens[index - 2].end,
            )
            if (w.id != index or not w.relation or not w.upos or not text[w.start:w.end].strip()
                    or (not shared and (w.start < end or text[end:w.start].strip()))):
                raise ValueError("Invalid or incomplete parser alignment")
            end = w.end
    if text[end:].strip():
        raise ValueError("Missing source suffix")
    return tuple(hints)


def unannotated(message: SourceMessage, domain: str) -> DirectDiagnostic:
    extractor = SituationExtractor(domain, joint=False)
    observation = extractor.observation(message)
    del observation["vocabulary"]

    def bind(answer: str) -> Result:
        graph = extractor.bind(message, answer)
        discovery = graph.discovery
        return Result(discovery.combined, discovery, {
            "slots": graph.positions, "rejections": [*graph.rejected, *discovery.rejections],
            "properties": [{**asdict(p), "value": p.value.model_dump(), "evidence": p.evidence.model_dump()}
                           for p in graph.properties],
        })

    return DirectDiagnostic(message, "syntax", {**observation, "syntax": None}, bind)


def requests(message: SourceMessage, domain: str, sentences: tuple[SyntaxSentence, ...]) -> dict[str, DirectDiagnostic]:
    control = unannotated(message, domain)
    hints = annotate(message.text, sentences)
    arms = {"control": control}
    for arm in ARMS[1:]:
        arms[arm] = replace(control, observation={**control.observation, "syntax": [h.for_arm(arm) for h in hints]})
    return arms
