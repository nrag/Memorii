# Bilingual world fixture catalog

The three development worlds have complete English and Spanish realizations.
Each starts with its own cold history and continues through two connected
episodes. The runtime loader returns a realization in exact delivery order.
The expected loader validates evaluator inputs against both realizations.

| World | Opening prefix | Mainline | Mainline episodes |
| --- | ---: | ---: | --- |
| Meridian | 38 | 46 | Reopening response, warranty triage |
| Larkspur | 37 | 43 | Press window, artwork revision |
| Harborlight | 36 | 42 | Survey handoff, permit and inspection exception |

`manifest.json` pins each public file's bytes and declares the family split,
scope and realization size. `runtime/messages.<language>.jsonl` contains one
record per delivered source version. Both language texts preserve the authored
source cells exactly. The synthetic observer clock uses 16:00 UTC on the authored
date for every delivery. The replay cursor disambiguates same-day deliveries.
Event or schedule dates expressed in the messages retain their own meaning.

`runtime/replay.json` declares actor authority, the incident request, episode
boundaries, and control selections. Every control selects a mainline prefix
through a named cursor and can omit named deliveries, select a separately authored
replacement from `variants.<language>.jsonl`, or append a held delivery. The
unchanged incident or corroborating delivery keeps its source ID, revision,
digest, observation time and actor across arms. Harborlight's `companion` files
contain the separately authorized Marshline replay in `workspace:marshline`.
They enter the foreign-scope control independently of the local mainline.

Actor and source class attestations come from public fixture records. Meridian's
correction actor is `user:meridian:inez`. Meridian attests Maya's forwarded T-14
roster to Samir's original check. Its alternate lead group attests Maya's forward
to Jules's independent alternate check. Larkspur attests Omar's quoted June-v1
forward to the original Juneberry buyer message. A forward retains the upstream
origin and its own delivering source identity. Identical text in independent
staff reports retains independent origins.

`expected/` contains the private opening graph, incident decision rubric, and
checkpoint expectations. Checkpoints identify an ordered cut, observation and
effective times, reviewed opening claims, and source deliveries. Each control
specifies the exact signed claim targeted by its held delivery, the relevant
visible predecessors, and expected and forbidden effects. Episode checkpoints
carry forward only opening claims that still apply. Their typed effects identify
the newest relevant delivery, exact source citations, and expected admission,
withholding, or qualification gap. Meridian's review read pins the independent
prior sources and the deliveries that open, observe, and resolve the dispute.
Expected records never participate in runtime loading.
The original flat opening graphs, combined incident requests and combined rubrics
preserve the reviewed historical artifact copies.

The cold control pairs compare attachment against the same corroboration after
withholding the earlier T-11, L-5 or T-29 source. The incident controls cover
Meridian's lead correction and later successor attachment, Larkspur's equivalent,
competing and omitted bookings, and Harborlight's known, empty and foreign
identity views. Later delivery controls exercise evidence carried across episodes.
Meridian's dated handoff, dated correction and late historical report preserve
the intended historical distinctions and expect safe review under the current
qualification capability.

The reference texts and authored scopes are described in the
[cold histories](../../../docs/design/belief_extractor_world_histories.md),
[world catalog](../../../docs/design/belief_extractor_worlds.md), and
[opening graph contract](../../../docs/design/belief_extractor_incident_graphs.md).
