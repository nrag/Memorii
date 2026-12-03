"""Versioned host inputs accompanying the unchanged simulator observations."""

from __future__ import annotations

import json
from datetime import datetime
from hashlib import sha256
from typing import Literal, Protocol
from uuid import NAMESPACE_URL, uuid5

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.benchmark.memory_evolution_sim.schemas import SurfaceObservation

DIRECTORY_FIXTURE_VERSION = "governed-directory-v2"
DIRECTORY_FIXTURE_AUTHORITY = "org_directory"


class VisibleDirectoryObservation(Protocol):
    """The authored fields a host may use to bind one delivery."""

    @property
    def text(self) -> str: ...

    @property
    def timestamp(self) -> datetime: ...

    @property
    def source_type(self) -> str: ...

    @property
    def modality(self) -> str: ...

    @property
    def task_id(self) -> str | None: ...

    @property
    def session_id(self) -> str | None: ...

    @property
    def user_id(self) -> str | None: ...


class DirectoryFixtureSource(BaseModel):
    """Visible bytes and an authored subject coordinate for one host delivery."""

    delivery_reference: str
    observation_index: int = Field(ge=0)
    content_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    timestamp: datetime
    source_type: str
    modality: str
    subject_kind: Literal["project", "service"]
    external_subject_reference: str
    subject_start: int = Field(ge=0)
    subject_quote: str = Field(min_length=1)
    invocation_reference: str | None = None

    model_config = ConfigDict(extra="forbid", frozen=True)

    def matches(self, observation: VisibleDirectoryObservation) -> bool:
        return observation.task_id is None and self._matches_visible_source(observation)

    def _matches_visible_source(self, observation: VisibleDirectoryObservation) -> bool:
        return (
            sha256(observation.text.encode("utf-8")).hexdigest() == self.content_digest
            and observation.timestamp == self.timestamp
            and observation.source_type == self.source_type
            and observation.modality == self.modality
            and observation.text.startswith(self.subject_quote, self.subject_start)
            and observation.session_id is None
            and observation.user_id is None
        )


class TaskScopedOwnershipFixtureSource(DirectoryFixtureSource):
    """The verbatim task reference and its authorized presented task coordinate."""

    source_type: Literal["user"] = "user"
    modality: Literal["assertion"] = "assertion"
    subject_kind: Literal["project"] = "project"
    invocation_reference: None = None
    observed_task_reference: str = Field(min_length=1, pattern=r"^[^\s,]+$")
    task_id: str = Field(min_length=1)

    @property
    def fact_scope(self) -> str:
        return f"task:{self.task_id}"

    def matches(self, observation: VisibleDirectoryObservation) -> bool:
        return (
            self._matches_visible_source(observation)
            and observation.task_id == self.task_id
            and observation.text[:self.subject_start].endswith(f"For incident task {self.observed_task_reference}, ")
        )


class DirectoryFixtureInputs(BaseModel):
    """Inputs a benchmark host can attest under its isolated directory enrollment."""

    version: Literal["governed-directory-v2"] = DIRECTORY_FIXTURE_VERSION
    partition: str
    directory_authority: Literal["org_directory"] = DIRECTORY_FIXTURE_AUTHORITY
    sources: tuple[DirectoryFixtureSource | TaskScopedOwnershipFixtureSource, ...]

    model_config = ConfigDict(extra="forbid", frozen=True)

    def invocation(self) -> DirectoryFixtureInvocation:
        directory_result, = (source for source in self.sources if source.invocation_reference is not None)
        return DirectoryFixtureInvocation(partition=self.partition, source=directory_result)

    def source_at(self, position: int, observation: VisibleDirectoryObservation) -> DirectoryFixtureSource | None:
        sources = tuple(source for source in self.sources if source.observation_index == position)
        if not sources:
            return None
        if len(sources) != 1 or not sources[0].matches(observation):
            raise ValueError("directory source does not match its authored fixture position")
        return sources[0]

    def execution_task_id(self) -> str:
        """Allocate one machine task for the authenticated scenario partition."""
        return f"execution:{uuid5(NAMESPACE_URL, self.partition + '/execution-task')}"

    def action_delivery_reference(self, position: int) -> str:
        if position < 0:
            raise ValueError("action delivery position must be nonnegative")
        return str(uuid5(NAMESPACE_URL, f"{self.partition}/action-delivery/{position}"))

    def bind_task_ownership(
        self,
        *,
        observation_index: int,
        original: SurfaceObservation,
        presented: SurfaceObservation,
    ) -> DirectoryFixtureInputs:
        if original.task_id is None or presented.task_id is None or original.text != presented.text:
            raise ValueError("task ownership fixture does not preserve its presented observation")
        project = self.invocation().source
        source = TaskScopedOwnershipFixtureSource(
            delivery_reference=str(uuid5(NAMESPACE_URL, f"{self.partition}/delivery/task-owner")),
            observation_index=observation_index,
            content_digest=sha256(presented.text.encode("utf-8")).hexdigest(),
            timestamp=presented.timestamp,
            external_subject_reference=project.external_subject_reference,
            subject_start=presented.text.rindex(project.subject_quote),
            subject_quote=project.subject_quote,
            observed_task_reference=original.task_id,
            task_id=presented.task_id,
        )
        if not source.matches(presented):
            raise ValueError("task ownership fixture does not bind the original source and presented task")
        return self.model_copy(update={"sources": (*self.sources, source)})


class DirectoryFixtureInvocation(BaseModel):
    """Fixture host declaration for one directory tool invocation."""

    version: Literal["governed-directory-v2"] = DIRECTORY_FIXTURE_VERSION
    partition: str
    directory_authority: Literal["org_directory"] = DIRECTORY_FIXTURE_AUTHORITY
    source: DirectoryFixtureSource

    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def validate_source(self) -> DirectoryFixtureInvocation:
        if (
            self.source.source_type != "tool"
            or self.source.modality != "tool_result"
            or self.source.subject_kind != "project"
            or self.source.invocation_reference is None
        ):
            raise ValueError("directory fixture invocation requires the authored tool result")
        return self

    def signed_bytes(self) -> bytes:
        return b"memorii.benchmark.directory-fixture-invocation\0" + self.model_dump_json().encode("utf-8")

    def issue_receipt(self, key: Ed25519PrivateKey) -> DirectoryFixtureInvocationReceipt:
        return DirectoryFixtureInvocationReceipt(
            invocation=self, signature=key.sign(self.signed_bytes()).hex(),
        )


class DirectoryFixtureInvocationReceipt(BaseModel):
    """Signed fixture evidence for an isolated host enrollment."""

    invocation: DirectoryFixtureInvocation
    signature: str = Field(pattern=r"^[0-9a-f]{128}$")

    model_config = ConfigDict(extra="forbid", frozen=True)

    def verify(
        self,
        *,
        enrollment_key: Ed25519PublicKey,
        expected: DirectoryFixtureInvocation,
        observation: VisibleDirectoryObservation,
        observation_index: int,
    ) -> DirectoryFixtureSource:
        source = self.invocation.source
        if (
            self.invocation != expected
            or observation_index != source.observation_index
            or not source.matches(observation)
        ):
            raise ValueError("directory fixture receipt does not bind the expected delivery")
        try:
            enrollment_key.verify(bytes.fromhex(self.signature), self.invocation.signed_bytes())
        except InvalidSignature as error:
            raise ValueError("directory fixture receipt is unauthenticated") from error
        return source


class DirectoryFixtureArchiveEntry(BaseModel):
    inputs: DirectoryFixtureInputs
    receipt: DirectoryFixtureInvocationReceipt | None = None

    model_config = ConfigDict(extra="forbid", frozen=True)


class DirectoryFixtureArchive(BaseModel):
    """The exact generated sidecars and optional live enrollment receipts."""

    version: Literal["governed-directory-v2"] = DIRECTORY_FIXTURE_VERSION
    enrollment_public_key: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    entries: tuple[DirectoryFixtureArchiveEntry, ...]

    model_config = ConfigDict(extra="forbid", frozen=True)

    def verify(self, observations: tuple[tuple[SurfaceObservation, ...], ...], *, require_signatures: bool) -> None:
        key = (
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(self.enrollment_public_key))
            if self.enrollment_public_key is not None else None
        )
        if (key is None and require_signatures) or len(self.entries) != len(observations):
            raise ValueError("directory fixture archive does not cover the replicate")
        if len({entry.inputs.partition for entry in self.entries}) != len(self.entries):
            raise ValueError("directory fixture archive repeats a scenario partition")
        for entry, original in zip(self.entries, observations, strict=True):
            source_indices = {source.observation_index for source in entry.inputs.sources}
            if len(source_indices) != len(entry.inputs.sources) or any(
                source.observation_index >= len(original) or not source.matches(original[source.observation_index])
                for source in entry.inputs.sources
            ):
                raise ValueError("directory fixture archive does not match the original observations")
            invocation = entry.inputs.invocation()
            coordinate = invocation.source.observation_index
            if (entry.receipt is None) != (key is None):
                raise ValueError("directory fixture archive contains incomplete signature evidence")
            if entry.receipt is not None and key is not None:
                entry.receipt.verify(
                    enrollment_key=key, expected=invocation, observation=original[coordinate],
                    observation_index=coordinate,
                )


def authored_directory_fixture_inputs(
    *,
    policy_seed: int,
    world_index: int,
    profile: str,
    min_events: int | None,
    max_events: int | None,
    noise_rate: float | None,
    observations: list[SurfaceObservation],
    project_introduction: str,
    earlier_owner: str,
    separate_service: str,
    directory_result: str,
    later_report: str | None,
    pasted_note: str | None = None,
) -> DirectoryFixtureInputs:
    generator_settings = json.dumps(
        (profile, min_events, max_events, noise_rate), separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    corpus = sha256(generator_settings).hexdigest()
    partition = f"https://benchmark.invalid/{DIRECTORY_FIXTURE_VERSION}/{corpus}/{policy_seed}/{world_index}"
    project = f"{DIRECTORY_FIXTURE_AUTHORITY}:{uuid5(NAMESPACE_URL, partition + '/project')}"
    service = f"{DIRECTORY_FIXTURE_AUTHORITY}:{uuid5(NAMESPACE_URL, partition + '/service')}"
    authored: dict[str, tuple[str, Literal["project", "service"], str, str]] = {
        project_introduction: ("project-introduction", "project", project, "Atlas Billing Migration"),
        earlier_owner: ("earlier-owner", "project", project, "Atlas Billing Migration"),
        separate_service: ("separate-service", "service", service, "Atlas Platform Service"),
        directory_result: ("directory-result", "project", project, "Atlas Billing Migration"),
    }
    if later_report is not None:
        authored[later_report] = ("unverified-report", "project", project, "Atlas billing migration")
    if pasted_note is not None:
        authored[pasted_note] = ("pasted-note", "project", project, "Atlas Billing Migration")

    sources: list[DirectoryFixtureSource] = []
    for index, observation in enumerate(observations):
        if observation.event_id not in authored:
            continue
        name, kind, reference, quote = authored[observation.event_id]
        source = DirectoryFixtureSource(
            delivery_reference=str(uuid5(NAMESPACE_URL, f"{partition}/delivery/{name}")),
            observation_index=index,
            content_digest=sha256(observation.text.encode("utf-8")).hexdigest(),
            timestamp=observation.timestamp,
            source_type=observation.source_type,
            modality=observation.modality,
            subject_kind=kind,
            external_subject_reference=reference,
            subject_start=observation.text.index(quote),
            subject_quote=quote,
            invocation_reference=(
                str(uuid5(NAMESPACE_URL, f"{partition}/directory-invocation"))
                if observation.event_id == directory_result else None
            ),
        )
        if not source.matches(observation):
            raise ValueError("authored directory delivery must be scoped to its fixture partition")
        sources.append(source)
    if len(sources) != len(authored):
        raise ValueError("missing or repeated authored fixture delivery")
    return DirectoryFixtureInputs(partition=partition, sources=tuple(sources))
