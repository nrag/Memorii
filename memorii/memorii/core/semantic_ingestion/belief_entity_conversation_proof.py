"""Independently derive closed conversational effects from authorized syntax."""

from __future__ import annotations

import re
from hashlib import sha256
from typing import NamedTuple

from memorii.core.memory_evolution.stanza_native_syntax import SyntaxSentence
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    BeliefPolicy,
    ConversationProof,
    ConversationProofForm,
    ConversationProofIssuer,
    ConversationProofProfile,
    CountedInteger,
    EffectiveInterval,
    EvidenceReference,
    OrganizationAffiliation,
    ScalarValue,
    SourceEntity,
    SourceMessage,
    SourceRelationship,
    SourceSpan,
)
from memorii.core.semantic_ingestion.belief_entity_organization_counts import (
    OrganizationCountBinding,
    bind_organization_counts,
    organization_affiliation,
    organization_counts_are_asserted,
)
from memorii.core.semantic_ingestion.stanza_candidate_extraction import StanzaCandidateBatch
from memorii.core.semantic_ingestion.stanza_candidate_relations import affirmative_scope
from memorii.core.semantic_ingestion.stanza_graph_candidates import uncommitted_cues

_SUBJECT = re.compile(r"[A-Z][A-Z0-9]{0,15}(?:-[A-Z0-9]{1,16})+")
_AMOUNT = re.compile(r"0|[1-9][0-9]{0,8}")
_WORDS = re.compile(r"[^ \t]+")
_OUTSIDE_ASSERTION = frozenset({"advcl", "conj", "ccomp", "parataxis", "acl", "mark"})
_NONASSERTED_MOOD = frozenset({"Mood=Cnd", "Mood=Imp", "Mood=Sub"})


class _BoundForm(NamedTuple):
    assertion: SourceSpan
    subject: SourceSpan
    cue: SourceSpan
    value: SourceSpan
    unit: SourceSpan | None
    negator: SourceSpan | None
    normalized: ScalarValue


def _span(text: str, offset: int, first: int, last: int) -> SourceSpan:
    return SourceSpan(start=offset + first, end=offset + last, quote=text[first:last])


def _bound_form(message: SourceMessage, form: ConversationProofForm) -> _BoundForm | None:
    statement = message.text.strip()
    if not statement or any(char in statement for char in "\r\n!?¿¡\"“”‘’«»"):
        return None
    text = statement.removesuffix(".")
    offset = len(message.text) - len(message.text.lstrip())
    words = tuple(_WORDS.finditer(text))
    cue_count = len(form.cue_tokens)
    if len(words) < cue_count + 2 or _SUBJECT.fullmatch(words[0][0]) is None or not any(
        char.isdigit() for char in words[0][0]
    ):
        return None
    cue_words = words[1:cue_count + 1]
    if tuple(word[0].casefold() for word in cue_words) != tuple(word.casefold() for word in form.cue_tokens):
        return None
    body = words[cue_count + 1:]
    unit = None
    if form.units:
        if len(body) < 2 or _AMOUNT.fullmatch(body[0][0]) is None:
            return None
        unit = _span(text, offset, body[1].start(), body[-1].end())
        normalized = next((item.normalized for item in form.units if item.surface.casefold() == unit.quote.casefold()), None)
        if normalized is None:
            return None
        value = _span(text, offset, *body[0].span())
        scalar = ScalarValue(kind="integer", value=CountedInteger(amount=int(value.quote), unit=normalized))
    else:
        value = _span(text, offset, body[0].start(), body[-1].end())
        normalized = next((item.normalized for item in form.values if item.surface.casefold() == value.quote.casefold()), None)
        if normalized is None:
            return None
        scalar = ScalarValue(kind="label", value=normalized)
    negative = next((word for word in cue_words if form.negator and word[0].casefold() == form.negator.casefold()), None)
    return _BoundForm(
        _span(statement, offset, 0, len(statement)), _span(text, offset, *words[0].span()),
        _span(text, offset, cue_words[0].start(), cue_words[-1].end()), value, unit,
        _span(text, offset, *negative.span()) if negative is not None else None, scalar,
    )


def _has_assertive_syntax(message: SourceMessage, sentence: SyntaxSentence, bound: _BoundForm) -> bool:
    tokens = sentence.tokens
    if not tokens or message.language is None:
        return False
    ids = {token.id for token in tokens}
    roots = tuple(token for token in tokens if token.head == 0)
    if len(ids) != len(tokens) or len(roots) != 1:
        return False
    position = bound.assertion.start
    excluded = uncommitted_cues(message.language)
    # An analyzer language also needs audited scope markers. New locales supply
    # them through the existing lexicon rather than gaining permissive defaults.
    if not excluded:
        return False
    present_finite = 0
    for token in tokens:
        if (not position <= token.start < token.end <= bound.assertion.end
                or message.text[position:token.start].strip() or token.head not in ids | {0}
                or token.role in _OUTSIDE_ASSERTION or token.features & _NONASSERTED_MOOD
                or token.role == "xcomp" and token.upos == "VERB"
                or token.lemma.casefold() in excluded):
            return False
        if (token.role in {"advmod", "neg"} or token.upos == "ADV" or "Polarity=Neg" in token.features) and (
            bound.negator is None or (token.start, token.end) != (bound.negator.start, bound.negator.end)
        ):
            return False
        if "VerbForm=Fin" in token.features:
            if "Tense=Pres" not in token.features:
                return False
            present_finite += 1
        elif token.role == "aux" and "VerbForm=Part" in token.features:
            return False
        position = token.end
    if position != bound.assertion.end or present_finite != 1:
        return False
    # Assess the full commitment scope for a denial too, while excluding only
    # its separately bound negator from the affirmative-scope detection pass.
    scope = sentence if bound.negator is None else SyntaxSentence(tuple(
        token for token in tokens if (token.start, token.end) != (bound.negator.start, bound.negator.end)
    ), sentence.names)
    if affirmative_scope(text=message.text, language=message.language, sentence=scope, uncommitted=excluded) != scope:
        return False
    root = roots[0]
    by_id = {token.id: token for token in tokens}
    subject_tokens = tuple(token for token in tokens if bound.subject.start <= token.start < token.end <= bound.subject.end)
    semantic_heads = {root.id} if root not in subject_tokens else set()
    if len(subject_tokens) > 1 and root in subject_tokens:
        # Some models make the first fragment of an ID the root and attach the
        # remaining subject fragment to the actual lexical predicate.
        semantic_heads = {token.head for token in subject_tokens if token.role == "nsubj" and token.head in by_id
                          and bound.cue.start <= by_id[token.head].start < bound.assertion.end}
    if not any(token.role == "nsubj" and token.head in semantic_heads for token in subject_tokens):
        return False
    if bound.negator is not None and not any(
        (token.start, token.end) == (bound.negator.start, bound.negator.end)
        and token.head in semantic_heads
        and (token.role in {"advmod", "neg"} or "Polarity=Neg" in token.features) for token in tokens
    ):
        return False
    return bound.unit is None or any(
        (token.start, token.end) == (bound.value.start, bound.value.end) and token.role == "nummod"
        and token.head in by_id and bound.unit.start <= by_id[token.head].start < by_id[token.head].end <= bound.unit.end
        for token in tokens
    )


def enrolled_proof_issuer(
    message: SourceMessage, predicate: str, policy: BeliefPolicy, *, authority_key: str | None = None,
) -> ConversationProofIssuer | None:
    origin = message.origin
    rule = policy.for_key(message.scope, authority_key or predicate)
    if (origin is None or origin.occurrence_id != message.source_id or origin.actor_id != message.actor_id
            or origin.source_class != message.source_class or rule is None or message.source_class not in rule.source_classes):
        return None
    evidence = EvidenceReference(evidence_id=message.source_id, scope=message.scope, source_id=message.source_id,
        revision=message.revision, digest=message.digest, source_class=message.source_class, actor_id=message.actor_id, origin=origin)
    if not rule.allows_record(evidence):
        return None
    return next((issuer for issuer in policy.conversation_issuers if issuer.scope == message.scope
        and issuer.predicate == predicate and message.actor_id in issuer.actors and message.source_class in issuer.source_classes), None)


def _witness(message: SourceMessage, profile: ConversationProofProfile, selection: str, fingerprint: str,
             form: ConversationProofForm, issuer: ConversationProofIssuer, bound: _BoundForm) -> ConversationProof:
    return ConversationProof(envelope_digest=sha256(message.model_dump_json().encode("utf-8")).hexdigest(),
        profile_digest=profile.digest(), selection_digest=selection, analyzer_fingerprint=fingerprint,
        predicate=form.predicate, issuer_namespace=issuer.issuer_namespace, identifier=bound.subject.quote,
        assertion=bound.assertion, subject=bound.subject, cue=bound.cue, value=bound.value, unit=bound.unit,
        negator=bound.negator, normalized=bound.normalized, polarity="negative" if bound.negator else "positive",
        interval=EffectiveInterval.current(message.observed_at))


def _organization_witness(
    message: SourceMessage, profile: ConversationProofProfile, selection: str, fingerprint: str,
    affiliation: OrganizationAffiliation, bound: OrganizationCountBinding,
) -> ConversationProof:
    return ConversationProof(
        envelope_digest=sha256(message.model_dump_json().encode("utf-8")).hexdigest(),
        profile_digest=profile.digest(), selection_digest=selection, analyzer_fingerprint=fingerprint,
        predicate=bound.measure.predicate, issuer_namespace=affiliation.issuer_namespace,
        identifier=affiliation.organization_id, assertion=bound.assertion,
        subject=bound.subject, cue=bound.cue, value=bound.value, unit=bound.unit,
        normalized=ScalarValue(kind="integer", value=CountedInteger(amount=bound.amount, unit=bound.measure.unit)),
        polarity="positive", affiliation=affiliation,
        interval=(EffectiveInterval.unknown() if bound.measure.seasonal_tail
                  else EffectiveInterval.current(message.observed_at)),
    )


def _organization_proof(
    message: SourceMessage, profile: ConversationProofProfile, policy: BeliefPolicy, bound: OrganizationCountBinding,
    *, selection: str, fingerprint: str,
) -> ConversationProof | None:
    issuer = enrolled_proof_issuer(message, bound.measure.predicate, policy)
    if issuer is None or (affiliation := organization_affiliation(message, policy, issuer.issuer_namespace)) is None:
        return None
    return _organization_witness(message, profile, selection, fingerprint, affiliation, bound)


def _organization_proofs(
    message: SourceMessage, profile: ConversationProofProfile, policy: BeliefPolicy, batch: StanzaCandidateBatch,
    *, selection: str, fingerprint: str,
) -> tuple[ConversationProof, ...]:
    matches: dict[str, list[ConversationProof]] = {}
    for form in profile.organization_counts:
        if form.language != message.language:
            continue
        for sentence in batch.sentences:
            if not sentence.tokens:
                continue
            assertion = _span(message.text, 0, sentence.tokens[0].start, sentence.tokens[-1].end)
            bounds = bind_organization_counts(message, form, assertion)
            if not organization_counts_are_asserted(message, sentence, bounds):
                continue
            for bound in bounds:
                proof = _organization_proof(message, profile, policy, bound, selection=selection, fingerprint=fingerprint)
                if proof is not None:
                    matches.setdefault(proof.predicate, []).append(proof)
    return tuple(rows[0] for rows in matches.values() if len(rows) == 1)


def _proof_members(proof: ConversationProof, subject_type: str) -> tuple[SourceEntity, SourceRelationship]:
    subject = SourceEntity(member_id=f"conversation-proof:subject:{proof.subject.start}", span=proof.subject,
        proposed_type=subject_type, distinguishing_key=proof.identifier, issuer_namespace=proof.issuer_namespace)
    relationship = SourceRelationship(member_id=f"conversation-proof:{proof.predicate}", span=proof.assertion,
        subject_member_id=subject.member_id, predicate=proof.predicate, object=proof.normalized,
        polarity=proof.polarity, interval=proof.interval, qualification="qualified",
        reason="matched_conversation_proof", conversation_proof=proof)
    return subject, relationship


def qualify_conversation_proof(
    message: SourceMessage, profile: ConversationProofProfile, policy: BeliefPolicy, batch: StanzaCandidateBatch,
    *, selection: str, fingerprint: str,
) -> tuple[tuple[SourceEntity, ...], tuple[SourceRelationship, ...]]:
    if (batch.source_digest, batch.language, batch.analyzer_fingerprint) != (message.digest, message.language, fingerprint):
        return (), ()
    matches = []
    if len(batch.sentences) == 1:
        for form in profile.forms:
            if (form.language != message.language
                    or (issuer := enrolled_proof_issuer(message, form.predicate, policy)) is None
                    or (bound := _bound_form(message, form)) is None
                    or not _has_assertive_syntax(message, batch.sentences[0], bound)):
                continue
            proof = _witness(message, profile, selection, fingerprint, form, issuer, bound)
            matches.append(_proof_members(proof, form.subject_type))
    if len(matches) > 1:
        matches.clear()
    matches.extend(_proof_members(proof, "organization") for proof in _organization_proofs(
        message, profile, policy, batch, selection=selection, fingerprint=fingerprint,
    ))
    return tuple({subject.member_id: subject for subject, _ in matches}.values()), tuple(
        relationship for _, relationship in matches
    )


def verify_conversation_proof(
    message: SourceMessage, profile: ConversationProofProfile, policy: BeliefPolicy, subject: SourceEntity,
    relationship: SourceRelationship, *, selection: str, fingerprint: str,
) -> bool:
    """Check the same trusted stage and independently recompute literal bindings at admission."""
    proof = relationship.conversation_proof
    if (proof is None or relationship.qualification != "qualified" or relationship.modality != "asserted"
            or relationship.basis != "direct" or relationship.slot is not None or relationship.correction
            or relationship.attributed_to_member_id is not None or relationship.withdrawal or relationship.qualifiers
            or (subject.member_id, subject.span, subject.distinguishing_key, subject.issuer_namespace) != (
                relationship.subject_member_id, proof.subject, proof.identifier, proof.issuer_namespace,
            ) or (relationship.predicate, relationship.object, relationship.polarity, relationship.span, relationship.interval)
            != (proof.predicate, proof.normalized, proof.polarity, proof.assertion, proof.interval)):
        return False
    if proof.affiliation is not None:
        return subject.proposed_type == "organization" and sum(
            bound.measure.predicate == proof.predicate
            and proof == _organization_proof(message, profile, policy, bound, selection=selection, fingerprint=fingerprint)
            for form in profile.organization_counts
            for bound in bind_organization_counts(message, form, proof.assertion)
        ) == 1
    return sum(form.language == message.language and form.predicate == proof.predicate
        and form.subject_type == subject.proposed_type
        and (issuer := enrolled_proof_issuer(message, form.predicate, policy)) is not None
        and (bound := _bound_form(message, form)) is not None
        and proof == _witness(message, profile, selection, fingerprint, form, issuer, bound) for form in profile.forms) == 1
