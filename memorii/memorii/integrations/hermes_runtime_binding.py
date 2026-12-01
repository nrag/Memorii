"""Hermes runtime binding shared by the optional bridge and first-party factory."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING, Literal

from memorii.core.memory_evolution.ingestion_contracts import AuthenticatedHostIngress
from memorii.core.provider.service import ProviderMemoryService
from memorii.integrations.catalog_read_binding import CatalogReadBinding

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.learned_entity_subtype import LearnedEntitySubtypeAuthoringRequest
    from memorii.core.semantic_ingestion.learned_relation import (
        LearnedRelationAuthoringRequest,
        OntologyCandidateReceipt,
        OntologyCandidateReview,
    )


@dataclass(frozen=True)
class HermesAuthenticatedOriginReceipt:
    """Bridge-owned receipt for one immutable, observed user-turn source."""

    session_id: str
    turn_ordinal: int
    author_id: str
    source_content_digest: str
    receipt_digest: str

    @classmethod
    def create(
        cls,
        *,
        session_id: str,
        turn_ordinal: int,
        author_id: str,
        source_content_digest: str,
    ) -> HermesAuthenticatedOriginReceipt:
        if (
            not session_id.strip()
            or turn_ordinal < 1
            or not author_id.strip()
            or len(source_content_digest) != 64
            or any(character not in "0123456789abcdef" for character in source_content_digest)
        ):
            raise ValueError("Hermes origin receipt coordinates are invalid")
        material = (
            f"{session_id}\0{turn_ordinal}\0{author_id}\0{source_content_digest}"
        ).encode()
        return cls(
            session_id=session_id,
            turn_ordinal=turn_ordinal,
            author_id=author_id,
            source_content_digest=source_content_digest,
            receipt_digest=sha256(
                b"memorii.hermes.authenticated-origin-receipt.v1\0" + material
            ).hexdigest(),
        )

    def verify(self) -> bool:
        try:
            expected = self.create(
                session_id=self.session_id,
                turn_ordinal=self.turn_ordinal,
                author_id=self.author_id,
                source_content_digest=self.source_content_digest,
            )
        except ValueError:
            return False
        return expected == self


@dataclass(frozen=True)
class HermesAuthenticatedForwardingReceipt:
    """Factory-issued proof binding one forwarded payload to its origin."""

    origin_receipt: HermesAuthenticatedOriginReceipt
    child_session_id: str
    child_source_content_digest: str
    receipt_digest: str

    @classmethod
    def create(
        cls,
        *,
        origin_receipt: HermesAuthenticatedOriginReceipt,
        child_session_id: str,
        child_source_content_digest: str,
    ) -> HermesAuthenticatedForwardingReceipt:
        if (
            not origin_receipt.verify()
            or not child_session_id.strip()
            or len(child_source_content_digest) != 64
            or any(
                character not in "0123456789abcdef"
                for character in child_source_content_digest
            )
        ):
            raise ValueError("Hermes forwarding receipt coordinates are invalid")
        material = (
            f"{origin_receipt.receipt_digest}\0{child_session_id}\0"
            f"{child_source_content_digest}"
        ).encode()
        return cls(
            origin_receipt=origin_receipt,
            child_session_id=child_session_id,
            child_source_content_digest=child_source_content_digest,
            receipt_digest=sha256(
                b"memorii.hermes.authenticated-forwarding-receipt.v1\0" + material
            ).hexdigest(),
        )

    def verify(self) -> bool:
        try:
            expected = self.create(
                origin_receipt=self.origin_receipt,
                child_session_id=self.child_session_id,
                child_source_content_digest=self.child_source_content_digest,
            )
        except ValueError:
            return False
        return expected == self


HermesOriginReceipt = (
    HermesAuthenticatedOriginReceipt | HermesAuthenticatedForwardingReceipt
)


@dataclass(frozen=True)
class HermesProviderRuntimeBinding:
    """One configured service and its host-owned authenticated ingress issuer."""

    service: ProviderMemoryService
    issue_ingress: Callable[[object], AuthenticatedHostIngress]
    completed_turn_runtime: object | None = None
    catalog_read: CatalogReadBinding | None = None
    absent_author_id: str = "memorii.hermes.author.absent.v1"
    revoke_structured_submission_grant: Callable[[str], None] | None = None
    activate_learned_candidate: Callable[[str], object] | None = None
    approve_learned_candidate: Callable[[str], OntologyCandidateReceipt] | None = None
    select_prior_learned_version: Callable[[str], object] | None = None
    learned_ontology_runtime: object | None = None
    learned_ontology_status: Callable[[], object] | None = None
    issue_origin_receipt: Callable[
        [str, int, str, str], HermesAuthenticatedOriginReceipt
    ] | None = None
    issue_forwarding_receipt: Callable[
        [HermesAuthenticatedOriginReceipt, str, str],
        HermesAuthenticatedForwardingReceipt,
    ] | None = None
    review_learned_candidate: Callable[[str], OntologyCandidateReview] | None = None
    reject_learned_candidate: Callable[[str], Literal["rejected"]] | None = None
    prepare_learned_rebase: Callable[[], OntologyCandidateReceipt] | None = None
    author_learned_relation: Callable[[LearnedRelationAuthoringRequest], OntologyCandidateReceipt] | None = None
    author_learned_entity_subtype: Callable[[LearnedEntitySubtypeAuthoringRequest], OntologyCandidateReceipt] | None = None
    retry_learned_catalog_refresh: Callable[[], bool] | None = None
    verify_source_only_startup: Callable[[], None] | None = None
    protected_release: Callable[[], AbstractContextManager[None]] | None = None
    protected_catalog_release: Callable[[], AbstractContextManager[None]] | None = None
    close_storage: Callable[[], None] | None = None
    protected_stock_read_release: Callable[[], AbstractContextManager[None]] | None = None


__all__ = [
    "HermesAuthenticatedForwardingReceipt",
    "HermesAuthenticatedOriginReceipt",
    "HermesOriginReceipt",
    "HermesProviderRuntimeBinding",
]
