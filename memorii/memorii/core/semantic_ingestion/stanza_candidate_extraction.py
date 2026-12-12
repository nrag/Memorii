"""Source-bound, open-label Stanza candidates with native sentence segmentation.

These are unverified observations. Dependency labels are parser data, not
semantic relationships or authority to write graph facts.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING, Any, Literal

from memorii.core.memory_evolution.stanza_native_syntax import SyntaxSentence, stanza_document_syntax
from memorii.core.semantic_ingestion.contracts import (
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.linguistic_adapters import (
    AnalyzerAssetManifest,
    load_stanza_pipeline,
    verify_local_assets,
)
from memorii.core.semantic_ingestion.stanza_candidate_relations import affirmative_scope, candidates, suggest_ner_type
from memorii.core.semantic_ingestion.stanza_graph_candidates import (
    graph_candidates,
    is_predicate_alias,
    uncommitted_cues,
)

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.belief_entity_discovery import DiscoveryTrace

_STANZA_PROCESS_LOCK = Lock()
_STANZA_PIPELINES: dict[tuple[str, Path, str, str], Callable[[str], Any]] = {}


def _analyze_with_sentence_repair(pipeline: Any, text: str) -> tuple[SyntaxSentence, ...]:
    """Reparse unpunctuated tokenizer fragments with the already-loaded model."""
    sentences = tuple(stanza_document_syntax(pipeline(text)))
    if len(sentences) < 2:
        return sentences
    grouped: list[list[SyntaxSentence]] = [[sentences[0]]]
    for sentence in sentences[1:]:
        previous = grouped[-1][-1]
        left, right = previous.tokens[-1], sentence.tokens[0]
        gap = text[left.end:right.start]
        left_labels = {name.label for name in previous.names if name.end == left.end and name.label}
        right_labels = {name.label for name in sentence.names if name.start == right.start and name.label}
        if (all(token.upos == "PROPN" for token in previous.tokens) and right.upos == "PROPN"
                and left_labels & right_labels and gap and gap.isspace() and "\n" not in gap and "\r" not in gap):
            grouped[-1].append(sentence)
        else:
            grouped.append([sentence])
    if all(len(group) == 1 for group in grouped):
        return sentences
    tokenizer = pipeline.processors["tokenize"]
    config = tokenizer.config
    previous_setting = config.get("no_ssplit")
    had_setting = "no_ssplit" in config
    repaired = []
    try:
        config["no_ssplit"] = True
        for group in grouped:
            if len(group) == 1:
                repaired.append(group[0])
                continue
            start, end = group[0].tokens[0].start, group[-1].tokens[-1].end
            parsed = tuple(stanza_document_syntax(pipeline(text[start:end])))
            if len(parsed) != 1:
                repaired.extend(group)
                continue
            repaired.append(SyntaxSentence(
                tuple(replace(token, start=token.start + start, end=token.end + start) for token in parsed[0].tokens),
                tuple(replace(name, start=name.start + start, end=name.end + start) for name in parsed[0].names),
            ))
    finally:
        if had_setting:
            config["no_ssplit"] = previous_setting
        else:
            config.pop("no_ssplit", None)
    return tuple(repaired)


@dataclass(frozen=True)
class StanzaCandidatePack:
    manifest: AnalyzerAssetManifest
    asset_root: Path
    package: str = "default_fast"


@dataclass(frozen=True)
class StanzaCandidateName:
    """An exact source span with the analyzer's open, unverified label."""
    start: int
    end: int
    quote: str
    raw_label: str
    sentence_start: int
    sentence_end: int


@dataclass(frozen=True)
class StanzaCandidateBatch:
    language: str
    source_digest: str
    analyzer_fingerprint: str
    sentences: tuple[SyntaxSentence, ...]
    names: tuple[StanzaCandidateName, ...]
    proposal: ProviderSemanticProposal
    status: Literal["unverified"] = "unverified"


class StanzaCandidateExtractor:
    """Produce open named-span and dependency evidence, without grammar rules."""

    def __init__(self, analyze: Callable[[str, str], Iterable[SyntaxSentence]], *, fingerprints: Mapping[str, str]):
        if not fingerprints or any(not language or len(value) != 64 or any(c not in "0123456789abcdef" for c in value)
                                   for language, value in fingerprints.items()):
            raise ValueError("candidate extraction requires selected analyzer fingerprints")
        self._analyze = analyze
        self._fingerprints = dict(fingerprints)

    @classmethod
    def from_packs(cls, packs: Mapping[str, StanzaCandidatePack]) -> StanzaCandidateExtractor:
        if not packs or any(not language or pack.manifest.analyzer_kind != "stanza"
                or language not in pack.manifest.supported_languages
                or not {"tokenize", "pos", "lemma", "depparse", "ner"}.issubset(
                    pack.manifest.processor_configuration) for language, pack in packs.items()):
            raise ValueError("each candidate language requires a complete Stanza manifest")
        selected = dict(packs)
        bound_pipelines: dict[str, Callable[[str], Any]] = {}
        def analyze(text: str, language: str) -> tuple[SyntaxSentence, ...]:
            with _STANZA_PROCESS_LOCK:
                if language in bound_pipelines:
                    return _analyze_with_sentence_repair(bound_pipelines[language], text)
                pack = selected[language]
                root = pack.asset_root.resolve(strict=True)
                key = (pack.manifest.resource_manifest_digest, root, language, pack.package)
                pipeline = _STANZA_PIPELINES.get(key)
                if pipeline is None:
                    pipeline = load_stanza_pipeline(manifest=pack.manifest, asset_root=root,
                                                    language=language, package=pack.package)
                    _STANZA_PIPELINES[key] = pipeline
                else:
                    verify_local_assets(manifest=pack.manifest, asset_root=root)
                bound_pipelines[language] = pipeline
                return _analyze_with_sentence_repair(pipeline, text)

        return cls(analyze, fingerprints={language: pack.manifest.contract().analyzer_fingerprint
                                          for language, pack in selected.items()})

    def extract(self, *, text: str, language: str, trace: DiscoveryTrace | None = None) -> StanzaCandidateBatch:
        if not text or language not in self._fingerprints:
            raise ValueError("source text or selected Stanza language is unavailable")
        sentences = tuple(self._analyze(text, language))
        names = []
        mentions = []
        facts = []
        for sentence in sentences:
            tokens = sentence.tokens
            if not tokens:
                if sentence.names:
                    raise ValueError("Stanza names have no sentence tokens")
                continue
            ids = {token.id for token in tokens}
            if len(ids) != len(tokens) or any(token.id <= 0 or token.head not in ids | {0}
                    or not 0 <= token.start < token.end <= len(text) for token in tokens):
                raise ValueError("Stanza tokens are not bound to the source")
            start, end = min(token.start for token in tokens), max(token.end for token in tokens)
            for name in sentence.names:
                if not start <= name.start < name.end <= end or not isinstance(name.label, str):
                    raise ValueError("Stanza name is not bound to its source sentence")
                quote = text[name.start:name.end]
                if trace is not None:
                    trace.native_mention(name.start, name.end, name.label, "ner")
                names.append(StanzaCandidateName(name.start, name.end, quote, name.label, start, end))
                mentions.append(ProviderMention(local_id=f"mention:{name.start}:{name.end}", mention_quote=quote,
                    mention_context_quote=text[start:end], proposed_type=suggest_ner_type(name.label)))
            scoped = affirmative_scope(text=text, language=language, sentence=sentence,
                                       uncommitted=uncommitted_cues(language))
            proposals = candidates(text=text, language=language, sentence=scoped) if scoped is not None else ()
            for candidate, label, subject_type, object_type in proposals:
                assertion = text[slice(*candidate.assertion_span)]
                anchor = text[slice(*candidate.predicate_span)]
                endpoints = (candidate.subject_span, candidate.object_span)
                relation_id = (f"relation:{candidate.predicate_span[0]}:{candidate.predicate_span[1]}:"
                               f"{endpoints[0][0]}:{endpoints[1][0]}")
                if trace is not None:
                    for span, suggestion in zip(endpoints, (subject_type, object_type), strict=True):
                        trace.native_mention(*span, suggestion, "sentence")
                    trace.native_fact(relation_id, candidate.assertion_span, endpoints[0], endpoints[1], label)
                if (text.count(assertion) != 1 or assertion.count(anchor) != 1
                        or any(assertion.count(text[slice(*span)]) != 1 for span in endpoints)):
                    if trace is not None:
                        trace.suppress(relation_id, "nonunique_source")
                    continue
                for span, suggestion in zip(endpoints, (subject_type, object_type), strict=True):
                    if any(name.start < span[1] and span[0] < name.end for name in sentence.names):
                        mentions = [mention for mention in mentions
                                    if not any(mention.local_id == f"mention:{name.start}:{name.end}"
                                               and name.start < span[1] and span[0] < name.end
                                               for name in sentence.names)]
                    local_id = f"mention:{span[0]}:{span[1]}"
                    if not any(mention.local_id == local_id for mention in mentions):
                        mentions.append(ProviderMention(local_id=local_id, mention_quote=text[slice(*span)],
                            mention_context_quote=text[start:end], proposed_type=suggestion))
                facts.append(ProviderFact(local_id=relation_id,
                    predicate_id=label, subject_entity_ref=f"mention:{endpoints[0][0]}:{endpoints[0][1]}",
                    object=ProviderEntityObject(entity_ref=f"mention:{endpoints[1][0]}:{endpoints[1][1]}"),
                    assertion_quote=assertion, predicate_anchor_quote=anchor,
                    polarity="positive", commitment="asserted"))
        graph_mentions, graph_facts, action_states = graph_candidates(text=text, language=language, sentences=sentences)
        if trace is not None:
            trace.native_graph(graph_mentions, graph_facts, action_states)
        selected = {item.local_id: item for item in graph_mentions}
        for item in mentions:
            if item.local_id in selected:
                # A syntax-bound endpoint can refine an otherwise untyped NER span.
                if selected[item.local_id].proposed_type is None and item.proposed_type is not None:
                    selected[item.local_id] = item
                continue
            fields = item.local_id.split(":")
            if len(fields) == 3 and fields[1].isdecimal() and fields[2].isdecimal():
                first, last = int(fields[1]), int(fields[2])
                if any(other.proposed_type != "event"
                       and len(parts := other.local_id.split(":")) == 3
                       and parts[1].isdecimal() and parts[2].isdecimal()
                       and ((int(parts[1]) <= first < last <= int(parts[2]))
                            or (first <= int(parts[1]) < int(parts[2]) <= last))
                       for other in selected.values()):
                    continue
            selected[item.local_id] = item
        if trace is not None:
            for mention in mentions:
                if mention.local_id not in selected:
                    trace.suppress(mention.local_id, "overlap")
        mentions = list(selected.values())
        identifiers = set(selected)
        retained = [fact for fact in facts if fact.subject_entity_ref in identifiers
                    and isinstance(fact.object, ProviderEntityObject) and fact.object.entity_ref in identifiers]
        if trace is not None:
            for fact in facts:
                if fact not in retained:
                    trace.suppress(fact.local_id, "missing_selected_endpoint")
        before_aliases = retained
        retained = [fact for fact in retained if not any(
            isinstance(other.object, ProviderEntityObject)
            and isinstance(fact.object, ProviderEntityObject)
            and {other.subject_entity_ref, other.object.entity_ref}
                == {fact.subject_entity_ref, fact.object.entity_ref}
            and other.predicate_anchor_quote == fact.predicate_anchor_quote
            and other.predicate_id != fact.predicate_id
            and is_predicate_alias(fact.predicate_id, other.predicate_id, language)
            for other in graph_facts)]
        if trace is not None:
            for fact in before_aliases:
                if fact not in retained:
                    trace.suppress(fact.local_id, "alias")
        edges = {(item.predicate_id, item.subject_entity_ref, item.object.entity_ref)
                 for item in retained if isinstance(item.object, ProviderEntityObject)}
        for fact in graph_facts:
            if not isinstance(fact.object, ProviderEntityObject):
                continue
            key = fact.predicate_id, fact.subject_entity_ref, fact.object.entity_ref
            if key not in edges and fact.subject_entity_ref in identifiers and fact.object.entity_ref in identifiers:
                retained.append(fact)
                edges.add(key)
            elif trace is not None:
                trace.suppress(fact.local_id, "duplicate" if key in edges else "missing_selected_endpoint")
        if len({item.local_id for item in mentions}) != len(mentions):
            raise ValueError("Stanza returned duplicate named-entity spans")
        return StanzaCandidateBatch(language=language, source_digest=sha256(text.encode("utf-8")).hexdigest(),
            analyzer_fingerprint=self._fingerprints[language], sentences=sentences, names=tuple(names),
            proposal=ProviderSemanticProposal(mentions=tuple(mentions), facts=tuple(retained),
                                              action_states=action_states, abstained=not (retained or action_states)))
