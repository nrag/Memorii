"""Luna-first, Stanza-only source candidate orchestration.

The caller owns authenticated source admission, the durable dispatch journal,
current egress authority, and candidate publication. This module does not
turn a proposal into committed graph truth.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from hashlib import sha256
from typing import Literal

from pydantic import Field

from memorii.core.semantic_ingestion.contracts import ProviderSemanticProposal, _ContentAddressedContract
from memorii.core.semantic_ingestion.luna_project_assertion_transport import ProjectAssertionDispatchResult
from memorii.core.semantic_ingestion.luna_recovery_dispatch import LunaRecoveryDispatchProgressV2
from memorii.core.semantic_ingestion.luna_stanza_recovery import LunaDispatchJournal, LunaStanzaProjectAssertionRecovery
from memorii.core.semantic_ingestion.stanza_candidate_extraction import StanzaCandidateExtractor
from memorii.core.semantic_ingestion.stanza_only_candidate import (
    StanzaOnlyCandidateV1,
    create_stanza_only_candidate,
    decode_stanza_only_candidate,
    encode_stanza_only_candidate,
    stanza_only_analysis_from_batch,
)


class StanzaOnlyRequestV1(_ContentAddressedContract):
    """Durable dispatch identity for one authenticated source and selection."""

    schema_version: Literal[1]
    source_id: str = Field(min_length=1)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_text_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    language: str = Field(min_length=1, max_length=64)
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.stanza-only-request.v1"
    _digest_field = "request_digest"

    @classmethod
    def for_source(cls, *, source_id: str, source_digest: str, source_text: str,
                   language: str, selection_digest: str) -> StanzaOnlyRequestV1:
        if not source_text:
            raise ValueError("Stanza-only request source must be nonempty")
        return super().create(schema_version=1, source_id=source_id, source_digest=source_digest,
            source_text_digest=sha256(source_text.encode("utf-8")).hexdigest(), language=language,
            selection_digest=selection_digest)


@dataclass(frozen=True)
class _FallbackCandidate:
    proposal: ProviderSemanticProposal
    artifact_bytes: bytes
    analyzer_manifest_digest: str


@dataclass(frozen=True)
class StanzaOnlyRunResult:
    origin: Literal["luna", "stanza", "source_only"]
    candidate: StanzaOnlyCandidateV1 | None
    attempts_lower_bound: int
    attempts_upper_bound: int


class StanzaOnlyRuntime:
    """Reuse durable three-attempt permits without a second local parser."""

    def __init__(self, *, extractor: StanzaCandidateExtractor, manifests: Mapping[str, tuple[str, str]],
                 selection_digest: str, is_authorized: Callable[[StanzaOnlyRequestV1], bool],
                 dispatch: Callable[..., ProjectAssertionDispatchResult]) -> None:
        if (not manifests or len(selection_digest) != 64 or any(c not in "0123456789abcdef" for c in selection_digest)
                or any(not language or len(pair) != 2 or any(len(digest) != 64
                    or any(c not in "0123456789abcdef" for c in digest) for digest in pair)
                    for language, pair in manifests.items())):
            raise ValueError("Stanza-only runtime requires content-addressed selected language packs")
        self._extractor, self._manifests = extractor, dict(manifests)
        self._selection_digest, self._authorized, self._dispatch = selection_digest, is_authorized, dispatch

    def extract(self, *, request: StanzaOnlyRequestV1, source_text: str, journal: LunaDispatchJournal,
                allow_dispatch: bool = True) -> StanzaOnlyRunResult | None:
        checked = StanzaOnlyRequestV1.model_validate(request.model_dump(mode="python"))
        binding = self._manifests.get(checked.language)
        if (checked.selection_digest != self._selection_digest
                or checked.source_text_digest != sha256(source_text.encode("utf-8")).hexdigest()
                or not self._authorized(checked)):
            return None
        # A language pack is needed only for local recovery. Keep Luna usable
        # when language detection is uncertain or the language is unsupported.
        manifest, analyzer_fingerprint = binding if binding is not None else (checked.selection_digest, None)

        def dispatch(request: StanzaOnlyRequestV1, *, permit: Callable[[], bool]) -> ProjectAssertionDispatchResult:
            return self._dispatch(request, source_text=source_text, permit=permit)

        def recover(current):
            if analyzer_fingerprint is None:
                return None
            batch = self._extractor.extract(text=source_text, language=current.language)
            if batch.analyzer_fingerprint != analyzer_fingerprint:
                raise ValueError("Stanza output does not match the selected analyzer fingerprint")
            proposal = batch.proposal
            if not (proposal.mentions or proposal.facts or proposal.action_states
                    or proposal.corrections or proposal.retractions):
                return None
            if proposal.abstained:
                proposal = proposal.model_copy(update={"abstained": False})
            evidence = stanza_only_analysis_from_batch(batch=batch, source_text=source_text, source_start=0,
                source_end=len(source_text), analyzer_manifest_digest=manifest)
            candidate = create_stanza_only_candidate(source_id=checked.source_id, source_digest=checked.source_digest,
                source_text=source_text, source_start=0, source_end=len(source_text), language=checked.language,
                selection_digest=checked.selection_digest, origin="stanza", proposal=proposal, stanza_analysis=evidence)
            return _FallbackCandidate(candidate.proposal, encode_stanza_only_candidate(candidate), manifest)

        controller = LunaStanzaProjectAssertionRecovery(profile_digest=checked.selection_digest,
            analyzer_manifest_digest=manifest, request_is_authorized=self._authorized, dispatch=dispatch, recover=recover,
            progress_type=LunaRecoveryDispatchProgressV2)
        result = controller.propose(request=checked, journal=journal, allow_dispatch=allow_dispatch)
        if result is None:
            return None
        dispatches = result.dispatch_progress.dispatches
        upper = len(dispatches)
        lower = upper - int(dispatches[-1:] == ("reserved",))
        if result.origin == "source_only":
            return StanzaOnlyRunResult("source_only", None, lower, upper)
        if result.origin == "luna" and result.proposal.abstained:
            return StanzaOnlyRunResult("source_only", None, lower, upper)
        if result.origin == "stanza":
            if result.artifact_bytes is None:
                return None
            candidate = decode_stanza_only_candidate(result.artifact_bytes)
        else:
            candidate = create_stanza_only_candidate(source_id=checked.source_id, source_digest=checked.source_digest,
                source_text=source_text, source_start=0, source_end=len(source_text), language=checked.language,
                selection_digest=checked.selection_digest, origin="luna", proposal=result.proposal)
        return StanzaOnlyRunResult(result.origin, candidate, lower, upper)
