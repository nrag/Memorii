"""Independent source-only replay for explicitly selected nominal-role assets."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisLaneResultV3,
    BootstrapNormalizedProposalV3,
    BootstrapProposalFactV3,
    PreparedSource,
)
from memorii.core.semantic_ingestion.nominal_role_qualification import NominalRoleEvidence
from memorii.core.semantic_ingestion.nominal_role_resources import (
    LanguageIndex,
    ResourceFile,
    load_nominalized_role_entries,
)

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.model_prepared_source import (
        ModelPartialPreparedSourceV4,
        ModelPreparedSourceV3,
    )
    from memorii.core.semantic_ingestion.nominal_role_records import NominalRoleEvidenceRecordV1


@dataclass(frozen=True)
class RoleToken:
    start: int
    end: int
    label: str


class SourceRoleAnalyzer(Protocol):
    """Selected trusted source-only model; never receives a proposed relation."""
    fingerprint: str

    def analyze(self, text: str) -> tuple[RoleToken, ...]: ...


def directory_fingerprint(root: Path) -> str:
    """Bind model weights, configuration, and tokenizer bytes to one identity."""
    digest = sha256()
    paths = tuple(root.rglob("*"))
    files = sorted(path for path in paths if path.is_file())
    if root.is_symlink() or not files or any(path.is_symlink() for path in paths):
        raise ValueError("model directory is empty or contains symlinks")
    for path in files:
        name = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(len(name).to_bytes(8, "big"))
        digest.update(name)
        content = sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                content.update(block)
        digest.update(content.digest())
    return digest.hexdigest()


class LocalTokenRoleAnalyzer:
    """Replay a locally pinned token-classification model with fast offsets."""

    def __init__(self, *, model_path: Path, fingerprint: str) -> None:
        if directory_fingerprint(model_path) != fingerprint:
            raise ValueError("semantic-role model assets do not match selected fingerprint")
        from transformers import AutoModelForTokenClassification, AutoTokenizer

        self.fingerprint = fingerprint
        self._tokenizer = AutoTokenizer.from_pretrained(model_path, local_files_only=True, use_fast=True)
        if not self._tokenizer.is_fast:
            raise ValueError("semantic-role tokenizer must provide source offsets")
        self._model = AutoModelForTokenClassification.from_pretrained(model_path, local_files_only=True)
        self._model.eval()

    def analyze(self, text: str) -> tuple[RoleToken, ...]:
        import torch

        inputs = self._tokenizer(text, return_tensors="pt", return_offsets_mapping=True, truncation=False)
        offsets = inputs.pop("offset_mapping")[0].tolist()
        with torch.inference_mode():
            indices = self._model(**inputs).logits.argmax(dim=-1)[0].tolist()
        return tuple(RoleToken(start, end, self._model.config.id2label[label])
                     for (start, end), label in zip(offsets, indices, strict=True) if start != end)


@dataclass(frozen=True)
class NominalResourceReplayer:
    """Recompute lexical inventories and model labels from source and assets."""
    wordnet: ResourceFile
    multilingual: ResourceFile
    nomlex: ResourceFile
    source_pack: LanguageIndex
    target_pack: LanguageIndex
    analyzer: SourceRoleAnalyzer

    def verify(
        self, *, evidence: NominalRoleEvidence, source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4,
        proposal: BootstrapNormalizedProposalV3,
    ) -> bool:
        if evidence.semantic_analyzer_fingerprint != self.analyzer.fingerprint:
            return False
        inventory = load_nominalized_role_entries(
            wordnet=self.wordnet, omw=self.multilingual, nomlex=self.nomlex,
            source_pack=self.source_pack, target_pack=self.target_pack,
            source_lemma=evidence.source_lemma, nominal_label=evidence.nominal_label,
        )
        if (inventory.resource_fingerprints != evidence.lexical_resource_fingerprints
                or inventory.source_senses != evidence.source_senses
                or inventory.nominal_senses != evidence.nominal_senses
                or inventory.readings != evidence.readings):
            return False
        segments = tuple(segment for segment in source.segments if segment.segment_id == proposal.segment_id)
        if len(segments) != 1:
            return False
        owned = segments[0].owned_projection_span
        if not 0 <= owned.start < owned.end <= len(source.semantic_text):
            return False
        text = source.semantic_text[owned.start:owned.end]
        tokens = self.analyzer.analyze(text)
        if any(not 0 <= token.start < token.end <= len(text) for token in tokens):
            return False
        roots = tuple(token for token in tokens if token.label == "r0:root")
        span = evidence.predicate_span.projection_span
        if (not roots or (min(t.start for t in roots) + owned.start, max(t.end for t in roots) + owned.start)
                != (span.start, span.end)):
            return False
        actual = tuple((t.start + owned.start, t.end + owned.start, t.label) for t in tokens if ":arg" in t.label)
        retained = tuple((a.span.projection_span.start, a.span.projection_span.end, a.role)
                         for a in evidence.semantic_arguments)
        return actual == retained


def prepare_nominal_role_record(
    *, selection_digest: str, fact: BootstrapProposalFactV3, proposal: BootstrapNormalizedProposalV3,
    lane_results: tuple[BootstrapAnalysisLaneResultV3, ...],
    source: PreparedSource | ModelPreparedSourceV3 | ModelPartialPreparedSourceV4, replayer: NominalResourceReplayer,
) -> NominalRoleEvidenceRecordV1 | None:
    """Build replayed, versioned candidate evidence from a selected local pack.

    The caller supplies the already normalized source-bound candidate; the
    model receives only the owned source text. This function does not persist.
    """
    from memorii.core.semantic_ingestion.contracts import ProjectionTextSpan, SegmentLocalTextSpan, SourceSpanReference
    from memorii.core.semantic_ingestion.nominal_role_qualification import (
        NominalRoleEnrollment,
        NominalRoleEvidence,
        SemanticArgumentEvidence,
        qualifies_nominal_role_fact,
    )
    from memorii.core.semantic_ingestion.nominal_role_records import NominalRoleEvidenceRecordV1
    from memorii.core.semantic_ingestion.source_literal_qualification import source_relation_evidence

    syntax = source_relation_evidence(fact=fact, proposal=proposal, lane_results=lane_results, source=source)
    if syntax is None or not syntax.predicate_lemmas[0] or syntax.predicate_lemmas[0] != syntax.predicate_lemmas[1]:
        return None
    segment, = (segment for segment in source.segments if segment.segment_id == proposal.segment_id)
    start, end = segment.owned_projection_span.start, segment.owned_projection_span.end
    text = source.semantic_text[start:end]
    tokens = replayer.analyzer.analyze(text)
    if any(not 0 <= token.start < token.end <= len(text) for token in tokens):
        return None
    context = fact.predicate_anchor.span
    semantic_arguments = []
    for token in tokens:
        if ":arg" not in token.label:
            continue
        projected_start, projected_end = start + token.start, start + token.end
        local_start = context.segment_local_span.start + projected_start - context.projection_span.start
        local_end = context.segment_local_span.start + projected_end - context.projection_span.start
        if local_start < 0:
            return None
        digest = sha256(source.semantic_text[projected_start:projected_end].encode("utf-8")).hexdigest()
        try:
            span = SourceSpanReference.create(
                source_id=context.source_id, projection_digest=context.projection_digest,
                projection_segment_id=context.projection_segment_id,
                retained_text_artifact=context.retained_text_artifact,
                projection_span=ProjectionTextSpan.create(artifact=context.projection_span.artifact,
                    start=projected_start, end=projected_end, substring_digest=digest),
                segment_local_span=SegmentLocalTextSpan.create(artifact=context.segment_local_span.artifact,
                    start=local_start, end=local_end, substring_digest=digest),
                text_mapping_proof=context.text_mapping_proof, source_reference=context.source_reference,
            )
        except ValueError:
            return None
        semantic_arguments.append(SemanticArgumentEvidence(token.label, span))
    inventory = load_nominalized_role_entries(
        wordnet=replayer.wordnet, omw=replayer.multilingual, nomlex=replayer.nomlex,
        source_pack=replayer.source_pack, target_pack=replayer.target_pack,
        source_lemma=syntax.predicate_lemmas[0], nominal_label=fact.predicate_id,
    )
    evidence = NominalRoleEvidence(
        source_id=proposal.source_id, source_digest=proposal.source_digest,
        preparation_fingerprint=proposal.preparation_fingerprint, segment_id=proposal.segment_id,
        predicate_span=fact.predicate_anchor.span, source_lemma=syntax.predicate_lemmas[0],
        nominal_label=fact.predicate_id, source_senses=inventory.source_senses, nominal_senses=inventory.nominal_senses,
        readings=inventory.readings, semantic_arguments=tuple(semantic_arguments),
        semantic_analyzer_fingerprint=replayer.analyzer.fingerprint,
        lexical_resource_fingerprints=inventory.resource_fingerprints,
    )
    enrollment = NominalRoleEnrollment(replayer, replayer.analyzer.fingerprint, inventory.resource_fingerprints)
    if not qualifies_nominal_role_fact(fact=fact, proposal=proposal, lane_results=lane_results,
                                        source=source, evidence=evidence, enrollment=enrollment):
        return None
    return NominalRoleEvidenceRecordV1.create(selection_digest=selection_digest, fact=fact,
                                               proposal=proposal, evidence=evidence)
