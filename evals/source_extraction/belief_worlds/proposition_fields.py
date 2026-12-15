"""Restrict supplemental field questions to shared predicted proposition evidence."""

from __future__ import annotations

from dataclasses import dataclass, replace

from memorii.core.semantic_ingestion.belief_entity_contracts import SourceSpan
from memorii.core.semantic_ingestion.participant_typing import _check, _position
from memorii.core.semantic_ingestion.proposition_mapping import Proposition
from memorii.core.semantic_ingestion.referent_fields import FieldExamination
from memorii.core.semantic_ingestion.relationship_evidence import contains, literal_span
from memorii.core.semantic_ingestion.relationship_prompts import FieldReference
from memorii.core.semantic_ingestion.schema_population import SchemaPopulation

from .referent_recovery import PAGE_SIZE


@dataclass(frozen=True)
class PropositionFields:
    pages: tuple[FieldExamination, ...]
    audit: dict
    _text: str
    _proofs: dict[tuple[int, int, int], tuple[SourceSpan, ...]]

    @classmethod
    def prepare(cls, compiler: SchemaPopulation, propositions: tuple[Proposition, ...],
                pages: list[FieldExamination]) -> PropositionFields:
        _check(compiler.message)
        for p in propositions:
            _position(compiler.message, p.proof)
            for participant, _ in p.participants:
                _position(compiler.message, participant)
                if not contains(p.proof, participant):
                    raise ValueError("Participant outside proposition")

        # Match the selected source occurrences, even when selection refined a participant's span.
        slots = compiler._empty().catalogue.slots
        coverage = {i: {n for n, p in enumerate(propositions, 1) if contains(p.proof, slot.span)}
                    for i, slot in enumerate(slots, 1)}
        allowed = {(q.owner, q.slot): set(q.targets)
                   for page in FieldExamination.pages(compiler) for q in page.questions}
        proofs = {}
        witnesses = []
        questions = []
        for page in pages:
            if page.compiler != compiler:
                raise ValueError("Field page belongs to a different source or catalogue")
            for q in page.questions:
                valid = allowed.pop((q.owner, q.slot), set())
                if not q.targets or len(set(q.targets)) != len(q.targets) or not valid.issuperset(q.targets):
                    raise ValueError("Invalid or repeated field question")
                targets = []
                for target in q.targets:
                    shared = sorted(coverage[q.owner] & coverage[target])
                    if shared:
                        targets.append(target)
                        proofs[q.owner, q.slot, target] = tuple(propositions[n - 1].proof for n in shared)
                        witnesses.append({"owner": q.owner, "slot": q.slot, "target": target, "propositions": shared})
                if targets:
                    questions.append(replace(q, targets=tuple(targets)))

        filtered = tuple(FieldExamination(compiler, tuple(questions[i:i + PAGE_SIZE]))
                         for i in range(0, len(questions), PAGE_SIZE))
        audit = {"questions_before": sum(len(p.questions) for p in pages),
                 "targets_before": sum(len(q.targets) for p in pages for q in p.questions),
                 "questions_after": len(questions), "targets_after": len(proofs), "witnesses": witnesses}
        return cls(filtered, audit, compiler.message.text, proofs)

    def accepts(self, ref: FieldReference) -> bool:
        """Check the original citation before the ordinary endpoint binder and repair."""
        proofs = self._proofs.get((ref.owner, ref.slot, ref.target), ())
        citation = literal_span(self._text, ref.evidence, ref.occurrence)
        return citation is not None and any(citation.start < p.end and p.start < citation.end for p in proofs)
