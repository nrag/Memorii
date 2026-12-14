"""Detached proposition participants and schema choices over immutable source occurrences."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256

from .belief_entity_contracts import (
    ExtractionResult,
    ProviderDispatchBounds,
    ReadContext,
    SourceDiagnostics,
    SourceMessage,
    SourceReference,
    SourceSpan,
)
from .context_prompts import _decode
from .context_review import _indices, _label
from .grounded_candidates import validate_source
from .relationship_candidates import _ordinal, prepare_catalogue
from .relationship_evidence import bounds, contains, literal_span
from .relationship_prompts import (
    CatalogueMention,
    CatalogueReply,
    ContextualTypingReply,
    ParticipantDiscoveryReply,
)
from .schema_population import BusinessSchema

DISCOVERY = "participant_discovery"
TYPING = "contextual_typing"
PAGE_SIZE = 16


def _position(message: SourceMessage, span: SourceSpan) -> int:
    occurrence = _ordinal(message.text, span)
    if occurrence is None:
        raise ValueError("Mention is not a literal source occurrence")
    return occurrence


def _check(message: SourceMessage) -> None:
    if sha256(message.text.encode()).hexdigest() != message.digest:
        raise ValueError("Stale participant source")


def _view(message: SourceMessage, labels: dict[SourceSpan, str | None]) -> ExtractionResult:
    # Rebuild detached candidates. No inherited references, qualifications or links.
    source = ExtractionResult(
        source=SourceReference.from_message(message),
        read_context=ReadContext(scope=message.scope, status="unavailable", reason="detached_trial"),
        extractor_policy="participant_typing", outcome="partial",
        source_diagnostics=SourceDiagnostics(),
        provider_dispatch_bounds=ProviderDispatchBounds(lower=0, upper=0),
    )
    rows = [CatalogueMention(quote=s.quote, occurrence=_position(message, s), label=labels[s])
            for s in sorted(labels, key=bounds)]
    catalogue = prepare_catalogue(message, source, (), ()).bind(CatalogueReply(mentions=rows))
    if catalogue.rejections or len(catalogue.expanded.entities) != len(labels):
        raise ValueError("Participant catalogue failed to bind exactly")
    validate_source(message, catalogue.expanded)
    return catalogue.expanded


@dataclass(frozen=True)
class Participants:
    view: ExtractionResult
    receipts: tuple[dict, ...]


@dataclass(frozen=True)
class ParticipantDiscovery:
    message: SourceMessage

    def observation(self) -> dict[str, object]:
        _check(self.message)
        return {"source_text": self.message.text}

    def bind(self, text: str) -> Participants:
        data = ParticipantDiscoveryReply.model_validate(_decode(text))
        labels: dict[SourceSpan, set[str]] = defaultdict(set)
        receipts: list[dict] = []
        for ordinal, row in enumerate(data.propositions, 1):
            proof = literal_span(self.message.text, row.evidence, row.occurrence)
            for number, item in enumerate(row.participants, 1):
                mention = literal_span(self.message.text, item.quote, item.occurrence)
                trace = {"proposition": ordinal, "participant": number}
                if proof is None or mention is None or not contains(proof, mention):
                    receipts.append({**trace, "reason": "invalid_evidence" if proof is None else
                                     "invalid_mention" if mention is None else "outside_proposition"})
                    continue
                try:
                    _label(item.role)
                    label = _label(item.label)
                except ValueError:
                    receipts.append({**trace, "reason": "invalid_role_or_type"})
                    continue
                choices = labels[mention]
                if label is not None:
                    choices.add(label)
                receipts.append({**trace, "mention": bounds(mention), "evidence": bounds(proof),
                                 "role": item.role, "label": label})
        # Distinct roles can reuse one occurrence. Conflicting class proposals abstain.
        selected = {s: next(iter(options)) if len(options) == 1 else None for s, options in labels.items()}
        return Participants(_view(self.message, selected), tuple(receipts))


@dataclass(frozen=True)
class ClassSignature:
    name: str
    fields: tuple[str, ...]
    references: tuple[str, ...]


def signatures(schema: BusinessSchema) -> tuple[ClassSignature, ...]:
    return tuple(ClassSignature(
        name, tuple(f"{key}: {kind}" for key, kind in sorted(obj.values.items())),
        tuple(f"{key} -> {', '.join(sorted(targets))}" for key, targets in sorted(obj.references.items())),
    ) for name, obj in sorted(schema.objects.items()))


def _spans(view: ExtractionResult) -> list[SourceSpan]:
    unique = {bounds(e.span): e.span for e in view.entities}
    return [unique[key] for key in sorted(unique)]


@dataclass(frozen=True)
class RoleHint:
    mention: SourceSpan
    proposition: SourceSpan
    role: str


@dataclass(frozen=True)
class ContextualTyping:
    message: SourceMessage
    mentions: tuple[SourceSpan, ...]
    classes: tuple[ClassSignature, ...]
    hints: tuple[RoleHint, ...] = ()

    @classmethod
    def pages(cls, message: SourceMessage, view: ExtractionResult,
              schema: BusinessSchema, hints: tuple[RoleHint, ...] = ()) -> tuple[ContextualTyping, ...]:
        validate_source(message, view)
        spans = _spans(view)
        for hint in hints:
            if hint.mention not in spans or not contains(hint.proposition, hint.mention):
                raise ValueError("Participant outside the nominated proposition")
            _label(hint.role)
            _position(message, hint.proposition)
        classes = signatures(schema)
        return tuple(cls(message, tuple(spans[i:i + PAGE_SIZE]), classes, hints)
                     for i in range(0, len(spans), PAGE_SIZE))

    def observation(self) -> dict[str, object]:
        _check(self.message)
        return {
            "source_text": self.message.text,
            "mentions": [{"index": i, "quote": span.quote, "occurrence": _position(self.message, span),
                          "contexts": [{"role": hint.role, "evidence": hint.proposition.quote,
                                        "occurrence": _position(self.message, hint.proposition)}
                                       for hint in self.hints if hint.mention == span]}
                         for i, span in enumerate(self.mentions, 1)],
            "classes": [{"index": i, "name": row.name, "fields": list(row.fields),
                         "references": list(row.references)} for i, row in enumerate(self.classes, 1)],
        }

    def bind(self, text: str) -> Participants:
        data = ContextualTypingReply.model_validate(_decode(text))
        _indices([row.index for row in data.decisions], len(self.mentions))
        selected: dict[SourceSpan, str | None] = {}
        receipts: list[dict] = []
        for row in data.decisions:
            span = self.mentions[row.index - 1]
            trace = {"index": row.index, "mention": bounds(span), "choice": row.choice}
            selected[span] = None
            if row.choice is None:
                if row.evidence is not None or row.occurrence is not None:
                    raise ValueError("Abstention must omit evidence")
                receipts.append({**trace, "abstained": True})
                continue
            if row.choice > len(self.classes) or row.evidence is None or row.occurrence is None:
                raise ValueError("Expected an offered class and complete evidence")
            proof = literal_span(self.message.text, row.evidence, row.occurrence)
            if proof is None or not contains(proof, span):
                receipts.append({**trace, "reason": "unbound_type_evidence"})
                continue
            selected[span] = self.classes[row.choice - 1].name
            receipts.append({**trace, "evidence": bounds(proof)})
        return Participants(_view(self.message, selected), tuple(receipts))

    @staticmethod
    def merge(message: SourceMessage, original: ExtractionResult,
              results: list[ExtractionResult]) -> ExtractionResult:
        validate_source(message, original)
        before = _spans(original)
        labels: dict[SourceSpan, str | None] = {}
        for page in results:
            validate_source(message, page)
            for ent in page.entities:
                if ent.span in labels:
                    raise ValueError("Repeated typing occurrence")
                labels[ent.span] = ent.proposed_type
        if list(labels) != before:
            raise ValueError("Typing changed the occurrence set or order")
        return _view(message, labels)
