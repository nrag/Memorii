# Vineyard verifier losses

The saved combined run matched **41 of 146** directed relationships before review and **30** afterwards. All 11 lost matches have one identifiable prediction each. Five citations were exact. Nine verdicts were unsupported, two were insufficient and none reported a conflict. Those verdicts describe a model's evidence assessment. Matching the reviewed graph and satisfying that assessment are separate tests.

## What changed when the batch grew

The 75 A proposals were an identical prefix of the 171 combined proposals across the 27 messages. Of the original 53 accepted proposals, seven lost support. Five of 22 previously rejected proposals gained support. Of the 11 lost strict matches, three changed from supported in A to rejected in the combined batch. Three already failed in A. The remaining five came from the supplemental field pass. The paired observations show instability. They cannot distinguish sensitivity to neighboring claims from ordinary run variation.

## Individual decisions

Receipt numbers give the zero-based attempt in the combined journal followed by the one-based claim within that attempt. The last column is an interpretation of the source and failed checks. The verifier returned flags and no prose rationale. Each row is scored independently against the entire reviewed message.

| Source and receipt | Directed relationship | Exact citation | A verdict | Combined verdict and failed checks | Interpretation |
| --- | --- | --- | --- | --- | --- |
| loading-roster 21/1 | load request → identifies_equipment_by_tag → actual machine | No | Supported | Unsupported. Direction, meaning, force, identity, time | Asking for a tag is an instruction. The expected graph encodes what a request identifies. The quote ends with an extra period. |
| fern-wash-gate 97/4 | E-40 delivery → dispatch_text_requested_for → me | No | Supported | Unsupported. Identity | The request refers back to the delivery through “the truck”. The speaker is “me”. The verifier accepted the meaning and direction. |
| dispatch-route 112/4 | today's E-40 route → serves_delivery_to → Fern Wash | Yes | Supported | Insufficient. Meaning, identity | The destination is expressed via the customer's south gate. The literal quote and endpoints stayed the same when the batch grew from four to eight. |
| original-b22-booking 177/5 | B-23 → booked_for → Juniper Bench | Yes | Unsupported | Unsupported. Direction, meaning, identity | “Juniper Bench has E-42 at 11 a.m. on B-23” leads with the customer. Reading the booking as subject requires the schema's inverse direction. |
| original-b22-booking 177/6 | B-23 → reserves → E-42 | No | Unsupported | Unsupported. Direction, meaning, identity | The same sentence ties the asset to the booking through “on”. The quote includes the customer. This loss removes the answer about the other booking. |
| supplier-latch-replacement 159/2 | fitted a replacement guard latch → installed → replacement guard latch | Yes | Unsupported | Unsupported. Grounding, direction, meaning, attribution, identity, time | The event contains its own target. The isolated phrase omits the technician. The grader accepts the nested event and object. |
| service-territory 10/4 | McMinnville shop → rents_out → vineyard equipment | No | No proposal | Unsupported. Direction, meaning | “We rent ... from” can describe the renter or the shop operating a rental service. The citation stops before the second site. |
| service-territory 10/5 | Independence depot → rents_out → vineyard equipment | Yes | No proposal | Unsupported. Direction, meaning | The full coordinated phrase still leaves the company as grammatical subject and the depot as a site. Full citation alone did not resolve the role. |
| supplier-transfer 89/4 | on loan to North Spur → covers_equipment_type → tippers | Yes | No proposal | Unsupported. All seven positive checks | The expected owner is an agreement inferred from a loan phrase. The message does not name a contract. The flags do not establish a more precise cause. |
| supplier-latch-replacement 159/5 | E-41 → owned_by → Kitt Shed | No | No proposal | Insufficient. Meaning | The possessive plus the loan strongly suggests ownership, but a possessive alone can describe custody. Only meaning failed. The quote includes the rest of the sentence. |
| release-status 282/2 | fitted latch → serial_reference_on → JC-411 | No | No proposal | Unsupported. Direction, meaning, force | A negated comparison references a serial on “the card”. The existence of a reference is distinct from a successful comparison. Linking the card to JC-411 requires the prior sentence. |

Meaning failed on 10, direction on eight, identity on seven, force and time on three each, grounding and attribution on two each. Counts overlap. Five exact citations failed, so changing quote boundaries alone cannot fix this. The verifier receives the source, surfaces, occurrence numbers, predicate, force, attribution, interval and citation. It does not receive the declared subject or target types or a field definition. A future controlled test could hold the same claims fixed and compare singleton and batch decisions, then separately test schema context. Do not union positive votes or promote unsupported claims.

## What the narrower supplement changes

Filtering old answers removes 46 bound proposals and retains 39 of 41 strict matches, including all 18 exact citations. The two lost matches cross predicted proposition boundaries. The Independence depot serves the Willamette Valley through “Both” in the following sentence. The fitted latch has its serial reference on JC-411 via “the card”. Only the first survived the earlier verifier. Ten of the eleven original verifier losses are still present before verification. Filtering is a precision intervention, with no evidence yet of post-verification improvement.

The signed-release path is a separate graph failure. The previous grouped graph could reach Fern Wash before verification. Its authorizes edge cited the release phrase without “I signed”. The strict scorer already marked the endpoint missing before screening. Counting that edge as a twelfth lost match would be incorrect. On the literal view multiple release mentions also prevent a unique start. Keep both diagnostics visible.

## Reproduction

Use the pinned `object-population-live.fuw87q00/comparison.json` and its sibling `progress.json` in the [implementation plan](occurrence-population.plan.md). Verify the journal digest and match its attempts to the report with shared consumers restored. For each source compare the strict `combined` repaired and screened relationship rows by ordinal. Isolate each candidate with its original full entity list and call `score_reviewed_extraction` to identify the matching proposal. Join the matching member to the verifier's index and the validated reply at `verification_attempt`. Compare the identical proposal against the `objects` decision, including exact reused batches. No reviewed labels or verdicts enter the new field requests.
