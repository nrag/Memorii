"""Stage and launch a revision-bound protected certification deployment.

The workflow verifies the independent archive SHA-256 before executing this
file from the archive. The release publisher prepares the observation
activation deployment at /tmp/memorii-live-certification/<source revision>.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from typing import BinaryIO

LAUNCHER = "observation_activation_launch.py"
DEPLOYMENT_SCHEMA = "memorii-live-certification-deployment-v2"
PINNED_MODULES = {
    "bootstrap": "observation_activation_bootstrap.py",
    "configuration": "deployment_configuration.py",
    "host": "live_certification_host.py",
}


def _open_regular(path: Path) -> BinaryIO:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    if not stat.S_ISREG(os.fstat(descriptor).st_mode):
        os.close(descriptor)
        raise ValueError(f"protected deployment file is not regular: {path.name}")
    return os.fdopen(descriptor, "rb")


@contextmanager
def _verified_archive(path: Path, expected_digest: str) -> Iterator[tarfile.TarFile]:
    with _open_regular(path) as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected_digest:
            raise ValueError("protected deployment archive SHA-256 mismatch")
        stream.seek(0)
        with tarfile.open(fileobj=stream, mode="r:") as archive:
            yield archive


def _archive_members(archive: tarfile.TarFile) -> dict[str, tarfile.TarInfo]:
    members: dict[str, tarfile.TarInfo] = {}
    for member in archive:
        name = member.name
        if (
            any(part in {"", ".", ".."} for part in name.split("/"))
            or "\\" in name
            or "\x00" in name
            or name in members
            or member.type not in {tarfile.DIRTYPE, tarfile.REGTYPE, tarfile.AREGTYPE}
            or member.issparse()
        ):
            raise ValueError(f"invalid protected deployment member: {name!r}")
        members[name] = member
    return members


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    values: dict[str, object] = {}
    for key, value in pairs:
        if key in values:
            raise ValueError(f"duplicate protected deployment field: {key}")
        values[key] = value
    return values


def _deployment_manifest(
    archive: tarfile.TarFile, members: dict[str, tarfile.TarInfo], args: argparse.Namespace
) -> tuple[str, dict[str, str], str, str]:
    manifest = members.get("launch.json")
    if manifest is None or not manifest.isfile() or manifest.size > 16_384:
        raise ValueError("protected deployment requires a bounded regular launch.json")
    manifest_stream = archive.extractfile(manifest)
    if manifest_stream is None:
        raise ValueError("protected deployment manifest cannot be read")
    with manifest_stream:
        data = json.load(manifest_stream, object_pairs_hook=_unique_fields)
    if not isinstance(data, dict) or set(data) != {
        "schema", "repository", "source_revision", "wheel_sha256", "python_version", "modules", "extraction_model",
        "extraction_model_release_sha256",
    }:
        raise ValueError("protected deployment manifest fields are invalid")
    if data["schema"] != DEPLOYMENT_SCHEMA:
        raise ValueError("protected deployment manifest schema is invalid")
    if not re.fullmatch(r"[a-f0-9]{40}", args.source_revision) or not re.fullmatch(r"[a-f0-9]{64}", args.wheel_sha256):
        raise ValueError("protected deployment requires exact source and wheel pins")
    if (data["repository"], data["source_revision"], data["wheel_sha256"]) != (
        args.repository, args.source_revision, args.wheel_sha256,
    ):
        raise ValueError("protected deployment does not match the expected repository, source revision and wheel")
    version = data["python_version"]
    if not isinstance(version, str) or not re.fullmatch(r"3\.[0-9]{2}\.[0-9]+", version):
        raise ValueError("protected deployment Python version is invalid")
    extraction_model = data["extraction_model"]
    if not isinstance(extraction_model, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:-]{0,79}", extraction_model):
        raise ValueError("protected deployment extraction model is invalid")
    model_release = data["extraction_model_release_sha256"]
    if not isinstance(model_release, str) or not re.fullmatch(r"[a-f0-9]{64}", model_release):
        raise ValueError("protected deployment extraction model release SHA-256 is invalid")
    digests = data["modules"]
    if (
        not isinstance(digests, dict)
        or set(digests) != {LAUNCHER, *PINNED_MODULES.values()}
        or any(not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest) for digest in digests.values())
        or any(name not in members or not members[name].isfile() for name in digests)
    ):
        raise ValueError("protected deployment module pins are invalid")
    return version, digests, extraction_model, model_release


def _extract(
    archive: tarfile.TarFile, members: dict[str, tarfile.TarInfo], destination: Path
) -> None:
    if not destination.is_absolute() or destination.parent.resolve(strict=True) != destination.parent:
        raise ValueError("protected deployment requires an absolute path with a canonical parent")
    destination.mkdir(mode=0o700)
    for name, member in members.items():
        path = destination / name
        if member.isdir():
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
            continue
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        source = archive.extractfile(member)
        if source is None:
            raise ValueError(f"protected deployment member cannot be read: {name!r}")
        with source, path.open("xb") as output:
            shutil.copyfileobj(source, output)
        path.chmod(0o700 if member.mode & stat.S_IXUSR else 0o600)


def _verify_modules(destination: Path, digests: dict[str, str]) -> None:
    if destination.resolve(strict=True) != destination or not destination.is_dir():
        raise ValueError("protected deployment directory is invalid")
    for name, expected_digest in digests.items():
        with _open_regular(destination / name) as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected_digest:
                raise ValueError(f"protected deployment module SHA-256 mismatch: {name}")


def _add_payload(archive: tarfile.TarFile, source: Path, name: str) -> None:
    status = source.lstat()
    member = tarfile.TarInfo(name)
    member.mode = stat.S_IMODE(status.st_mode) & 0o700
    if stat.S_ISDIR(status.st_mode):
        member.type = tarfile.DIRTYPE
        archive.addfile(member)
        for child in sorted(source.iterdir()):
            _add_payload(archive, child, f"{name}/{child.name}")
    elif stat.S_ISREG(status.st_mode):
        with _open_regular(source) as stream:
            member.size = os.fstat(stream.fileno()).st_size
            archive.addfile(member, stream)
    else:
        raise ValueError(f"protected deployment input is neither a regular file nor a directory: {name!r}")


def _pack(args: argparse.Namespace) -> int:
    """Make the archive from a dedicated tree of already prepared release inputs."""
    root = args.prepared_root
    if not root.is_absolute() or root.resolve(strict=True) != root or not root.is_dir():
        raise ValueError("protected deployment packing requires a canonical prepared directory")
    if (
        not args.archive.is_absolute()
        or args.archive.parent.resolve(strict=True) != args.archive.parent
        or args.archive.is_relative_to(root)
    ):
        raise ValueError("protected deployment archive must be outside the prepared directory at a canonical path")
    modules = {LAUNCHER, *PINNED_MODULES.values()}
    required = modules | {"environment", "authority"}
    if {entry.name for entry in root.iterdir()} != required:
        raise ValueError("protected deployment input must contain the four host modules, environment and public authority")
    if any(not stat.S_ISDIR((root / name).lstat().st_mode) for name in ("environment", "authority")):
        raise ValueError("protected deployment environment and authority must be directories")
    digests = {}
    for name in sorted(modules):
        with _open_regular(root / name) as stream:
            digests[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    manifest = json.dumps({
        "schema": DEPLOYMENT_SCHEMA,
        "repository": args.repository,
        "source_revision": args.source_revision,
        "wheel_sha256": args.wheel_sha256,
        "python_version": args.python_version,
        "modules": digests,
        "extraction_model": args.extraction_model,
        "extraction_model_release_sha256": args.extraction_model_release_sha256,
    }, sort_keys=True).encode()
    with tempfile.NamedTemporaryFile(dir=args.archive.parent) as packed:
        with tarfile.open(fileobj=packed, mode="w") as archive:
            member = tarfile.TarInfo("launch.json")
            member.size = len(manifest)
            archive.addfile(member, BytesIO(manifest))
            _add_payload(archive, Path(__file__).resolve(), "live_certification_workflow.py")
            for name in sorted(required):
                _add_payload(archive, root / name, name)
        packed.seek(0)
        with tarfile.open(fileobj=packed, mode="r:") as archive:
            members = _archive_members(archive)
            _deployment_manifest(archive, members, args)
            for name, expected in digests.items():
                stream = archive.extractfile(members[name])
                if stream is None:
                    raise ValueError(f"protected deployment module cannot be read: {name}")
                with stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                        raise ValueError(f"protected deployment module changed during packing: {name}")
        packed.seek(0)
        digest = hashlib.file_digest(packed, "sha256").hexdigest()
        os.link(packed.name, args.archive)
    print(f"deployment_sha256={digest}")
    return 0


def _launch(
    args: argparse.Namespace, python_version: str, digests: dict[str, str], extraction_model: str, model_release: str,
) -> int:
    if platform.python_version() != python_version:
        raise ValueError("protected deployment requires the exact prepared Python version")
    if not all(path.is_absolute() for path in (args.source_checkout, args.storage_root)):
        raise ValueError("protected deployment requires absolute source checkout and storage paths")
    if not re.fullmatch(r"[a-f0-9]{64}", args.execution_identity_sha256):
        raise ValueError("protected deployment requires an exact production execution identity pin")
    with tempfile.TemporaryDirectory(prefix="memorii-live-launch-") as workspace:
        pycache = Path(workspace) / "pycache"
        pycache.mkdir(mode=0o700)
        command = [
            sys.executable, "-I", "-S", "-X", f"pycache_prefix={pycache}",
            str(args.destination / LAUNCHER),
        ]
        for role, name in PINNED_MODULES.items():
            command.extend([f"--{role}", str(args.destination / name), f"--{role}-sha256", digests[name]])
        command.extend([
            "--", "run-replicate",
            "--source-checkout", str(args.source_checkout),
            "--source-revision", args.source_revision,
            "--expected-wheel-sha256", args.wheel_sha256,
            "--expected-execution-identity-sha256", args.execution_identity_sha256,
            "--extraction-model", extraction_model,
            "--extraction-model-release-sha256", model_release,
            "--storage-root", str(args.storage_root),
            "--seed", str(args.seed),
            "--replicate", str(args.replicate),
        ])
        return subprocess.run(command, cwd=workspace, check=False).returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="operation", required=True)
    pack = subparsers.add_parser("pack")
    stage = subparsers.add_parser("stage")
    run = subparsers.add_parser("run")
    for operation in (pack, stage, run):
        operation.add_argument("--archive", type=Path, required=True)
        operation.add_argument("--repository", required=True)
        operation.add_argument("--source-revision", required=True)
        operation.add_argument("--wheel-sha256", required=True)
    for operation in (stage, run):
        operation.add_argument("--archive-sha256", required=True)
        operation.add_argument("--destination", type=Path, required=True)
    pack.add_argument("--prepared-root", type=Path, required=True)
    pack.add_argument("--python-version", required=True)
    pack.add_argument("--extraction-model", required=True)
    pack.add_argument("--extraction-model-release-sha256", required=True)
    run.add_argument("--source-checkout", type=Path, required=True)
    run.add_argument("--storage-root", type=Path, required=True)
    run.add_argument("--execution-identity-sha256", required=True)
    run.add_argument("--seed", type=int, required=True)
    run.add_argument("--replicate", type=int, required=True)
    args = parser.parse_args()
    try:
        if args.operation == "pack":
            return _pack(args)
        if args.operation == "stage" and "OPENAI_API_KEY" in os.environ:
            raise ValueError("OPENAI_API_KEY must be absent during protected deployment staging")
        with _verified_archive(args.archive, args.archive_sha256) as archive:
            members = _archive_members(archive)
            version, digests, extraction_model, model_release = _deployment_manifest(archive, members, args)
            if args.operation == "stage":
                _extract(archive, members, args.destination)
        _verify_modules(args.destination, digests)
        if args.operation == "stage":
            print(f"python_version={version}")
            return 0
        return _launch(args, version, digests, extraction_model, model_release)
    except (OSError, ValueError, tarfile.TarError) as error:
        parser.exit(2, f"Protected certification deployment failed: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
