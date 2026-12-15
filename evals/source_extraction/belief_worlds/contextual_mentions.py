"""Detached occurrence selection for contextual population, before any scoring."""

from __future__ import annotations

from pathlib import Path

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    SourceMessage,
    SourceSpan,
)
from memorii.core.semantic_ingestion.grounded_candidates import validate_source
from memorii.core.semantic_ingestion.participant_typing import _position, _view
from memorii.core.semantic_ingestion.relationship_evidence import bounds, contains
from memorii.core.semantic_ingestion.relationship_prompts import CatalogueMention
from memorii.core.semantic_ingestion.schema_population import BusinessSchema

from .candidate_inputs import _read
from .contextual_archive import load_supplement, load_typed
from .diagnostic_archive import Cohort
from .diagnostic_runner import Views
from .offline_comparison import _pinned, _sample

BASE = "baseline"
EXPAND = "boundaries"
FILTER = "filtered"
BOTH = "combined"
ARMS = (BASE, EXPAND, FILTER, BOTH)


def catalogue(message: SourceMessage, view: ExtractionResult) -> tuple[CatalogueMention, ...]:
    validate_source(message, view)
    return tuple(CatalogueMention(quote=e.span.quote, occurrence=_position(message, e.span),
                                  label=e.proposed_type)
                 for e in view.entities if e.proposed_type is not None)


def select(message: SourceMessage, baseline: ExtractionResult, alternate: ExtractionResult,
           retained: ExtractionResult, flat: ExtractionResult, joint: ExtractionResult) -> dict[str, ExtractionResult]:
    for view in (baseline, alternate, retained, flat, joint):
        validate_source(message, view)
    primary = {e.span: e.proposed_type for e in baseline.entities}
    other = {e.span: e.proposed_type for e in alternate.entities}
    if len(primary) != len(baseline.entities) or len(other) != len(alternate.entities):
        raise ValueError("Expected one contextual decision per occurrence")
    direct = {bounds(e.span) for e in flat.entities}
    grouped = {bounds(e.span) for e in joint.entities}
    # Only the contextual classifier supplies a class. Agreement is on source
    # offsets, never surface similarity, old class names or business vocabulary.
    extra = {s: label for s, label in other.items()
             if label is not None and s not in primary and bounds(s) in direct and bounds(s) in grouped}
    used = [ref for edge in retained.relationships
            for ref in (edge.subject, edge.object, edge.attributed_to) if ref is not None]
    protected = {bounds(e.span) for e in retained.entities if e.reference in used}
    corroborated = direct | grouped | {bounds(s) for s in other} | protected
    typed = {s: label for s, label in primary.items() if label is not None}
    # Remove an unsupported outer phrase only if a narrower typed mention
    # survives inside it. Never use an alternate to evict a retained proposal.
    def keep(span: SourceSpan) -> bool:
        return bounds(span) in corroborated or not any(n != span and contains(span, n) for n in typed)

    filtered: dict[SourceSpan, str | None] = {s: label for s, label in typed.items() if keep(s)}
    return {BASE: baseline, EXPAND: _view(message, primary | extra),
            FILTER: _view(message, filtered), BOTH: _view(message, filtered | extra)}


def inputs(base: Path, cohort: Cohort, schema: BusinessSchema) -> Views:
    primary = load_typed(base, cohort, schema)
    alternate = load_supplement(base, cohort, schema)
    archive = _read(_pinned(base / "direct-situations.wa536zyf/comparison.json", cohort.pins["comparison_sha256"]))
    views: Views = {arm: {} for arm in ARMS}
    for key, message in cohort.messages.items():
        joint = _sample(message, archive["cases"][key]["joint"]).result
        for arm, view in select(message, primary[key], alternate[key],
                                cohort.baseline[key], cohort.flat[key], joint).items():
            views[arm][key] = view
    return views
