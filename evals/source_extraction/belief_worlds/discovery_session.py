"""Authorize one direct experiment and freeze detached diagnostics before grading."""

from __future__ import annotations

import hashlib
import json
import threading
import unicodedata
import uuid
from collections.abc import Callable, Mapping
from importlib.util import find_spec
from pathlib import Path
from typing import TYPE_CHECKING

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    EntityBeliefReader,
    SourceMessage,
    SourceReference,
)
from memorii.core.semantic_ingestion.belief_entity_discovery import (
    CATALOGUE_MODES,
    CONTEXT_MODES,
    EXPERIMENT_STAGES,
    INCREMENTAL_MODES,
    STATEMENT_MODES,
    DiscoveryProfile,
    DiscoveryTrace,
    Mode,
    statement_budget,
    statement_ref,
    statement_selection,
)
from memorii.core.semantic_ingestion.context_dispatch import ContextTrial
from memorii.core.semantic_ingestion.context_prompts import context_contract
from memorii.core.semantic_ingestion.relationship_prompts import relationship_contract
from memorii.core.semantic_ingestion.stanza_luna_fewshot import (
    luna_graph_contract,
    luna_graph_examples,
)
from memorii.core.semantic_ingestion.stanza_only_position_graph import (
    position_graph_contract,
)
from memorii.core.semantic_ingestion.statement_extraction import statement_contract

if TYPE_CHECKING:
    from .context_replay import HistoryRead


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def implementation_digest() -> str:
    module = find_spec("memorii.core.semantic_ingestion")
    if module is None or not module.origin:
        raise RuntimeError("Source discovery requires an installed or local semantic ingestion package")
    ingestion = Path(module.origin).parent
    package = ingestion.parents[1]
    evaluator = Path(__file__).resolve().parents[1]
    files = {
        "memorii": [
            *ingestion.glob("*.py"),
            *(package / "core/prompts").glob("*.py"),
            *ingestion.glob("resources/luna_*.json"),
            package / "tools/identity_hygiene.py",
            package / "prompts/luna_graph_extraction/v1.yaml",
            package / "prompts/source_position_graph/v1.yaml",
            package / "prompts/source_mention_graph/v1.yaml",
            package / "prompts/source_event_graph/v1.yaml",
            package / "prompts/source_phrase_graph/v1.yaml",
            package / "prompts/contextual_normalization/v1.yaml",
            package / "prompts/contextual_verification/v1.yaml",
            package / "prompts/schema_verification/v1.yaml",
            package / "prompts/mention_catalogue/v1.yaml",
            package / "prompts/catalogue_relationships/v1.yaml",
            package / "prompts/guided_relationships/v1.yaml",
            package / "prompts/semantic_refinement/v1.yaml",
            package / "prompts/mention_typing/v1.yaml",
            package / "prompts/cited_mention_types/v1.yaml",
            package / "prompts/described_mention_types/v1.yaml",
            package / "prompts/domain_vocabulary/v1.yaml",
            package / "prompts/direct_flat_graph/v1.yaml",
            package / "prompts/direct_situations/v1.yaml",
            package / "prompts/relationship_citations/v1.yaml",
            package / "prompts/prior_graph_extraction/v1.yaml",
            package / "prompts/syntax_flat_graph/v1.yaml",
            package / "prompts/schema_population/v1.yaml",
            package / "prompts/relationship_completion/v1.yaml",
            package / "prompts/participant_discovery/v1.yaml",
            package / "prompts/contextual_typing/v1.yaml",
            package / "prompts/referent_selection/v1.yaml",
            package / "prompts/mention_grouping/v1.yaml",
            package / "prompts/field_examination/v1.yaml",
            package / "prompts/proposition_mapping/v1.yaml",
            package / "prompts/proposition_frames/v1.yaml",
            package / "prompts/proposition_links/v1.yaml",
        ],
        "evals": [*evaluator.glob("*.py"), *(evaluator / "belief_worlds").glob("*.py")],
    }
    return _digest(
        {
            f"{prefix}/{path.relative_to(package if prefix == 'memorii' else evaluator)}": hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
            for prefix, paths in files.items()
            for path in paths
        }
    )


def prompt_identities() -> dict[str, tuple[str, str]]:
    original = luna_graph_contract().registration_digest
    examples = hashlib.sha256(json.dumps(luna_graph_examples()).encode()).hexdigest()
    return {
        "observe": (original, examples),
        "indexed": (position_graph_contract().registration_digest, hashlib.sha256(b"[]").hexdigest()),
        "expanded": (original, examples),
        "suggested": (statement_contract("suggested").registration_digest, examples),
        "events": (statement_contract("events").registration_digest, examples),
        **{mode: (context_contract("phrases").registration_digest, examples) for mode in CONTEXT_MODES},
        **{stage: (context_contract(stage).registration_digest, hashlib.sha256(b"[]").hexdigest())
           for stage in ("normalize", "verify")},
        **{"review_" + stage: (relationship_contract(stage).registration_digest, hashlib.sha256(b"[]").hexdigest())
           for stage in ("catalogue", "links", "guided", "refine", *EXPERIMENT_STAGES)},
    }


class DiscoverySession:
    """A single-use grant tied to a closed set of local envelopes and one producer."""

    def __init__(self, mode: Mode, messages: Mapping[str, SourceMessage], *, opening_count: int | None = None):
        if mode not in ("observe", "indexed", *STATEMENT_MODES):
            raise ValueError("Unknown source discovery profile")
        if ((mode in INCREMENTAL_MODES) != (opening_count is not None)
                or opening_count is not None and not 0 <= opening_count <= len(messages)):
            raise ValueError("Incremental mode requires an explicit prior grant")
        self.opening_count = opening_count
        self._trial: ContextTrial | None = None
        self.mode: Mode = mode
        self.run_id = uuid.uuid4().hex
        self._messages = dict(messages)
        self._traces: dict[SourceReference, DiscoveryTrace] = {}
        self._lock = threading.Lock()
        self._active = True
        self.profile: DiscoveryProfile | None = None
        self.code = implementation_digest()
        self.arms = prompt_identities()
        self.registration, self.examples = self.arms[mode]

    def begin_trial(self, message: SourceMessage, reader: EntityBeliefReader,
                    history: HistoryRead | None = None) -> ContextTrial:
        with self._lock:
            ordered = tuple(self._messages.values())
            index = len(self._traces)
            if (self.mode not in CONTEXT_MODES or self.profile is None or not self._active
                    or index >= len(ordered) or ordered[index] != message
                    or self._trial is not None and self._trial.message == message):
                raise ValueError("Invalid trial order or profile")
            if self.opening_count is not None:
                if (history is None or history.message != message or history.reader is not reader
                        or history.sources != ordered[:min(index, self.opening_count)]
                        or history.snapshot.scope != message.scope or not history.current()):
                    raise PermissionError("History does not cover the authorized prefix")
            elif history is not None:
                raise PermissionError("This profile has no history grant")
            self._trial = ContextTrial(
                message, reader, history.current if history else lambda: True,
                (self.arms["normalize"][0], self.arms["verify"][0]),
                history.reader.as_of if history else None,
                history.sources if history else (), history.hints if history else (),
                relation_registrations=(self.arms["review_catalogue"][0], self.arms["review_links"][0])
                if self.mode in CATALOGUE_MODES else None,
                guidance_registrations=(self.arms["review_guided"][0], self.arms["review_refine"][0])
                if self.mode == "guidance" else None,
                experiment_registrations=(self.arms["review_types"][0], self.arms["review_frames"][0],
                                          self.arms["review_project"][0]) if self.mode == "experiments" else None,
                grounded_registration=self.arms["review_guided"][0] if self.mode == "grounded" else None,
            )
            return self._trial

    def bind(self, selection: str, model: str, processing: Callable[[SourceMessage], bool]) -> DiscoveryProfile:
        if self.profile is not None:
            raise ValueError("Discovery grant is already bound")
        cohort = {SourceReference.from_message(m): m for m in self._messages.values()}
        if len(cohort) != len(self._messages) or not all(processing(m) for m in cohort.values()):
            raise ValueError("Discovery requires distinct authorized envelopes")
        self.base = selection
        selection = statement_selection(selection, self.mode, self.registration, self.examples)

        def permitted(message: SourceMessage, run_id: str, mode: Mode) -> bool:
            return (
                self._active
                and mode == self.mode
                and run_id == self.run_id
                and processing(message)
                and cohort.get(SourceReference.from_message(message)) == message
            )

        def publish(source: SourceReference, trace: DiscoveryTrace) -> None:
            with self._lock:
                if not self._active or source not in cohort or source in self._traces:
                    raise ValueError("Unexpected or duplicate discovery receipt")
                self._traces[source] = trace

        self.profile = DiscoveryProfile(
            self.mode, self.run_id, selection, self.registration, model, permitted, publish, self.base, self.examples,
            permits_trial=lambda trial: self._active and trial is self._trial,
        )
        return self.profile

    def freeze(self, messages: Mapping[str, SourceMessage]) -> dict[str, dict]:
        if self.profile is None or not self._active or list(messages.items()) != list(self._messages.items()):
            raise ValueError("Discovery source cohort changed")
        with self._lock:
            try:
                traces = {}
                for key, message in messages.items():
                    if not self.profile.permitted(message, self.run_id, self.mode):
                        raise PermissionError("Discovery receipt no longer authorized")
                    trace = self._traces.get(SourceReference.from_message(message))
                    if trace is None:
                        denied = self._trial if self._trial and self._trial.message == message else None
                        attempts = denied.output.primary_attempts if denied and denied.output.revoked else ()
                        traces[key] = {
                            "complete": False,
                            "reason": "observation_missing",
                            "origin": None,
                            "attempts": [
                                {**attempt.model_dump(mode="json"), "input_tokens": None, "output_tokens": None,
                                 "incomplete_reason": None, "rejection_reason": None}
                                for attempt in attempts
                            ],
                            "native_calls": 0,
                            "native_hint_calls": 0,
                            "suggestion_count": 0,
                            "stages": {},
                        }
                    else:
                        traces[key] = trace.export()
                return traces
            finally:
                self._active = False
                self._traces.clear()

    def receipt(
        self, identity: dict, policies: set[tuple[str, str]], ordered_digest: str, traces: dict, summary: dict
    ) -> dict:
        if (
            self.profile is None
            or self._active
            or self.code != implementation_digest()
            or self.arms != prompt_identities()
        ):
            raise ValueError("Discovery inputs are unavailable or changed")
        common = {
            k: v for k, v in identity.items() if k not in ("luna_prompt_registration_sha256", "luna_examples_sha256")
        }
        pins = {
            "inputs": common,
            "ordered_sources": ordered_digest,
            "model": self.profile.model,
            "policy": sorted(policies),
            "base_selection": self.base,
            "unicode": unicodedata.unidata_version,
            "thresholds": "strict_discovery:v1",
            "code": self.code,
            "arms": self.arms,
        }
        return {
            "run_id": self.run_id,
            "profile": self.mode,
            "shared_sha256": _digest(pins),
            "selection_sha256": self.profile.selection,
            "shared": pins,
            "codec": statement_ref(self.mode),
            "budget": {"max_output_tokens": statement_budget(self.mode)[0], "timeout_seconds": statement_budget(self.mode)[1]},
            "traces": traces,
            "summary": summary,
        }
