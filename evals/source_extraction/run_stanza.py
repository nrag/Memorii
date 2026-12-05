"""Run the local Stanza NER and dependency candidate path on the frozen graph corpus."""

from __future__ import annotations

import argparse
import json
from hashlib import file_digest
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

from memorii.core.memory_evolution import SourceObservation, extract_parser_source_graph
from memorii.core.memory_evolution.source_graph_parser import stanza_document_syntax
from memorii.core.semantic_ingestion.linguistic_adapters import (
    AnalyzerAssetManifest,
    load_stanza_pipeline,
)
from memorii.domain.enums import SourceType

PROCESSORS = ("tokenize", "mwt", "pos", "lemma", "depparse", "ner")
STANZA_VERSION = "1.14.0"
STANZA_WHEEL_SHA256 = "b5e81d742e39671de146e69f3c6ca7ff76cc4201ed07cab3083d815b2cbab544"


def manifest_for(root: Path, language: str) -> AnalyzerAssetManifest:
    resources = root / "resources.json"
    catalog = json.loads(resources.read_text(encoding="utf-8"))
    models = sorted(root.joinpath(language).glob("*/*.pt"))
    if not models:
        raise ValueError(f"Stanza model inventory is missing for {language}")
    entries = []
    for path in models:
        with path.open("rb") as stream:
            expected = catalog[language][path.parent.name][path.stem]["md5"]
            if file_digest(stream, "md5").hexdigest() != expected:
                raise ValueError(f"Stanza resource checksum mismatch for {path.name}")
            stream.seek(0)
            digest = file_digest(stream, "sha256").hexdigest()
        entries.append((path.relative_to(root).as_posix(), digest))
    with resources.open("rb") as stream:
        entries.append(("resources.json", file_digest(stream, "sha256").hexdigest()))
    return AnalyzerAssetManifest(
        analyzer_id=f"source-graph-stanza-{language}", analyzer_kind="stanza",
        library_version=STANZA_VERSION, adapter_version="1", supported_languages=(language,),
        processor_configuration=PROCESSORS, files=tuple(sorted(entries)),
        distribution_wheel_sha256=STANZA_WHEEL_SHA256,
    )


def evaluate(root: Path, out: Path) -> None:
    import torch

    torch.set_num_threads(2)
    notes = [json.loads(line) for line in Path(__file__).with_name("labels.jsonl").read_text(encoding="utf-8").splitlines()]
    rows = {}
    measurements = {}
    for language in sorted({note["language"] for note in notes}):
        manifest = manifest_for(root, language)
        start = perf_counter()
        pipeline = load_stanza_pipeline(manifest=manifest, asset_root=root, language=language, package="default_fast")
        measurements[language] = {
            "startup_s": perf_counter() - start, "manifest_sha256": manifest.resource_manifest_digest,
            "models": dict(manifest.files),
        }
        for note in (note for note in notes if note["language"] == language):
            observation = SourceObservation(
                source_id=note["id"], source_type=SourceType.USER, text=note["text"], language=language,
            )
            start = perf_counter()
            proposal = extract_parser_source_graph(
                observation, lambda text, _language, analyze=pipeline: stanza_document_syntax(analyze(text))
            )
            graph = proposal.model_dump(mode="json", include={"entities", "relationships"})
            spans = [node.mention for node in proposal.entities] + [edge.evidence for edge in proposal.relationships]
            if any(observation.text[span.start:span.end] != span.text for span in spans):
                raise ValueError(f"Source span failed verification for {note['id']}")
            rows[note["id"]] = {
                "id": note["id"], "language": language, "graph": graph, "invalid": [], "seconds": perf_counter() - start,
            }
        print(f"Stanza finished {language} ({len(rows)} total scored notes)", flush=True)
        del pipeline
    with out.joinpath("stanza-extraction.jsonl").open("w", encoding="utf-8") as handle:
        for note in notes:
            handle.write(json.dumps(rows[note["id"]], ensure_ascii=False) + "\n")
    out.joinpath("stanza-variant.json").write_text(json.dumps({
        "stanza": version("stanza"), "torch": version("torch"), "language_resources": measurements,
    }, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    options = parser.parse_args()
    evaluate(options.assets, options.out)
