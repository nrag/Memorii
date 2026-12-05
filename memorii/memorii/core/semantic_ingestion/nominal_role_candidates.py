"""Source-only nominal candidate generation for an explicitly selected pack."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisLaneResultV3,
    BootstrapNormalizedProposalV3,
    BootstrapProposalFactV3,
    PreparedSource,
)
from memorii.core.semantic_ingestion.nominal_role_resources import (
    LanguageIndex,
    LexicalInventory,
    ResourceFile,
    source_nominal_candidates,
)
from memorii.core.semantic_ingestion.source_literal_qualification import (
    qualifies_open_source_literal_fact,
    source_relation_evidence,
)

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.model_prepared_source import (
        ModelPartialPreparedSourceV4,
        ModelPreparedSourceV3,
    )


@dataclass(frozen=True)
class SourceNominalCandidate:
    """Uncommitted, source-derived relationship candidate."""
    predicate_id: str
    subject_mention_digest: str
    object_mention_digest: str
    source_lemma: str
    inventory: LexicalInventory


def generate_source_nominal_candidates(
    *, fact: BootstrapProposalFactV3, proposal: BootstrapNormalizedProposalV3,
    lane_results: tuple[BootstrapAnalysisLaneResultV3, ...], source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
    wordnet: ResourceFile, omw: ResourceFile, nomlex: ResourceFile,
    source_pack: LanguageIndex, target_pack: LanguageIndex, max_candidates: int = 64,
) -> tuple[SourceNominalCandidate, ...]:
    """Generate labels only from a qualified source clause and both head lemmas.

    These are suggestions, not committed facts: the separately enrolled role
    replayer must still validate each resulting relationship and source scope.
    """
    if not qualifies_open_source_literal_fact(fact=fact, proposal=proposal, lane_results=lane_results, source=source):
        return ()
    structure = source_relation_evidence(fact=fact, proposal=proposal, lane_results=lane_results, source=source)
    if structure is None or not structure.predicate_lemmas[0] or structure.predicate_lemmas[0] != structure.predicate_lemmas[1]:
        return ()
    if fact.object.kind != "entity":
        return ()
    lemma = structure.predicate_lemmas[0]
    choices = source_nominal_candidates(wordnet=wordnet, omw=omw, nomlex=nomlex, source_pack=source_pack,
                                        target_pack=target_pack, source_lemma=lemma, max_candidates=max_candidates)
    return tuple(SourceNominalCandidate(
        predicate_id=item.label,
        subject_mention_digest=(fact.object.mention_digest if item.role == "subject" else fact.subject_mention_digest),
        object_mention_digest=(fact.subject_mention_digest if item.role == "subject" else fact.object.mention_digest),
        source_lemma=lemma, inventory=item.inventory,
    ) for item in choices)
