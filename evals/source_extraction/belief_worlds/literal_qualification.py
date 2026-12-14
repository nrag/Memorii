"""Independent literal assertion checks. Only the enrolled qualifier has authority."""

from __future__ import annotations

from dataclasses import dataclass

from belief_extractor_eval_fixture import rule_pack
from memorii.core.memory_evolution.stanza_native_syntax import (
    SyntaxSentence,
    SyntaxToken,
)
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    RelationshipProposal,
    SourceMessage,
    SourceReference,
    SourceSpan,
)
from memorii.core.semantic_ingestion.belief_entity_qualification import (
    qualify_candidate,
)
from memorii.core.semantic_ingestion.context_review import _operands
from memorii.core.semantic_ingestion.contracts import (
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.grounded_candidates import validate_source
from memorii.core.semantic_ingestion.relationship_candidates import _ordinal
from memorii.core.semantic_ingestion.relationship_evidence import bounds, contains
from memorii.core.semantic_ingestion.relationship_guidance import _paths
from memorii.core.semantic_ingestion.semantic_typing import _direct
from memorii.core.semantic_ingestion.stanza_luna_fewshot_adapter import (
    _occurrence_context,
)
from memorii.core.semantic_ingestion.stanza_only_candidate import (
    create_stanza_only_candidate,
)

from .discovery_session import _digest


@dataclass(frozen=True)
class LiteralAssertion:
    subject: SourceSpan
    verb: SourceSpan
    target: SourceSpan
    lemma: str
    clause: SourceSpan
    adjuncts: tuple[SourceSpan, ...]


def _read(text: str, sentence: SyntaxSentence) -> LiteralAssertion | None:
    """Read the source without any candidate terms, graph state or expected answers."""
    tokens = sentence.tokens
    paths = _paths(sentence, len(text))
    roots = [t for t in tokens if t.head == 0]
    if len(roots) != 1:
        return None
    root = roots[0]
    if (root.upos != "VERB" or not root.lemma.isalpha()
            or not {"VerbForm=Fin", "Mood=Ind"} <= root.features
            or {"Voice=Pass", "Polarity=Neg", "Tense=Fut"} & root.features):
        return None
    subjects = [t for t in tokens if t.head == root.id and t.relation == "nsubj"]
    objects = [t for t in tokens if t.head == root.id and t.relation == "obj"]
    if len(subjects) != 1 or len(objects) != 1:
        return None
    # Keep nominal adjuncts in the evidence and withhold them from the simple
    # assertion check. Never strip auxiliaries, attribution or dependent clauses.
    adjuncts = [t for t in tokens if t.head == root.id and t.role == "obl"]
    for token in tokens:
        if token.role == "punct":
            gap = text[token.start:token.end]
            if gap == "-" and token.start > 0 and token.end < len(text) and (
                text[token.start-1].isalnum() and text[token.end].isalnum()
            ):
                continue
            if token != tokens[-1] or gap not in {".", "。"}:
                return None
        elif token != root and token not in (*subjects, *objects, *adjuncts):
            nominal = {"det", "amod", "compound", "flat", "nummod", "nmod", "case"}
            if any(a.id in paths[token.id] for a in adjuncts):
                nominal.update({"cc", "conj"})
            if (token.role not in nominal or token.head == root.id or token.upos in {"AUX", "VERB"}
                    or token.relation == "compound:prt"):
                return None
        if token.features & {"PronType=Neg", "PronType=Int", "Polarity=Neg"}:
            return None

    def span(first: SyntaxToken, last: SyntaxToken) -> SourceSpan:
        return SourceSpan(start=first.start, end=last.end, quote=text[first.start:last.end])

    def operand(head: SyntaxToken) -> SourceSpan | None:
        group = [t for t in tokens if head.id in paths[t.id]]
        if any(t not in group for t in tokens if group[0].start <= t.start < group[-1].end):
            return None
        return span(group[0], group[-1])

    subject, target = operand(subjects[0]), operand(objects[0])
    extra = tuple(operand(t) for t in adjuncts)
    retained = tuple(x for x in extra if x is not None)
    if not subject or not target or len(extra) != len(retained):
        return None
    end = tokens[-2] if tokens[-1].role == "punct" else tokens[-1]
    return LiteralAssertion(subject, span(root, root), target, root.lemma, span(tokens[0], end), retained)


def _host(message: SourceMessage, edge: RelationshipProposal, proof: LiteralAssertion) -> str:
    if not message.language:
        raise ValueError("Expected a source language")
    mentions = []
    for ref, span in (("subject", proof.subject), ("target", proof.target)):
        ordinal = _ordinal(message.text, span)
        context = _occurrence_context(message.text, span.quote, ordinal) if ordinal else None
        if context is None:
            return "ambiguous_operand"
        mentions.append(ProviderMention(local_id=ref, mention_quote=span.quote, mention_context_quote=context))
    fact = ProviderFact(local_id="claim", subject_entity_ref="subject", object=ProviderEntityObject(entity_ref="target"),
                        predicate_id=edge.predicate, assertion_quote=edge.span.quote, predicate_anchor_quote=proof.verb.quote,
                        polarity=edge.polarity, commitment=edge.modality)
    proposal = ProviderSemanticProposal(mentions=tuple(mentions), facts=(fact,), abstained=False)
    candidate = create_stanza_only_candidate(
        source_id=message.source_id, source_digest=message.digest, source_text=message.text,
        source_start=0, source_end=len(message.text), language=message.language,
        selection_digest=_digest(proposal.model_dump(mode="json")), origin="luna", proposal=proposal,
    )
    if candidate.rejected_members:
        return "candidate_binding"
    # Rebinding through a unique substring must identify exactly the source occurrence we read.
    quotes = {(q.member_id, q.field): (q.start, q.end) for q in candidate.quotes}
    if any(quotes.get(key) != bounds(span) for key, span in (
        (("subject", "mention"), proof.subject), (("target", "mention"), proof.target),
        (("claim", "claim.assertion"), edge.span), (("claim", "claim.predicate"), proof.verb),
    )):
        return "changed_occurrence"
    _, _, diagnostics, _ = qualify_candidate(message, candidate, rule_pack(message.language))
    diagnostic, = diagnostics
    return diagnostic.reason


@dataclass(frozen=True)
class LiteralQualifier:
    source: SourceReference
    readings: tuple[LiteralAssertion, ...]

    @classmethod
    def read(cls, message: SourceMessage, syntax: tuple[SyntaxSentence, ...]) -> LiteralQualifier:
        source = SourceReference.from_message(message)
        if not _direct(source) or not message.origin or message.origin.source_class != message.source_class:
            return cls(source, ())
        return cls(source, tuple(row for sentence in syntax if (row := _read(message.text, sentence))))

    def check(self, message: SourceMessage, view: ExtractionResult) -> list[dict]:
        validate_source(message, view)
        if self.source != view.source:
            raise ValueError("Literal reader belongs to a different source")
        records = []
        for edge in view.relationships:
            result = {"member": edge.member_id, "host_status": edge.qualification,
                      "reason": "protected_or_unbound", "shadow_support": False}
            records.append(result)
            pair = _operands(edge, view.entities, message.text)
            if pair is None:
                continue
            if (edge.polarity != "positive" or edge.modality != "asserted" or edge.basis != "direct"
                    or edge.attributed_to or edge.qualifiers or edge.interval.precision != "unknown"
                    or edge.assessment.prior_status == "disputed"):
                result.update(reason="unsupported_force_or_scope")
                continue
            readings = [p for p in self.readings if contains(edge.span, p.verb)]
            if len(readings) != 1:
                result.update(reason="no_unique_literal_clause")
                continue
            proof, = readings
            result.update(clause=bounds(proof.clause), subject=bounds(proof.subject),
                          target=bounds(proof.target), adjuncts=[bounds(x) for x in proof.adjuncts])
            if (edge.span.start != proof.clause.start or not contains(edge.span, proof.clause)
                    or message.text[proof.clause.end:edge.span.end] not in {"", ".", "。"}):
                result.update(reason="clause_mismatch")
            elif (pair[0].span, pair[1].span) != (proof.subject, proof.target):
                result.update(reason="operand_or_direction_mismatch")
            elif edge.predicate.casefold() not in {proof.verb.quote.casefold(), proof.lemma.casefold()}:
                result.update(reason="predicate_mismatch")
            else:
                host = _host(message, edge, proof)
                bound = host in {"unsupported_source_form", "matched_source_rule"}
                result.update(host_check=host, anchor=bounds(proof.verb), literal_roles_bound=bound,
                              reason="unresolved_adjuncts" if bound and proof.adjuncts else host,
                              shadow_support=bound and not proof.adjuncts)
        return records
