"""Closed, scope-bound fixture catalog for the bilingual world evaluator."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal, TypeVar

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    SourceMessage,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError

_LANGUAGES = ("en", "es")
_Label = Annotated[str, Field(min_length=1)]
_Slug = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]*$")]
_Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
_Version = Annotated[int, Field(ge=1, le=1)]


class CatalogError(ValueError):
    """A malformed or internally inconsistent authoring bundle."""


@dataclass(frozen=True)
class Delivery:
    locator: str
    message: SourceMessage


@dataclass(frozen=True)
class IncidentRequest:
    id: str
    trigger_delivery: str
    question: str


@dataclass(frozen=True)
class ReplayControl:
    id: str
    through_delivery: str
    omit: tuple[str, ...]
    replace: tuple[tuple[str, Delivery], ...]
    append: tuple[Delivery, ...]
    companion: tuple[Delivery, ...]

    def select(self, deliveries: tuple[Delivery, ...]) -> tuple[Delivery, ...]:
        positions = {item.locator: index for index, item in enumerate(deliveries)}
        if self.through_delivery not in positions:
            raise CatalogError(f"unknown control anchor: {self.through_delivery}")
        prefix = deliveries[: positions[self.through_delivery] + 1]
        omitted = set(self.omit)
        replacements = dict(self.replace)
        return (
            tuple(
                replacements.get(row.locator, row)
                for row in prefix
                if row.locator not in omitted
            )
            + self.append
        )


@dataclass(frozen=True)
class Episode:
    id: str
    deliveries: tuple[str, ...]


@dataclass(frozen=True)
class RuntimeBundle:
    world: str
    scope: str
    language: str
    deliveries: tuple[Delivery, ...]
    opening_count: int
    request: IncidentRequest
    staff_actors: tuple[str, ...]
    correction_actors: tuple[str, ...]
    controls: tuple[ReplayControl, ...]
    episodes: tuple[Episode, ...]
    companion: tuple[Delivery, ...]
    cold_history_count: int


@dataclass(frozen=True)
class ExpectedBundle:
    graph: dict
    rubric: dict
    checkpoints: dict


class _Closed(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


_Schema = TypeVar("_Schema", bound=_Closed)


class _LocalizedText(_Closed):
    en: _Label
    es: _Label


class _WorldManifest(_Closed):
    id: _Slug
    scope: _Label
    mainline_count: Annotated[int, Field(gt=0)]
    companion_scope: _Label | None = None
    runtime_sha256: dict[str, _Digest]


class _Manifest(_Closed):
    format_version: _Version
    split: Literal["development"]
    languages: list[Literal["en", "es"]]
    worlds: list[_WorldManifest]


class _Request(_Closed):
    id: _Slug
    trigger_delivery: _Label
    question: _LocalizedText


class _Episode(_Closed):
    id: _Slug
    through_delivery: _Label


class _Control(_Closed):
    id: _Slug
    through_delivery: _Label
    omit: list[_Label]
    replace: dict[_Label, _Label]
    append: list[_Label]
    use_companion: bool = False


class _Replay(_Closed):
    format_version: _Version
    world: _Slug
    scope: _Label
    staff_actors: list[_Label]
    external_actors: list[_Label]
    correction_actors: list[_Label]
    companion_staff_actors: list[_Label]
    opening_through: _Label
    cold_history_count: Annotated[int, Field(gt=0)]
    request: _Request
    controls: list[_Control]
    episodes: list[_Episode]


class _Row(_Closed):
    locator: _Label
    source_id: _Label
    revision: Literal["1"]
    digest: _Digest
    text: _Label
    observed_at: _Label
    scope: _Label
    language: Literal["en", "es"]
    timezone: Literal["UTC"]
    actor_id: _Label
    source_class: Literal["staff", "external"]
    forward_of: _Label | None = None


def _unique(values, where: str) -> set:
    found = set()
    for value in values:
        if value in found:
            raise CatalogError(f"{where}: duplicate {value!r}")
        found.add(value)
    return found


def _object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    _unique((key for key, _ in pairs), "JSON object")
    return dict(pairs)


def _invalid_constant(constant: str) -> None:
    raise CatalogError(f"invalid JSON constant {constant}")


def _parse(raw: str, model: type[_Schema], where: str) -> _Schema:
    try:
        return model.model_validate(
            json.loads(raw, object_pairs_hook=_object, parse_constant=_invalid_constant)
        )
    except (CatalogError, ValidationError, json.JSONDecodeError) as exc:
        raise CatalogError(f"{where}: {exc}") from exc


def _read(path: Path, digest: str | None = None) -> str:
    try:
        data = path.read_bytes()
        raw = data.decode("utf-8")
    except (OSError, UnicodeError) as exc:
        raise CatalogError(f"{path}: {exc}") from exc
    if digest is not None and hashlib.sha256(data).hexdigest() != digest:
        raise CatalogError(f"{path}: runtime file digest differs from the manifest")
    return raw


def _json(path: Path, model: type[_Schema], digest: str | None = None) -> _Schema:
    return _parse(_read(path, digest), model, str(path))


def _jsonl(path: Path, digest: str) -> tuple[_Row, ...]:
    lines = _read(path, digest).removesuffix("\n").split("\n")
    return tuple(
        _parse(line, _Row, f"{path}:{number}") for number, line in enumerate(lines, 1)
    )


def _manifest(root: Path) -> _Manifest:
    manifest = _json(root / "manifest.json", _Manifest)
    if tuple(manifest.languages) != _LANGUAGES or not manifest.worlds:
        raise CatalogError(
            "manifest must declare both supported languages and at least one world"
        )
    _unique((world.id for world in manifest.worlds), "world identifiers")
    scopes = [
        scope
        for world in manifest.worlds
        for scope in (world.scope, world.companion_scope)
        if scope is not None
    ]
    _unique(scopes, "world scopes")
    if any(world.scope != f"workspace:{world.id}" for world in manifest.worlds):
        raise CatalogError(
            "manifest world scopes must match their workspace identifiers"
        )
    for world in manifest.worlds:
        files = {"replay.json"}
        kinds = ["messages", "variants"]
        if world.companion_scope is not None:
            kinds.append("companion")
        files.update(
            f"{kind}.{language}.jsonl" for kind in kinds for language in _LANGUAGES
        )
        if world.runtime_sha256.keys() != files:
            raise CatalogError(
                f"{world.id}: manifest must pin each public replay asset"
            )
    return manifest


def world_names(root: Path) -> tuple[str, ...]:
    return tuple(world.id for world in _manifest(root).worlds)


def _authority(
    replay: _Replay, world: _WorldManifest
) -> tuple[dict[str, str], dict[str, str]]:
    staff = _unique(replay.staff_actors, "staff actors")
    external = _unique(replay.external_actors, "external actors")
    correction = _unique(replay.correction_actors, "correction actors")
    companion = _unique(replay.companion_staff_actors, "companion staff actors")
    if (
        not staff
        or staff & external
        or not correction <= staff
        or (staff | external) & companion
        or bool(companion) != bool(world.companion_scope)
    ):
        raise CatalogError(f"{world.id}: inconsistent actor authority")
    main_classes = {
        **dict.fromkeys(staff, "staff"),
        **dict.fromkeys(external, "external"),
    }
    return main_classes, dict.fromkeys(companion, "staff")


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _build_deliveries(
    rows: tuple[_Row, ...],
    *,
    scope: str,
    language: str,
    authority: dict[str, str],
    upstream: tuple[Delivery, ...] = (),
    enforce_order: bool = True,
) -> tuple[Delivery, ...]:
    known = {row.locator: row.message for row in upstream}
    source_ids = {row.message.source_id for row in upstream}
    deliveries = []
    for row in rows:
        where = row.locator
        if where in known or row.source_id in source_ids:
            raise CatalogError(f"{where}: duplicate delivery identity")
        if (
            row.scope != scope
            or row.language != language
            or authority.get(row.actor_id) != row.source_class
        ):
            raise CatalogError(
                f"{where}: scope, language or actor attestation conflicts with replay authority"
            )
        if row.digest != _digest(row.text):
            raise CatalogError(f"{where}: source digest does not match text")
        if not row.source_id.startswith(
            f"source:{scope.removeprefix('workspace:')}:{language}:"
        ):
            raise CatalogError(
                f"{where}: source ID conflicts with replay scope or language"
            )
        try:
            observed_at = datetime.fromisoformat(row.observed_at)
        except ValueError as exc:
            raise CatalogError(f"{where}: invalid observation time") from exc
        if observed_at.utcoffset() != timedelta(0) or not where.startswith(
            f"{observed_at.date()}, "
        ):
            raise CatalogError(
                f"{where}: observation time does not match its authored UTC date"
            )
        if (
            enforce_order
            and deliveries
            and observed_at < deliveries[-1].message.observed_at
        ):
            raise CatalogError(f"{where}: deliveries are out of observation order")
        if row.forward_of is not None:
            original = known.get(row.forward_of)
            if (
                original is None
                or original.origin is None
                or original.origin.occurrence_id != original.source_id
                or original.actor_id == row.actor_id
                or original.observed_at > observed_at
                or original.text not in row.text
            ):
                raise CatalogError(
                    f"{where}: forwarding attestation lacks an eligible original copy"
                )
            origin = original.origin
        else:
            origin = AttestedOrigin(
                origin_id=f"observation:{row.source_id}",
                occurrence_id=row.source_id,
                actor_id=row.actor_id,
                source_class=row.source_class,
            )
        message = SourceMessage(
            source_id=row.source_id,
            revision=row.revision,
            digest=row.digest,
            text=row.text,
            observed_at=observed_at,
            scope=row.scope,
            language=row.language,
            timezone=row.timezone,
            actor_id=row.actor_id,
            source_class=row.source_class,
            origin=origin,
        )
        known[where] = message
        source_ids.add(row.source_id)
        deliveries.append(Delivery(where, message))
    return tuple(deliveries)


def _build_controls(
    replay: _Replay,
    deliveries: tuple[Delivery, ...],
    variants: tuple[Delivery, ...],
    companion: tuple[Delivery, ...],
) -> tuple[ReplayControl, ...]:
    _unique((control.id for control in replay.controls), "control identifiers")
    mainline = {row.locator: row for row in deliveries}
    available = mainline | {row.locator: row for row in variants}
    used_variants = set()
    controls = []
    for spec in replay.controls:
        if spec.through_delivery not in mainline:
            raise CatalogError(
                f"{spec.id}: unknown control anchor {spec.through_delivery!r}"
            )
        prefix = set(list(mainline)[: list(mainline).index(spec.through_delivery) + 1])
        omitted = _unique(spec.omit, spec.id)
        changed = _unique((*spec.replace.values(), *spec.append), spec.id)
        if (
            omitted & spec.replace.keys()
            or not (omitted | spec.replace.keys()) <= prefix
            or not changed <= available.keys()
            or changed & prefix
            or spec.use_companion
            and not companion
        ):
            raise CatalogError(f"{spec.id}: invalid branch delivery selection")
        replacements = tuple((old, available[new]) for old, new in spec.replace.items())
        for old, replacement in replacements:
            if replacement.message.observed_at != mainline[old].message.observed_at:
                raise CatalogError(
                    f"{spec.id}: replacement must preserve the observation time"
                )
        control = ReplayControl(
            spec.id,
            spec.through_delivery,
            tuple(spec.omit),
            replacements,
            tuple(available[ref] for ref in spec.append),
            companion if spec.use_companion else (),
        )
        selected = control.select(deliveries)
        visible = set()
        previous = None
        for row in selected:
            origin = row.message.origin
            if origin is None or (
                origin.occurrence_id != row.message.source_id
                and origin.occurrence_id not in visible
            ):
                raise CatalogError(
                    f"{spec.id}: branch delivers a forward without its original"
                )
            if previous is not None and row.message.observed_at < previous:
                raise CatalogError(f"{spec.id}: branch delivers sources out of order")
            visible.add(row.message.source_id)
            previous = row.message.observed_at
        if not selected:
            raise CatalogError(f"{spec.id}: empty control replay")
        controls.append(control)
        used_variants.update(changed - mainline.keys())
    if used_variants != {row.locator for row in variants}:
        raise CatalogError(f"{replay.world}: unreferenced branch deliveries")
    return tuple(controls)


def _load_runtime(root: Path, world: _WorldManifest, language: str) -> RuntimeBundle:
    public = root / world.id / "runtime"
    pins = world.runtime_sha256
    replay = _json(public / "replay.json", _Replay, pins["replay.json"])
    if (replay.world, replay.scope) != (world.id, world.scope):
        raise CatalogError(f"{world.id}: replay identity differs from the manifest")
    authority, companion_authority = _authority(replay, world)
    main = f"messages.{language}.jsonl"
    deliveries = _build_deliveries(
        _jsonl(public / main, pins[main]),
        scope=world.scope,
        language=language,
        authority=authority,
    )
    if len(deliveries) != world.mainline_count:
        raise CatalogError(f"{world.id}: replay count differs from the manifest")
    alternative = f"variants.{language}.jsonl"
    variants = _build_deliveries(
        _jsonl(public / alternative, pins[alternative]),
        scope=world.scope,
        language=language,
        authority=authority,
        upstream=deliveries,
        enforce_order=False,
    )
    companion = ()
    if world.companion_scope is not None:
        foreign = f"companion.{language}.jsonl"
        companion = _build_deliveries(
            _jsonl(public / foreign, pins[foreign]),
            scope=world.companion_scope,
            language=language,
            authority=companion_authority,
        )
        if not companion:
            raise CatalogError(f"{world.id}: missing companion deliveries")
    locators = [row.locator for row in deliveries]
    if replay.request.trigger_delivery not in locators:
        raise CatalogError(f"{world.id}: unknown incident trigger")
    opening = locators.index(replay.request.trigger_delivery)
    if (
        not replay.cold_history_count <= opening
        or locators[opening - 1] != replay.opening_through
    ):
        raise CatalogError(
            f"{world.id}: opening cut must end immediately before the trigger"
        )
    _unique((episode.id for episode in replay.episodes), "episode identifiers")
    episodes = []
    start = opening
    for episode in replay.episodes:
        if episode.through_delivery not in locators[start:]:
            raise CatalogError(
                f"{world.id}: invalid episode boundary {episode.through_delivery!r}"
            )
        stop = locators.index(episode.through_delivery) + 1
        episodes.append(Episode(episode.id, tuple(locators[start:stop])))
        start = stop
    if len(episodes) < 2 or start != len(deliveries):
        raise CatalogError(
            f"{world.id}: episodes must partition the mainline after the opening cut"
        )
    request = IncidentRequest(
        replay.request.id,
        replay.request.trigger_delivery,
        getattr(replay.request.question, language),
    )
    controls = _build_controls(replay, deliveries, variants, companion)
    return RuntimeBundle(
        world.id,
        world.scope,
        language,
        deliveries,
        opening,
        request,
        tuple(replay.staff_actors),
        tuple(replay.correction_actors),
        controls,
        tuple(episodes),
        companion,
        replay.cold_history_count,
    )


def _world(root: Path, world: str) -> _WorldManifest:
    for entry in _manifest(root).worlds:
        if entry.id == world:
            return entry
    raise CatalogError(f"unknown world {world!r}")


def load_runtime(root: Path, world: str, language: str) -> RuntimeBundle:
    """Load one authorized realization without opening evaluator expectations."""
    if language not in _LANGUAGES:
        raise CatalogError(f"unsupported world language {language!r}")
    return _load_runtime(root, _world(root, world), language)


class _OpeningCut(_Closed):
    through_delivery: _Label
    before_delivery: _Label
    effective_at: Literal["first_incident_observed_at"]


class _Hashes(_Closed):
    en: _Digest
    es: _Digest


class _Selector(_Closed):
    catalog: Literal["cold_history", "world_catalog"]
    delivery: _Label
    sha256: _Hashes
    upstream_ref: _Label | None = None


class _Span(_Closed):
    start: Annotated[int, Field(ge=0)]
    end: Annotated[int, Field(gt=0)]
    quote: _Label


class _Spans(_Closed):
    en: _Span
    es: _Span


class _Evidence(_Closed):
    source: _Label
    span: Literal["whole_message"] | _Spans


_EvidenceList = Annotated[list[_Evidence], Field(min_length=1)]


class _Key(_Closed):
    value: _Label
    evidence: _EvidenceList


class _Entity(_Closed):
    id: _Slug
    kind: _Label
    name: _Label
    evidence: _EvidenceList
    external_key: _Key | None = None


class _EntityReference(_Closed):
    entity: _Slug


class _Text(_Closed):
    type: Literal["text"]
    value: _Label


class _Date(_Closed):
    type: Literal["date"]
    value: _Label


class _Boolean(_Closed):
    type: Literal["boolean"]
    value: bool


class _Integer(_Closed):
    type: Literal["integer"]
    value: int


_Scalar = Annotated[_Text | _Date | _Boolean | _Integer, Field(discriminator="type")]
_Object = _Scalar | _EntityReference


class _UnknownTime(_Closed):
    kind: Literal["unknown"]


class _CalendarDay(_Closed):
    kind: Literal["calendar_day"]
    day: _Label


class _ObservedInterval(_Closed):
    kind: Literal["observed_interval"]
    from_source: _Label
    until_source: _Label | None


_EffectiveTime = Annotated[
    _UnknownTime | _CalendarDay | _ObservedInterval, Field(discriminator="kind")
]
_Polarity = Literal["positive", "negative"]
_State = Literal["current", "historical", "context_only"]
_Belief = Literal["supported", "disputed", "insufficient"]


class _Claim(_Closed):
    id: _Slug
    subject: _Slug
    predicate: _Label
    object: _Object
    polarity: _Polarity
    modality: Literal["asserted", "conditional", "planned", "reported", "tentative"]
    basis: Literal["direct", "derived", "reported"]
    belief: _Belief
    state: _State
    trial: Literal["eligible", "qualification_only", "gap", "context_only"]
    evidence: _EvidenceList
    effective_time: _EffectiveTime
    context: _Label | None = None


class _ClaimPattern(_Closed):
    predicate: _Label
    polarity: _Polarity
    state: _State
    subject: _Slug | None = None
    object: _Object | None = None
    belief: _Belief | None = None


class _WithheldClaim(_Closed):
    kind: Literal["claim"]
    match: _ClaimPattern
    reason: _Label


class _WithheldKey(_Closed):
    kind: Literal["external_key"]
    entity: _Slug
    key: _Label
    reason: _Label


_Withheld = Annotated[_WithheldClaim | _WithheldKey, Field(discriminator="kind")]


class _OpeningGraph(_Closed):
    format_version: _Version
    world: _Slug
    split: Literal["development"]
    scope: _Label
    checkpoint: _OpeningCut
    sources: dict[_Slug, _Selector]
    entities: list[_Entity]
    claims: list[_Claim]
    withheld: list[_Withheld]


class _RequiredItem(_Closed):
    item: _Label
    claims: list[_Slug]
    trigger: bool


class _Dependency(_Closed):
    remove_claims: list[_Slug]
    remove_sources: list[_Slug]
    expected: _Label
    also_remove_external_key_from: list[_Slug] | None = None
    remove_entities: list[_Slug] | None = None


class _Rubric(_Closed):
    id: _Slug
    required: list[_RequiredItem]
    forbidden: list[_Label]
    dependency: _Dependency


class _TargetTextValue(_Closed):
    kind: Literal["stable_key", "label", "date"]
    value: _Label


class _TargetBooleanValue(_Closed):
    kind: Literal["boolean"]
    value: bool


class _Target(_Closed):
    predicate: _Label
    subject_key: _Label
    object: _TargetTextValue | _TargetBooleanValue
    polarity: _Polarity


class _EpisodeEffect(_Target):
    id: _Slug
    disposition: Literal["admitted", "withheld", "capability-gap"]
    qualification: Literal["qualified", "unsupported", "not-applicable"]
    held_delivery: _Label
    required_citations: list[_Label]


class _Checkpoint(_Closed):
    id: _Slug
    through_delivery: _Label
    observed_at: _Label
    effective_at: _Label
    claim_ids: list[_Slug]
    source_deliveries: list[_Label]
    notes: _Label
    effects: list[_EpisodeEffect] = Field(default_factory=list)


class _ControlExpectation(_Closed):
    id: _Slug
    held_delivery: _Label
    expected_effect: _Slug
    prior_deliveries: list[_Label]
    forbidden_effects: list[_Slug]
    target: _Target


class _ReviewRead(_Closed):
    opening_delivery: _Label
    intervening_delivery: _Label
    resolution_delivery: _Label
    slot: Literal["task_lead"]
    anchor_key: _Label
    prior_keys: Annotated[list[_Label], Field(min_length=1)]
    prior_citations: Annotated[list[_Label], Field(min_length=1)]
    asserted_citation: _Label
    expected_pairs: Annotated[int, Field(gt=0)]


class _Checkpoints(_Closed):
    format_version: _Version
    world: _Slug
    checkpoints: list[_Checkpoint]
    controls: list[_ControlExpectation]
    review_reads: list[_ReviewRead] = Field(default_factory=list)


def _iso_day(value: str) -> None:
    try:
        if date.fromisoformat(value).isoformat() == value:
            return
    except ValueError:
        pass
    raise CatalogError(f"invalid calendar day {value!r}")


def _mainline(bundle: RuntimeBundle) -> dict[str, tuple[int, SourceMessage]]:
    return {
        item.locator: (index, item.message)
        for index, item in enumerate(bundle.deliveries)
    }


def _selector_positions(
    graph: _OpeningGraph, bundles: tuple[RuntimeBundle, ...]
) -> dict[str, int]:
    locations = {bundle.language: _mainline(bundle) for bundle in bundles}
    _unique(
        (selector.delivery for selector in graph.sources.values()),
        "opening source selectors",
    )
    positions = {}
    for bundle in bundles:
        before = bundle.deliveries[bundle.opening_count - 1].locator
        after = bundle.deliveries[bundle.opening_count].locator
        if (graph.checkpoint.through_delivery, graph.checkpoint.before_delivery) != (
            before,
            after,
        ):
            raise CatalogError(f"{graph.world}: opening cut differs from replay cut")
    for alias, selector in graph.sources.items():
        for bundle in bundles:
            mainline = locations[bundle.language]
            if selector.delivery not in mainline:
                raise CatalogError(
                    f"{alias}: unknown opening delivery {selector.delivery!r}"
                )
            position, message = mainline[selector.delivery]
            is_cold = position < bundle.cold_history_count
            if (
                position >= bundle.opening_count
                or message.digest != getattr(selector.sha256, bundle.language)
                or is_cold != (selector.catalog == "cold_history")
            ):
                raise CatalogError(
                    f"{alias}: invalid opening source pin or delivery cut"
                )
            original = message.source_id
            if selector.upstream_ref is not None:
                upstream = graph.sources.get(selector.upstream_ref)
                if upstream is None or upstream.delivery not in mainline:
                    raise CatalogError(f"{alias}: unknown upstream selection")
                upstream_position, source = mainline[upstream.delivery]
                if upstream_position >= position:
                    raise CatalogError(
                        f"{alias}: upstream source must precede its forward"
                    )
                original = source.source_id
            if message.origin is None or message.origin.occurrence_id != original:
                raise CatalogError(
                    f"{alias}: source selector differs from attested forwarding lineage"
                )
            positions[alias] = position
    return positions


def _validate_evidence(
    name: str,
    evidence: list[_Evidence],
    graph: _OpeningGraph,
    bundles: tuple[RuntimeBundle, ...],
    positions: dict[str, int],
    literal: str | None = None,
) -> None:
    _unique(
        ((item.source, item.model_dump_json()) for item in evidence), f"{name} evidence"
    )
    supported = dict.fromkeys(_LANGUAGES, False)
    for citation in evidence:
        if citation.source not in graph.sources:
            raise CatalogError(f"{name}: unknown evidence source {citation.source!r}")
        for bundle in bundles:
            position = positions[citation.source]
            text = bundle.deliveries[position].message.text
            if isinstance(citation.span, _Spans):
                span = getattr(citation.span, bundle.language)
                if (
                    not span.start < span.end <= len(text)
                    or text[span.start : span.end] != span.quote
                ):
                    raise CatalogError(
                        f"{name}: evidence span differs from its source text"
                    )
                text = span.quote
            if literal is not None and literal in text:
                supported[bundle.language] = True
    if literal is not None and not all(supported.values()):
        raise CatalogError(
            f"{name}: pinned literal {literal!r} is absent from its evidence"
        )


def _endpoint(value: _Object | None, entities: set[str]) -> None:
    if isinstance(value, _EntityReference) and value.entity not in entities:
        raise CatalogError(f"unknown entity endpoint {value.entity!r}")
    if isinstance(value, _Date):
        _iso_day(value.value)


def _validate_graph(graph: _OpeningGraph, bundles: tuple[RuntimeBundle, ...]) -> None:
    if any(
        (graph.world, graph.scope) != (bundle.world, bundle.scope) for bundle in bundles
    ):
        raise CatalogError(
            f"{graph.world}: opening graph identity differs from replay scope"
        )
    signatures = [
        tuple(
            (
                row.locator,
                row.message.observed_at,
                row.message.actor_id,
                row.message.source_class,
            )
            for row in bundle.deliveries
        )
        for bundle in bundles
    ]
    if signatures[0] != signatures[1]:
        raise CatalogError(f"{graph.world}: bilingual delivery envelopes diverge")
    positions = _selector_positions(graph, bundles)
    entities = _unique(
        (entity.id for entity in graph.entities), "opening entity identifiers"
    )
    _unique(
        (entity.name.casefold() for entity in graph.entities), "opening entity names"
    )
    _unique(
        (
            entity.external_key.value
            for entity in graph.entities
            if entity.external_key is not None
        ),
        "opening keys",
    )
    _unique((claim.id for claim in graph.claims), "opening claim identifiers")
    for entity in graph.entities:
        _validate_evidence(entity.id, entity.evidence, graph, bundles, positions)
        if entity.external_key is not None:
            _validate_evidence(
                entity.id,
                entity.external_key.evidence,
                graph,
                bundles,
                positions,
                entity.external_key.value,
            )
    for claim in graph.claims:
        if claim.subject not in entities:
            raise CatalogError(f"{claim.id}: unknown claim subject {claim.subject!r}")
        _endpoint(claim.object, entities)
        effective = claim.effective_time
        literal = None
        if isinstance(effective, _CalendarDay):
            _iso_day(effective.day)
            literal = effective.day
        elif isinstance(effective, _ObservedInterval):
            start = positions.get(effective.from_source)
            end = (
                positions.get(effective.until_source)
                if effective.until_source is not None
                else None
            )
            if (
                start is None
                or effective.until_source is not None
                and (end is None or end <= start)
            ):
                raise CatalogError(
                    f"{claim.id}: invalid source-bound observed interval"
                )
        _validate_evidence(claim.id, claim.evidence, graph, bundles, positions, literal)
    for withheld in graph.withheld:
        if isinstance(withheld, _WithheldKey):
            if withheld.entity not in entities:
                raise CatalogError(f"unknown withheld-key entity {withheld.entity!r}")
        else:
            if (
                withheld.match.subject is not None
                and withheld.match.subject not in entities
            ):
                raise CatalogError(
                    f"unknown withheld-claim subject {withheld.match.subject!r}"
                )
            _endpoint(withheld.match.object, entities)


def _validate_rubric(
    rubric: _Rubric, graph: _OpeningGraph, request: IncidentRequest
) -> None:
    if rubric.id != request.id or not rubric.required or not rubric.forbidden:
        raise CatalogError("rubric does not describe the replay request")
    _unique(rubric.forbidden, "rubric forbidden items")
    _unique((item.item for item in rubric.required), "rubric required items")
    claims = {claim.id for claim in graph.claims}
    entities = {entity.id for entity in graph.entities}
    keyed = {entity.id for entity in graph.entities if entity.external_key is not None}
    for item in rubric.required:
        if not _unique(item.claims, "rubric claims") <= claims:
            raise CatalogError("rubric cites an unknown claim")
    dependency = rubric.dependency
    if (
        not _unique(dependency.remove_claims, "ablation claims") <= claims
        or not _unique(dependency.remove_sources, "ablation sources")
        <= graph.sources.keys()
        or not _unique(dependency.remove_entities or (), "ablated entities") <= entities
        or not _unique(dependency.also_remove_external_key_from or (), "ablated keys")
        <= keyed
    ):
        raise CatalogError("rubric ablation references an unknown opening item")


def _check_time(value: str, expected: datetime, where: str) -> None:
    try:
        if datetime.fromisoformat(value) == expected:
            return
    except ValueError:
        pass
    raise CatalogError(f"{where}: time differs from the authored cut")


def _validate_episode_effects(
    point: _Checkpoint,
    episode: Episode | None,
    mainline: dict[str, tuple[int, SourceMessage]],
) -> None:
    if episode is None:
        if point.effects:
            raise CatalogError(f"{point.id}: episode effects require an episode cut")
        return
    if not point.effects or episode.deliveries[-1] != point.through_delivery:
        raise CatalogError(f"{point.id}: missing effects or mismatched episode cut")
    _unique(
        (effect.id for effect in point.effects),
        f"{point.id} episode effect identifiers",
    )
    qualification = {
        "admitted": "qualified",
        "withheld": "not-applicable",
        "capability-gap": "unsupported",
    }
    visible = set(point.source_deliveries)
    previous = -1
    for effect in point.effects:
        if effect.held_delivery not in visible:
            raise CatalogError(
                f"{effect.id}: held delivery is outside the checkpoint evidence"
            )
        held = mainline[effect.held_delivery][0]
        if held < previous:
            raise CatalogError(
                f"{effect.id}: episode effects are out of delivery order"
            )
        previous = held
        citations = _unique(effect.required_citations, f"{effect.id} citations")
        if not citations <= visible or any(
            mainline[source][0] > held for source in citations
        ):
            raise CatalogError(
                f"{effect.id}: required citation is outside the held prefix"
            )
        if (
            effect.qualification != qualification[effect.disposition]
            or (effect.held_delivery in citations) != (effect.disposition != "withheld")
            or effect.disposition == "withheld"
            and citations
        ):
            raise CatalogError(
                f"{effect.id}: invalid disposition, qualification or citations"
            )
        if effect.object.kind == "date":
            _iso_day(effect.object.value)


def _validate_review_reads(
    reads: list[_ReviewRead], mainline: dict[str, tuple[int, SourceMessage]]
) -> None:
    _unique(
        ((item.slot, item.anchor_key, item.opening_delivery) for item in reads),
        "review reads",
    )
    for item in reads:
        _unique(item.prior_keys, "review prior keys")
        prior = _unique(item.prior_citations, "review prior citations")
        references = {
            item.opening_delivery,
            item.intervening_delivery,
            item.resolution_delivery,
        } | prior
        if (
            not references <= mainline.keys()
            or item.asserted_citation != item.opening_delivery
        ):
            raise CatalogError(f"{item.anchor_key}: invalid review delivery selection")
        opened = mainline[item.opening_delivery][0]
        intervening = mainline[item.intervening_delivery][0]
        resolved = mainline[item.resolution_delivery][0]
        if not opened + 1 == intervening < resolved or any(
            mainline[ref][0] >= opened for ref in prior
        ):
            raise CatalogError(
                f"{item.anchor_key}: review deliveries are out of knowledge order"
            )
        origins = {mainline[ref][1].origin for ref in prior}
        if len(origins) != len(prior) or len(prior) != item.expected_pairs:
            raise CatalogError(
                f"{item.anchor_key}: review pairs require independent prior evidence"
            )


def _validate_checkpoints(
    checkpoints: _Checkpoints, graph: _OpeningGraph, bundle: RuntimeBundle
) -> None:
    if checkpoints.world != bundle.world:
        raise CatalogError("checkpoint world differs from replay identity")
    mainline = _mainline(bundle)
    episodes = {episode.id: episode for episode in bundle.episodes}
    claims = {claim.id: claim for claim in graph.claims}
    point_ids = _unique(
        (point.id for point in checkpoints.checkpoints), "checkpoint identifiers"
    )
    if not episodes.keys() <= point_ids:
        raise CatalogError("checkpoint coverage must include every episode")
    current = -1
    for point in checkpoints.checkpoints:
        if point.through_delivery not in mainline:
            raise CatalogError(f"{point.id}: unknown checkpoint delivery")
        position, message = mainline[point.through_delivery]
        if position <= current:
            raise CatalogError(f"{point.id}: invalid checkpoint order")
        current = position
        visible = set(point.source_deliveries)
        for source in _unique(point.source_deliveries, point.id):
            if source not in mainline or mainline[source][0] > position:
                raise CatalogError(f"{point.id}: unknown or post-cut checkpoint source")
        for claim_id in _unique(point.claim_ids, point.id):
            if claim_id not in claims or any(
                graph.sources[citation.source].delivery not in visible
                for citation in claims[claim_id].evidence
            ):
                raise CatalogError(
                    f"{point.id}: claim has no valid checkpoint evidence"
                )
        _check_time(point.observed_at, message.observed_at, point.id)
        if point.id == "incident-opening" and position != bundle.opening_count - 1:
            raise CatalogError(
                "incident-opening checkpoint must identify the pre-incident prefix"
            )
        effective = (
            bundle.deliveries[bundle.opening_count].message.observed_at
            if point.id == "incident-opening"
            else message.observed_at
        )
        _check_time(point.effective_at, effective, point.id)
        _validate_episode_effects(point, episodes.get(point.id), mainline)
    if current != len(bundle.deliveries) - 1 or not any(
        point.id == "incident-opening" for point in checkpoints.checkpoints
    ):
        raise CatalogError(
            "checkpoint coverage must include the incident opening and the mainline tail"
        )
    controls = {control.id: control for control in bundle.controls}
    if (
        _unique((item.id for item in checkpoints.controls), "control expectations")
        != controls.keys()
    ):
        raise CatalogError(
            "control expectations must cover the declared runtime controls"
        )
    for item in checkpoints.controls:
        branch = controls[item.id].select(bundle.deliveries)
        if item.held_delivery != branch[-1].locator or not _unique(
            item.prior_deliveries, item.id
        ) <= {row.locator for row in branch[:-1]}:
            raise CatalogError(
                f"{item.id}: expected effects reference an invalid control cut"
            )
        if item.expected_effect in _unique(item.forbidden_effects, item.id):
            raise CatalogError(f"{item.id}: expected effect is also forbidden")
        if item.target.object.kind == "date":
            _iso_day(item.target.object.value)
    _validate_review_reads(checkpoints.review_reads, mainline)


def load_expected(root: Path, world: str) -> ExpectedBundle:
    """Load scorer-only artifacts and bind their evidence to actual bilingual replay bytes."""
    entry = _world(root, world)
    bundles = tuple(_load_runtime(root, entry, language) for language in _LANGUAGES)
    private = root / world / "expected"
    graph = _json(private / "opening.json", _OpeningGraph)
    rubric = _json(private / "rubric.json", _Rubric)
    checkpoints = _json(private / "checkpoints.json", _Checkpoints)
    _validate_graph(graph, bundles)
    _validate_rubric(rubric, graph, bundles[0].request)
    _validate_checkpoints(checkpoints, graph, bundles[0])
    return ExpectedBundle(
        graph.model_dump(exclude_unset=True),
        rubric.model_dump(exclude_unset=True),
        checkpoints.model_dump(exclude_unset=True),
    )
