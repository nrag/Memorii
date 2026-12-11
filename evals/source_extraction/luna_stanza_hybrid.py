"""Replay Luna proposals with local Stanza-assisted citation grounding."""

from __future__ import annotations

import json
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from stanza_runtime_class_evals import graph_scores, scored_graph_exact

from memorii.core.memory_evolution.stanza_native_syntax import SyntaxToken, stanza_document_syntax
from memorii.core.semantic_ingestion.contracts import (
    ProviderEntityObject,
    ProviderFact,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.linguistic_adapters import load_stanza_pipeline
from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphStanzaPack
from memorii.core.semantic_ingestion.stanza_only_candidate import (
    StanzaCandidateQuoteV1,
    StanzaOnlyCandidateV1,
    create_stanza_only_candidate,
)


class StanzaSyntaxAnalyzer:
    def __init__(self, packs, assets):
        self._packs = packs
        self._assets = assets
        self._pipelines = {}
        self.metadata = {language: {"resource_manifest_digest": pack.manifest().resource_manifest_digest,
                                    "runtime_version": pack.manifest().library_version, "package": "default_fast"}
                         for language, pack in packs.items()}

    def prepare(self, languages):
        for language in sorted(set(languages)):
            self._pipeline(language)

    def _pipeline(self, language):
        if language not in self._packs:
            raise ValueError(f"no Stanza pack for {language}")
        if language not in self._pipelines:
            self._pipelines[language] = load_stanza_pipeline(
                manifest=self._packs[language].manifest(), asset_root=self._assets,
                language=language, package="default_fast",
            )
        return self._pipelines[language]

    def analyze(self, text, language):
        return tuple(stanza_document_syntax(self._pipeline(language)(text)))


def create_analyzer(config: Path, assets: Path):
    """Load each selected language lazily, reusing the production parser cache."""
    payload = json.loads(config.read_text(encoding="utf-8"))
    packs = [OpenGraphStanzaPack.model_validate(value) for value in payload["stanza_packs"]]
    if len({pack.language for pack in packs}) != len(packs):
        raise ValueError("duplicate Stanza language pack")
    return StanzaSyntaxAnalyzer({pack.language: pack for pack in packs}, assets)


def _candidate(note, proposal, selection_digest):
    source = note["text"]
    return create_stanza_only_candidate(
        source_id=note["id"], source_digest=sha256(source.encode("utf-8")).hexdigest(),
        source_text=source, source_start=0, source_end=len(source), language=note["language"],
        selection_digest=selection_digest, origin="luna", proposal=proposal,
    )


def _unique_span(source, quote):
    start = source.find(quote)
    if start < 0 or source.find(quote, start + 1) >= 0:
        return None
    return start, start + len(quote)


def _dependency_connected(sentence, spans, start, end):
    """Require one in-span dependency connection between every selected span."""
    tokens = sentence.tokens
    selected = []
    for first, last in spans:
        overlaps = [token for token in tokens if token.start < last and first < token.end]
        if not overlaps:
            return False
        selected.append({token.id for token in overlaps})
    by_id = {token.id: token for token in tokens if start <= token.start and token.end <= end}
    if any(token_id not in by_id for group in selected for token_id in group):
        return False
    adjacency = {token_id: set() for token_id in by_id}
    for token in by_id.values():
        if token.head in by_id:
            adjacency[token.id].add(token.head)
            adjacency[token.head].add(token.id)
    visited = set(selected[0])
    queue = list(visited)
    while queue:
        for neighbor in adjacency[queue.pop()] - visited:
            visited.add(neighbor)
            queue.append(neighbor)
    return all(group & visited for group in selected[1:])


def _source_envelopes(source, assertion, required_spans, sentences):
    """Recover an omitted coordinated clause between two verbatim fragments."""
    envelopes = set()
    for split in range(1, len(assertion)):
        if not assertion[split - 1].isspace():
            continue
        prefix, suffix = assertion[:split].rstrip(), assertion[split:].lstrip()
        if len(prefix.split()) < 2 or len(suffix.split()) < 2:
            continue
        left, right = _unique_span(source, prefix), _unique_span(source, suffix)
        if left is None or right is None or left[1] >= right[0]:
            continue
        if any(not (left[0] <= start < end <= left[1] or right[0] <= start < end <= right[1])
               for start, end in required_spans):
            continue
        for sentence in sentences:
            if not (sentence.tokens and sentence.tokens[0].start <= left[0] < right[1] <= sentence.tokens[-1].end):
                continue
            gap = [token for token in sentence.tokens if left[1] <= token.start and token.end <= right[0]]
            if any(token.role in {"aux", "mark", "neg", "advmod"}
                   or {"Polarity=Neg", "Mood=Cnd", "Mood=Sub"} & token.features for token in gap):
                continue
            by_id = {token.id: token for token in sentence.tokens}
            if any(token.role == "cc" and token.head in by_id and by_id[token.head].role == "conj"
                   and right[0] <= by_id[token.head].start and by_id[token.head].end <= right[1]
                   for token in gap):
                envelopes.add((left[0], right[1]))
    return tuple(sorted(envelopes))


def ground_rejected_facts(note, proposal, candidate, sentences):
    """Extend a rejected quote only when a single dependency-connected span exists."""
    source = note["text"]
    rejected = set(candidate.rejected_members)
    mention_spans = {quote.member_id: (quote.start, quote.end) for quote in candidate.quotes
                     if quote.field == "mention"}
    repairs = []
    facts = []
    for fact in proposal.facts:
        if fact.local_id not in rejected or not isinstance(fact.object, ProviderEntityObject):
            facts.append(fact)
            continue
        refs = [fact.subject_entity_ref, fact.object.entity_ref]
        if fact.attributed_to_entity_ref is not None:
            refs.append(fact.attributed_to_entity_ref)
        if any(ref not in mention_spans for ref in refs):
            facts.append(fact)
            continue
        if fact.assertion_quote in source:
            facts.append(fact)
            continue
        anchor = _unique_span(source, fact.predicate_anchor_quote)
        if anchor is None:
            facts.append(fact)
            continue
        required = [anchor, *(mention_spans[ref] for ref in refs)]
        assertions = _source_envelopes(source, fact.assertion_quote, required, sentences)
        choices = set()
        for assertion in assertions:
            start, end = assertion
            quote = source[start:end]
            if _unique_span(source, quote) != (start, end):
                continue
            for sentence_index, sentence in enumerate(sentences):
                if (sentence.tokens and sentence.tokens[0].start <= start < end <= sentence.tokens[-1].end
                        and _dependency_connected(sentence, required, start, end)):
                    choices.add((start, end, sentence_index))
        if len(choices) != 1:
            facts.append(fact)
            continue
        start, end, _ = choices.pop()
        quote = source[start:end]
        if quote == fact.assertion_quote:
            facts.append(fact)
            continue
        facts.append(fact.model_copy(update={"assertion_quote": quote}))
        repairs.append({"member_id": fact.local_id, "original_quote": fact.assertion_quote,
                        "repaired_quote": quote, "start": start, "end": end})
    return proposal.model_copy(update={"facts": tuple(facts)}), repairs


def normalize_leading_articles(note, proposal, candidate, sentences, selection, *, protect_assignment_subject=False):
    """Trim a bound leading definite article when all fact evidence survives."""
    source = note["text"]
    repairs = []
    bound = {quote.member_id: quote for quote in candidate.quotes if quote.field.endswith(".assertion")}
    accepted = {fact.local_id for fact in candidate.proposal.facts}
    for fact in proposal.facts:
        assertion = bound.get(fact.local_id)
        if fact.local_id not in accepted or assertion is None:
            continue
        options = []
        for sentence in sentences:
            tokens = sentence.tokens
            leading = [token for token in tokens if token.start == assertion.start]
            if len(leading) != 1:
                continue
            article = leading[0]
            if article.upos != "DET" or article.role != "det" or not {"Definite=Def", "PronType=Art"} <= article.features:
                continue
            if any(name.start < article.end and article.start < name.end for name in sentence.names):
                continue
            heads = [token for token in tokens if token.id == article.head and token.upos == "NOUN"
                     and article.end <= token.start < token.end <= assertion.end]
            if len(heads) != 1 or not (tokens[0].start <= assertion.start < assertion.end <= tokens[-1].end):
                continue
            if protect_assignment_subject and fact.predicate_id == "assigned_to" and heads[0].role == "nsubj":
                continue
            after = article.end
            while after < assertion.end and source[after].isspace():
                after += 1
            if after == article.end or after >= assertion.end:
                continue
            required = [quote for quote in candidate.quotes if quote.member_id == fact.local_id
                        and quote.field != f"{fact.local_id}.assertion"]
            refs = [fact.subject_entity_ref]
            if isinstance(fact.object, ProviderEntityObject):
                refs.append(fact.object.entity_ref)
            if fact.attributed_to_entity_ref is not None:
                refs.append(fact.attributed_to_entity_ref)
            required.extend(quote for quote in candidate.quotes if quote.member_id in refs and quote.field == "mention")
            if any(quote.start < after for quote in required):
                continue
            new_quote = source[after:assertion.end]
            if _unique_span(source, new_quote) != (after, assertion.end):
                continue
            options.append((after, new_quote))
        if len(options) != 1:
            continue
        start, new_quote = options[0]
        replacement = fact.model_copy(update={"assertion_quote": new_quote})
        amended = proposal.model_copy(update={"facts": tuple(replacement if item.local_id == fact.local_id else item
                                                               for item in proposal.facts)})
        rebound = _candidate(note, amended, selection)
        if rebound.rejected_members != candidate.rejected_members:
            continue
        proposal, candidate = amended, rebound
        repairs.append({"member_id": fact.local_id, "original_quote": fact.assertion_quote,
                        "repaired_quote": new_quote, "start": start, "end": assertion.end})
    return proposal, candidate, repairs


_Span = tuple[int, int]
_ScopeTrim = tuple[int, int, str]


def _contains(bounds: _Span, span: StanzaCandidateQuoteV1 | SyntaxToken) -> bool:
    return bounds[0] <= span.start < span.end <= bounds[1]


def _nominal_apposition(
    source: str, tokens: tuple[SyntaxToken, ...], endpoints: tuple[StanzaCandidateQuoteV1, ...],
) -> int | None:
    """Recognize a final comma-delimited common-noun description of an endpoint."""
    commas = [index for index, token in enumerate(tokens) if source[token.start:token.end] == ","]
    if not commas:
        return None
    cut = commas[-1]
    if cut == 0 or cut == len(tokens) - 1:
        return None
    suffix = tokens[cut + 1:]
    retained_heads = {
        token.id for token in tokens[:cut]
        if any(_contains((endpoint.start, endpoint.end), token) for endpoint in endpoints)
    }
    roots = [token for token in suffix if token.role == "appos" and token.head in retained_heads]
    if len(roots) != 1:
        return None
    root, = roots
    if root.upos != "NOUN":
        return None
    # A flat nominal description can be detached. Keep clauses, modifiers
    # such as "former", names, conjunctions and additional discourse scope.
    by_id = {token.id: token for token in suffix}
    for token in suffix:
        if (token.upos not in {"NOUN", "ADP", "DET"} or token.relation.endswith(":tmod")
                or {"Polarity=Neg", "PronType=Neg", "Mood=Cnd", "Mood=Sub"} & token.features):
            return None
        seen = set()
        while token.id != root.id:
            if (token.head not in by_id or token.id in seen
                    or token.role not in {"det", "compound", "flat", "nmod", "case"}):
                return None
            seen.add(token.id)
            token = by_id[token.head]
    return tokens[cut - 1].end


def _event_without_actor(
    source: str, tokens: tuple[SyntaxToken, ...], fact: ProviderFact,
    endpoints: tuple[StanzaCandidateQuoteV1, ...], anchor: StanzaCandidateQuoteV1,
    candidate: StanzaOnlyCandidateV1,
) -> int | None:
    """Keep a verb-led event clause with its target and independently bound actor."""
    event, target = endpoints
    if event.start != anchor.start or not _contains((event.start, event.end), target):
        return None
    verbs = [token for token in tokens if token.start == anchor.start and token.upos == "VERB"
             and token.role == "root" and token.end <= anchor.end]
    leading = [token for token in tokens if token.end <= event.start]
    if (len(verbs) != 1 or not leading or any(token.upos != "PROPN" for token in leading)
            or not source[leading[-1].end:event.start].isspace()):
        return None
    subjects = [token for token in leading if token.head == verbs[0].id and token.relation == "nsubj"]
    if len(subjects) != 1:
        return None
    subject, = subjects
    if any(token != subject and (token.head != subject.id or token.role not in {"flat", "compound"})
           for token in leading):
        return None
    actor_ids = {quote.member_id for quote in candidate.quotes if quote.field == "mention"
                 and quote.start == leading[0].start and quote.end == leading[-1].end}
    related_ids = {other.local_id for other in candidate.proposal.facts
                   if isinstance(other.object, ProviderEntityObject)
                   and other.subject_entity_ref == fact.subject_entity_ref
                   and other.object.entity_ref in actor_ids
                   and other.polarity == "positive" and other.commitment == "asserted"
                   and other.attributed_to_entity_ref is None
                   and other.temporal_qualifier_quotes == fact.temporal_qualifier_quotes}
    if not any(quote.member_id in related_ids and quote.field == f"{quote.member_id}.predicate"
               and (quote.start, quote.end) == (anchor.start, anchor.end) for quote in candidate.quotes):
        return None
    return event.start


def normalize_citation_scope(note, proposal, candidate, sentences, selection):
    """Trim an independently grounded fact's quote using local syntax only."""
    source = note["text"]
    repairs = []
    for fact in proposal.facts:
        if (not isinstance(fact.object, ProviderEntityObject) or fact.polarity != "positive"
                or fact.commitment != "asserted" or fact.attributed_to_entity_ref is not None):
            continue
        quotes = {quote.field: quote for quote in candidate.quotes if quote.member_id == fact.local_id}
        assertion = quotes.pop(f"{fact.local_id}.assertion", None)
        anchor = quotes.get(f"{fact.local_id}.predicate")
        if assertion is None or anchor is None:
            continue
        mentions = {quote.member_id: quote for quote in candidate.quotes if quote.field == "mention"}
        endpoints = (mentions[fact.subject_entity_ref], mentions[fact.object.entity_ref])
        required = (*endpoints, *(quote for quote in candidate.quotes
                                  if quote.member_id == fact.local_id and quote != assertion))
        options: list[_ScopeTrim] = []
        for sentence in sentences:
            tokens = tuple(token for token in sentence.tokens if _contains((assertion.start, assertion.end), token))
            if not tokens or (tokens[0].start, tokens[-1].end) != (assertion.start, assertion.end):
                continue
            if any(token.start < boundary < token.end for token in sentence.tokens
                   for boundary in (assertion.start, assertion.end)):
                continue
            end = _nominal_apposition(source, tokens, endpoints)
            if end is not None and not any(end < span.end and span.start < assertion.end
                                            for span in (*sentence.names, *mentions.values())):
                options.append((assertion.start, end, "trailing_nominal_apposition"))
            start = _event_without_actor(source, tokens, fact, endpoints, anchor, candidate)
            if start is not None:
                options.append((start, assertion.end, "event_target_without_actor"))
        valid = [(start, end, rule) for start, end, rule in options
                 if all(_contains((start, end), quote) for quote in required)
                 and _unique_span(source, source[start:end]) == (start, end)]
        if len(valid) != 1:
            continue
        (start, end, rule), = valid
        new_quote = source[start:end]
        replacement = fact.model_copy(update={"assertion_quote": new_quote})
        amended = proposal.model_copy(update={"facts": tuple(replacement if item.local_id == fact.local_id else item
                                                               for item in proposal.facts)})
        rebound = _candidate(note, amended, selection)
        unchanged = tuple(quote for quote in candidate.quotes if quote != assertion)
        current = tuple(quote for quote in rebound.quotes if (quote.member_id, quote.field)
                        != (assertion.member_id, assertion.field))
        if rebound.rejected_members != candidate.rejected_members or current != unchanged:
            continue
        proposal, candidate = amended, rebound
        repairs.append({"member_id": fact.local_id, "rule": rule, "original_quote": assertion.quote,
                        "repaired_quote": new_quote, "start": start, "end": end})
    return proposal, candidate, repairs


_CLOSING_QUOTES = {"”": "“", "»": "«", '"': '"'}
_QUOTE_MARKS = frozenset("\"“”«»‘’‹›„‟")


def _terminal_punctuation_cut(source, sentence, assertion, anchor, attribution):
    """Locate a detachable final full stop or a single attributed quote's closing delimiter."""
    tokens = sentence.tokens
    if not tokens or not _contains((tokens[0].start, tokens[-1].end), assertion):
        return None
    boundary = len(tokens)
    while boundary and tokens[boundary - 1].upos == "PUNCT" and tokens[boundary - 1].role == "punct":
        boundary -= 1
    if not 0 < boundary < len(tokens):
        return None
    final_word = tokens[boundary - 1]
    end = final_word.end
    terminal = tokens[boundary:]
    if assertion.end not in {token.end for token in terminal} or terminal[0].start != end:
        return None
    if any(name.start < assertion.end and name.end > end for name in sentence.names):
        return None

    suffix = source[end:tokens[-1].end]
    if "." in suffix:
        word = source[final_word.start:end]
        if ("Abbr=Yes" in final_word.features or "." in word or len(word) == 1
                or (boundary > 1 and "." in source[tokens[boundary - 2].start:tokens[boundary - 2].end])):
            return None
        if final_word.upos == "PROPN" and word.isalpha() and len(word) <= 4 and not any(
            name.label == "PERSON" and name.start <= final_word.start < end <= name.end for name in sentence.names
        ):
            return None
    if suffix == ".":
        return end

    closing = suffix.strip(".")
    opening = _CLOSING_QUOTES.get(closing)
    if opening is None or suffix not in {closing, f".{closing}", f"{closing}."} or attribution is None:
        return None
    delimiters = [(offset, mark) for offset, mark in enumerate(source[tokens[0].start:end], tokens[0].start)
                  if mark in _QUOTE_MARKS]
    if len(delimiters) != 1:
        return None
    (offset, mark), = delimiters
    if mark == opening and assertion.start <= attribution.start < attribution.end <= offset < anchor.start:
        return end
    return None


def normalize_terminal_punctuation(note, proposal, candidate, sentences, selection):
    """Trim punctuation from an assertion span and leave all other source bindings intact."""
    source = note["text"]
    repairs = []
    for fact in proposal.facts:
        if not isinstance(fact.object, ProviderEntityObject):
            continue
        quotes = {quote.field: quote for quote in candidate.quotes if quote.member_id == fact.local_id}
        assertion = quotes.pop(f"{fact.local_id}.assertion", None)
        anchor = quotes.get(f"{fact.local_id}.predicate")
        if assertion is None or anchor is None:
            continue
        mentions = {quote.member_id: quote for quote in candidate.quotes if quote.field == "mention"}
        attribution = mentions.get(fact.attributed_to_entity_ref) if fact.commitment == "quoted" else None
        endpoints = (mentions[fact.subject_entity_ref], mentions[fact.object.entity_ref])
        required = (*endpoints, *(quote for quote in candidate.quotes
                                  if quote.member_id == fact.local_id and quote != assertion))
        if fact.attributed_to_entity_ref:
            required = (*required, mentions[fact.attributed_to_entity_ref])
        options = [end for sentence in sentences
                   if (end := _terminal_punctuation_cut(source, sentence, assertion, anchor, attribution)) is not None
                   and all(_contains((assertion.start, end), quote) for quote in required)]
        if len(options) != 1:
            continue
        end, = options
        new_quote = source[assertion.start:end]
        if _unique_span(source, new_quote) != (assertion.start, end):
            continue
        replacement = fact.model_copy(update={"assertion_quote": new_quote})
        amended = proposal.model_copy(update={"facts": tuple(replacement if item.local_id == fact.local_id else item
                                                               for item in proposal.facts)})
        rebound = _candidate(note, amended, selection)
        unchanged = tuple(quote for quote in candidate.quotes if quote != assertion)
        current = tuple(quote for quote in rebound.quotes if (quote.member_id, quote.field)
                        != (assertion.member_id, assertion.field))
        if rebound.rejected_members != candidate.rejected_members or current != unchanged:
            continue
        proposal, candidate = amended, rebound
        repairs.append({"member_id": fact.local_id, "rule": "terminal_punctuation",
                        "original_quote": assertion.quote, "repaired_quote": new_quote,
                        "start": assertion.start, "end": end})
    return proposal, candidate, repairs


def _has_bound_event_link(candidate, event_id, predicate, anchor, object_ids, covering):
    """Require support for a distinct edge to survive shortening the target quote."""
    for fact in candidate.proposal.facts:
        if (fact.predicate_id != predicate or fact.subject_entity_ref != event_id
                or not isinstance(fact.object, ProviderEntityObject) or fact.object.entity_ref not in object_ids
                or fact.polarity != "positive" or fact.commitment != "asserted"
                or fact.attributed_to_entity_ref is not None or fact.temporal_qualifier_quotes):
            continue
        quotes = {quote.field: quote for quote in candidate.quotes if quote.member_id == fact.local_id}
        predicate_quote = quotes.get(f"{fact.local_id}.predicate")
        assertion = quotes.get(f"{fact.local_id}.assertion")
        if (predicate_quote is not None and predicate_quote.start == anchor
                and assertion is not None and all(_contains((assertion.start, assertion.end), item) for item in covering)):
            return True
    return False


def _has_direct_object(tokens, verb_id, target):
    pending = [token.id for token in tokens if token.head == verb_id and token.role in {"obj", "iobj"}]
    seen = set()
    while pending:
        identifier = pending.pop()
        if identifier in seen:
            continue
        seen.add(identifier)
        if any(token.id == identifier and _contains((target.start, target.end), token) for token in tokens):
            return True
        pending.extend(token.id for token in tokens if token.head == identifier
                       and token.role in {"flat", "compound", "appos", "nummod"})
    return False


def _event_takes_target(tokens, verb, event, target, candidate, target_id, event_ids):
    if _has_direct_object(tokens, verb.id, target):
        return True
    if event.end > target.start or any(token.head == verb.id and token.role in {"obj", "iobj"} for token in tokens):
        return False

    # In a shared-object coordination, retain both verbs and the object within one quote.
    for conjunct in tokens:
        if not (event.end <= conjunct.start < target.start and conjunct.head == verb.id
                and conjunct.role == "conj" and conjunct.upos == "VERB"):
            continue
        if (any(token.head == conjunct.id and token.role == "nsubj" for token in tokens)
                or not _has_direct_object(tokens, conjunct.id, target)):
            continue
        if any(quote.member_id in event_ids and quote.field == "mention" and quote.start == conjunct.start
               and _has_bound_event_link(candidate, quote.member_id, "target", conjunct.start, {target_id}, ())
               for quote in candidate.quotes):
            return True
    return False


def _target_prefix_cut(source, sentence, fact, assertion, anchor, event, target, candidate, event_ids):
    tokens = sentence.tokens
    if (not tokens or not _contains((tokens[0].start, tokens[-1].end), assertion) or event.start != anchor.start
            or target.start < event.start or event.start <= assertion.start
            or any(token.start < boundary < token.end for token in tokens
                   for boundary in (assertion.start, event.start, assertion.end))):
        return None
    if any(token.role in {"aux", "mark", "advcl", "advmod", "neg", "discourse"}
           or token.relation.endswith(":tmod")
           or {"Polarity=Neg", "PronType=Neg", "Mood=Cnd", "Mood=Sub", "Mood=Imp", "ConjType=Disj"} & token.features
           for token in tokens):
        return None
    verbs = [token for token in tokens if token.start == anchor.start and token.end <= anchor.end
             and token.upos == "VERB" and token.role in {"root", "conj"}]
    leading = tuple(token for token in tokens if _contains((assertion.start, event.start), token))
    if len(verbs) != 1 or not leading or leading[0].start != assertion.start:
        return None
    verb, = verbs
    if not source[leading[-1].end:event.start].isspace():
        return None
    # Dependency role `cc` does not establish whether the conjunction is additive or disjunctive.
    if any(token.upos != "PROPN" for token in leading):
        return None
    subjects = [token for token in tokens if token.head == verb.id and token.relation == "nsubj"]
    if len(subjects) != 1:
        return None
    subject, = subjects
    if subject not in leading or any(token != subject and (token.head != subject.id
                                     or token.role not in {"flat", "compound"}) for token in leading):
        return None
    actor_ids = {quote.member_id for quote in candidate.quotes if quote.field == "mention"
                 and (quote.start, quote.end) == (leading[0].start, leading[-1].end)}
    # The original actor citation retains the removed subject.
    if not _has_bound_event_link(candidate, fact.subject_entity_ref, "performed_by", anchor.start, actor_ids, leading):
        return None
    if not _event_takes_target(tokens, verb, event, target, candidate, fact.object.entity_ref, event_ids):
        return None
    if not _dependency_connected(sentence, ((anchor.start, anchor.end), (target.start, target.end)),
                                 event.start, assertion.end):
        return None
    return event.start


def normalize_target_citations(note, proposal, candidate, sentences, selection):
    """Trim independently grounded leading context, preserving the anchored event and target."""
    source = note["text"]
    repairs = []
    event_ids = {mention.local_id for mention in candidate.proposal.mentions if mention.proposed_type == "event"}
    for fact in proposal.facts:
        if (fact.predicate_id != "target" or fact.subject_entity_ref not in event_ids
                or not isinstance(fact.object, ProviderEntityObject) or fact.polarity != "positive"
                or fact.commitment != "asserted" or fact.attributed_to_entity_ref is not None
                or fact.temporal_qualifier_quotes):
            continue
        quotes = {quote.field: quote for quote in candidate.quotes if quote.member_id == fact.local_id}
        assertion = quotes.pop(f"{fact.local_id}.assertion", None)
        anchor = quotes.get(f"{fact.local_id}.predicate")
        if assertion is None or anchor is None:
            continue
        mentions = {quote.member_id: quote for quote in candidate.quotes if quote.field == "mention"}
        event, target = mentions[fact.subject_entity_ref], mentions[fact.object.entity_ref]
        required = (event, target, *quotes.values())
        options = [start for sentence in sentences if (start := _target_prefix_cut(
            source, sentence, fact, assertion, anchor, event, target, candidate, event_ids)) is not None
            and all(_contains((start, assertion.end), quote) for quote in required)]
        if len(options) != 1:
            continue
        start, = options
        new_quote = source[start:assertion.end]
        if _unique_span(source, new_quote) != (start, assertion.end):
            continue
        replacement = fact.model_copy(update={"assertion_quote": new_quote})
        amended = proposal.model_copy(update={"facts": tuple(replacement if item.local_id == fact.local_id else item
                                                               for item in proposal.facts)})
        rebound = _candidate(note, amended, selection)
        unchanged = tuple(quote for quote in candidate.quotes if quote != assertion)
        current = tuple(quote for quote in rebound.quotes if (quote.member_id, quote.field)
                        != (assertion.member_id, assertion.field))
        if (rebound.rejected_members != candidate.rejected_members or current != unchanged
                or rebound.proposal != candidate.proposal.model_copy(update={"facts": tuple(
                    replacement if item.local_id == fact.local_id else item for item in candidate.proposal.facts
                )})):
            continue
        proposal, candidate = amended, rebound
        repairs.append({"member_id": fact.local_id, "rule": "event_target_leading_context",
                        "original_quote": assertion.quote, "repaired_quote": new_quote,
                        "start": start, "end": assertion.end})
    return proposal, candidate, repairs


def _schedule_tokens(sentence, assertion, event, date, anchor, *, standalone_cue=None, source):
    if not sentence.tokens or not _contains((sentence.tokens[0].start, sentence.tokens[-1].end), assertion):
        return ()
    # Conditional or separately subordinate facts need their original context.
    if any(token.role == "parataxis" or (token.role == "mark" and token.upos == "SCONJ")
           or (token.role == "advcl" and not ("VerbForm=Inf" in token.features
                                             and _contains((event.start, event.end), token)))
           or {"Polarity=Neg", "Mood=Cnd", "Mood=Sub"} & token.features for token in sentence.tokens):
        return ()
    context = (sentence.tokens if standalone_cue is not None else
               (token for token in sentence.tokens if _contains((assertion.start, event.start), token)))
    if any(token.role == "advmod" or (token.role == "aux" and token.relation != "aux:pass"
                                   and "Tense=Fut" not in token.features)
           for token in context):
        return ()
    required = (event, date, anchor)
    start = event.start
    if standalone_cue is not None:
        if any(token.role in {"acl", "ccomp", "conj"} for token in sentence.tokens) or any(
            mark in source[sentence.tokens[0].start:sentence.tokens[-1].end] for mark in _QUOTE_MARKS
        ):
            return ()
        required = (*required, standalone_cue)
        start = assertion.start
    bounds = (start, assertion.end)
    if not all(_contains(bounds, quote) for quote in required):
        return ()
    connected = (event, date, standalone_cue) if standalone_cue is not None else (event, date)
    if not _dependency_connected(sentence, [(quote.start, quote.end) for quote in connected], *bounds):
        return ()
    return tuple(token for token in sentence.tokens if _contains((date.start, date.end), token))


def _other_member_uses_entity(proposal, fact_id, entity_id):
    return (proposal.corrections or proposal.retractions or proposal.identity_operations
            or any(entity_id in (other.subject_entity_ref, other.attributed_to_entity_ref,
                                 getattr(other.object, "entity_ref", None))
                   for other in proposal.facts if other.local_id != fact_id)
            or any(entity_id in role.entity_refs for state in proposal.action_states for role in state.role_bindings))


def _date_without_article(proposal, fact, mention, date, tokens, source, *, standalone=False):
    first, *rest = tokens
    # A syntactically attached definite article may introduce a numeric date.
    if not rest:
        return mention
    head = rest[0]
    numeric_head = head.upos == "NUM" or (standalone and "NumType=Ord" in head.features)
    if (first.start != date.start or rest[-1].end != date.end or not numeric_head
            or first.role != "det" or first.head != rest[0].id
            or not {"Definite=Def", "PronType=Art"} <= first.features
            or not source[first.end:rest[0].start].isspace()):
        return mention
    if _other_member_uses_entity(proposal, fact.local_id, mention.local_id):
        return mention
    date_text = source[rest[0].start:date.end]
    if _unique_span(source, date_text) != (rest[0].start, date.end):
        return mention
    return mention.model_copy(update={"mention_quote": date_text})


def _standalone_event_article_cut(source, sentence, event, assertion, cue, anchor):
    if event.start != assertion.start or any(span.start < event.end and event.start < span.end
                                             for span in sentence.names):
        return None
    tokens = [token for token in sentence.tokens if _contains((event.start, event.end), token)]
    if len(tokens) < 2:
        return None
    article, *remaining = tokens
    if (article.start != event.start or remaining[-1].end != event.end or article.role != "det"
            or article.upos != "DET" or not {"Definite=Def", "PronType=Art"} <= article.features
            or any(token.upos == "PROPN" for token in remaining)):
        return None
    start = remaining[0].start
    heads = [token for token in remaining if token.id == article.head and token.upos == "NOUN"
             and token.role == "nsubj"]
    if (len(heads) != 1 or not source[article.end:start].isspace() or min(cue.start, anchor.start) < start
            or not any(token.id == heads[0].head and token.upos in {"ADJ", "VERB"}
                       and _contains((cue.start, cue.end), token) for token in sentence.tokens)
            or _unique_span(source, source[start:event.end]) != (start, event.end)):
        return None
    return start


_SCHEDULE_CONFIRMATION_LEMMAS = {
    "en": frozenset({"agree", "approve", "commit", "confirm"}),
    "es": frozenset({"acordar", "aprobar", "aprobado", "comprometer", "confirmar", "confirmado"}),
}


def _cuts_schedule_confirmation(sentence, assertion, event, cues, language):
    """Find a confirmation predicate or nominal modifier lost at the cut."""
    lemmas = _SCHEDULE_CONFIRMATION_LEMMAS.get(language, ())
    prefix = (assertion.start, event.start)
    confirmation = [
        token for token in sentence.tokens
        if token.lemma in lemmas and token.upos in {"ADJ", "VERB"} and _contains(prefix, token)
        and any(_contains((cue.start, cue.end), token) for cue in cues)
    ]
    confirmation_ids = {token.id for token in confirmation}
    event_tokens = [token for token in sentence.tokens if _contains((event.start, event.end), token)]
    if any(token.head in confirmation_ids and token.role in {"xcomp", "ccomp", "advcl", "nsubj", "obj"}
           for token in event_tokens):
        return True
    # Stanza can attach an infinitive to the noun modified by the confirmation.
    modified = {token.head for token in confirmation if token.role in {"acl", "amod"}}
    confirmed_nouns = {token.id for token in sentence.tokens
                       if token.id in modified and token.upos == "NOUN" and _contains(prefix, token)}
    return any(token.head in confirmed_nouns and token.role == "acl" and "VerbForm=Inf" in token.features
               for token in event_tokens)


@lru_cache(maxsize=1)
def _past_occurrence_date_markers():
    path = Path(__file__).with_name("past-occurrence-date-markers.training.json")
    return {language: {tuple(marker) for marker in markers}
            for language, markers in json.loads(path.read_bytes()).items()}


def _performed_occurrence_tokens(source, sentence, assertion, actor, event, date, anchor, cue, point_markers, *,
                                 allow_calendar_article_variants=False):
    date_tokens = _schedule_tokens(sentence, assertion, event, date, anchor, standalone_cue=cue, source=source)
    if not date_tokens or not _contains((event.start, event.end), cue):
        return ()
    if not source[actor.end:event.start].isspace():
        return ()
    fronted = allow_calendar_article_variants and date.end <= actor.start
    if fronted:
        if source[date.end:actor.start].strip() != ",":
            return ()
        citation_start = gap_start = assertion.start
    else:
        if date.start < event.end or assertion.start not in (actor.start, event.start):
            return ()
        citation_start, gap_start = event.start, event.end
    if not _contains((citation_start, assertion.end), anchor):
        return ()
    roots = [token for token in sentence.tokens if token.role == "root" and token.upos == "VERB"
             and {"Tense=Past", "VerbForm=Fin"} <= token.features and _contains((cue.start, cue.end), token)]
    actor_tokens = [token for token in sentence.tokens if _contains((actor.start, actor.end), token)]
    if (len(roots) != 1 or not actor_tokens or actor_tokens[0].start != actor.start
            or actor_tokens[-1].end != actor.end or any(token.upos != "PROPN" for token in actor_tokens)):
        return ()
    root, = roots
    subjects = [token for token in actor_tokens if token.head == root.id and token.relation == "nsubj"]
    date_heads = [token for token in date_tokens if token.head == root.id and token.role == "obl"]
    if len(subjects) != 1 or len(date_heads) != 1:
        return ()
    date_head, = date_heads
    gap = [token for token in sentence.tokens if _contains((gap_start, date.start), token)]
    markers = gap
    if allow_calendar_article_variants and gap:
        article = gap[-1]
        if (article.role == "det" and article.upos == "DET" and article.head == date_head.id
                and {"Definite=Def", "PronType=Art"} <= article.features):
            markers = gap[:-1]
    case_tokens = [token for token in sentence.tokens if token.head == date_head.id and token.role == "case"]
    if (markers != case_tokens or tuple(token.lemma for token in markers) not in point_markers
            or source[gap_start:date.start].split() != [source[token.start:token.end] for token in gap]):
        return ()
    subject, = subjects
    if any(token != subject and (token.head != subject.id or token.role not in {"flat", "compound"})
           for token in actor_tokens):
        return ()
    if not _dependency_connected(sentence, [(event.start, event.end), (date.start, date.end)],
                                 citation_start, assertion.end):
        return ()
    return citation_start, date_tokens


def normalize_past_occurrences(note, proposal, candidate, sentences, selection, *, allow_calendar_article_variants=False,
                               trim_fronted_performer_citations=False):
    """Trim a redundant actor from a past date citation and rebind its date."""
    source = note["text"]
    point_markers = _past_occurrence_date_markers().get(note["language"])
    repairs = []
    if point_markers is None:
        return proposal, candidate, repairs
    for fact in candidate.proposal.facts:
        if (fact.predicate_id != "occurred_at" or not isinstance(fact.object, ProviderEntityObject)
                or fact.polarity != "positive" or fact.commitment != "asserted"
                or fact.attributed_to_entity_ref is not None or fact.temporal_qualifier_quotes):
            continue
        mentions = {item.local_id: item for item in candidate.proposal.mentions}
        quotes = {(quote.member_id, quote.field): quote for quote in candidate.quotes}
        event_id, date_id = fact.subject_entity_ref, fact.object.entity_ref
        if mentions[event_id].proposed_type != "event" or mentions[date_id].proposed_type != "time_expression":
            continue
        event, date = quotes[event_id, "mention"], quotes[date_id, "mention"]
        states = [state for state in candidate.proposal.action_states
                  if (quotes[state.local_id, "action"].start, quotes[state.local_id, "action"].end) == (event.start, event.end)]
        performers = [item for item in candidate.proposal.facts
                      if item.predicate_id == "performed_by" and item.subject_entity_ref == event_id]
        if len(states) != 1 or states[0].state_id != "completed" or len(performers) != 1:
            continue
        state, = states
        performer, = performers
        if (not isinstance(performer.object, ProviderEntityObject) or performer.polarity != "positive"
                or performer.commitment != "asserted" or performer.attributed_to_entity_ref is not None
                or performer.temporal_qualifier_quotes or mentions[performer.object.entity_ref].proposed_type != "person"):
            continue
        actor = quotes[performer.object.entity_ref, "mention"]
        performed = quotes[performer.local_id, f"{performer.local_id}.assertion"]
        assertion = quotes[fact.local_id, f"{fact.local_id}.assertion"]
        anchor = quotes[fact.local_id, f"{fact.local_id}.predicate"]
        cue = quotes[state.local_id, "state"]
        if not _contains((performed.start, performed.end), cue):
            continue
        fronted = date.end <= actor.start
        performer_anchor = quotes[performer.local_id, f"{performer.local_id}.predicate"]
        can_trim_performer = (trim_fronted_performer_citations and fronted and performed.start == assertion.start
                              and performed.end == event.end and _contains((actor.start, event.end), performer_anchor))
        options = [option for sentence in sentences if (option := _performed_occurrence_tokens(
            source, sentence, assertion, actor, event, date, anchor, cue, point_markers,
            allow_calendar_article_variants=allow_calendar_article_variants or can_trim_performer,
        ))]
        if len(options) != 1:
            continue
        (start, date_tokens), = options
        end = assertion.end
        evidence = source[start:end]
        if _unique_span(source, evidence) != (start, end):
            continue
        original_date = mentions[date_id]
        date_alias = any(quote.field == "mention" and quote.member_id != date_id and
                         (quote.start, quote.end) == (date.start, date.end) for quote in candidate.quotes)
        amended_date = (original_date if date_alias or (fronted and not allow_calendar_article_variants) else
                        _date_without_article(proposal, fact, original_date, date, date_tokens, source, standalone=True))
        performer_evidence = source[actor.start:event.end] if can_trim_performer else performed.quote
        if can_trim_performer and _unique_span(source, performer_evidence) != (actor.start, event.end):
            performer_evidence = performed.quote
        occurrence_changed = evidence != assertion.quote or amended_date != original_date
        performer_changed = performer_evidence != performed.quote
        if not occurrence_changed and not performer_changed:
            continue
        replacements = {fact.local_id: fact.model_copy(update={"assertion_quote": evidence})}
        allowed = {(fact.local_id, f"{fact.local_id}.assertion"), (date_id, "mention")}
        if performer_changed:
            replacements[performer.local_id] = performer.model_copy(update={"assertion_quote": performer_evidence})
            allowed.add((performer.local_id, f"{performer.local_id}.assertion"))
        amended = proposal.model_copy(update={
            "mentions": tuple(amended_date if item.local_id == date_id else item for item in proposal.mentions),
            "facts": tuple(replacements.get(item.local_id, item) for item in proposal.facts),
        })
        rebound = _candidate(note, amended, selection)
        before = tuple(quote for quote in candidate.quotes if (quote.member_id, quote.field) not in allowed)
        after = tuple(quote for quote in rebound.quotes if (quote.member_id, quote.field) not in allowed)
        if rebound.rejected_members != candidate.rejected_members or after != before:
            continue
        proposal, candidate = amended, rebound
        if occurrence_changed:
            repairs.append({"member_id": fact.local_id, "original_quote": assertion.quote, "repaired_quote": evidence,
                            "start": start, "end": end, "date_member_id": date_id,
                            "original_date": original_date.mention_quote, "repaired_date": amended_date.mention_quote})
        if performer_changed:
            repairs.append({"member_id": performer.local_id, "rule": "fronted_performer_date",
                            "original_quote": performed.quote, "repaired_quote": performer_evidence,
                            "start": actor.start, "end": event.end})
    return proposal, candidate, repairs


def normalize_schedule_evidence(note, proposal, candidate, sentences, selection, *, allow_standalone=False,
                                trim_standalone_event_articles=False, protect_schedule_confirmation=False):
    """Trim supported schedule evidence and rebind a date with a detached article."""
    source = note["text"]
    repairs = []
    for fact in proposal.facts:
        if (fact.predicate_id != "scheduled_for" or not isinstance(fact.object, ProviderEntityObject)
                or fact.polarity != "positive" or fact.commitment != "asserted"
                or fact.attributed_to_entity_ref is not None or fact.temporal_qualifier_quotes):
            continue
        mentions = {item.local_id: item for item in candidate.proposal.mentions}
        event_id, date_id = fact.subject_entity_ref, fact.object.entity_ref
        if event_id not in mentions or date_id not in mentions:
            continue
        if mentions[event_id].proposed_type != "event" or mentions[date_id].proposed_type != "time_expression":
            continue
        quotes = {(quote.member_id, quote.field): quote for quote in candidate.quotes}
        assertion = quotes.get((fact.local_id, f"{fact.local_id}.assertion"))
        if assertion is None:
            continue
        anchor = quotes[fact.local_id, f"{fact.local_id}.predicate"]
        event, date = quotes[event_id, "mention"], quotes[date_id, "mention"]
        action_span = (event.start, event.end)
        states = [state for state in candidate.proposal.action_states if state.state_id == "planned" and
                  (quotes[state.local_id, "action"].start, quotes[state.local_id, "action"].end) == action_span]
        if not states:
            continue
        # Dropped actor and scheduling language must still be present in a bound assignment.
        assignment_cues = [quotes[other.local_id, f"{other.local_id}.predicate"] for other in candidate.proposal.facts
                           if other.predicate_id == "assigned_to" and other.subject_entity_ref == event_id
                           and other.polarity == "positive" and other.commitment == "asserted"
                           and other.attributed_to_entity_ref is None
                           and quotes[other.local_id, f"{other.local_id}.assertion"].start <= assertion.start
                           and event.end <= quotes[other.local_id, f"{other.local_id}.assertion"].end]
        standalone_cue = None
        if not assignment_cues:
            if (not allow_standalone or len(states) != 1 or any(
                other.predicate_id == "assigned_to" and other.subject_entity_ref == event_id for other in proposal.facts
            )):
                continue
            if any(item.local_id not in (event_id, date_id) and item.proposed_type in {"event", "time_expression"}
                   and _contains((assertion.start, assertion.end), quotes[item.local_id, "mention"])
                   for item in candidate.proposal.mentions):
                continue
            standalone_cue = quotes[states[0].local_id, "state"]
            if standalone_cue.start < date.end and date.start < standalone_cue.end:
                continue
        options = [(sentence, tokens) for sentence in sentences
                   if (tokens := _schedule_tokens(sentence, assertion, event, date, anchor,
                                                   standalone_cue=standalone_cue, source=source))]
        if len(options) != 1:
            continue
        (sentence, date_tokens), = options
        start, end = (assertion.start if standalone_cue is not None else event.start), assertion.end
        if protect_schedule_confirmation and assignment_cues and _cuts_schedule_confirmation(
            sentence, assertion, event, [*assignment_cues, *(quotes[state.local_id, "state"] for state in states)],
            note["language"],
        ):
            start = assertion.start
        amended_event = mentions[event_id]
        amended_state = None
        if standalone_cue is not None and trim_standalone_event_articles:
            state, = states
            overlapping_state = any(
                quote.field == "action" and quote.member_id != state.local_id
                and quote.start < event.end and event.start < quote.end for quote in candidate.quotes
            )
            if not _other_member_uses_entity(proposal, fact.local_id, event_id) and not overlapping_state:
                cut = _standalone_event_article_cut(source, sentence, event, assertion, standalone_cue, anchor)
                if cut is not None and any(quote.field == "mention" and quote.member_id != event_id
                                           and quote.start < cut and event.start < quote.end
                                           for quote in candidate.quotes):
                    cut = None
                if cut is not None and state.execution_branch_local_id is None and not state.role_bindings:
                    start = cut
                    event_text = source[start:event.end]
                    amended_event = amended_event.model_copy(update={"mention_quote": event_text})
                    amended_state = state.model_copy(update={"action_anchor_quote": event_text})
        evidence = source[start:end]
        if _unique_span(source, evidence) != (start, end):
            continue
        original_date = mentions[date_id]
        amended_date = _date_without_article(proposal, fact, original_date, date, date_tokens, source,
                                             standalone=standalone_cue is not None)
        if evidence == assertion.quote and amended_date == original_date:
            continue
        replacements = {date_id: amended_date, event_id: amended_event}
        allowed = {(fact.local_id, f"{fact.local_id}.assertion"), (date_id, "mention")}
        updates = {
            "mentions": tuple(replacements.get(mention.local_id, mention) for mention in proposal.mentions),
            "facts": tuple(item.model_copy(update={"assertion_quote": evidence}) if item.local_id == fact.local_id
                           else item for item in proposal.facts),
        }
        if amended_state is not None:
            updates["action_states"] = tuple(amended_state if item.local_id == amended_state.local_id else item
                                             for item in proposal.action_states)
            allowed.update({(event_id, "mention"), (amended_state.local_id, "action")})
        amended = proposal.model_copy(update=updates)
        rebound = _candidate(note, amended, selection)
        original_quotes = tuple(quote for quote in candidate.quotes if (quote.member_id, quote.field) not in allowed)
        rebound_quotes = tuple(quote for quote in rebound.quotes if (quote.member_id, quote.field) not in allowed)
        if (rebound.rejected_members != candidate.rejected_members or rebound_quotes != original_quotes):
            continue
        proposal, candidate = amended, rebound
        repairs.append({"member_id": fact.local_id, "original_quote": assertion.quote, "repaired_quote": evidence,
                        "start": start, "end": end, "date_member_id": date_id,
                        "original_date": original_date.mention_quote, "repaired_date": amended_date.mention_quote,
                        **({"event_member_id": event_id, "original_event": event.quote,
                            "repaired_event": amended_event.mention_quote} if amended_state is not None else {}),
                        **({"standalone": True} if standalone_cue is not None else {})})
    return proposal, candidate, repairs


def replay(notes, baseline, analyzer, *, normalize_articles=False, trim_scope=False, trim_punctuation=False,
           trim_targets=False, repair_stitched=True, protect_assignment_subject=False, repair_schedules=False,
           repair_standalone_schedules=False, trim_standalone_event_articles=False, repair_past_occurrences=False,
           allow_calendar_article_variants=False, trim_fronted_performer_citations=False,
           protect_schedule_confirmation=False):
    """Score original Luna proposals after source-grounding, with no provider calls."""
    rows = baseline["cases"]
    if len(rows) != len(notes) or any((row["id"], row["language"]) != (note["id"], note["language"])
                                      for row, note in zip(rows, notes, strict=True)):
        raise ValueError("one-call report does not match the selected corpus")
    selection = baseline["selection_digest"]
    totals = {group: Counter() for group in ("all", "en", "es")}
    cases = []
    for note, row in zip(notes, rows, strict=True):
        started = perf_counter()
        proposal = (ProviderSemanticProposal.model_validate_json(json.dumps(row["proposal"]))
                    if row["proposal"] is not None else None)
        candidate = _candidate(note, proposal, selection) if proposal is not None else None
        if candidate is not None and candidate.model_dump(mode="json") != row["candidate"]:
            raise ValueError(f"one-call source binding no longer matches {note['id']}")
        repairs = []
        article_repairs = []
        scope_repairs = []
        punctuation_repairs = []
        target_repairs = []
        schedule_repairs = []
        occurrence_repairs = []
        performer_repairs = []
        if candidate is not None:
            sentences = analyzer.analyze(text=note["text"], language=note["language"])
            if repair_stitched:
                proposal, repairs = ground_rejected_facts(note, proposal, candidate, sentences)
                candidate = _candidate(note, proposal, selection)
            if normalize_articles:
                proposal, candidate, article_repairs = normalize_leading_articles(
                    note, proposal, candidate, sentences, selection, protect_assignment_subject=protect_assignment_subject)
            if trim_scope:
                proposal, candidate, scope_repairs = normalize_citation_scope(
                    note, proposal, candidate, sentences, selection)
            if trim_punctuation:
                proposal, candidate, punctuation_repairs = normalize_terminal_punctuation(
                    note, proposal, candidate, sentences, selection)
            if trim_targets:
                proposal, candidate, target_repairs = normalize_target_citations(
                    note, proposal, candidate, sentences, selection)
            if repair_schedules:
                proposal, candidate, schedule_repairs = normalize_schedule_evidence(
                    note, proposal, candidate, sentences, selection, allow_standalone=repair_standalone_schedules,
                    trim_standalone_event_articles=trim_standalone_event_articles,
                    protect_schedule_confirmation=protect_schedule_confirmation)
            if repair_past_occurrences:
                proposal, candidate, occurrence_repairs = normalize_past_occurrences(
                    note, proposal, candidate, sentences, selection,
                    allow_calendar_article_variants=allow_calendar_article_variants,
                    trim_fronted_performer_citations=trim_fronted_performer_citations)
                if trim_fronted_performer_citations:
                    performer_repairs = [repair for repair in occurrence_repairs
                                         if repair.get("rule") == "fronted_performer_date"]
                    occurrence_repairs = [repair for repair in occurrence_repairs
                                          if repair.get("rule") != "fronted_performer_date"]
            accepted = {fact.local_id for fact in candidate.proposal.facts}
            repairs = [repair for repair in repairs if repair["member_id"] in accepted]
        elapsed = round((perf_counter() - started) * 1000, 3)
        counts = graph_scores(note, candidate)
        rejected = list(candidate.rejected_members) if candidate is not None else []
        exact = (row["transport_outcome"] in ("accepted", "abstained") and candidate is not None
                 and not row["transport_rejected_members"] and not rejected and scored_graph_exact(counts))
        case = {**row, "proposal": proposal.model_dump(mode="json") if proposal is not None else None,
                "candidate": candidate.model_dump(mode="json") if candidate is not None else None,
                "binding_rejected_members": rejected, "scored_graph_exact": exact, **counts,
                "elapsed_ms": round(row["elapsed_ms"] + elapsed, 3), "stanza_repairs": repairs,
                "stanza_elapsed_ms": elapsed,
                "additional_provider_attempts": 0}
        if normalize_articles:
            case["article_repairs"] = article_repairs
        if trim_scope:
            case["scope_repairs"] = scope_repairs
        if trim_punctuation:
            case["punctuation_repairs"] = punctuation_repairs
        if trim_targets:
            case["target_repairs"] = target_repairs
        if repair_schedules:
            case["schedule_repairs"] = schedule_repairs
        if repair_past_occurrences:
            case["occurrence_repairs"] = occurrence_repairs
        if trim_fronted_performer_citations:
            case["performer_repairs"] = performer_repairs
        cases.append(case)
        for group in ("all", note["language"]):
            summary = totals[group]
            summary.update(counts)
            summary["notes"] += 1
            summary["provider_attempts"] += row["provider_attempts"]
            summary["additional_provider_attempts"] += 0
            summary["elapsed_ms"] += row["elapsed_ms"] + elapsed
            summary["stanza_elapsed_ms"] += elapsed
            summary[f"outcome_{row['transport_outcome']}"] += 1
            summary["scored_graph_exact_notes"] += int(exact)
            summary["stanza_repairs"] += len(repairs)
            if normalize_articles:
                summary["article_repairs"] += len(article_repairs)
            if trim_scope:
                summary["scope_repairs"] += len(scope_repairs)
            if trim_punctuation:
                summary["punctuation_repairs"] += len(punctuation_repairs)
            if trim_targets:
                summary["target_repairs"] += len(target_repairs)
            if repair_schedules:
                summary["schedule_repairs"] += len(schedule_repairs)
            if repair_past_occurrences:
                summary["occurrence_repairs"] += len(occurrence_repairs)
            if trim_fronted_performer_citations:
                summary["performer_repairs"] += len(performer_repairs)
    scores = {group: {key: round(value, 3) if key.endswith("elapsed_ms") else value
                      for key, value in counts.items()} for group, counts in totals.items()}
    return {"scores": scores, "cases": cases, "stanza_assets": getattr(analyzer, "metadata", {})}
