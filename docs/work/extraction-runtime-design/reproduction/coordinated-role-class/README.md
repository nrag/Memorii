# Coordinated relational noun class diagnostic

This is a source-only Stanza fallback experiment using an explicitly selected
English dependency pack. It exercises arbitrary relational nouns; the pack
contains grammatical paths and no entity or relationship vocabulary. The
notes are separate from the frozen 50-note corpus. The first positive sentence
was previously used to inspect parser trees, so only the second positive is a
fresh example. The third note checks a negated first clause followed by a
positive sibling.

`nominal-pack-v2.json` binds the exact local WordNet, OMW, NOMLEX and role
model assets by digest. It is an experimental input, not an installed default.
`notes.jsonl` has SHA-256
`9abf55eaa01bfe1700a5cbb9611ba5a3089bbb24ad45aa78aad93566e37f7f92`.
`class-report.json` is the direct production-class result using a Docker-built
wheel (SHA-256 `f2db80701b68bbe52ef819e11dac711e8d9e8b6bf6139306cbfa2baecd9e020b`)
and two actual local analyzers. It made zero provider calls and did not write
or read the graph.

Both positives produced both relations with correct relation labels, direction
and citations. Their subject spans include a leading article that the labels do
not include, so exact directed-edge and exact-citation metrics are 0/5 even
though four subject spans contain the labeled names. The negative first clause
produced no relation; the valid positive sibling was also withheld. These are
open source-boundary and per-clause qualification issues. The three-note check
does not establish general extraction quality or replace the full evaluation.
