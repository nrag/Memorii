"""Conservative typed clause evidence over a real source-bound analysis.

This builds structural evidence, not an authority to commit semantic facts.
An enrolled capability must compare genuinely independent analyzer results and
verify that their manifests, source bytes, scope and writer authority match.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from unicodedata import category, name

from memorii.core.semantic_ingestion.contracts import (
    ClauseAnalysis,
    ClauseArgument,
    LinguisticAnalysis,
    ProjectionTextSpan,
    SegmentLocalTextSpan,
    SourceSpanReference,
)


@dataclass(frozen=True)
class LiteralStructurePolicy:
    """Parser-specific structural labels supplied by the selected model pack."""

    subject_dependencies: frozenset[str]
    object_dependencies: frozenset[str]
    argument_dependencies: frozenset[str]
    terminal_punctuation: frozenset[str]

    def __post_init__(self) -> None:
        if (
            not self.subject_dependencies or not self.object_dependencies
            or self.subject_dependencies & self.object_dependencies
            or any(not value for value in self.subject_dependencies | self.object_dependencies | self.argument_dependencies)
            or any(
                not mark or any(
                    char.isalnum() or char in "\"'`" or category(char) in {"Pi", "Pf"}
                    or "QUESTION MARK" in name(char, "") for char in mark
                )
                for mark in self.terminal_punctuation
            )
        ):
            raise ValueError("literal structure policy is invalid")


def build_source_literal_clauses(
    *, analysis: LinguisticAnalysis, context: SourceSpanReference, source_text: str, policy: LiteralStructurePolicy,
) -> LinguisticAnalysis:
    """Derive source-bound direct-clause evidence or retain an unresolved analysis.

    Only an unambiguous one-verb, one-subject, one-object structure without
    unaccounted tokens or explicit negative features is represented as active.
    Predicate meaning remains the exact source wording; inferred relation
    labels and all more complex scope require a separate qualified capability.
    """
    if analysis.source_id != context.source_id:
        raise ValueError("linguistic analysis belongs to another source")
    width = context.projection_span.end - context.projection_span.start
    if (
        len(source_text) != width
        or sha256(source_text.encode("utf-8")).hexdigest() != context.projection_span.substring_digest
    ):
        raise ValueError("source text does not match its context span")
    tokens = analysis.tokens
    by_id = {token.token_id: token for token in tokens}
    for token in tokens:
        span = token.source_span
        start = span.projection_span.start - context.projection_span.start
        end = span.projection_span.end - context.projection_span.start
        if (
            span.projection_digest != context.projection_digest
            or span.projection_segment_id != context.projection_segment_id
            or span.retained_text_artifact != context.retained_text_artifact
            or span.text_mapping_proof != context.text_mapping_proof
            or not 0 <= start < end <= width
            or source_text[start:end] != token.surface_text
            or sha256(token.surface_text.encode("utf-8")).hexdigest() != span.projection_span.substring_digest
        ):
            raise ValueError("linguistic token is not bound to the supplied source")
    basic = tuple(arc for arc in analysis.dependencies if not arc.enhanced)
    roots = [arc for arc in basic if arc.governor_token_id is None]
    clauses: tuple[ClauseAnalysis, ...] = ()
    if analysis.status == "complete" and len(roots) == 1:
        root = by_id[roots[0].dependent_token_id]
        children = [arc for arc in basic if arc.governor_token_id == root.token_id]
        subjects = [arc for arc in children if arc.relation in policy.subject_dependencies]
        objects = [arc for arc in children if arc.relation in policy.object_dependencies]
        negative = any(
            feature.name in {"Polarity", "PronType"} and feature.value == "Neg"
            for token in tokens for feature in token.morphological_features
        )
        unsupported_mood = any(
            feature.name == "Mood" and feature.value != "Ind"
            or feature.name == "Voice" and feature.value == "Pass"
            for feature in root.morphological_features
        )
        if root.upos == "VERB" and len(subjects) == len(objects) == 1 and not negative and not unsupported_mood:
            def subtree(head: str) -> set[str]:
                found = {head}
                pending = [head]
                while pending:
                    current = pending.pop()
                    for arc in basic:
                        if arc.governor_token_id == current and arc.dependent_token_id not in found:
                            found.add(arc.dependent_token_id)
                            pending.append(arc.dependent_token_id)
                return found

            subject_ids = subtree(subjects[0].dependent_token_id)
            object_ids = subtree(objects[0].dependent_token_id)
            final_lexical_end = max(token.source_span.projection_span.end for token in tokens if token.upos != "PUNCT")
            punctuation = {
                token.token_id for token in tokens
                if token.upos == "PUNCT" and token.surface_text in policy.terminal_punctuation
                and token.source_span.projection_span.start >= final_lexical_end
            }
            covered = subject_ids | object_ids | {root.token_id} | punctuation
            if (
                not subject_ids & object_ids and covered == set(by_id)
                and all(by_id[item].upos not in {"VERB", "AUX", "PUNCT"} for item in subject_ids | object_ids)
                and all(
                    arc.relation in policy.argument_dependencies for arc in basic
                    if arc.governor_token_id in subject_ids | object_ids
                )
            ):
                def argument_span(ids: set[str]) -> SourceSpanReference:
                    selected = [by_id[item] for item in ids]
                    start = min(item.source_span.projection_span.start for item in selected) - context.projection_span.start
                    end = max(item.source_span.projection_span.end for item in selected) - context.projection_span.start
                    if any(
                        token.token_id not in ids and start <= token.source_span.projection_span.start - context.projection_span.start < end
                        for token in tokens
                    ):
                        raise ValueError("argument dependency subtree is discontinuous")
                    digest = sha256(source_text[start:end].encode("utf-8")).hexdigest()
                    return SourceSpanReference.create(
                        source_id=context.source_id, projection_digest=context.projection_digest,
                        projection_segment_id=context.projection_segment_id,
                        retained_text_artifact=context.retained_text_artifact,
                        projection_span=ProjectionTextSpan.create(
                            artifact=context.projection_span.artifact,
                            start=context.projection_span.start + start, end=context.projection_span.start + end,
                            substring_digest=digest,
                        ),
                        segment_local_span=SegmentLocalTextSpan.create(
                            artifact=context.segment_local_span.artifact,
                            start=context.segment_local_span.start + start, end=context.segment_local_span.start + end,
                            substring_digest=digest,
                        ),
                        text_mapping_proof=context.text_mapping_proof, source_reference=context.source_reference,
                    )

                try:
                    subject_span, object_span = argument_span(subject_ids), argument_span(object_ids)
                except ValueError:
                    pass
                else:
                    arguments = tuple(sorted((
                        ClauseArgument.create(grammatical_role="subject", head_token_id=subjects[0].dependent_token_id,
                                              source_span=subject_span, mention_digest=None),
                        ClauseArgument.create(grammatical_role="object", head_token_id=objects[0].dependent_token_id,
                                              source_span=object_span, mention_digest=None),
                    ), key=lambda item: (item.source_span.reference_digest, item.grammatical_role, item.argument_digest)))
                    clauses = (ClauseAnalysis.create(
                        source_span=context, parent_clause_id=None, predicate_head_token_id=root.token_id,
                        predicate_span=root.source_span, arguments=arguments, voice="active", negation_token_ids=(),
                        dependency_arc_ids=tuple(arc.arc_id for arc in analysis.dependencies),
                        morphological_polarity_features=(), mood_features=(), modality_features=(),
                        quotation_evidence=None, coordination_group_ids=(), limitations=(),
                    ),)
    values = {name: getattr(analysis, name) for name in type(analysis).model_fields
              if name not in {"analysis_digest", "clauses", "status", "diagnostics"}}
    return LinguisticAnalysis.create(
        **values, clauses=clauses, status="complete" if clauses else "partial",
        diagnostics=() if clauses else ("source_literal_scope_unresolved",),
    )
