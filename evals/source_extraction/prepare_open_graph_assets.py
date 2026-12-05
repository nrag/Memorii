"""Prepare explicitly supplied open-graph language assets for evaluation."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import tempfile
import zipfile
from email.parser import BytesParser
from pathlib import Path
from unicodedata import category, name


def _digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def _copy(source: Path, root: Path, relative: Path, expected: str | None = None) -> dict:
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        raise ValueError("asset path must be relative to its root")
    if source.is_symlink() or not source.is_file():
        raise ValueError(f"asset is not a regular file: {source}")
    digest = _digest(source)
    if expected is not None and digest != expected:
        raise ValueError(f"asset digest does not match its supplied manifest: {source}")
    target = root / relative
    if target.exists():
        if _digest(target) != digest:
            raise ValueError(f"conflicting assets use the same path: {relative}")
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(source, target)
        except OSError:
            shutil.copyfile(source, target)
    return {"relative_path": relative.as_posix(), "sha256": digest}


def _wheel_version(wheel: Path) -> str:
    if wheel.is_symlink() or not wheel.is_file() or wheel.suffix != ".whl":
        raise ValueError("spaCy distribution must be an actual local wheel file")
    with zipfile.ZipFile(wheel) as archive:
        metadata = [name for name in archive.namelist() if name.endswith(".dist-info/METADATA")]
        if len(metadata) != 1:
            raise ValueError("spaCy wheel must have exactly one metadata file")
        data = BytesParser().parsebytes(archive.read(metadata[0]))
    if (data.get("Name") or "").casefold() != "spacy" or not data.get("Version"):
        raise ValueError("wheel metadata must identify a spaCy distribution and version")
    return str(data["Version"])


def _verify_spacy_runtime(wheel: Path, runtime: Path) -> None:
    if runtime.is_symlink() or not runtime.is_dir():
        raise ValueError("spaCy runtime must be an existing non-symlink directory")
    checked = 0
    with zipfile.ZipFile(wheel) as archive:
        for member in archive.infolist():
            if member.is_dir() or not member.filename.startswith(("spacy/", "spacy.libs/")):
                continue
            relative = Path(member.filename)
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError("spaCy wheel contains an unsafe path")
            target = runtime / relative
            if target.is_symlink() or not target.is_file():
                raise ValueError(f"spaCy runtime is missing a wheel file: {relative}")
            digest = hashlib.sha256()
            with archive.open(member) as source:
                for chunk in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(chunk)
            if _digest(target) != digest.hexdigest():
                raise ValueError(f"spaCy runtime differs from the supplied wheel: {relative}")
            checked += 1
    if not checked:
        raise ValueError("spaCy wheel contains no runtime files")


def _validate_structure(value: object) -> None:
    fields = {"subject_dependencies", "object_dependencies", "argument_dependencies", "terminal_punctuation"}
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("each parser requires an explicit complete structure policy")
    for key, items in value.items():
        if (not isinstance(items, list) or any(not isinstance(item, str) or not item for item in items)
                or items != sorted(set(items)) or key in {"subject_dependencies", "object_dependencies"} and not items):
            raise ValueError("parser structure values must be nonempty strings in sorted unique lists")
    if set(value["subject_dependencies"]) & set(value["object_dependencies"]):
        raise ValueError("subject and object dependency labels must be distinct")
    if any(char.isalnum() or char in "\"'`" or category(char) in {"Pi", "Pf"} or "QUESTION MARK" in name(char, "")
           for mark in value["terminal_punctuation"] for char in mark):
        raise ValueError("terminal punctuation must not include alphanumeric, quote or question characters")


def prepare(*, spec: Path, output_assets: Path, output_config: Path) -> None:
    """Stage supplied files without inventing grammar, language or wheel identities."""
    data = json.loads(spec.read_text(encoding="utf-8"))
    fields = {"language_model", "language_runtime_version", "minimum_probability_ppm", "minimum_margin_ppm",
              "stanza_assets", "stanza_packs", "spacy_runtime", "spacy_packs"}
    if not isinstance(data, dict) or set(data) != fields:
        raise ValueError("asset specification must contain exactly the documented fields")
    if output_assets.exists() or output_config.exists():
        raise ValueError("output asset directory and config must not already exist")
    if not output_assets.parent.is_dir() or not output_config.parent.is_dir():
        raise ValueError("output parent directories must already exist")
    entries = json.loads(Path(data["stanza_packs"]).read_text(encoding="utf-8"))
    if not isinstance(entries, list) or any(not isinstance(item, dict) or set(item) != {"pack", "structure"} for item in entries):
        raise ValueError("Stanza packs must be a list of pack and structure objects")
    stanza = {item["pack"]["language"]: item for item in entries}
    if len(stanza) != len(entries):
        raise ValueError("Stanza pack languages must be unique")
    pairs = []
    with tempfile.TemporaryDirectory(prefix=".open-graph-assets-", dir=output_assets.parent) as directory:
        stage = Path(directory) / "assets"
        stage.mkdir()
        detector = _copy(Path(data["language_model"]), stage, Path("language/lid.ftz"))
        for item in data["spacy_packs"]:
            required = {"language", "model_directory", "distribution_wheel", "adapter_version", "structure"}
            if not isinstance(item, dict) or set(item) != required:
                raise ValueError("spaCy pack must contain exactly the documented fields")
            language = item["language"]
            if language not in stanza or any(pair["language"] == language for pair in pairs):
                raise ValueError("each spaCy pack needs one unique matching Stanza pack")
            _validate_structure(stanza[language]["structure"])
            _validate_structure(item["structure"])
            stanza_pack = dict(stanza[language]["pack"])
            for asset in stanza_pack["assets"]:
                relative = Path(asset["relative_path"])
                _copy(Path(data["stanza_assets"]) / relative, stage, relative, asset["sha256"])
            model_root = Path(item["model_directory"])
            if model_root.is_symlink() or not model_root.is_dir():
                raise ValueError("spaCy model directory must be an existing non-symlink directory")
            model_files = sorted(path for path in model_root.rglob("*") if path.is_file())
            if not model_files:
                raise ValueError("spaCy model directory is empty")
            base = Path("spacy") / language
            assets = [_copy(path, stage, base / path.relative_to(model_root)) for path in model_files]
            wheel = Path(item["distribution_wheel"])
            version = _wheel_version(wheel)
            _verify_spacy_runtime(wheel, Path(data["spacy_runtime"]))
            spacy_pack = {"language": language, "analyzer_id": f"source-graph-spacy-{language}",
                          "library_version": version, "adapter_version": item["adapter_version"],
                          "distribution_wheel_sha256": _digest(wheel), "processors": ["parser"],
                          "assets": assets, "model_path": base.as_posix()}
            pairs.append({"language": language, "stanza": stanza_pack, "spacy": spacy_pack,
                          "stanza_structure": stanza[language]["structure"], "spacy_structure": item["structure"]})
        if not pairs:
            raise ValueError("at least one paired language is required")
        pairs.sort(key=lambda pair: pair["language"])
        config = {"language_model": detector, "language_runtime_version": data["language_runtime_version"],
                  "minimum_probability_ppm": data["minimum_probability_ppm"],
                  "minimum_margin_ppm": data["minimum_margin_ppm"], "language_pairs": pairs}
        os.rename(stage, output_assets)
        with output_config.open("x", encoding="utf-8") as stream:
            json.dump(config, stream, indent=2, sort_keys=True)
            stream.write("\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--output-assets", required=True, type=Path)
    parser.add_argument("--output-config", required=True, type=Path)
    args = parser.parse_args()
    prepare(spec=args.spec, output_assets=args.output_assets, output_config=args.output_config)
    print(f"Prepared assets at {args.output_assets} and configuration at {args.output_config}")


if __name__ == "__main__":
    main()
