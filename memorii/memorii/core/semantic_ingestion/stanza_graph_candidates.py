"""Source-bound graph candidates built from Stanza's dependency analysis.

The lexicon offers suggestions, not a closed entity or predicate ontology.
All output remains unverified until independently qualified by the caller.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from importlib.resources import files

from memorii.core.memory_evolution.stanza_native_syntax import NamedSpan, SyntaxSentence, SyntaxToken
from memorii.core.semantic_ingestion.contracts import (
    ProviderActionState, ProviderEntityObject, ProviderFact, ProviderMention,
)
from memorii.core.semantic_ingestion.stanza_candidate_relations import affirmative_scope, suggest_ner_type


@lru_cache(maxsize=1)
def _lexicon() -> dict:
    data = json.loads(files("memorii.core.semantic_ingestion").joinpath(
        "resources/stanza_graph_lexicon.v1.json").read_text("utf-8"))
    if data.get("schema_id") != "memorii.stanza-graph-lexicon.v1":
        raise ValueError("unknown Stanza graph lexicon")
    return data


def is_predicate_alias(candidate: str, canonical: str, language: str) -> bool:
    """Suppress a literal duplicate only when a curated relation claims it."""
    rule = _lexicon()["predicate_cues"].get(canonical, {})
    return candidate.casefold() in rule.get(language, ())


def uncommitted_cues(language: str) -> frozenset[str]:
    return frozenset(_lexicon()["uncommitted_cues"].get(language, ()))


def _event_state(trigger: SyntaxToken, sentence: SyntaxSentence, language: str) -> tuple[str, SyntaxToken] | None:
    """Use tense from the event or its attached auxiliaries, never a sibling."""
    tokens = {token.id: token for token in sentence.tokens}
    future_cues = set(_lexicon()["future_cues"].get(language, ()))
    governing = tokens.get(trigger.head)
    finite = any(feature.startswith("Tense=") or feature == "VerbForm=Fin" for feature in trigger.features)
    if trigger.upos == "VERB" and trigger.relation in {"xcomp", "ccomp"}:
        if governing is None or governing.lemma not in future_cues or finite:
            return None
    carrier = trigger
    if trigger.upos == "NOUN":
        if governing is None or governing.upos != "VERB" or trigger.role not in {"nsubj", "obj", "obl"}:
            return None
        carrier = governing
    local = [carrier, *(token for token in sentence.tokens if token.head == carrier.id and token.role == "aux")]
    future = [token for token in local if "Tense=Fut" in token.features
              or (token != carrier and token.lemma in future_cues)]
    past = [token for token in local if "Tense=Past" in token.features]
    if trigger.upos == "VERB" and not finite and governing is not None and governing.lemma in future_cues \
            and trigger.relation in {"xcomp", "advcl", "csubj"}:
        future.append(governing)
    if future and past:
        return None
    if future:
        return "planned", future[0]
    if past:
        return "completed", past[0]
    return None


@dataclass(frozen=True)
class _Entity:
    start: int
    end: int
    kind: str | None
    identifier_type: str | None = None

    @property
    def key(self) -> str:
        return f"mention:{self.start}:{self.end}"


def _proper_names(tokens: tuple[SyntaxToken, ...], text: str) -> tuple[NamedSpan, ...]:
    groups: list[list[SyntaxToken]] = []
    for token in tokens:
        if token.upos == "PROPN":
            if groups and groups[-1][-1].end <= token.start and text[groups[-1][-1].end:token.start].isspace():
                groups[-1].append(token)
            else:
                groups.append([token])
    return tuple(NamedSpan(group[0].start, group[-1].end, "") for group in groups)


def _numbered_names(tokens: tuple[SyntaxToken, ...], text: str) -> set[tuple[int, int]]:
    """Keep a postposed, flat number with the nominal it identifies."""
    by_id = {token.id: token for token in tokens}
    spans = set()
    for token in tokens:
        head = by_id.get(token.head)
        if head is None or head.upos not in {"NOUN", "PROPN", "NUM"} or head.end >= token.start:
            continue
        prefix, suffix = text[head.start:head.end], text[token.start:token.end]
        if not (prefix.isalnum() and any(char.isalpha() for char in prefix) and suffix[:1].isdecimal()):
            continue
        gap = text[head.end:token.start]
        joined = token.role in {"flat", "compound"} and gap in {"-", "\u2010", "\u2011"} and suffix.isalnum()
        numbered = (token.role == "flat" and token.upos == "NUM" and head.upos != "NUM"
                    and suffix.isdecimal() and gap.isspace() and "\n" not in gap and "\r" not in gap)
        if joined or numbered:
            spans.add((head.start, token.end))
    return spans


def _trim_named_span(name: NamedSpan, tokens: tuple[SyntaxToken, ...], text: str) -> NamedSpan:
    covered = tuple(token for token in tokens if name.start <= token.start < token.end <= name.end)
    if not covered or (covered[0].start, covered[-1].end) != (name.start, name.end):
        return name
    last = covered[-1]
    if (last.role == "case" and last.upos == "PART" and name.start < last.start
            and text[last.start] in {"'", "\u2019"} and text[last.start - 1].isalnum()
            and any(head.id == last.head for head in covered[:-1])):
        return NamedSpan(name.start, last.start, name.label)
    if len(covered) >= 3:
        subject, copula, *proper = covered
        if (subject.upos == "PRON" and subject.role == "nsubj" and copula.role == "cop"
                and subject.head == copula.head and any(token.id == copula.head for token in proper)
                and all(token.upos == "PROPN" for token in proper)):
            return NamedSpan(proper[0].start, name.end, name.label)
    return name


def _identifier_type(text: str, words: list[SyntaxToken], tokens: tuple[SyntaxToken, ...]) -> str | None:
    """Read a type from a nominal designator, never from the format of a code."""
    def adjacent(left: SyntaxToken, right: SyntaxToken) -> bool:
        gap = text[left.end:right.start]
        return gap.isspace() and "\n" not in gap and "\r" not in gap

    first, last = words[0], words[-1]
    surface = text[first.start:last.end]
    if not (any(c.isalpha() for c in surface) and any(c.isdecimal() for c in surface)):
        return None
    # A numbered common noun names its own class. A count before a noun
    # or the letter prefix of a compact code carries no such information.
    if (len(words) == 2 and first.upos == "NOUN" and last.upos == "NUM"
            and last.head == first.id and last.role == "flat"
            and adjacent(first, last) and first.lemma.isalpha()):
        return first.lemma.casefold()
    if first.role not in {"flat", "appos"} or any(c.isspace() for c in surface):
        return None
    head = next((token for token in tokens if token.id == first.head), None)
    if head is None or head.upos != "NOUN" or head.end >= first.start:
        return None
    parts = [token for token in tokens if token.head == head.id and token.role == "compound"
             and token.upos == "NOUN" and token.end <= head.start]
    parts.append(head)
    for part, following in zip(parts, [*parts[1:], first], strict=True):
        if not part.lemma.isalpha() or not adjacent(part, following):
            return None
    return "_".join(part.lemma.casefold() for part in parts)


def _entities(text: str, sentence: SyntaxSentence, language: str,
              prior: dict[str, set[str]], identifier_types: dict[str, set[str]]) -> list[_Entity]:
    tokens = sentence.tokens
    lexicon = _lexicon()
    cues = {word.casefold(): kind for kind, languages in lexicon["entity_cues"].items()
            for word in languages.get(language, ())}
    proper = _proper_names(tokens, text)
    native = tuple(_trim_named_span(name, tokens, text) for name in sentence.names)
    numbered = {(start, end) for start, end in _numbered_names(tokens, text) if all(
        not (start < name.end and name.start < end) or start <= name.start < name.end <= end for name in native
    )}
    names = []
    for name in native:
        covering = next((item for item in proper if item.start <= name.start < name.end <= item.end
                         and sum(other.start < item.end and item.start < other.end
                                 for other in native) == 1), None)
        names.append(NamedSpan(covering.start, covering.end, name.label) if covering else name)
    names.extend(proper)
    names.extend(NamedSpan(start, end, "") for start, end in numbered)
    result: list[_Entity] = []
    for name in sorted(names, key=lambda item: (item.start, -item.end, not item.label)):
        if any(item.start < name.end and name.start < item.end for item in result):
            continue
        words = [token for token in tokens if name.start <= token.start < token.end <= name.end
                 and token.upos != "PUNCT"]
        if not words:
            continue
        # NER occasionally labels an entire clause as one name. A finite
        # predicate with distinct, explicit proper-name arguments is evidence
        # to keep the raw NER span as evidence but not use it as a mention.
        if any(anchor.upos == "VERB"
               and any(feature.startswith("Tense=") or feature == "VerbForm=Fin" for feature in anchor.features)
               and any(word.upos == "PROPN" and word.head == anchor.id and word.role in {"nsubj", "csubj"}
                       for word in words)
               and any(word.upos == "PROPN" and word.head == anchor.id
                       and (word.role in {"obj", "iobj"} or word.relation == "obl:agent") for word in words)
               for anchor in words):
            continue
        if (name.start, name.end) not in numbered:
            while len(words) > 1 and (words[0].lemma in cues or words[0].upos in {"DET", "ADP"}):
                words.pop(0)
            while len(words) > 1 and words[-1].lemma in cues:
                words.pop()
            if len(words) == 1 and words[0].lemma in cues:
                continue
        first, last = words[0].start, words[-1].end
        ids = {word.id for word in words}
        kind_hints = {cues[token.lemma] for token in tokens if token.lemma in cues and token.id not in ids
                      and (token.id == min(ids) - 1 or token.id == max(ids) + 1
                           or (token.head in ids and token.role in {"appos", "compound", "flat"})
                           or (token.head in ids and token.role == "nsubj" and any(
                               other.head in ids and other.relation == "cop" for other in tokens))
                           or any(word.head == token.id and word.role in {"appos", "compound", "flat", "nmod"}
                                  for word in words))}
        known = prior.get(text[first:last].casefold(), set())
        if len(kind_hints) == 1:
            kind = next(iter(kind_hints))
        elif kind_hints:
            kind = suggest_ner_type(name.label) if name.label else None
        elif len(known) == 1:
            kind = next(iter(known))
        else:
            kind = suggest_ner_type(name.label) if name.label else None
        hint = None
        if name.label in {"DATE", "TIME"}:
            kind = "time_expression"
        elif not kind_hints:
            # Only an unambiguous, case-sensitive repeat in this message
            # may inherit the designator of a previously described code.
            quote = text[first:last]
            hint = _identifier_type(text, words, tokens)
            if hint:
                identifier_types.setdefault(quote, set()).add(hint)
            elif (previous := identifier_types.get(quote)) and len(previous) == 1:
                hint = next(iter(previous))
        result.append(_Entity(first, last, kind, hint))
    return result


def _temporal(text: str, sentence: SyntaxSentence, language: str) -> list[_Entity]:
    data = _lexicon()
    cues = set(data["temporal_cues"].get(language, ()))
    modifiers = set(data["temporal_modifiers"].get(language, ()))
    out = [_Entity(name.start, name.end, "time_expression") for name in sentence.names
           if name.label in {"DATE", "TIME"}]
    months = set(data["months"].get(language, ()))
    for index, token in enumerate(sentence.tokens):
        raw = text[token.start:token.end]
        try:
            parsed = date.fromisoformat(raw)
        except ValueError:
            parsed = None
        if parsed is not None and len(raw) == 10:
            out.append(_Entity(token.start, token.end, "time_expression"))
        if (token.upos == "NUM" and index + 2 < len(sentence.tokens)
                and sentence.tokens[index + 1].upos == "ADP"
                and sentence.tokens[index + 2].lemma in months):
            end_index = index + 3
            while end_index < len(sentence.tokens) and sentence.tokens[end_index].upos in {"ADP", "NUM"}:
                end_index += 1
            out.append(_Entity(token.start, sentence.tokens[end_index - 1].end, "time_expression"))
        if token.lemma not in cues:
            continue
        start = token.start
        if index and sentence.tokens[index - 1].lemma in modifiers:
            start = sentence.tokens[index - 1].start
            if index > 1 and sentence.tokens[index - 2].upos == "DET":
                start = sentence.tokens[index - 2].start
        out.append(_Entity(start, token.end, "time_expression"))
    return [item for item in dict.fromkeys(out)
            if not any(other != item and other.start <= item.start < item.end <= other.end for other in out)]


def _related(entity: _Entity, anchor: SyntaxToken, sentence: SyntaxSentence,
             required: frozenset[str] | None = None, *, direct_argument: bool = False) -> bool:
    tokens = {token.id: token for token in sentence.tokens}
    ancestors: set[int] = set()
    parent = anchor
    for _ in range(4):
        if parent.head not in tokens or parent.head in ancestors:
            break
        ancestors.add(parent.head)
        parent = tokens[parent.head]
    for token in sentence.tokens:
        if not entity.start <= token.start < token.end <= entity.end:
            continue
        current = token
        for _ in range(4):
            if required is None and (current.id == anchor.id or current.id in ancestors):
                return True
            if current.head == anchor.id and (current.relation in required if required is not None
                                              else current.role in {"nsubj", "csubj", "obj", "iobj", "obl", "nmod", "advmod", "flat", "compound", "appos"}):
                return True
            if required is None and anchor.upos != "VERB" and current.head == anchor.head and current.role in {"nsubj", "csubj", "obj", "iobj", "obl", "nmod", "advmod"}:
                return True
            continuing = {"flat", "compound", "appos"}
            if not direct_argument:
                continuing.add("nmod")
            if required is None:
                continuing |= {"obj", "iobj", "obl", "acl", "advmod", "nummod"}
            if current.role not in continuing or current.head not in tokens:
                break
            current = tokens[current.head]
    return False


def _unique(entities: list[_Entity], kind: str) -> _Entity | None:
    found = [entity for entity in entities if entity.kind == kind]
    return found[0] if len(found) == 1 else None


def _event(text: str, sentence: SyntaxSentence, language: str, times: list[_Entity]) -> tuple[_Entity, SyntaxToken, str | None, SyntaxToken] | None:
    data = _lexicon()
    tokens = sentence.tokens
    verbs = [token for token in tokens if token.upos == "VERB" and token.lemma in data["event_verbs"].get(language, ())]
    verbs = [token for token in verbs if not (token.lemma in data["future_cues"].get(language, ())
             and any(child.head == token.id and child.upos == "VERB" for child in verbs))]
    nouns = [token for token in tokens if token.upos == "NOUN" and token.lemma in data["event_nouns"].get(language, ())]
    triggers = verbs or nouns
    if len(triggers) != 1:
        return None
    trigger = triggers[0]
    state_evidence = _event_state(trigger, sentence, language)
    if state_evidence is None:
        return None
    state, state_anchor = state_evidence
    surface = nouns[0] if len(nouns) == 1 and trigger.lemma in data["light_verbs"].get(language, ()) else trigger
    included = [surface]
    seen = {surface.id}
    for parent in included:
        roles = {"obj", "compound", "obl", "nmod", "expl"} if parent == surface else {"det", "amod", "compound", "flat", "nmod", "case", "appos", "nummod"}
        for token in tokens:
            time = token.lemma in data["temporal_cues"].get(language, ()) or any(token.start < item.end and item.start < token.end for item in times)
            if token.id not in seen and token.head == parent.id and token.role in roles and not time:
                included.append(token)
                seen.add(token.id)
    return _Entity(min(item.start for item in included), max(item.end for item in included), "event"), trigger, state, state_anchor


def graph_candidates(*, text: str, language: str, sentences: tuple[SyntaxSentence, ...]) -> tuple[tuple[ProviderMention, ...], tuple[ProviderFact, ...], tuple[ProviderActionState, ...]]:
    data = _lexicon()
    all_mentions: list[ProviderMention] = []
    facts: list[ProviderFact] = []
    actions: list[ProviderActionState] = []
    prior: dict[str, set[str]] = {}
    identifier_types: dict[str, set[str]] = {}
    for sentence in sentences:
        tokens = tuple(token for token in sentence.tokens if token.upos != "PUNCT")
        if not tokens:
            continue
        start, end = min(t.start for t in sentence.tokens), max(t.end for t in sentence.tokens)
        context = text[start:end]
        entities = _entities(text, sentence, language, prior, identifier_types)
        scoped = affirmative_scope(text=text, language=language, sentence=sentence,
                                   uncommitted=uncommitted_cues(language))
        if scoped is not None:
            sentence = scoped
            tokens = tuple(token for token in sentence.tokens if token.upos != "PUNCT")
            content_start, content_end = min(t.start for t in tokens), max(t.end for t in tokens)
            clause = text[content_start:content_end]
            temporals = _temporal(text, sentence, language)
            entities = [item for item in entities if item.kind != "time_expression"
                        or not any(other.start <= item.start < item.end <= other.end for other in temporals)]
            entities.extend(temporals)
            event = _event(text, sentence, language, [item for item in entities if item.kind == "time_expression"])
            if event is not None:
                item, trigger, state, state_anchor = event
                if not any(existing.start == item.start and existing.end == item.end for existing in entities):
                    entities.append(item)
                if state is not None:
                    actions.append(ProviderActionState(local_id=f"state:{item.start}:{item.end}", logical_action_local_id=item.key,
                        action_anchor_quote=text[item.start:item.end], state_id=state,
                        state_anchor_quote=text[state_anchor.start:state_anchor.end], assertion_quote=clause, role_bindings=()))

            def add_fact(predicate: str, left: _Entity, right: _Entity, anchor: SyntaxToken, *,
                         endpoints: bool = False, state_anchor: SyntaxToken | None = None) -> None:
                lo = min(left.start, right.start, anchor.start) if endpoints else content_start
                hi = max(left.end, right.end, anchor.end) if endpoints else content_end
                if endpoints and state_anchor is not None:
                    lo, hi = min(lo, state_anchor.start), max(hi, state_anchor.end)
                assertion = text[lo:hi]
                anchor_quote = text[anchor.start:anchor.end]
                if anchor.start < lo or anchor.end > hi or assertion.count(anchor_quote) != 1:
                    return
                facts.append(ProviderFact(local_id=f"edge:{predicate}:{left.start}:{right.start}:{anchor.start}",
                    predicate_id=predicate, subject_entity_ref=left.key, object=ProviderEntityObject(entity_ref=right.key),
                    assertion_quote=assertion, predicate_anchor_quote=anchor_quote, polarity="positive", commitment="asserted"))

            def select(kind: str, anchor: SyntaxToken, required: frozenset[str] | None = None) -> _Entity | None:
                choices = [item for item in entities if item.kind == kind
                           and _related(item, anchor, sentence, required)]
                if len(choices) > 1 and required is None:
                    subjects = [item for item in choices if _related(
                        item, anchor, sentence, frozenset({"nsubj", "csubj"}))]
                    if len(subjects) == 1:
                        return subjects[0]
                return choices[0] if len(choices) == 1 else None

            for predicate, rule in data["predicate_cues"].items():
                for anchor in tokens:
                    if anchor.lemma not in rule.get(language, ()):
                        continue
                    if anchor.upos == "VERB" and rule.get("actor_object"):
                        passive = any(t.head == anchor.id and t.relation == "nsubj:pass" for t in tokens)
                        actor = frozenset({"obl:agent"}) if passive else frozenset({"nsubj", "csubj"})
                        target = frozenset({"nsubj:pass"}) if passive else frozenset({"obj", "iobj"})
                        left, right = select(rule["subject"], anchor, target), select(rule["object"], anchor, actor)
                        if (left is None or right is None) and not passive and anchor.head:
                            left, right = select(rule["subject"], anchor), select(rule["object"], anchor, frozenset({"obl:unmarked"}))
                    else:
                        left, right = select(rule["subject"], anchor), select(rule["object"], anchor)
                    if left is not None and right is not None and left != right:
                        add_fact(predicate, left, right, anchor, endpoints=predicate in {"issued_by", "issued_on"})
                        break
            if event is not None:
                item, trigger, state, state_anchor = event
                roles = [("time_expression", "scheduled_for" if state == "planned" else "occurred_at")]
                if trigger.lemma in data["counterparty_cues"].get(language, ()):
                    roles.append(("organization", "counterparty"))
                if trigger.lemma in data["target_cues"].get(language, ()):
                    roles.append(("service", "target"))
                for kind, predicate in roles:
                    target = _unique(entities, kind)
                    governing = next((word for word in tokens if word.id == trigger.head
                                      and word.lemma in data["future_cues"].get(language, ())), None)
                    if target is not None and (_related(target, trigger, sentence)
                                               or (governing is not None and _related(target, governing, sentence))):
                        add_fact(predicate, item, target, trigger,
                                 endpoints=True,
                                 state_anchor=state_anchor if predicate == "scheduled_for" else None)
                if state is not None:
                    actor_roles = frozenset({"nsubj", "csubj", "nsubj:pass", "obl:arg"})
                    governing = next((word for word in tokens if word.id == trigger.head
                                      and word.lemma in data["future_cues"].get(language, ())), None)
                    actors = [entity for entity in entities if entity != item and entity.kind != "time_expression"
                              and (_related(entity, trigger, sentence, actor_roles)
                                   or (governing is not None and _related(entity, governing, sentence, actor_roles)))]
                    if len(actors) == 1:
                        add_fact("assigned_to" if state == "planned" else "performed_by", item, actors[0], trigger,
                                 endpoints=True)
            dependency = next((token for token in tokens if token.lemma in data["dependency_cues"].get(language, ())), None)
            services = [item for item in entities if item.kind == "service"]
            if dependency is not None and len(services) == 2:
                subjects = [item for item in services if _related(item, dependency, sentence, frozenset({"nsubj"}))]
                if len(subjects) == 1:
                    add_fact("depends_on", subjects[0], next(item for item in services if item != subjects[0]), dependency)
            known_verbs = {cue for rule in data["predicate_cues"].values() for cue in rule.get(language, ())}
            known_verbs.update(data["dependency_cues"].get(language, ()))
            known_verbs.update(data["event_verbs"].get(language, ()))
            known_verbs.update(data["future_cues"].get(language, ()))
            for anchor in tokens:
                if anchor.upos != "VERB" or anchor.lemma in known_verbs:
                    continue
                passive = any(token.head == anchor.id and token.relation == "nsubj:pass" for token in tokens)
                subject_roles = frozenset({"obl:agent"}) if passive else frozenset({"nsubj", "csubj"})
                object_roles = frozenset({"nsubj:pass"}) if passive else frozenset({"obj", "iobj"})
                subjects = [item for item in entities if _related(item, anchor, sentence, subject_roles,
                                                                  direct_argument=True)]
                objects = [item for item in entities if _related(item, anchor, sentence, object_roles,
                                                                 direct_argument=True)]
                if len(subjects) == len(objects) == 1 and subjects[0] != objects[0]:
                    endpoints = {subjects[0].key, objects[0].key}
                    governed = False
                    by_id = {token.id: token for token in tokens}
                    for existing in facts:
                        if (not isinstance(existing.object, ProviderEntityObject)
                                or {existing.subject_entity_ref, existing.object.entity_ref} != endpoints):
                            continue
                        for cue in tokens:
                            if text[cue.start:cue.end] != existing.predicate_anchor_quote:
                                continue
                            node = cue
                            visited: set[int] = set()
                            while node.head in by_id and node.upos != "VERB" and node.id not in visited:
                                visited.add(node.id)
                                if node.head == anchor.id:
                                    governed = True
                                    break
                                node = by_id[node.head]
                    if not governed:
                        add_fact(anchor.lemma, subjects[0], objects[0], anchor)
        for item in entities:
            # Free-form type suggestions must not select typed relation rules.
            all_mentions.append(ProviderMention(local_id=item.key, mention_quote=text[item.start:item.end],
                mention_context_quote=context, proposed_type=item.identifier_type or item.kind))
            if item.kind:
                prior.setdefault(text[item.start:item.end].casefold(), set()).add(item.kind)
    return tuple(all_mentions), tuple(facts), tuple(actions)
