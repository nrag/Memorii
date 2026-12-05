"""Exercise Luna retry exhaustion and Stanza recovery on the frozen source notes offline."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict
from run_stanza import manifest_for

from memorii.core.memory_evolution.source_graph import (
    SourceGraphEntity,
    SourceGraphRelationship,
    SourceGraphSpan,
)
from memorii.core.semantic_ingestion.contracts import BootstrapSemanticProposalRequestV3
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
    VerifiedBootstrapV3ResourcePolicy,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import (
    CurrentBootstrapV3QuoteAuthority,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import (
    CurrentBootstrapV3RequestMaterializer,
)
from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
    LunaProjectAssertionTransport,
    LunaResponsesSdkError,
)
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    LunaRecoveryDispatchProgress,
    is_luna_recovery_dispatch_transition,
)
from memorii.core.semantic_ingestion.luna_stanza_recovery import (
    LunaStanzaProjectAssertionRecovery,
    LunaStanzaRecoveryResult,
)
from memorii.core.semantic_ingestion.project_assertion_dispatch import (
    ProjectAssertionDispatchRecorder,
)
from memorii.core.semantic_ingestion.project_assertions import (
    ProjectAssertionProviderProposalAdapter,
)
from memorii.core.semantic_ingestion.project_assertions_profile import (
    ProjectAssertionsEgressPolicy,
    load_project_assertions_bundle,
)
from memorii.core.semantic_ingestion.stanza_project_assertions import (
    StanzaProjectAssertionRecovery,
)
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)

LABELS = Path(__file__).with_name("labels.jsonl")
LABELS_SHA256 = "37d0ef86000a8cab35d9ca04c2b1895fde3b18020cf03d0bb4d1551a6a94c8f5"
LUNA_MODEL = "gpt-6-luna"
SCRIPTED_STATUS_CODES = (408, 429, 503)
PROJECT_PREDICATES = {"project_owner": "owner", "project_deadline": "deadline"}


class LabeledGraph(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    entities: tuple[SourceGraphEntity, ...]
    relationships: tuple[SourceGraphRelationship, ...]


class LabeledNote(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    split: Literal["validation"]
    language: Literal["en", "es"]
    text: str
    expected: LabeledGraph


class Edge(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    predicate: str
    subject: SourceGraphSpan
    object: SourceGraphSpan
    citation: SourceGraphSpan

    def direction(self) -> tuple[str, SourceGraphSpan, SourceGraphSpan]:
        return self.predicate, self.subject, self.object


@dataclass
class InMemoryJournal:
    value: object = None

    def read(self) -> tuple[bool, object]:
        return True, self.value

    def advance(self, *, expected: object, updated: object) -> bool:
        if self.value != expected or not is_luna_recovery_dispatch_transition(expected, updated):
            return False
        self.value = updated
        return True


@dataclass
class ScriptedResponses:
    calls: int = 0

    @property
    def responses(self) -> ScriptedResponses:
        return self

    def sdk(self, *, api_key: str, timeout: float, max_retries: int) -> ScriptedResponses:
        if api_key != "offline-fixture" or max_retries != 0 or timeout <= 0:
            raise ValueError("Expected a controlled Responses SDK with retries disabled")
        return self

    def create(self, *, model: str, store: bool, background: bool, **_request: object) -> object:
        if model != LUNA_MODEL or store or background or self.calls >= len(SCRIPTED_STATUS_CODES):
            raise ValueError("Unexpected dispatch outside the controlled failure script")
        status = SCRIPTED_STATUS_CODES[self.calls]
        self.calls += 1
        raise LunaResponsesSdkError("scripted offline failure", status_code=status)


@dataclass(frozen=True)
class CaseResult:
    note: LabeledNote
    dispatches: int
    expected: frozenset[Edge]
    accepted: frozenset[Edge]

    @property
    def matched_direction(self) -> int:
        return len({edge.direction() for edge in self.accepted} & {edge.direction() for edge in self.expected})

    @property
    def matched_citations(self) -> int:
        return len(self.accepted & self.expected)

    @property
    def label_in_recovery_scope(self) -> bool:
        if self.note.language != "en" or len(self.expected) != 1:
            return False
        edge, = self.expected
        return edge.citation.text == self.note.text.rstrip(".") and (
            edge.predicate == "owner"
            or edge.predicate == "deadline" and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", edge.object.text) is not None
        )

    def row(self) -> dict[str, object]:
        return {
            "id": self.note.id,
            "language": self.note.language,
            "label_in_recovery_scope": self.label_in_recovery_scope,
            "scripted_luna_dispatches": self.dispatches,
            "recovery": (
                "unsupported_language" if self.note.language == "es" else "accepted" if self.accepted else "withheld"
            ),
            "expected_edges": len(self.expected),
            "matched_directed_edges": self.matched_direction,
            "matched_exact_citations": self.matched_citations,
            "accepted_edges": [edge.model_dump(mode="json") for edge in self.accepted],
        }


def gold_edges(note: LabeledNote) -> frozenset[Edge]:
    entities = {entity.id: entity.mention for entity in note.expected.entities}
    return frozenset(
        Edge(predicate=edge.predicate, subject=entities[edge.subject_id], object=entities[edge.object_id],
             citation=edge.evidence)
        for edge in note.expected.relationships
    )


def accepted_edges(
    result: LunaStanzaRecoveryResult, request: BootstrapSemanticProposalRequestV3, quotes: CurrentBootstrapV3QuoteAuthority,
) -> frozenset[Edge]:
    if result.origin != "stanza" or not result.dispatch_progress.recovery_permitted:
        raise ValueError("The controlled round recovered without confirmed Luna failures")
    if result.artifact_bytes is None:
        raise ValueError("Stanza recovery produced no validation artifact")
    artifact = json.loads(result.artifact_bytes)
    if (
        artifact["producer"] != "stanza" or artifact["corroborator"] != "deterministic_source_graph"
        or artifact["request_digest"] != request.request_digest
        or artifact["analyzer_manifest_digest"] != result.analyzer_manifest_digest
    ):
        raise ValueError("Recovered proposal has inconsistent source provenance")

    def span(quote: str) -> SourceGraphSpan:
        bound = quotes.resolve(quote, request.segment.context_text, True)
        return SourceGraphSpan(text=quote, start=bound.projection_span.start, end=bound.projection_span.end)

    mentions = {mention.local_id: mention.mention_quote for mention in result.proposal.mentions}
    fact, = result.proposal.facts
    value = mentions[fact.object.entity_ref] if fact.object.kind == "entity" else fact.object.canonical_value
    return frozenset({Edge(
        predicate=PROJECT_PREDICATES[fact.predicate_id], subject=span(mentions[fact.subject_entity_ref]),
        object=span(value), citation=span(fact.assertion_quote),
    )})


def metrics(rows: list[CaseResult]) -> dict[str, object]:
    expected = sum(len(row.expected) for row in rows)
    submitted = sum(len(row.accepted) for row in rows)

    def precision_recall(matched: int) -> dict[str, object]:
        return {
            "matched": matched,
            "precision": matched / submitted if submitted else None,
            "recall": matched / expected if expected else None,
        }

    return {
        "notes": len(rows),
        "scripted_luna_dispatches": sum(row.dispatches for row in rows),
        "locally_accepted_facts": submitted,
        "expected_edges": expected,
        "directed_edges": precision_recall(sum(row.matched_direction for row in rows)),
        "exact_citations": precision_recall(sum(row.matched_citations for row in rows)),
    }


def evaluate(asset_root: Path) -> dict[str, object]:
    import torch

    torch.set_num_threads(2)
    corpus = LABELS.read_bytes()
    if sha256(corpus).hexdigest() != LABELS_SHA256:
        raise ValueError("The frozen source-extraction labels have changed")
    notes = [LabeledNote.model_validate_json(line) for line in corpus.splitlines()]
    if Counter(note.language for note in notes) != {"en": 25, "es": 25} or len({note.id for note in notes}) != 50:
        raise ValueError("Expected 25 unique frozen notes per language")

    bundle = load_project_assertions_bundle()
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(bundle).for_extraction_model(
        LUNA_MODEL, release_sha256=sha256(b"scripted offline Luna failures").hexdigest(),
    )
    materializer = CurrentBootstrapV3RequestMaterializer(resource_policy=policy)
    quotes = CurrentBootstrapV3QuoteAuthority()
    adapter = ProjectAssertionProviderProposalAdapter(
        semantic_contract_digest=policy.catalog_digest, resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
    )
    manifest = manifest_for(asset_root, "en")
    stanza = StanzaProjectAssertionRecovery.from_manifest(adapter=adapter, manifest=manifest, asset_root=asset_root)
    egress = ProjectAssertionsEgressPolicy()
    rows = []
    for note in notes:
        expected = gold_edges(note)
        if note.language == "es":
            rows.append(CaseResult(note=note, dispatches=0, expected=expected, accepted=frozenset()))
            continue
        source = build_bootstrap_freeform_prepared_source(
            source_id=note.id, source_text=note.text, source_digest=sha256(note.text.encode("utf-8")).hexdigest(),
        )
        material = materializer.materialize(source=source)
        request, = material.runtime_authority.proposal_requests
        quotes.register(material)

        def authorized(
            candidate: BootstrapSemanticProposalRequestV3, *, admitted: BootstrapSemanticProposalRequestV3 = request,
        ) -> bool:
            return candidate == admitted and candidate.provider_egress_decision_digest is not None and egress.permits(
                direct_user_authored=candidate.segment.message_admission_identity is not None,
                installation_scope_authorized=True,
                segment_text=candidate.segment.segment_text,
            )

        recorder = ProjectAssertionDispatchRecorder()
        sdk = ScriptedResponses()
        transport = LunaProjectAssertionTransport(
            adapter=adapter, egress_authorized=authorized, model=LUNA_MODEL, dispatches=recorder,
            credential_resolver=lambda: "offline-fixture", sdk_factory=sdk.sdk,
        )
        coordinator = LunaStanzaProjectAssertionRecovery(
            profile_digest=policy.provider_binding_digest, analyzer_manifest_digest=stanza.analyzer_manifest_digest,
            request_is_authorized=authorized, dispatch=transport.dispatch_once, recover=stanza.recover,
        )
        journal = InMemoryJournal()
        result = coordinator.propose(request=request, journal=journal)
        attempts = recorder.attempts()
        progress = LunaRecoveryDispatchProgress.model_validate(journal.value)
        if (
            len(attempts) != sdk.calls or sdk.calls != len(SCRIPTED_STATUS_CODES) or not progress.recovery_permitted
            or any(row.outcome != "sdk_error" or row.request_digest != request.request_digest for row in attempts)
        ):
            raise ValueError(f"Incomplete retry evidence for {note.id}")
        actual = accepted_edges(result, request, quotes) if result is not None and result.origin == "stanza" else frozenset()
        rows.append(CaseResult(note=note, dispatches=len(attempts), expected=expected, accepted=actual))

    english = [row for row in rows if row.note.language == "en"]
    spanish = [row for row in rows if row.note.language == "es"]
    return {
        "evaluation": "offline_fixture_recovery_component",
        "corpus_sha256": LABELS_SHA256,
        "language_scope": "The admitted request fixture and recovery profile support English only.",
        "model_name": LUNA_MODEL,
        "scripted_failure_statuses": SCRIPTED_STATUS_CODES,
        "stanza_analyzer_manifest_sha256": stanza.analyzer_manifest_digest,
        "stanza_resource_manifest_sha256": manifest.resource_manifest_digest,
        "live_provider_requests": 0,
        "writer_attached": False,
        "active_memory_writes": 0,
        "all_notes": metrics(rows),
        "by_language": {"en": metrics(english), "es": metrics(spanish)},
        "english_labels_by_recovery_scope": {
            "single_whole_source_owner_or_iso_deadline": metrics([row for row in english if row.label_in_recovery_scope]),
            "outside_supported_assertion_shape": metrics([row for row in english if not row.label_in_recovery_scope]),
        },
        "cases": [row.row() for row in rows],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="Existing directory for the results JSON")
    options = parser.parse_args()
    report = evaluate(options.assets)
    options.out.joinpath("luna-stanza-recovery.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "cases"}, indent=2))
