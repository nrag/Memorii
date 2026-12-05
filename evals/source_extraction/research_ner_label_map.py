"""Class-only experiment: map corroborated NER tags to unverified type suggestions.

This experiment does not enroll a production capability or authorize a write.
"""
from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AnalyzerLabelMap(BaseModel):
    analyzer_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    labels: dict[str, str]
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _nonempty(self):
        if not self.labels or any(not key.strip() or not value.strip() for key, value in self.labels.items()):
            raise ValueError("NER label mappings must be nonempty")
        return self


class LanguageLabelMap(BaseModel):
    language: str = Field(min_length=1)
    stanza: AnalyzerLabelMap
    spacy: AnalyzerLabelMap
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class ResearchNerLabelMap(BaseModel):
    schema_version: int = Field(ge=1, le=1)
    language_packs: tuple[LanguageLabelMap, ...] = Field(min_length=1)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _languages(self):
        languages = [pack.language for pack in self.language_packs]
        if languages != sorted(set(languages)):
            raise ValueError("NER mapping languages must be distinct and sorted")
        return self


def load_research_ner_label_map(path: Path) -> ResearchNerLabelMap:
    return ResearchNerLabelMap.model_validate_json(path.read_bytes())


def research_analyzer_suggestions(*, observations, bundle, language, config):
    """Keep each mapped analyzer suggestion separate, even when tags disagree."""
    packs = [pack for pack in config.language_packs if pack.language == language]
    if len(packs) != 1:
        return ()
    pack, = packs
    if (bundle.stanza.analysis.analyzer_fingerprint != pack.stanza.analyzer_fingerprint
            or bundle.spacy.analysis.analyzer_fingerprint != pack.spacy.analyzer_fingerprint):
        raise ValueError("research NER map does not match selected analyzer fingerprints")
    suggestions = []
    for row in observations:
        for name, raw, policy, digest in (("stanza", bundle.stanza, pack.stanza, row.stanza_mention_digest),
                                          ("spacy", bundle.spacy, pack.spacy, row.spacy_mention_digest)):
            matches = [item for item in raw.analysis.mentions if item.mention_digest == digest]
            if len(matches) != 1:
                raise ValueError("research NER observation does not bind its analyzer mention")
            label = matches[0].entity_label
            if label in policy.labels:
                suggestions.append({"quote": row.quote, "start": row.start, "end": row.end,
                    "analyzer": name, "analyzer_fingerprint": policy.analyzer_fingerprint,
                    "raw_tag": label, "suggested_type": policy.labels[label], "type_status": "unverified"})
    return tuple(suggestions)


def apply_research_ner_label_map(*, candidate, observations, bundle, language, config):
    """Alter only class-eval source-mention suggestions, never a committed record."""
    from memorii.core.semantic_ingestion.contracts import ProviderSemanticProposal
    from memorii.core.semantic_ingestion.stanza_source_proposals import QualifiedStanzaSourceRecoveryCandidate

    packs = [pack for pack in config.language_packs if pack.language == language]
    if len(packs) != 1:
        return candidate
    pack, = packs
    if (bundle.stanza.analysis.analyzer_fingerprint != pack.stanza.analyzer_fingerprint
            or bundle.spacy.analysis.analyzer_fingerprint != pack.spacy.analyzer_fingerprint):
        raise ValueError("research NER map does not match selected analyzer fingerprints")
    by_quote = {row.quote: row for row in observations}
    mentions = []
    for mention in candidate.proposal.mentions:
        row = by_quote.get(mention.mention_quote)
        mapped = []
        if row is not None:
            for raw, policy, digest in ((bundle.stanza, pack.stanza, row.stanza_mention_digest),
                                        (bundle.spacy, pack.spacy, row.spacy_mention_digest)):
                matches = [item for item in raw.analysis.mentions if item.mention_digest == digest]
                if len(matches) != 1 or matches[0].entity_label not in policy.labels:
                    break
                mapped.append(policy.labels[matches[0].entity_label])
        value = mapped[0] if len(mapped) == 2 and mapped[0] == mapped[1] else None
        mentions.append(mention.model_copy(update={"proposed_type": value}))
    proposal = ProviderSemanticProposal.model_validate({**candidate.proposal.model_dump(mode="python"),
                                                         "mentions": tuple(mentions)})
    artifact = json.loads(candidate.artifact_bytes)
    artifact["proposal"] = proposal.model_dump(mode="json")
    return QualifiedStanzaSourceRecoveryCandidate(proposal=proposal,
        artifact_bytes=json.dumps(artifact, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8"),
        analyzer_manifest_digest=candidate.analyzer_manifest_digest)
