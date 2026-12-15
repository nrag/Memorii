"""Frozen joint control and offline-only substitutes for missing specialist calls."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from memorii.core.semantic_ingestion.context_prompts import context_contract
from memorii.core.semantic_ingestion.participant_typing import _position
from memorii.core.semantic_ingestion.relationship_evidence import contains
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    PopulationReply,
    ReferentReply,
    relationship_contract,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)

from . import population_trial as trial
from .candidate_inputs import _read
from .contextual_population import _verification_key
from .contextual_projection import project
from .diagnostic_requests import Result, evidence
from .discovery_session import _digest
from .object_population import scalar_plan
from .offline_comparison import _pinned
from .population_binding import bind_pair
from .proposition_archive import REFERENCE, REFERENCE_SHA256, Inputs
from .referent_archive import Replay
from .referent_comparison import BOTH, SELECT
from .referent_recovery import encode

MAPPING = "proposition-mapping-live.d59mlyo1/comparison.json"
MAPPING_SHA256 = "26b009dde63bcd0c340f80276d44b19f200fb56ae171021d0a0d5ce9fcc79416"


@dataclass(frozen=True)
class Control:
    reply: PopulationReply
    pair: tuple[Result, Result]
    repair: dict
    key: str
    decisions: list[dict]


@dataclass(frozen=True)
class Proxy:
    fields: Replay
    source: SchemaPopulation
    values: PopulationReply

    def scalar_reply(self, target: SchemaPopulation) -> tuple[str, dict]:
        translated, lost = project(self.source, scalar_plan(target), self.values)
        return translated.model_dump_json(), lost

    def field_projection(self, target: SchemaPopulation) -> tuple[Replay, dict]:
        # Count losses once per catalogue, even when questions span several pages.
        (compiler, reply), = self.fields.proposals
        links = PopulationReply(references=reply.references, values=[])
        translated, lost = project(compiler, target, links)
        return replace(self.fields, proposals=((target, translated),)), lost


def read(base: Path, inputs: dict[str, Inputs], schema: BusinessSchema, offline: bool
         ) -> tuple[dict[str, Control], dict[str, Proxy]]:
    # load_inputs already checks the four historical arms, source order, assets and prompts.
    archive = _read(_pinned(base / REFERENCE, REFERENCE_SHA256))
    mapped = _read(_pinned(base / MAPPING, MAPPING_SHA256)) if offline else None
    if mapped and (mapped["mode"] != "live" or mapped["sources"] != archive["sources"]
                   or mapped["reference_sha256"] != REFERENCE_SHA256
                   or mapped["prompts"]["map_propositions"] != relationship_contract("map_propositions").registration_digest
                   or mapped["prompts"]["verify"] != context_contract("verify").registration_digest):
        raise ValueError("Incompatible saved mapping")
    controls = {}
    proxies = {}
    for key, plan in inputs.items():
        f = plan.original
        row = archive["cases"][key][SELECT]
        reply = plan.offline_reply
        if reply is None or row["extraction"] != "completed":
            raise ValueError("Missing frozen joint population")
        request = trial._request(f.message, f.mentions, schema)
        original, fixed, audit = bind_pair(request, schema, reply.model_dump_json())
        if (fixed.discovery is None or _digest(audit) != _digest(row["repair"])
                or _digest(evidence(original)) != _digest(row["original"])
                or _digest(evidence(fixed)) != _digest(row["repaired"])):
            raise ValueError("Frozen binding did not reproduce")
        controls[key] = Control(reply, (original, fixed), audit, _verification_key(fixed.discovery),
                                row["decisions"])
        if mapped is None:
            continue
        # The completed incremental prediction is a different joint call. Isolate only
        # its scalar operands. The incomplete source-only predictions never enter the trial.
        candidate = mapped["cases"][key]["incremental"]
        obs = candidate["observation"]
        mentions = tuple(CatalogueMention.model_validate({a: b for a, b in m.items() if a != "index"})
                         for m in obs["mentions"])
        source = SchemaPopulation.prepare(f.message, mentions, schema)
        if (candidate["outcome"] != "completed" or candidate["input_digest"] != _digest(obs)
                or any(obs[k] != v for k, v in source.observation().items())):
            raise ValueError("Incomplete or changed scalar proxy")
        raw = PopulationReply.model_validate(candidate["repair"]["reply"])
        _, repaired, _ = bind_pair(trial._request(f.message, mentions, schema), schema, raw.model_dump_json())
        if _digest(evidence(repaired)) != _digest(candidate["repaired"]):
            raise ValueError("Saved scalar binding changed")
        previous = archive["cases"][key][BOTH]
        if previous["input_digest"] != _digest(request.observation) or previous["examination"]["outcome"] != "complete":
            raise ValueError("Missing compatible field predictions")
        fields = PopulationReply.model_validate(previous["repair"]["reply"])
        replay = Replay(ReferentReply.model_validate(row["selection"][0]["reply"]), ((f, fields),))
        proxies[key] = Proxy(replay, source, PopulationReply(references=[], values=raw.values))
    return controls, proxies


def nested_proxy(plan: Inputs) -> str:
    """Simulate only nested alternatives within one proposition. Never equate repeated names."""
    entities = plan.selected.entities
    groups = []
    used: set[int] = set()
    for i in sorted(range(len(entities)), key=lambda j: -len(entities[j].span.quote)):
        outer = entities[i]
        if i in used:
            continue
        indices = [j for j, e in enumerate(entities)
                   if e.proposed_type == outer.proposed_type and contains(outer.span, e.span)]
        if len(indices) < 2 or used.intersection(indices):
            continue
        # A container over two separate participants is not evidence of common identity.
        if any(not (contains(entities[a].span, entities[b].span) or contains(entities[b].span, entities[a].span))
               for a in indices for b in indices):
            continue
        witnesses = [p.proof for p in plan.propositions if contains(p.proof, outer.span)]
        if not witnesses:
            continue
        proof = min(witnesses, key=lambda w: len(w.quote))
        groups.append({"representative": i + 1, "aliases": [j + 1 for j in indices if i != j],
                       "evidence": proof.quote, "occurrence": _position(plan.original.message, proof)})
        used.update(indices)
    return encode({"groups": groups})
