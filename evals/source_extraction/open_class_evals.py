"""Evaluate the selected open graph production classes without a Hermes runtime."""

from __future__ import annotations

import json
import tempfile
import time
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

from memorii.core.memory_evolution.bootstrap_profile import (
    BootstrapAuthenticatedLanguageEvidence,
    BootstrapProfileReleaseBuilder,
    BootstrapProfileReleaseVerifier,
)
from memorii.core.memory_evolution.models import SourceObservation
from memorii.core.memory_evolution.source_graph import SourceGraphSpan
from memorii.core.semantic_ingestion.bootstrap_v3_proposal import (
    normalize_bootstrap_provider_proposal,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
    VerifiedBootstrapV3ResourcePolicy,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import (
    CurrentBootstrapV3QuoteAuthority,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import (
    CurrentBootstrapV3RequestMaterializer,
)
from memorii.core.semantic_ingestion.detected_luna_stanza_recovery import (
    classify_open_luna_dispatch,
)
from memorii.core.semantic_ingestion.detected_stanza_qualification import (
    assess_detected_stanza_candidates,
)
from memorii.core.semantic_ingestion.linguistic_adapters import (
    LinguisticAdapterUnavailable,
)
from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
    LunaOpenGraphTransport,
    owned_segment_text,
)
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    LunaRecoveryDispatchProgressV2,
    is_luna_recovery_dispatch_transition,
)
from memorii.core.semantic_ingestion.luna_stanza_recovery import (
    LunaStanzaProjectAssertionRecovery,
)
from memorii.core.semantic_ingestion.open_graph_proposals import (
    OpenGraphProposalAdapter,
)
from memorii.core.semantic_ingestion.project_assertion_dispatch import (
    ProjectAssertionDispatchRecorder,
)
from memorii.core.semantic_ingestion.project_assertions_profile import (
    load_project_assertions_bundle,
)
from memorii.core.semantic_ingestion.source_language_detection import (
    FastTextSourceLanguageDetector,
)
from memorii.core.semantic_ingestion.source_literal_v3_lanes import (
    SourceLiteralV3LaneSet,
)
from memorii.core.semantic_ingestion.source_preparation import (
    BootstrapDetectedTextPreparationProducer,
    BootstrapTextPreparationProducer,
    make_text_preparation_request,
)
from memorii.core.semantic_ingestion.stanza_source_proposals import (
    StanzaSourcePack,
    StanzaSourceProposalExtractor,
    StanzaSourceRecovery,
    UnverifiedStanzaSourceProposal,
)
from memorii.domain.enums import SourceType
from memorii.integrations.hermes_local_authority import authorize_local_level2
from run_extraction_evals import (
    _diagnostic_matches,
    _proposal_edges,
    _proposal_entities,
    _proposal_event_states,
    _stage_event_state_profile,
    _stage_nominal_profile,
    _stage_open_profile,
    _stage_sentence_profile,
    _stage_source_clause_profile,
    _stage_source_literal_date_profile,
    _stage_source_nominal_date_profile,
    _stage_source_syntax_profile,
    _summary,
    _typed_matches,
    gold_edges,
    load_labeled_notes,
)
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)


def _selected_event_states(*, proposal, candidate, mention_capability_selected):
    """Score only independently observed states present in the selected proposal."""
    from memorii.core.semantic_ingestion.source_event_state_publication_v2 import (
        event_mention_matches_selected_proposal,
    )
    from memorii.core.semantic_ingestion.source_event_state_rederivation import (
        selected_proposal_supports_event_state,
    )

    if candidate is None or candidate.candidate.observation.state is None:
        return set()
    observation = candidate.candidate.observation
    fact_selected = selected_proposal_supports_event_state(proposals=(proposal,), candidate=candidate)
    mention_selected = (mention_capability_selected and
        ((proposal.status == "abstained" and not proposal.operation_members) or proposal.status == "complete") and
        event_mention_matches_selected_proposal(observation=observation, bundle=candidate.bundle, proposal=proposal))
    if not (fact_selected or mention_selected):
        return set()
    return {(SourceGraphSpan(text=observation.event.quote, start=observation.event.start,
                             end=observation.event.end), observation.state.state)}


class _ClassJournal:
    """In-memory CAS journal for the production retry controller in class evaluation."""

    def __init__(self):
        self.value = None

    def read(self):
        return True, self.value

    def advance(self, *, expected, updated):
        if self.value != expected or not is_luna_recovery_dispatch_transition(expected, updated):
            return False
        self.value = updated
        return True


def _class_source_id(text: str) -> str:
    return "source:extraction-eval:" + sha256(text.encode("utf-8")).hexdigest()


def _selected_nominal_context(*, nominal, request, material):
    from memorii.core.semantic_ingestion.detected_source_contracts import (
        BootstrapDetectedSegmentLanguageRoute,
    )
    from memorii.core.semantic_ingestion.nominal_qualification_context import (
        NominalQualificationContext,
    )

    route = request.segment.bootstrap_projection.bootstrap_route
    if not isinstance(route, BootstrapDetectedSegmentLanguageRoute):
        return None
    captured = nominal.capture_pair(stanza_request=material.linguistic_request(request, "stanza"),
                                    spacy_request=material.linguistic_request(request, "spacy"))
    if captured is None:
        return None
    return NominalQualificationContext(nominal, captured[2], route.selected_language,
                                       nominal.label_language(route.selected_language))


def _qualified_date_records(*, capability, request, material, lanes, proposal):
    """Requalify the final normalized proposal before scoring literal spans."""
    from memorii.core.semantic_ingestion.bootstrap_v3_evidence import (
        BootstrapV3EvidenceProducer,
    )
    from memorii.core.semantic_ingestion.contracts import BootstrapProposalFactV3

    facts = tuple(item for item in proposal.operation_members
                  if isinstance(item, BootstrapProposalFactV3) and item.object.kind == "literal")
    if not facts:
        return {}
    context = capability.capture(request=request, material=material)
    if context is None:
        return {}
    evidence = BootstrapV3EvidenceProducer(stanza=lanes.stanza, spacy=lanes.spacy,
        predicate_event_detection=lanes.predicate, temporal_resolution=lanes.temporal).produce(
        requests=(request,), linguistic_request=material.linguistic_request, predicate_request=material.predicate_request,
        temporal_request=material.temporal_request, payload_limit_authority=material.runtime_authority.payload_limit_authority,
        renew=lambda: capability.is_current())
    if evidence is None:
        return {}
    records = {}
    for fact in facts:
        record = context.qualify(fact=fact, proposal=proposal, lane_results=evidence, source=material.source)
        if record is not None:
            records[(proposal.proposal_digest, fact.fact_digest)] = record
    return records


def _qualified_date_entities(records):
    return {("time_expression", SourceGraphSpan(text=record.literal_evidence.quote,
        start=record.literal_evidence.span.projection_span.start, end=record.literal_evidence.span.projection_span.end))
        for record in records.values()}


def _fixture_observation(*, source_id: str, text: str):
    digest = sha256(text.encode()).hexdigest()
    seed = build_bootstrap_freeform_prepared_source(source_id=source_id, source_digest=digest, source_text=text)
    projection = seed.semantic_text_projection
    evidence = BootstrapAuthenticatedLanguageEvidence.create(
        source_id=source_id, source_digest=digest, original_text_digest=digest,
        delivery_principal_binding_digest="a" * 64, segment_governance_set_digest="b" * 64,
        governance_carrier_artifact_digest=seed.governance_carrier_artifact.artifact_digest,
        segment_governance_carriers_digest=seed.segment_governance_carriers.carrier_set_digest,
        message_admission_carriers_digest=seed.message_admission_carriers.carrier_set_digest,
        language_declaration=None, language_evidence_kind="missing", language_evidence_trust="missing",
        language_governance_agreement="missing",
    )
    return SourceObservation(
        source_id=source_id, source_digest=digest, text=text, source_type=SourceType.USER,
        delivery_key_digest="c" * 64, retained_text_artifact=projection.retained_text_artifact,
        required_outcome_scopes=projection.required_outcome_scopes, semantic_context=seed.semantic_context,
        semantic_text_projection=projection, segment_governance_carriers=seed.segment_governance_carriers,
        message_admission_carriers=seed.message_admission_carriers,
        governance_carrier_artifact=seed.governance_carrier_artifact, admission_scope_authorization_proof=object(),
        bootstrap_language_evidence=evidence,
    )


def evaluate_open_class(*, mode: str, assets: Path, config: Path, output: Path, limit: int | None,
                        key: str | None, model: str, dataset: Path | None, dataset_sha256: str | None,
                        sentence_assets: Path | None = None, sentence_policy: Path | None = None,
                        nominal_config: Path | None = None, event_state_config: Path | None = None,
                        event_facts: bool = False,
                        source_mentions: bool = False, source_syntax_config: Path | None = None,
                        source_clause_config: Path | None = None,
                        source_literal_dates: bool = False, source_literal_date_config: Path | None = None,
                        source_nominal_date_config: Path | None = None,
                        research_ner_label_map: Path | None = None):
    if mode not in {"live", "fallback"} or mode == "live" and not key:
        raise ValueError("live class evaluation requires a provider key")
    if (sentence_assets is None) != (sentence_policy is None):
        raise ValueError("sentence assets and policy must be supplied together")
    if source_syntax_config is not None and not source_mentions:
        raise ValueError("source syntax requires source mentions")
    if event_facts and event_state_config is None:
        raise ValueError("event facts require selected source event packs")
    if source_literal_dates != (source_literal_date_config is not None):
        raise ValueError("source literal dates require an explicit V2 role-pack config")
    if source_nominal_date_config is not None and not source_literal_dates:
        raise ValueError("nominal date config requires selected source literal dates")
    if research_ner_label_map is not None and not source_mentions:
        raise ValueError("research NER label map requires selected source mentions")
    label_map = None
    if research_ner_label_map is not None:
        from research_ner_label_map import load_research_ner_label_map

        label_map = load_research_ner_label_map(research_ner_label_map)
    notes, digest = load_labeled_notes(dataset=dataset, dataset_sha256=dataset_sha256)
    total = len(notes)
    if limit is not None:
        notes = notes[:limit]
    rows = []
    with tempfile.TemporaryDirectory(prefix="memorii-open-class-eval-") as directory:
        home = Path(directory)
        authorize_local_level2(hermes_home=home)
        selection = _stage_open_profile(config_path=config, assets=assets, home=home, model=model)
        root = home / "memorii" / "open-graph-assets"
        detector = FastTextSourceLanguageDetector.from_local_model(
            model_path=root / selection.language_model.relative_path, model_sha256=selection.language_model.sha256,
            expected_fasttext_version=selection.language_runtime_version,
            minimum_probability_ppm=selection.minimum_probability_ppm, minimum_margin_ppm=selection.minimum_margin_ppm,
        )
        policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
        lanes = SourceLiteralV3LaneSet(
            resource_policy=policy, selection=selection, installation_id=selection.installation_id,
            bootstrap_sidecar_digest=selection.bootstrap_sidecar_digest, asset_root=root,
            detector_fingerprint=detector.model_fingerprint,
        )
        mention_capability = None
        if source_mentions:
            from memorii.core.semantic_ingestion.source_mention_capability import (
                EnrolledSourceMentionCapability,
            )
            from memorii.integrations.hermes_local_authority import (
                select_local_source_mention_capability,
            )

            mention_selection = select_local_source_mention_capability(hermes_home=home)
            mention_capability = EnrolledSourceMentionCapability(lanes=lanes, selection=mention_selection,
                                                                  is_current=lambda: True)
        syntax_capability = None
        if source_syntax_config is not None:
            from memorii.core.semantic_ingestion.source_syntax_capability import (
                EnrolledSourceSyntaxCapability,
            )

            syntax_selection = _stage_source_syntax_profile(config_path=source_syntax_config, home=home)
            syntax_capability = EnrolledSourceSyntaxCapability(mentions=mention_capability, selection=syntax_selection,
                                                                is_current=lambda: True)
        date_selection = None
        date_capability = None
        if source_literal_dates:
            from memorii.core.semantic_ingestion.source_literal_date_role_capability import (
                EnrolledSourceLiteralDateRoleCapability,
            )

            assert source_literal_date_config is not None
            date_selection = _stage_source_literal_date_profile(config_path=source_literal_date_config, home=home)
            date_capability = EnrolledSourceLiteralDateRoleCapability(lanes=lanes, selection=date_selection,
                                                                       is_current=lambda: True)
        nominal_date_capability = None
        nominal_date_selection = None
        if source_nominal_date_config is not None:
            from memorii.core.semantic_ingestion.source_nominal_date_capability import (
                EnrolledSourceNominalDateCapability,
            )

            nominal_date_selection = _stage_source_nominal_date_profile(config_path=source_nominal_date_config, home=home)
            nominal_date_capability = EnrolledSourceNominalDateCapability(lanes=lanes, selection=nominal_date_selection,
                                                                          is_current=lambda: True)
        clause_capability = None
        clause_selection = None
        if source_clause_config is not None:
            from memorii.core.semantic_ingestion.source_clause_capability import (
                EnrolledSourceClauseCapability,
            )

            clause_selection = _stage_source_clause_profile(config_path=source_clause_config, home=home)
            clause_capability = EnrolledSourceClauseCapability(lanes=lanes, selection=clause_selection,
                                                                 is_current=lambda: True)
        event_capability = None
        if event_state_config is not None:
            from memorii.core.semantic_ingestion.source_event_capability import (
                EnrolledSourceEventCapability,
            )

            event_selection = _stage_event_state_profile(config_path=event_state_config, home=home,
                                                          base_selection=selection)
            event_capability = EnrolledSourceEventCapability(lanes=lanes, selection=event_selection,
                                                             is_current=lambda: True)
        nominal = None
        if nominal_config is not None:
            from memorii.core.semantic_ingestion.nominal_enrollment import (
                enroll_nominal_capability,
            )

            nominal_selection = _stage_nominal_profile(config_path=nominal_config, assets=assets, home=home)
            nominal = enroll_nominal_capability(lanes=lanes, selection=nominal_selection)
        profile = BootstrapProfileReleaseVerifier.verify(payloads=BootstrapProfileReleaseBuilder.build().payloads)
        if sentence_assets is not None and sentence_policy is not None:
            from memorii.core.semantic_ingestion.model_sentence_segmentation import (
                ModelSentenceSegmenter,
            )
            from memorii.core.semantic_ingestion.model_source_preparation import (
                ModelTextPreparationProducer,
            )
            from memorii.core.semantic_ingestion.sat_sentence_model import (
                LocalSaTSentenceModel,
            )

            sentence_selection = _stage_sentence_profile(
                assets=sentence_assets, policy_path=sentence_policy, home=home, base_selection=selection,
            )
            sentence_model = LocalSaTSentenceModel(
                selection=sentence_selection, base_selection_digest=selection.selection_digest, asset_root=root,
            )
            producer = ModelTextPreparationProducer(
                profile=profile, detector=detector, selection=selection, lanes=lanes,
                sentence_selection=sentence_selection,
                segmenter=ModelSentenceSegmenter(policy=sentence_selection.policy, model=sentence_model), asset_root=root,
            )
            preparation_policy = sentence_selection.policy
            materializer = CurrentBootstrapV3RequestMaterializer(
                resource_policy=policy, lanes=lanes, model_policy_is_current=lambda candidate: (
                    sentence_selection.authorizes_policy(candidate, base_selection_digest=selection.selection_digest,
                                                         asset_root=root)
                ), literal_date_selection=date_selection,
            )
        else:
            producer = BootstrapDetectedTextPreparationProducer(profile=profile, detector=detector, selection=selection, lanes=lanes)
            preparation_policy = profile.artifacts.profile_manifest.preparation_policy
            materializer = CurrentBootstrapV3RequestMaterializer(resource_policy=policy, lanes=lanes,
                                                                 literal_date_selection=date_selection)
        extractor = StanzaSourceProposalExtractor.from_packs({
            pair.language: StanzaSourcePack(manifest=pair.stanza.manifest(), asset_root=root,
                                            structure_policy=pair.stanza_structure.policy())
            for pair in selection.language_pairs
        }, relational_noun_patterns=nominal.stanza_candidate_patterns() if nominal else None,
           nominal_candidate_providers=nominal.stanza_nominal_providers() if nominal else None,
           allow_source_bound_iso_dates=source_literal_dates,
           source_date_role_packs=({pack.language: pack for pack in date_selection.language_packs}
                                   if date_selection is not None else None),
           source_clause_packs=({pack.language: pack for pack in clause_selection.language_packs}
                                if clause_selection is not None else None))
        for note in notes:
            started = time.perf_counter()
            observation = _fixture_observation(source_id=_class_source_id(note.text), text=note.text)
            language_decisions = []
            for start, end in (() if sentence_assets is not None else BootstrapTextPreparationProducer._safe_ranges(note.text, 4096)):
                decision = detector.detect(
                    note.text[start:end], available_languages={pair.language for pair in selection.language_pairs},
                )
                language_decisions.append({"start": start, "end": end, "status": decision.status,
                                           "language": decision.language, "source_digest": decision.source_digest,
                                           "model_fingerprint": decision.model_fingerprint})
            classify, _, _ = producer.classify_detected_projection(
                profile=profile, ingress=None, projection=observation.semantic_text_projection,
            )
            predicted, entities, event_states, origins, diagnostics = set(), set(), set(), [], []
            validated_mentions = []
            validated_syntax = []
            research_ner_suggestions = []
            unscored_literals, unscored_operations = [], []
            attempt_count = 0
            if classify == "selected_pipeline_pending":
                source = producer(make_text_preparation_request(observation=observation, policy=preparation_policy))
                if sentence_assets is not None:
                    language_decisions = [{"start": proof.route.unicode_scalar_start,
                                           "end": proof.route.unicode_scalar_end,
                                           "status": "selected", "language": proof.route.selected_language,
                                           "source_digest": proof.route.source_digest,
                                           "model_fingerprint": detector.model_fingerprint}
                                          for proof in source.detected_proofs]
                material = materializer.materialize(source=source)
                quotes = CurrentBootstrapV3QuoteAuthority()
                quotes.register(material)
                adapter = OpenGraphProposalAdapter(resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
                                                  allow_source_bound_iso_dates=source_literal_dates)
                for request in material.runtime_authority.proposal_requests:
                    route = request.segment.bootstrap_projection.bootstrap_route
                    lane = lanes.for_route(route)
                    def assess(current, candidate, *, material=material, quotes=quotes):
                        context = None
                        clause_context = (clause_capability.capture(request=current, material=material)
                                          if clause_capability is not None and candidate.proposal.facts else None)
                        date_context = None
                        nominal_date_context = None
                        event_fact_context = None
                        if event_facts and event_capability is not None and candidate.proposal.facts:
                            from memorii.core.semantic_ingestion.source_event_fact_context import (
                                SourceEventFactContextV1,
                            )

                            captured = event_capability.capture(request=current, material=material)
                            if captured is not None:
                                event_fact_context = SourceEventFactContextV1(
                                    capability=event_capability, selection=captured[0], bundle=captured[1])
                        if date_capability is not None and any(fact.object.kind == "literal" for fact in candidate.proposal.facts):
                            from memorii.core.semantic_ingestion.detected_stanza_qualification import (
                                DetectedQualificationResult,
                            )

                            date_context = date_capability.capture(request=current, material=material)
                            if date_context is None:
                                return DetectedQualificationResult("unavailable")
                            if nominal_date_capability is not None:
                                nominal_date_context = nominal_date_capability.capture(request=current, material=material)
                        if nominal is not None:
                            from memorii.core.semantic_ingestion.detected_stanza_qualification import (
                                DetectedQualificationResult,
                            )

                            context = _selected_nominal_context(nominal=nominal, request=current, material=material)
                            if context is None:
                                return DetectedQualificationResult("unavailable")
                        return assess_detected_stanza_candidates(
                            request=current, candidate=candidate, material=material, lanes=lanes,
                            resolve_quote=quotes.resolve, projection_quote_verifier=quotes, is_current=lambda: True,
                            nominal_context=context,
                            allow_source_bound_iso_dates=source_literal_dates,
                            date_role_context=date_context,
                            clause_context=clause_context,
                            nominal_date_context=nominal_date_context,
                            event_fact_context=event_fact_context,
                        )

                    def qualify(current, candidate, *, assess=assess):
                        return assess(current, candidate).proposal
                    def record_source_diagnostics(items, *, diagnostics=diagnostics):
                        diagnostics.extend({"stage": "stanza_source", "reason": item.reason,
                                            "anchor_start": item.anchor_start, "anchor_end": item.anchor_end}
                                           for item in items)
                    def refine(current, candidate, *, material=material):
                        from memorii.core.semantic_ingestion.source_name_refinement import (
                            refine_source_names,
                        )

                        context = _selected_nominal_context(nominal=nominal, request=current, material=material)
                        if context is None:
                            raise LinguisticAdapterUnavailable("selected name evidence is unavailable")
                        return refine_source_names(request=current, candidate=candidate, material=material, context=context)
                    pack = next(pair for pair in selection.language_pairs if pair.language == route.selected_language)
                    selected_refinement = (refine if nominal is not None and "ner" in pack.stanza.processors
                                           and "ner" in pack.spacy.processors else None)
                    def augment_selected(current, candidate, *, material=material):
                        from memorii.core.semantic_ingestion.source_nominal_date_observation import (
                            augment_with_source_nominal_dates,
                        )

                        if event_facts and event_capability is not None:
                            from memorii.core.semantic_ingestion.source_event_proposals import (
                                augment_with_source_event_candidate,
                            )

                            selected = event_capability.propose(request=current, material=material)
                            if selected is not None:
                                candidate = augment_with_source_event_candidate(request=current, source=material.source,
                                                                                 candidate=candidate, selected=selected)
                        if nominal_date_capability is not None:
                            context = nominal_date_capability.capture(request=current, material=material)
                            if context is not None:
                                candidate = augment_with_source_nominal_dates(request=current, source=material.source,
                                                                              candidate=candidate, context=context)
                        return candidate
                    recover = StanzaSourceRecovery(extractor=extractor, analyzer_manifest_digest=lane.stanza_manifest.manifest_digest,
                                                   qualify=qualify, diagnostic_sink=record_source_diagnostics,
                                                   refine_candidate=selected_refinement,
                                                   augment_candidate=augment_selected if nominal_date_capability is not None or event_facts else None)
                    def recover_selected(current, *, recover=recover, material=material, lane=lane, quotes=quotes, route=route):
                        result = recover.recover(current)
                        if mention_capability is None:
                            return result
                        from memorii.core.semantic_ingestion.detected_mention_qualification import (
                            attach_stanza_mentions,
                            select_stanza_mentions,
                        )

                        captured = mention_capability.capture(request=current, material=material)
                        if captured is None:
                            raise LinguisticAdapterUnavailable("selected mention evidence is unavailable")
                        mention_selection, bundle, mention_observations = captured
                        additional = select_stanza_mentions(request=current, material=material,
                            selection=mention_selection, bundle=bundle, analyzer_manifest_digest=lane.stanza_manifest.manifest_digest)
                        if additional is not None and label_map is not None:
                            from research_ner_label_map import apply_research_ner_label_map

                            additional = apply_research_ner_label_map(candidate=additional,
                                observations=mention_observations.observations, bundle=bundle,
                                language=route.selected_language, config=label_map)
                        if result is None:
                            result = additional
                        elif additional is not None:
                            result = attach_stanza_mentions(request=current, material=material, candidate=result,
                                additional=additional, resolve_quote=quotes.resolve, projection_quote_verifier=quotes)
                        if syntax_capability is not None and any(
                                item.language == route.selected_language for item in syntax_capability.selection.language_packs):
                            from memorii.core.semantic_ingestion.detected_syntax_qualification import (
                                select_stanza_syntax,
                            )

                            syntax_capture = syntax_capability.capture(request=current, material=material)
                            if syntax_capture is None:
                                raise LinguisticAdapterUnavailable("selected syntax evidence is unavailable")
                            selected, syntax_bundle, syntax_pack, _ = syntax_capture
                            syntax = select_stanza_syntax(request=current, material=material, selection=selected,
                                bundle=syntax_bundle, pack=syntax_pack, analyzer_manifest_digest=lane.stanza_manifest.manifest_digest)
                            if result is None:
                                result = syntax
                            elif syntax is not None:
                                result = attach_stanza_mentions(request=current, material=material, candidate=result,
                                    additional=syntax, resolve_quote=quotes.resolve, projection_quote_verifier=quotes)
                        return result
                    if mode == "fallback":
                        try:
                            result = recover_selected(request)
                        except LinguisticAdapterUnavailable as error:
                            diagnostics.append({"stage": "independent_qualification", "error": str(error)})
                            origins.append("qualifier_unavailable")
                            continue
                        proposal = result.proposal if result else None
                        origins.append("stanza" if result else "withheld")
                    else:
                        recorder = ProjectAssertionDispatchRecorder()
                        transport = LunaOpenGraphTransport(adapter=adapter, egress_authorized=lambda _: True,
                            credential_resolver=lambda: key, model=model, dispatches=recorder,
                            literal_date_selection=date_selection)
                        def dispatch(current, *, permit, transport=transport, route=route, assess=assess,
                                     diagnostics=diagnostics, material=material, quotes=quotes):
                            result = transport.dispatch_once(current, permit=permit)
                            diagnostics.extend({"stage": "source_evidence", "kind": item.kind,
                                                "local_id": item.local_id, "reason": item.reason}
                                               for item in result.rejected_members)
                            if result.outcome == "accepted" and result.proposal is not None:
                                candidate = UnverifiedStanzaSourceProposal(language=route.selected_language,
                                    source_text=owned_segment_text(current), proposal=result.proposal, syntax=(), diagnostics=())
                                mention_only = (mention_capability is not None and bool(result.proposal.mentions)
                                    and not (result.proposal.facts or result.proposal.corrections
                                             or result.proposal.retractions or result.proposal.action_states
                                             or result.proposal.identity_operations))
                                if mention_only:
                                    from memorii.core.semantic_ingestion.detected_stanza_qualification import (
                                        DetectedQualificationResult,
                                    )

                                    assessment = DetectedQualificationResult("rejected")
                                else:
                                    assessment = assess(current, candidate)
                                if assessment.status == "rejected" and mention_capability is not None:
                                    from memorii.core.semantic_ingestion.detected_mention_qualification import (
                                        assess_primary_mentions,
                                    )
                                    from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
                                        ProjectAssertionDispatchResult,
                                    )

                                    captured = mention_capability.capture(request=current, material=material)
                                    if captured is None:
                                        return ProjectAssertionDispatchResult("unavailable", dispatched=True)
                                    mention_selection, bundle, _ = captured
                                    mentions = assess_primary_mentions(request=current, material=material,
                                        candidate=result.proposal, selection=mention_selection, bundle=bundle,
                                        resolve_quote=quotes.resolve, projection_quote_verifier=quotes)
                                    syntax = None
                                    if syntax_capability is not None and any(
                                            item.language == route.selected_language
                                            for item in syntax_capability.selection.language_packs):
                                        from memorii.core.semantic_ingestion.detected_syntax_qualification import (
                                            assess_primary_syntax,
                                        )

                                        syntax_capture = syntax_capability.capture(request=current, material=material)
                                        if syntax_capture is None:
                                            return ProjectAssertionDispatchResult("unavailable", dispatched=True)
                                        selected, syntax_bundle, syntax_pack, _ = syntax_capture
                                        syntax = assess_primary_syntax(request=current, material=material,
                                            candidate=result.proposal, selection=selected, bundle=syntax_bundle,
                                            pack=syntax_pack, resolve_quote=quotes.resolve,
                                            projection_quote_verifier=quotes)
                                    if mentions.status == "unavailable" or syntax is not None and syntax.status == "unavailable":
                                        return ProjectAssertionDispatchResult("unavailable", dispatched=True)
                                    chosen = {item.local_id for outcome in (mentions, syntax) if outcome is not None
                                              and outcome.proposal is not None for item in outcome.proposal.mentions}
                                    if chosen:
                                        from memorii.core.semantic_ingestion.contracts import (
                                            ProviderSemanticProposal,
                                        )

                                        return ProjectAssertionDispatchResult("accepted", dispatched=True,
                                            proposal=ProviderSemanticProposal(mentions=tuple(item for item in result.proposal.mentions
                                                                                           if item.local_id in chosen), abstained=False),
                                            response_bytes=result.response_bytes,
                                            rejected_members=result.rejected_members)
                                return classify_open_luna_dispatch(result, qualification=assessment.status)
                            return classify_open_luna_dispatch(result)
                        controller = LunaStanzaProjectAssertionRecovery(
                            profile_digest=selection.selection_digest, analyzer_manifest_digest=lane.stanza_manifest.manifest_digest,
                            request_is_authorized=lambda _: True, dispatch=dispatch, recover=recover_selected,
                            progress_type=LunaRecoveryDispatchProgressV2,
                        )
                        try:
                            result = controller.propose(request=request, journal=_ClassJournal())
                        except LinguisticAdapterUnavailable as error:
                            diagnostics.append({"stage": "independent_qualification", "error": str(error)})
                            origins.append("qualifier_unavailable")
                            attempt_count += len(recorder.attempts())
                            continue
                        proposal = result.proposal if result else None
                        origins.append(result.origin if result else "unavailable")
                        if result is not None:
                            diagnostics.append({"stage": "recovery_controller",
                                                "dispatch_states": list(result.dispatch_progress.dispatches)})
                        attempt_count += len(recorder.attempts())
                        diagnostics.extend({"outcome": item.outcome, "provider_status": item.provider_status.value,
                                            "failure_code": item.failure_code.value if item.failure_code else None}
                                           for item in recorder.attempts())
                    if proposal is not None:
                        if (mention_capability is not None and proposal.mentions and not proposal.abstained
                                and not (proposal.facts or proposal.corrections or proposal.retractions
                                         or proposal.action_states or proposal.identity_operations)):
                            proposal = type(proposal).model_validate({**proposal.model_dump(mode="python"), "abstained": True})
                        normalized = normalize_bootstrap_provider_proposal(
                            provider=proposal, request=request, originating_attempt_digest="0" * 64,
                            resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
                            payload_limit_authority=material.runtime_authority.payload_limit_authority,
                        )
                        if mention_capability is not None and normalized.mentions:
                            from memorii.core.semantic_ingestion.source_mention_publication import (
                                _same_mention_span,
                            )

                            captured = mention_capability.capture(request=request, material=material)
                            if captured is None:
                                raise LinguisticAdapterUnavailable("selected mention evidence is unavailable")
                            _mention_selection, _bundle, observations = captured
                            matched_observations = []
                            for observed in observations.observations:
                                if any(item.mention_quote == observed.quote and _same_mention_span(
                                        item.mention_span, observed.source_span, quote=observed.quote)
                                        for item in normalized.mentions):
                                    matched_observations.append(observed)
                                    validated_mentions.append({"quote": observed.quote, "start": observed.start,
                                        "end": observed.end, "proposed_types": list(observed.proposed_types),
                                        "type_status": "unverified"})
                            if label_map is not None:
                                from research_ner_label_map import research_analyzer_suggestions

                                research_ner_suggestions.extend(research_analyzer_suggestions(
                                    observations=matched_observations, bundle=_bundle,
                                    language=route.selected_language, config=label_map))
                        if syntax_capability is not None and normalized.mentions and any(
                                item.language == route.selected_language for item in syntax_capability.selection.language_packs):
                            captured = syntax_capability.capture(request=request, material=material)
                            if captured is None:
                                raise LinguisticAdapterUnavailable("selected syntax evidence is unavailable")
                            for observed in captured[3].observations:
                                if any(item.mention_quote == observed.quote and _same_mention_span(
                                        item.mention_span, observed.source_span, quote=observed.quote)
                                        for item in normalized.mentions):
                                    span = observed.source_span.projection_span
                                    validated_syntax.append({"quote": observed.quote, "start": span.start, "end": span.end,
                                        "evidence_kind": observed.kind, "semantic_status": "unverified"})
                        payload = SimpleNamespace(normalized_proposals=(normalized,))
                        date_records = (_qualified_date_records(capability=date_capability, request=request,
                            material=material, lanes=lanes, proposal=normalized) if date_capability is not None else {})
                        if nominal_date_capability is not None:
                            nominal_date_records = _qualified_date_records(capability=nominal_date_capability, request=request,
                                material=material, lanes=lanes, proposal=normalized)
                            if set(date_records) & set(nominal_date_records):
                                raise ValueError("multiple date evidence records bind the same fact")
                            date_records.update(nominal_date_records)
                        predicted.update(_proposal_edges(payload, unscored_literals=unscored_literals,
                                                         unscored_operations=unscored_operations,
                                                         qualified_date_records=date_records))
                        entities.update(_proposal_entities(payload))
                        entities.update(_qualified_date_entities(date_records))
                        if event_capability is None:
                            event_states.update(_proposal_event_states(payload))
                        else:
                            selected = event_capability.propose(request=request, material=material)
                            event_states.update(_selected_event_states(proposal=normalized, candidate=selected,
                                mention_capability_selected=mention_capability is not None))
            expected = gold_edges(note)
            containment, citations = _diagnostic_matches(predicted, expected)
            typed_edges, typed_citations = _typed_matches(predicted, entities, note)
            row = {"id": note.id, "language": note.language, "origin": ",".join(origins) if origins else classify,
                   "source_language_decisions": language_decisions,
                   "provider_attempts": attempt_count, "provider_diagnostics": diagnostics,
                   "expected_edges": len(expected), "expected_entities": len(note.expected.entities),
                   "matched_entities": len(entities & {(item.type, item.mention) for item in note.expected.entities}),
                   **({"validated_source_mentions": validated_mentions,
                       "expected_source_mention_spans": len({(item.mention.text, item.mention.start, item.mention.end)
                                                             for item in note.expected.entities}),
                       "matched_source_mention_spans": len({(item["quote"], item["start"], item["end"])
                           for item in validated_mentions} & {(item.mention.text, item.mention.start, item.mention.end)
                                                              for item in note.expected.entities})} if source_mentions else {}),
                   **({"validated_source_syntax": validated_syntax,
                       "expected_source_syntax_spans": len({(item.mention.text, item.mention.start, item.mention.end)
                                                            for item in note.expected.entities}),
                       "matched_source_syntax_spans": len({(item["quote"], item["start"], item["end"])
                           for item in validated_syntax} & {(item.mention.text, item.mention.start, item.mention.end)
                                                            for item in note.expected.entities})} if source_syntax_config else {}),
                   "expected_event_states": sum(item.state is not None for item in note.expected.entities),
                   "matched_event_states": len(event_states & {(item.mention, item.state) for item in note.expected.entities
                                                                if item.state is not None}),
                   "proposed_event_states": [{"mention": span.model_dump(mode="json"), "state": state}
                                             for span, state in sorted(event_states, key=lambda item: (item[0].start, item[1]))],
                   "matched_directed_edges": len({edge.direction() for edge in predicted} & {edge.direction() for edge in expected}),
                   "matched_exact_citations": len(predicted & expected), "matched_typed_edges": typed_edges,
                   "matched_typed_citations": typed_citations, "endpoint_containment_matches": containment,
                   "independent_exact_citation_matches": citations,
                   "proposed_edges": [edge.model_dump(mode="json") for edge in sorted(predicted, key=lambda x: (x.predicate, x.subject.start))],
                   "proposed_entities": [{"type": kind, "mention": span.model_dump(mode="json")}
                                         for kind, span in sorted(entities, key=lambda item: (item[1].start, item[0]))],
                   "entity_type_evidence": "unverified_proposal_suggestions",
                   **({"research_ner_type_suggestions": research_ner_suggestions} if label_map is not None else {}),
                   "unscored_literal_edges": unscored_literals, "unscored_operations": unscored_operations,
                   "new_committed_claims": 0,
                   "elapsed_seconds": time.perf_counter() - started}
            rows.append(row)
            summary = _summary(rows)
            for group in (summary["all"], *summary["by_language"].values()):
                group.pop("committed_claims")
            report = {"level": "class", "profile": "open graph V2", "mode": mode, "corpus_sha256": digest,
                      "research_ner_label_map_sha256": (sha256(research_ner_label_map.read_bytes()).hexdigest()
                                                          if research_ner_label_map else None),
                      "research_ner_label_map_scope": ("class-only unverified fallback suggestions; no graph writes"
                                                       if research_ner_label_map else None),
                      "source_mention_selection_digest": (mention_capability.selection.selection_digest
                                                          if mention_capability else None),
                      "nominal_selection_digest": nominal.selection.selection_digest if nominal else None,
                      "event_state_selection_digest": event_capability.selection.selection_digest if event_capability else None,
                      "event_state_config_sha256": sha256(event_state_config.read_bytes()).hexdigest() if event_state_config else None,
                      "source_syntax_config_sha256": sha256(source_syntax_config.read_bytes()).hexdigest() if source_syntax_config else None,
                      "source_clause_config_sha256": sha256(source_clause_config.read_bytes()).hexdigest() if source_clause_config else None,
                      "source_literal_date_selection_digest": date_selection.selection_digest if date_selection else None,
                      "source_literal_date_config_sha256": sha256(source_literal_date_config.read_bytes()).hexdigest() if source_literal_date_config else None,
                      "source_nominal_date_selection_digest": nominal_date_selection.selection_digest if nominal_date_selection else None,
                      "source_nominal_date_config_sha256": sha256(source_nominal_date_config.read_bytes()).hexdigest() if source_nominal_date_config else None,
                      "event_facts_selected": event_facts,
                      "open_profile_config_sha256": sha256(config.read_bytes()).hexdigest(),
                      "sentence_policy_sha256": (sha256(sentence_policy.read_bytes()).hexdigest()
                                                 if sentence_policy is not None else None),
                      "open_selection_digest": selection.selection_digest,
                      "complete": len(rows) == total, "selected_cases_completed": len(rows) == len(notes),
                      "writer_attached": False, "language_source": "source text, independent of dataset labels",
                      "scope": "Direct production extraction classes and independent qualification; no graph writes.",
                      "live_provider_calls": sum(item["provider_attempts"] for item in rows), "summary": summary, "cases": rows}
            output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            print(f"{len(rows)}/{len(notes)} {note.id}: {row['origin']}", flush=True)
    return report
