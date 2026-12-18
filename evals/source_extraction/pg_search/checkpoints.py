"""Populate a Docker volume once. Verify it before each offline experiment."""

import hashlib
import shutil
import sys
import urllib.request
from pathlib import Path

COLBERT = "c1e84128e85ef755c096a95bdb06b47793b13acf"
QWEN = "e61197ed45024b0ed8a2d74b80b4d909f1255473"
MODELS = {
    COLBERT: (
        "colbert-ir/colbertv2.0",
        [
            "cbdcc01dc7772fd0e5e1d85d5de695faf8c4935ae3c7ea3fdb6c24397b284f3c",
            "5fd1c882abbd30517dced455a2c9768945ec726b96727927e4959348d9de550b",
            "a16a31c8d474339d7a46afe7eb8583b24f8b74806af6e25294506523f9d0acfb",
            "3f58890b1dfdfec066ef12ba431fa9d56992da9e30a53489242c4156e37e9017",
        ],
    ),
    QWEN: (
        "Qwen/Qwen3-Reranker-0.6B",
        [
            "d479c427a9ca5295218063d4f9aca4f297ab4ac27487cca7af42c84643d51ef0",
            "aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4",
            "253153d0738ceb4c668d2eff957714dd2bea0b56de772a9fdccd96cbf517e6a0",
            "27cd75a405b9c1b46b59abfd88aaa209e6fed2a1972cde9b70e7659537c5e65b",
        ],
    ),
}
FILES = ("config.json", "tokenizer.json", "tokenizer_config.json", "model.safetensors")
ROOT = Path("/models")


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def verify(download: bool = False) -> None:
    for revision, (name, hashes) in MODELS.items():
        for filename, expected in zip(FILES, hashes, strict=True):
            path = ROOT / revision / filename
            if not path.exists() and download:
                path.parent.mkdir(exist_ok=True)
                url = f"https://huggingface.co/{name}/resolve/{revision}/{filename}"
                partial = path.with_suffix(".part")
                with urllib.request.urlopen(url, timeout=180) as source, partial.open("wb") as out:
                    shutil.copyfileobj(source, out)
                if digest(partial) != expected:
                    raise ValueError(f"Download failed checksum {path}")
                partial.replace(path)
            if digest(path) != expected:
                raise ValueError(f"Checkpoint failed checksum {path}")
        print("Verified", name, revision)


if __name__ == "__main__":
    verify(download=sys.argv[1:] == ["--download"])
