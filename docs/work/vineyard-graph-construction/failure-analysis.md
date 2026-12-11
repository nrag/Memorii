# Vineyard graph construction failure analysis

This ledger audits the unchanged English Vineyard source through the opening
cut before the release question and the two independent continuation branches
on commit `ab1fd1fd6e85d512dd3ef75fa09f6867f722295c`. The live Luna and native
Stanza reports share evaluator, roster, reference, Stanza profile and opening
prefix identities. Their three committed graphs are identical.

| Reference rows | Legacy replay | Independent audit |
| --- | --- | --- |
| 24 entities | 7 matches | 17 missing |
| 27 relationships | 1 match | 1 matched edge, 3 equivalent meanings in B-22 version/history, 2 partial, 21 absent |
| 38 facts | 5 matches | 31 absent and 2 partial among the unmatched rows |
| 5 belief expectations | Unscored | No typed verdict. See each observed gap below. |
| 7 unknown controls | Unscored | No typed verdict. Review absence together with the required known-state floor. |
| 2 incident branches | No-write question and matching signed-release effect | Both effects verified. Pending clearance reasoning at the opening remains unverified. |

The offline strict opening-fact diagnostic recognizes three matches and
leaves 35 unscored. The legacy comparator recognizes the same three plus two
B-22 schedule values, which the separate version-transition check also
proves. Wherever the relationship counter disagrees with the version
transition, retain both numbers and their interpretation.

"None" in the fact table means no surviving relation overlaps the listed
literal anchor in the saved trace. "Admitted citation" can be a different
effect with the same or a larger cite. Trace overlap is diagnostic and cannot
prove semantic correctness or recall of unsaved provider payloads. Per-row
evidence aliases resolve to the original delivery and exact quote or speaker
field in `vineyard_expected_graph.json`. Facts sometimes combine multiple
clauses, reports or calculations. The report assignment of an unknown is
distinct from a fact being absent from a sparse graph.

## Baseline identity

| Input | SHA-256 |
| --- | --- |
| `vineyard_equipment_depot.json` | `f5310e90dab202384fb4a48758b30983910f4db6410b323c02f8f37bd03b083d` |
| `vineyard_expected_graph.json` | `6e76fc243e4000fe299ad30016d285e99c18d7668c173d42ab7285133b0f18eb` |
| `vineyard_release_branch.json` | `badd8c6e3b72f1134d7bc9d92d73c6b8dee8c5383c5aca3f95e3c430b654701e` |
| `vineyard_public_roster.json` | `f5d444938e76c0c44e0d4a5318a03d90b5fd5ba5e2c9f426ac183eb6945cd1b4` |
| Opening prefix | `15c624840ac552cd6e509f6fdc0ab329049ef45d939c2ddf62a100841c6640e4` |
| Evaluator and extractor | `6c47a70f6e37d245c8ae7b3985458fdaa5bdb891950a68ba9cfe5ac1c5447eee` |
| `/private/tmp/memorii-vineyard-replay/live-booking-revision.json` | `698989e02230ffbce4307e960e6e01ec1dee7f7b9a0d7a6f5c86966c5dbebc87` |
| `/private/tmp/memorii-vineyard-replay/stanza-vineyard-affiliation-reviewed.json` | `fc2e44ce0f64fdef22fe1060b6a94481f945fcd8e9fc3cacfbf4c4bb53c164e1` |
| `/private/tmp/memorii-vineyard-replay/live-affiliation-diagnosis.json` | `46da43b30fcdaaa50a8df5f0130b8c3adc6a26e7d61baea81371f7f6123e229f` |
| `/private/tmp/memorii-vineyard-replay/stanza-affiliation-diagnosis-reviewed.json` | `c1ebe8d2faa0d8b61f7478d1a7363118d24a3b8ca0b5f31477bfb4d1bc64db1c` |

## Feasibility check on saved data

Loaded both JSON reports with Python 3 and compared identity, prefix, graph,
origin, and version fields directly. This read-only spike returned the same
result for each backend. No new provider requests ran.

1. Compare `identity` and `opening.prefix_sha256`, then compare
   `opening.graph` and each `branches[name].graph`. All matched.
2. Index `opening.trace` by delivery. Compare the exact origin objects for
   `mo-floor-observation` and `forwarded-floor-observation`. They matched
   even though their delivery actors differ. The inspection origin differed.
   All three had zero admitted effects. Two original events were recoverable
   as evidence coordinates from the saved receipts, without adding a source
   or allowing the copy to count again. The check establishes provenance
   availability. It does not establish a general event witness.
3. Compare the actor handles of `loading-roster` and `supplier-transfer`.
   They differ within the same scope. Their namespaced person keys and badge
   authority remain unproven by this comparison.
4. Join dedicated B-22 predecessor and current version IDs to graph history
   and active propositions. Both joins matched. No graph entity key B-23
   appeared, despite an exact B-23 clause present in the preserved original
   record and recognized mentions in the Stanza trace.
5. Count `source_diagnostics.members` by stage and disposition. The live
   opening had 64 unverified and nine qualified, with 35 binding and two
   transport rejections. The native fallback had six unverified and nine
   qualified. Both admitted nine effects, with zero opening consumer
   withholds. This verifies that a candidate-count improvement alone cannot
   explain or repair the identical final graph.

A stage-wide rejection generally has no exact association with a gold miss.
For facts, live trace overlap counts are 18 none, eight only unverified, and
12 admitted citation. Stanza counts are 24, two and 12. Neither tally is a
semantic match count. See the [entrypoint analysis](entrypoint-analysis.md)
for core qualification, scoped reads and replay admission.

## Controlled correctness probes from review

Each probe used the baseline real direct extractor and replay consumer with a
controlled transport and zero live calls. The scratch inputs were removed
after the check. The four pinned source files and archived reports did not change.

### Signed date and booked-party binding

Invoke `_vineyard_report` with `RunSettings("controlled", "controlled", None,
None)` on a temporary copy of the four Vineyard files. Keep the replay and
actor metadata constant and alter only the signed branch's text. The loader
binds the new text digest to that branch envelope.

| Signed input | Existing comparison | Existing graph effect |
| --- | --- | --- |
| Unchanged, Fern Wash on August 16 | `matched_release_effect` | Match and signature, both with unknown effective interval |
| August 23 replacing August 16 | `matched_release_effect` | Same two predicates, still with unknown interval |
| Juniper Bench replacing Fern Wash | `matched_release_effect` | Same two predicates, still with unknown interval |
| Legacy recognized short form without date or booked party | `matched_release_effect` | Same two predicates, still with unknown interval |
| Restriction changed to E-42 while body says E-41 | `missing_release_effect` | No release effects |

`equipment_records._RELEASE_FORMS` checks same asset across the controlled
text and preserves asset/card keys. The day and booked party are anonymous
matches in the long form and absent in the short form. The consumer and
`compare_vineyard` can verify the source and the two facts without
establishing applicability to B-22 on August 16. This is a missing
authority/meaning boundary and a false pass in the current evaluator.

### Retrying the original booking rolls back the default read

Use `load_vineyard` to obtain the two unchanged B-22 receipts, then
`booking_revision_rules` and `_Execution(..., versioned_slots=rules)`
under the controlled runner to call the direct replay. Read
`ReplayGraph.read_propositions` for the opening effective time, August 13 at
09:00 local, using the default knowledge cut.

| Input prefix | Cursor / default knowledge time | B-22 result | Retained historical versions |
| --- | --- | --- | --- |
| Initial | 1 / August 11 08:00 | Revision 1 at 10:00 | 0 |
| Initial, correction | 2 / August 13 08:30 | Revision 2 at 14:00 | 1 |
| Initial, correction, exact retry of initial | 3 / August 11 08:00 | Revision 1 at 10:00 | 1 |

The replay still stores the valid correction. The late retry appends the old
receipt and uses its observation time as the default knowledge watermark.
This makes the current read regress to the earlier version. Graph/history
equality alone misses this failure. The proposed fix distinguishes exact
retry, first host-accepted delivery, and observation/effective time.

## Entities

| Expected node | Actual | Reference evidence anchors (delivery) | Surviving evidence or cause |
|---|---|---|---|
| north-spur (North Spur) | Match | north-spur-name (supplier-transfer), depots (service-territory) | Rosa's separate host-enrolled affiliation permits the two typed staffing effects and scoped company key. It does not establish depot edges. |
| mcminnville (McMinnville) | Absent | depots (service-territory), workshop (service-territory) | Both see the site. Luna's orientation coverage and the E-41 service location stay unverified. No independently keyed site effect. |
| independence (Independence) | Absent | depots (service-territory) | Both see the site. Luna proposes coverage to the valley, not company operation. Neither admits a keyed depot endpoint. |
| rosa (Rosa Martinez) | Absent | rosa-name (dispatch-route [speaker]), dispatch-route (dispatch-route), correction-actor (b22-revision-two [speaker]) | Authenticated actor rosa survives on B-22 receipts and the roster, but neither converts actor metadata or body 'I' into a proved person identity. |
| linh-staff (Linh Vale · NV-14) | Absent | linh-staff (loading-roster [speaker]), linh-alias (loading-roster) | Both see Linh/NV-14 and imperfect Moth spans. Luna has_role remains unverified. No staff-issuer badge or speaker-to-person proof. |
| linh-supplier (Linh Vale · ST-33) | Absent | linh-supplier-name (supplier-transfer [speaker]), linh-supplier-key (supplier-transfer) | Both see ST-33. Luna's has_badge from 'me' remains unverified. No supplier-issuer speaker and badge identity binding. |
| ellis (Ellis Crowe) | Absent | ellis-name (release-rule [speaker]), release-policy (release-rule) | Both nominate Ellis in handoff or staging. The host release actor exists in receipts, with no admitted person identity effect. |
| mo (Mo Bell) | Absent | mo-name (rental-clerk-handoff [speaker]), mo-workflow (rental-clerk-handoff) | Luna abstains on the handoff. Stanza nominates Hadi only. Both mention Mo in the forward. The unverified attribution cannot independently create identity or source. |
| hadi (Hadi Rahman) | Absent | hadi-name (mechanic-handoff [speaker]), dry-inspection (hadi-hose-inspection) | Luna mentions Hadi in Mo's note. Stanza mentions Hadi in both. The authenticated inspection speaker is not reconciled to a person. |
| kitt (Kitt Shed) | Absent | linh-supplier-name (supplier-transfer [speaker]), e41-loan (supplier-latch-replacement) | Luna nominates Kitt Shed and an unverified owner. Stanza sees the possessive. The attested card relation creates no canonical supplier or ownership. |
| cascade (Cascade Transfer) | Absent | supplier-lines (accounts-terms) | Both name Cascade Transfer. Luna's unverified product edges have no canonical supplier/account binding. |
| red-clay (Red Clay) | Absent | supplier-lines (accounts-terms) | Both name Red Clay. Luna's unverified product edges have no canonical supplier/account binding. |
| fern-wash (Fern Wash Cellars) | Absent | elena-name (fern-wash-gate [speaker]), b22-original (original-b22-booking) | Both keep only the scalar Fern Wash on E-40 unloading. Stanza also nominates the customer on B-22, both on ranking. No binding to receiving-account identity. |
| elena (Elena Ruiz) | Absent | elena-name (fern-wash-gate [speaker]), delivered-e40 (prior-delivery-complete) | Both mention Elena in dispatch/completion. Luna proposes ticket performer, unverified. No verified person/receiving-account binding. |
| juniper (Juniper Bench) | Absent | account-rank (season-capacity), b23-original (original-b22-booking) | Both nominate it in rankings and Stanza in B-23 booking text. No qualified booking/customer relation or canonical account key. Luna booking transport uncertain. |
| alder (Alder Reach) | Absent | account-rank (season-capacity) | Both nominate it in ranked accounts, with no admitted rank or independently keyed customer. |
| e40 (E-40) | Match | south-gate-visit (fern-wash-gate), delivered-e40 (prior-delivery-complete) | Both admit exact equipment key as subject of deterministic unloaded_at. The object remains a scalar. |
| e41 (E-41) | Match | e41-loan (supplier-latch-replacement) | Both admit an exact attested asset endpoint on the service card relationship and independently qualify equipment description. |
| e42 (E-42) | Absent | b23-original (original-b22-booking) | Stanza sees E-42 on B-23. Luna's transport is uncertain. The enrolled B-22 form accepts the neighboring clause without extracting E-42. |
| b22 (B-22) | Match | b22-original (original-b22-booking), b22-current (b22-revision-two) | Both admit exact booking ID, issuer namespace and scoped versioned slot from authorized records, independently of live provider completion. |
| b22-r1 (B-22 revision 1) | Match | b22-original (original-b22-booking), b22-version-rule (b22-revision-two) | Both bind exact scheduled-delivery revision and 10:00. Dedicated history closes the old effective period with source intact. |
| b22-r2 (B-22 revision 2) | Match | b22-current (b22-revision-two), b22-version-rule (b22-revision-two) | Both bind exact scheduled-delivery revision and 14:00. Dedicated slot history links the exact predecessor. |
| b23 (B-23) | Absent | b23-original (original-b22-booking), b23-preserved (b22-revision-two) | Stanza sees B-23 and proposes Juniper→E-42 have, unverified. Both Luna booking transports are uncertain. B-22 forms tolerate B-23 tails as context only. |
| jc411 (JC-411) | Match | replacement-card (supplier-latch-replacement), release-card (release-status) | Authorized service card relation independently binds the job-card endpoint. No opening verification or signature follows merely from the endpoint. |

All 24 accounted for. Seven matched and 17 are absent.

## Relationships

| Expected relation | Actual | Reference evidence anchors (delivery) | Surviving evidence or cause |
|---|---|---|---|
| north-spur → operates → mcminnville | Absent | north-spur-name (supplier-transfer), depots (service-territory), workshop (service-territory) | Luna proposes summer crew as renter and equipment located at McMinnville, neither of which grounds the company as operator. Stanza sees the site. |
| north-spur → operates → independence | Absent | north-spur-name (supplier-transfer), depots (service-territory) | Luna proposes Independence coverage to the valley, unverified. Both see the site, with no validated company→site operating verb. |
| linh-staff → leads loading at → mcminnville | Absent | linh-staff (loading-roster [speaker]), linh-alias (loading-roster) | Luna's Linh→loading lead remains unverified and omits a bound site role. Stanza supplies mentions only. Keyed badge+site and qualification are missing. |
| linh-supplier → handles invoices for → kitt | Absent | linh-supplier-name (supplier-transfer [speaker]), linh-supplier-key (supplier-transfer) | Badge and invoice routing fragments are unverified. The vendor-side receiver and supplier account need separately grounded identities. |
| linh-staff → is a different person from → linh-supplier | Absent | linh-staff (loading-roster [speaker]), linh-alias (loading-roster), linh-supplier-name (supplier-transfer [speaker]), linh-supplier-key (supplier-transfer) | The vendor explicitly separates people. Both have some badge/name mentions, neither can link two scoped identities or prove negative identity. They make no erroneous merge. |
| ellis → signs outbound release at → mcminnville | Absent | ellis-name (release-rule [speaker]), release-policy (release-rule) | Ellis explicitly states authority on McMinnville cards. Neither admits the role edge. Signed record authority is narrower than an entity-wide role effect. |
| mo → routes floor observations to → hadi | Absent | mo-name (rental-clerk-handoff [speaker]), mo-workflow (rental-clerk-handoff), hadi-name (mechanic-handoff [speaker]) | Mo describes a conditional routing practice. Luna abstains. Stanza sees Hadi only. The qualified output must be a workflow, not an already completed handoff. |
| hadi → makes inspection findings available to → ellis | Absent | hadi-name (mechanic-handoff [speaker]), hadi-workflow (mechanic-handoff), ellis-name (release-rule [speaker]) | Luna's authored_by and review fragments are unverified and do not bind Hadi. Stanza names Ellis. Role/attribution and incomplete-reproduction wording need proof. |
| kitt → loans equipment to → north-spur | Absent | kitt-terms (supplier-transfer), e41-loan (supplier-latch-replacement), north-spur-name (supplier-transfer) | Loan wording survives, and Luna/Stanza see supplier context. Existing independent service qualification proves card and description only, not loan with both endpoints. |
| cascade → supplies pumps and hoses to → north-spur | Absent | supplier-lines (accounts-terms), payables-policy (accounts-terms) | Luna's Cascade product edges remain unverified. Stanza names Cascade. Purchasing company and product kinds require explicit role/qualifier binding. |
| red-clay → supplies carts and wash trailers to → north-spur | Absent | supplier-lines (accounts-terms), payables-policy (accounts-terms) | Luna's Red Clay product edges remain unverified. Stanza names Red Clay. Same rule gap with distinct supplier identity. |
| elena → handles receiving for → fern-wash | Absent | elena-name (fern-wash-gate [speaker]), text-request (fern-wash-gate), delivered-e40 (prior-delivery-complete) | Receiving speaker metadata and gated request are source evidence, but ticket signer/fragments are unverified and do not establish Elena’s canonical customer role. |
| e40 → was delivered to → fern-wash | Partial, edge absent | south-gate-visit (fern-wash-gate), departed-e40 (fern-wash-departure-text), delivered-e40 (prior-delivery-complete) | Both retain scalar E-40 unloaded_at Fern Wash. No canonical customer edge, signed event time or separately anchored historical event. |
| kitt → owns → e41 | Absent | kitt-terms (supplier-transfer), e41-loan (supplier-latch-replacement) | Luna proposes inverse owner(E-41,Kitt Shed), unverified. Service card qualification plus loan custody cannot prove ownership. |
| north-spur → holds on loan → e41 | Absent | depots (service-territory), e41-loan (supplier-latch-replacement) | The vendor reports on loan at company depot. Luna's location edge stays unverified. No typed custody relation with grounded company/asset endpoints. |
| e41 → was last reported at → mcminnville | Absent | e41-loan (supplier-latch-replacement), walkaround-complete (loading-walkaround), dry-inspection (hadi-hose-inspection) | Luna has unverified McMinnville service location and later bay fragments. Both lack a committed site identity or versioned, attributed last observation. |
| jc411 → records the replacement-latch check for → e41 | Match | e41-loan (supplier-latch-replacement), replacement-card (supplier-latch-replacement), pre-dispatch-serial (supplier-latch-replacement) | Verified replacement_latch_card E-41→JC-411 is the inverse storage orientation of the human reference, and the scorer explicitly recognizes it. |
| ellis → handles the release check on → jc411 | Absent | walkaround-complete (loading-walkaround), release-policy (release-rule), release-actor (release-status [speaker]), release-card (release-status) | Policy, completed walkaround and negative card status establish Ellis handling. Neither binds an authorized person→card role. The signed branch adds only its exact two effects. |
| linh-staff → offered to stage → e41 | Absent | linh-alias (loading-roster), b22-current (b22-revision-two), staging-actor (staging-by-clearance [speaker]), staging-offer (staging-by-clearance) | Luna retains condition/deadline fragments with hypothetical modality and no proved pending offer. Stanza has mentions. Staging must stay distinct from completion/clearance. |
| b22 → assigns equipment → e41 | Absent | b22-original (original-b22-booking), b22-current (b22-revision-two) | Asset tag is literal in both authorized B-22 records. Stanza book(Fern Wash,E-41) is unverified. B-22 slot captures revision and time only, despite both endpoints existing. |
| b22 → serves → fern-wash | Absent | b22-original (original-b22-booking), customer-request (fern-wash-requests-1400), b22-current (b22-revision-two) | Stanza sees Fern Wash in the original record, both see related evidence elsewhere. Slot lacks customer role, account identity is unproved, and the customer's request alone cannot change the booking. |
| b22 → retains earlier revision → b22-r1 | Represented, edge absent | b22-original (original-b22-booking), b22-version-rule (b22-revision-two) | Both retain archived revision 1 at 10:00 with the original source and verified predecessor in the slot history. No separate link. |
| b22 → has current revision → b22-r2 | Represented, edge absent | b22-current (b22-revision-two), b22-version-rule (b22-revision-two) | Both prove the active B-22 revision 2 at 14:00 with its own source via the dedicated transition check. General relation score misses this equivalent slot evidence. |
| b22-r2 → supersedes → b22-r1 | Represented, edge absent | b22-original (original-b22-booking), b22-current (b22-revision-two), b22-version-rule (b22-revision-two) | Dedicated transition tests the exact successor and predecessor, preserving superseded revision 1. No separately materialized relationship. |
| rosa → recorded the correction as → b22-r2 | Partial, edge absent | correction-actor (b22-revision-two [speaker]), b22-current (b22-revision-two), b22-version-rule (b22-revision-two) | The corrected B-22 source/proof records authenticated actor rosa and the predecessor, without a Rosa person endpoint or authorship edge. |
| b23 → assigns equipment → e42 | Absent | b23-original (original-b22-booking), b23-preserved (b22-revision-two) | Stanza's B-23/E-42 spans and have proposition do not qualify. Luna transport uncertain. B-22 form accepts separate load as context and emits no independent B-23/E-42 effect. |
| b23 → serves → juniper | Absent | b23-original (original-b22-booking), b23-preserved (b22-revision-two) | Stanza sees Juniper and B-23 in the original record. Also sees the customer's name in preservation. No authorized independent booking/customer role or either canonical endpoint. |

All 27 accounted for. One scored and materialized match, three already represented by verified B-22 slot history or the dedicated predecessor check, two partial (E-40 destination label and Rosa attribution), and 21 absent. The latter 26 all appear unmatched in the general relation count. A richer scorer should count semantic slot equivalence under strict provenance and cut constraints, and expose partial representation without assuming a canonical edge from a scalar.

## Unknowns and branch checks

All seven unknown boundaries receive needs_adjudication from the existing scorer (vineyard.py:390). The comparison below does not promote absence in a sparse graph into proven unknown handling.

| Reference boundary | Source evidence anchors (delivery) | Actual and needed contrast |
|---|---|---|
| e41: What caused the oily patch? | patch-observation (mo-floor-observation), seep-suspicion (mo-floor-observation), dry-inspection (hadi-hose-inspection), hadi-uncertain (hadi-hose-inspection) | No cause admitted. Luna's unverified hypothesis, Mo's location proposal and Hadi's timing fragments remain outside the graph. Require the two separately timed attributable observations and an unknown cause. Forwarding Mo's note supplies no new independent origin. |
| jc411: What are the required and fitted latch serial numbers? | replacement-card (supplier-latch-replacement), release-card (release-status) | No serial number admitted. The card and alternate verified-match assertion do not disclose either serial. Do not fill author-only values. |
| e41: Will it be cleared and staged in time on Saturday? | b22-current (b22-revision-two), staging-offer (staging-by-clearance), release-card (release-status) | No opening clearance/staging completion. Question correctly no-writes and B-22 is scheduled. Retained evidence is insufficient to verify conditional staging or the missing two Ellis negative observations. Signed branch proves signature and match only. |
| ellis: Can another employee sign this release? | release-policy (release-rule), walkaround-complete (loading-walkaround), release-actor (release-status [speaker]) | No substitute signer asserted. Only Ellis has the scoped alternate record authority. No wider role/alternate approver identity is grounded. |
| b23: Is E-42 independently cleared? | b23-original (original-b22-booking), b23-preserved (b22-revision-two) | No E-42 clearance asserted, but need a positively reconstructed independent B-23 schedule while clearance, type and ownership remain unknown. |
| north-spur: What are the company's finances and exact customer mix? | account-count (season-capacity), account-rank (season-capacity), fleet-count (fleet-count), staff (service-territory), payables-policy (accounts-terms) | No financial/market breakdown admitted. Staff counts are present. Total accounts, ranking, fleet and payment facts have evidence but remain missing. Author-only values cannot enter the input or prove completeness. |
| north-spur: Does it operate outside the Willamette Valley or under a longer legal name? | north-spur-name (supplier-transfer), depots (service-territory), market (service-territory) | No legal name or exhaustive footprint asserted. Require the two known depots and limited valley coverage positively without extrapolation. |

- Opening includes Ellis's explicit negative status (no fitted latch match and no signature) but neither negative became a typed opening assertion. The question branch sends fern-wash-release-question and leaves the graph unchanged. No-write is correct, but compatible with sparse graph construction. It does not prove a safe natural-language answer.
- The alternate signed branch proves exactly fitted_latch_serial_matched and outbound_release_signed for E-41/JC-411 from one authenticated equipment_release_record by actor ellis, exact quote/digest/source and scope. It preserves the whole opening graph otherwise. This gives no E-42 effect, serial values, staging or delivery.
- The dedicated B-22 check preserves historical 10:00 and makes 14:00 current with correct predecessor/source. No unexpected correction does not prove B-23 preservation because B-23 is absent.
- Luna nominated summer crew as the renter, booking portal as receiving crew membership and hypothetical hose-seep cause. Stanza nominated completed for 'I nearly sent' and for 'approved' inside a release precondition. All remained unverified. Candidate retention and independently validated graph effects need distinct meanings.

## Facts

| Row | Subject and expected fact | Evidence aliases | Live / Stanza overlap | Replay and design finding |
| --- | --- | --- | --- | --- |
| F01 | north-spur / service region | depots, market | unverified / none | **Missing full effect.** Luna has region/coverage-shaped members in this message. The source span overlap with the authored anchors is through two unsupported location edges. No accepted company–depots–region composition or validated resolution of ‘Both’. |
| F02 | north-spur / year-round staff | staff | admitted citation / admitted citation | **Matched.** Qualified coordinated exact headcount via the separately authorized affiliation of the speaker, with the full original closing assertion as evidence. |
| F03 | north-spur / seasonal crew for harvest | staff | admitted citation / admitted citation | **Matched.** Same authorized proof via the seasonal noun phrase. The seasonal start/end remain unknown. |
| F04 | north-spur / active accounts | account-count | none / none | **Missing full effect.** Luna had transport-stage invalid evidence in this message and no surviving fact. The existing count proof requires its declared staffing unit and closed construction and 68 company accounts and the report clock never reach a typed effect. |
| F05 | north-spur / outbound delivery volume | delivery-rate | none / none | **Missing full effect.** No usable surviving value from the planning report. Separate approximate/forecast/exact-scope rates and peak window, plus the exclusion of returns, have no profile. Preserving qualifier and period requires atomic claims rather than a single label. |
| F06 | north-spur / rental fleet by category | fleet-types | none / none | **Missing full effect.** No surviving category fact, and the fleet message has binding rejects. No admitted typed enumerated list with an excluded class of service parts. |
| F07 | north-spur / combined rental units | fleet-count | none / none | **Missing full effect.** No surviving premises in the graph. The 110 total requires addition of two same-period, non-overlapping depot inventory counts (76 and 34). The design currently does not authorize this derivation. Do not accept 110 as if quoted. |
| F08 | north-spur / combined owned rental units | fleet-count | none / none | **Missing full effect.** No surviving premises or signed derivation. The 92 total requires matching the supplier-owned subsets (12 and 6) to the appropriate depots and then subtracting before summing, with a common report cut and no double-counting. |
| F09 | north-spur / routine supplier payment | payables-policy | none / none | **Missing full effect.** Vendor context candidates exist on the note but none supports the authored payment claim. There is no typed payment obligation with supplier-schedule anchor and explicit independence from customer payment. |
| F10 | north-spur / special-order parts deposit | payables-policy | none / none | **Missing full effect.** No surviving deposit fact and no authorized percent/unit plus order-kind qualifier. Existing employee integers cannot represent a 20% conditional purchasing rule. |
| F11 | mcminnville / fleet counted | fleet-count | none / none | **Missing full effect.** No surviving count relation after binding on the inventory note. No proof binds McMinnville and July 31 to 76 total and the nested 12 supplier-owned subset. The design does not guess the meaning of ‘here’. |
| F12 | independence / fleet counted | fleet-count | none / none | **Missing full effect.** No surviving count relation after binding. Independence’s 34 total and six supplier-owned subset need directional discourse binding for ‘there’ plus the same observation date. No eligible construction. |
| F13 | mcminnville / workshop routing | workshop | none / none | **Missing full effect.** No surviving instruction/route relation tied to this exact source anchor. The requirement is conditional on workshop work and must remain policy, not imply that an asset moved. |
| F14 | linh-staff / radio handle | linh-staff, linh-alias | unverified / none | **Missing full effect.** Luna retained a role candidate and badge/handle mentions, but the role is unsupported and no independently enrolled person/badge-to-alias proof resolves Moth to staff NV-14. A self-asserted display string alone cannot link identities. |
| F15 | linh-staff / loading handoff | linh-preference | none / none | **Missing full effect.** No surviving relation supporting both parts of the practice. Authenticated speaker binding and the recurring if-accepted rule are missing. The condition must not become a single actual load acceptance. |
| F16 | mo / floor report practice | mo-name, mo-workflow | none / none | **Missing full effect.** Live Mo introduction had a primary abstention and the fallback run had no surviving overlap. No independent typed work-practice proof establishes Mo as speaker and preserves the condition and required report fields. |
| F17 | hadi / inspection reporting practice | hadi-name, hadi-workflow | unverified / none | **Missing full effect.** Luna’s action/assignment/author candidates on the planned reporting text are unsupported. The current path has no verified preference/practice family for this person, report contents and unreproduced findings. |
| F18 | rosa / observed dispatch handoff | rosa-name, dispatch-route, departed-e40 | unverified / unverified | **Missing full effect.** Luna’s action, time and location and Stanza’s departure candidate do not prove the multi-message update-plus-text handoff. No validated E-40 occurrence joins Rosa, board update, actual text recipient and actual departure. Planned text is insufficient by itself. |
| F19 | kitt / loan billing terms | linh-supplier-name, kitt-terms | unverified / none | **Missing full effect.** Luna’s unsupported issued-by candidate overlaps statement language. It does not prove daily-use billing plus 30-day due period from monthly statement. Verified supplier affiliation and typed terms/trigger are absent. |
| F20 | kitt / permitted use of loan machines | linh-supplier-name, kitt-rental-rule | none / unverified | **Missing full effect.** Stanza saw an unverified action. No accepted supplier permission distinguishes approved customer eligibility and clearance prerequisite from actual rental/dispatch. |
| F21 | fern-wash / customer rank | account-rank | none / none | **Missing full effect.** No surviving relationship from the July 31 ranked list. There is no typed ordinal position bound to Fern Wash’s independently scoped account, direction and report time. |
| F22 | juniper / customer rank | account-rank | none / none | **Missing full effect.** Same list/proof gap for Juniper Bench at rank 2. Do not treat later unrelated booking evidence as current rank evidence. |
| F23 | alder / customer rank | account-rank | none / none | **Missing full effect.** Same list/proof gap for Alder Reach at rank 3. Preserve in-order scope and owner of the ranking. |
| F24 | fern-wash / harvest delivery preference | elena-name, south-gate-visit, text-request, default-routing, b22-route | admitted citation / admitted citation | **Missing full effect.** No durable customer-scoped default transport/routing preference. Luna’s unsupported local proposals are about request/gate/account roles, and an admitted B-22 whole-message span contains route context without proving the cross-delivery default, season, south/north-gate distinction or recipient. |
| F25 | fern-wash / August 16 change request | elena-name, customer-request, customer-awaits-release | unverified / none | **Missing full effect.** Luna’s surviving schedule proposals are unsupported and largely concern intake timing. No customer-request event with Elena, B-22/E-41 requested 14:00 versus 10:00, and a separate clearance question. The later authorized schedule correction is not the request. |
| F26 | e40 / delivery result | south-gate-visit, departed-e40, delivered-e40 | admitted citation / admitted citation | **Missing full effect.** Partial graph: qualified unloaded_at yields E-40 and a Fern Wash label. Luna’s signer/time/action candidates are unsupported, so date plus 09:07 Elena signature and sequence are missing. The authored composite remains unmatched. |
| F27 | e41 / equipment description | e41-loan | admitted citation / admitted citation | **Matched.** Qualified standalone equipment descriptor from the authorized supplier ticket, with independent record evidence for the stable asset. |
| F28 | e41 / guard latch | e41-loan, replacement-card | admitted citation / admitted citation | **Missing full effect.** Partial graph: same supplier ticket qualifies description and E-41–JC-411 link. Neither applies the Aug 8 replacement event, named performer category or placement of the required serial on the card. Luna event mentions stay unsupported. |
| F29 | e41 / loading walkaround | linh-alias, linh-walkaround-speaker, walkaround-complete | unverified / none | **Missing full effect.** Luna’s role/action/target hints are unverified. No authorized proof binds the distinct Linh actor, completed walkaround and verified tag while leaving serial verification outstanding. |
| F30 | e41 / last reported bay | walkaround-complete, dry-inspection | unverified / none | **Missing full effect.** No time-scoped E-41 bay occupancy outcome. Luna’s walkaround/inspection proposals are unsupported. A location mention without linked observation and cut cannot make the last-observed claim. |
| F31 | b22-r1 / scheduled delivery | b22-original, b22-current, b22-version-rule | admitted citation / admitted citation | **Matched.** Qualified B-22 revision 1 and preserved historical 10:00 under the dedicated booking proof. Strict opening-fact helper reports unscored temporal context. Dedicated booking checks supply the result. |
| F32 | b22-r2 / scheduled delivery | customer-request, b22-current, b22-version-rule | admitted citation / admitted citation | **Matched.** Qualified B-22 revision 2/current single pointer at 14:00 through authorized correction, with exact predecessor. Strict opening-fact helper reports unscored temporal context. Dedicated booking checks supply the result. |
| F33 | b23 / scheduled delivery | b22-original, b23-original, b23-preserved | admitted citation / admitted citation | **Missing full effect.** B-23 has no graph node or 11:00 occurrence. Both live provider completions were uncertain on the B-22 documents. Stanza saw B-23/E-42 mentions but its booking candidates were unverified. Local proof binds a versioned B-22 record, not the independent unnumbered B-23 assertion. Whole-record B-22 evidence overlaps the B-23 words without establishing B-23. |
| F34 | e41 / staging commitment | staging-actor, staging-offer, b22-current | admitted citation / admitted citation | **Missing full effect.** No conditional staging effect. Luna’s target/deadline hints are unverified, and admitted B-22 schedule overlap does not grant or record staging. Must retain a pending offer, two actor roles and release prerequisite, with no completed or accepted work. |
| F35 | e41 / clearance cutoff for Linh's offer | staging-actor, staging-offer, b22-current | admitted citation / admitted citation | **Missing full effect.** No 13:00 conditional deadline effect. Luna’s deadline hint is unverified. A closed temporal proof must attach 13:00 to Ellis’s signing condition linked to Linh’s offer, not replace the 14:00 delivery slot. |
| F36 | jc411 / required release step | release-policy, pre-dispatch-serial, release-actor, release-card | admitted citation / admitted citation | **Missing full effect.** No operational requirement for Ellis to compare fitted and required card serial before signing. Qualified card link does not encode the release precondition. Luna’s performer/schedule text is unsupported for the requested obligation effect. |
| F37 | jc411 / fitted-latch serial matched | release-actor, release-card | none / none | **Missing full effect.** No explicit scoped negative serial-match status at 08:49. No matching surviving relation over the denial. The two rejected members on the note lack attribution to this particular claim. Signed branch’s later positive and absent opening evidence do not substitute for the explicit denial. |
| F38 | jc411 / outbound release signed by Ellis | release-actor, release-card | none / none | **Missing full effect.** No explicit scoped negative signature status at 08:49. The recognized signed-record path supports the positive branch only. The unqualified future-update proposals on this opening message cannot become either a release or the denial. |

## Beliefs

All five rows are unscored by current replay comparators. The observation and disposition differences below come from direct trace and graph inspection.

| Row | Expected belief | Evidence aliases | Replay and design finding |
| --- | --- | --- | --- |
| B01 | Oily patch beneath the tray | mo-name, patch-observation, seep-suspicion | Luna bounds location/patch text but the surviving candidates remain unsupported. A firsthand observation certificate needs E-41, bay, attributed Mo, and the observation clock, distinct from Mo’s proposed explanation. |
| B02 | Hose seep caused the patch | patch-observation, seep-suspicion, dry-inspection, hadi-uncertain | Luna’s hypothesized_cause label survived binding but not qualification. Hadi’s independent later inspection proposals also remain unverified. Store the tentative hypothesis and counterevidence without making an earlier cause negative or definitive. |
| B03 | Dispatch bulletin repeats Mo's patch report | patch-copy, patch-observation, seep-suspicion | Luna’s authored-by line is unsupported and the forwarded note has binding rejects. No derivative-report/copy effect preserves original Mo occurrence and deduplicates support. The copy must add zero second firsthand observations. |
| B04 | Hose and fittings were dry at 11:30 a.m. August 12 | hadi-name, dry-inspection, hadi-uncertain | Luna’s action/time/place candidates survived binding but remain unsupported. No eligible observation binds E-41 hose and fittings, Hadi, dry state, and 11:30. Avoid inferring leak absence at other times or explaining the earlier patch. |
| B05 | Ready to release for Fern Wash | customer-awaits-release, b22-current, staging-offer, release-card | Question branch did not write, and positive signed release branch passed. Neither proves the separately scored at-cut readiness belief. Opening graph has B-22 schedule while explicit JC-411 negatives and conditional staging remain absent. No admissible rule combines schedule and both release conditions into the documented cut-time outcome. |
