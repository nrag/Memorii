"""Source-local referent alternatives and explicit examination of schema references."""

from __future__ import annotations

from dataclasses import dataclass

from .belief_entity_contracts import ExtractionResult, SourceMessage, SourceSpan
from .context_prompts import _decode
from .grounded_candidates import validate_source
from .participant_typing import RoleHint, _position, _view
from .relationship_evidence import bounds, contains, literal_span
from .relationship_prompts import FieldExaminationReply, FieldReference, ReferentReply
from .schema_population import SchemaPopulation


@dataclass(frozen=True)
class Anchor:
    span: SourceSpan
    label: str
    group: int
    retained: bool
    contexts: tuple[RoleHint, ...]


@dataclass(frozen=True)
class ReferentSelection:
    message: SourceMessage
    candidates: tuple[Anchor, ...]

    @classmethod
    def prepare(cls, message: SourceMessage, views: tuple[ExtractionResult, ...],
                hints: tuple[RoleHint, ...]) -> ReferentSelection:
        choices: dict[tuple[SourceSpan, str], bool] = {}
        for i, view in enumerate(views):
            validate_source(message, view)
            for entity in view.entities:
                if entity.proposed_type is not None:
                    choices.setdefault((entity.span, entity.proposed_type), i == 0)
        for hint in hints:
            _position(message, hint.proposition)
            _position(message, hint.mention)
            if not contains(hint.proposition, hint.mention):
                raise ValueError("Role outside proposition")
        if len(choices) > 64:
            raise ValueError("Referent candidate budget exceeded")
        # Overlap suggests competing readings, never an identity merge.
        group = right = 0
        anchors = []
        for span, label in sorted(choices, key=lambda r: (bounds(r[0]), r[1])):
            if span.start >= right:
                group += 1
            right = max(right, span.end)
            anchors.append(Anchor(span, label, group, choices[span, label],
                                  tuple(h for h in hints if h.mention == span)))
        return cls(message, tuple(anchors))

    def observation(self) -> dict[str, object]:
        return {"source_text": self.message.text, "candidates": [
            {"index": i, "group": c.group, "retained": c.retained, "quote": c.span.quote,
             "occurrence": _position(self.message, c.span), "label": c.label,
             "contexts": [{"role": h.role, "evidence": h.proposition.quote} for h in c.contexts]}
            for i, c in enumerate(self.candidates, 1)]}

    def bind(self, text: str) -> ExtractionResult:
        reply = ReferentReply.model_validate(_decode(text))
        covered = [c.index for c in reply.selections] + reply.discard
        if sorted(covered) != list(range(1, len(self.candidates) + 1)):
            raise ValueError("Every source candidate needs one decision")
        selected: dict[SourceSpan, str | None] = {}
        for choice in reply.selections:
            anchor = self.candidates[choice.index - 1]
            span = literal_span(self.message.text, choice.quote, choice.occurrence)
            if span is None or not (contains(anchor.span, span) or contains(span, anchor.span)):
                raise ValueError("Refinement must stay at its source occurrence")
            if span in selected:
                raise ValueError("Duplicate selected occurrence")
            selected[span] = anchor.label
        return _view(self.message, selected)


@dataclass(frozen=True)
class Question:
    owner: int
    slot: int
    targets: tuple[int, ...]


class FieldDecisionError(ValueError):
    """Only catalogue positions and fixed diagnostic codes may reach reports."""

    def __init__(self, reason: str, question: int, field: str) -> None:
        self.code = f"field/{question}/{field}/{reason}"
        super().__init__(self.code)


@dataclass(frozen=True)
class FieldExamination:
    compiler: SchemaPopulation
    questions: tuple[Question, ...]

    @classmethod
    def pages(cls, compiler: SchemaPopulation) -> tuple[FieldExamination, ...]:
        questions = []
        for owner, mention in enumerate(compiler.mentions, 1):
            for slot, field in enumerate(compiler.fields, 1):
                if field.owner_type != mention.label or not field.targets:
                    continue
                targets = tuple(i for i, other in enumerate(compiler.mentions, 1)
                                if i != owner and other.label in field.targets)
                if targets:
                    questions.append(Question(owner, slot, targets))
        # Keep all targets of one field together. Never truncate a long catalogue.
        return tuple(cls(compiler, tuple(questions[i:i+32])) for i in range(0, len(questions), 32))

    def observation(self) -> dict[str, object]:
        return {"source_text": self.compiler.message.text,
                "mentions": self.compiler.observation()["mentions"],
                "questions": [{"index": i, "owner": q.owner,
                               "field": self.compiler.fields[q.slot - 1].name,
                               "targets": list(q.targets)} for i, q in enumerate(self.questions, 1)]}

    def bind(self, text: str) -> tuple[FieldReference, ...]:
        answer = FieldExaminationReply.model_validate(_decode(text))
        # Several targets, or a reported disagreement, can share a field.
        answered = {a.question for a in answer.answers}
        coverage = [*answered, *answer.insufficient, *answer.inapplicable]
        for index in coverage:
            if index > len(self.questions):
                raise FieldDecisionError("out_of_range", index, "question")
            if coverage.count(index) > 1:
                raise FieldDecisionError("conflict", index, "disposition")
        for index in range(1, len(self.questions) + 1):
            if index not in coverage:
                raise FieldDecisionError("missing", index, "disposition")
        refs: list[FieldReference] = []
        seen = set()
        for row in answer.answers:
            question = self.questions[row.question - 1]
            if row.target not in question.targets:
                raise FieldDecisionError("not_offered", row.question, "target")
            if row.attribution and row.attribution > len(self.compiler.mentions):
                raise FieldDecisionError("out_of_range", row.question, "attribution")
            key = (row.question, row.target, row.polarity, row.modality, row.attribution)
            if key in seen:
                raise FieldDecisionError("duplicate", row.question, "answer")
            seen.add(key)
            refs.append(FieldReference(owner=question.owner, slot=question.slot,
                                       **row.model_dump(exclude={"question"})))
        return tuple(refs)
