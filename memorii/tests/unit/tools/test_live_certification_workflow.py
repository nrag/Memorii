from __future__ import annotations

import hashlib
import io
import json
import os
import platform
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

WORKFLOW_HELPER = Path(__file__).resolve().parents[4] / "tools" / "live_certification_workflow.py"
REPOSITORY = "example/memorii"
REVISION = "a" * 40
WHEEL = "b" * 64
MODEL_RELEASE = "d" * 64
EXECUTION_IDENTITY = "e" * 64
LAUNCHER = "observation_activation_launch.py"
BOOTSTRAP = "observation_activation_bootstrap.py"
CONFIGURATION = "deployment_configuration.py"
HOST = "live_certification_host.py"


def _write_capsule(
    path: Path,
    *,
    unsafe_member: tuple[str, bytes] | None = None,
    repository: str = REPOSITORY,
    revision: str = REVISION,
    wheel: str = WHEEL,
    extraction_model: str | None = "gpt-6-luna",
    model_release: str | None = MODEL_RELEASE,
    duplicate_model: bool = False,
) -> dict[str, str]:
    modules = {
        LAUNCHER: (
            b"import json, os, stat, sys\n"
            b"assert sys.flags.isolated and sys.flags.no_site and sys.pycache_prefix\n"
            b"assert stat.S_IMODE(os.stat(sys.pycache_prefix).st_mode) == 0o700\n"
            b"assert not any('memorii' in files for _, _, files in os.walk(sys.pycache_prefix))\n"
            b"assert os.environ['OPENAI_API_KEY'] == 'fake-test-credential'\n"
            b"print(json.dumps(sys.argv[1:]))\n"
        ),
        BOOTSTRAP: b"# exact bootstrap bytes\n",
        CONFIGURATION: b"# exact configuration bytes\n",
        HOST: b"# exact measured host bytes\n",
    }
    digests = {name: hashlib.sha256(content).hexdigest() for name, content in modules.items()}
    manifest = {
        "schema": "memorii-live-certification-deployment-v2",
        "repository": repository,
        "source_revision": revision,
        "wheel_sha256": wheel,
        "python_version": platform.python_version(),
        "modules": digests,
    }
    if extraction_model is not None:
        manifest["extraction_model"] = extraction_model
    if model_release is not None:
        manifest["extraction_model_release_sha256"] = model_release
    manifest_json = json.dumps(manifest)
    if duplicate_model:
        manifest_json = manifest_json[:-1] + ', "extraction_model": "gpt-other"}'
    with tarfile.open(path, mode="w") as archive:
        contents = {
            "launch.json": manifest_json.encode(),
            "live_certification_workflow.py": WORKFLOW_HELPER.read_bytes(),
            "environment/bin/prepared": b"offline deployment\n",
            **modules,
        }
        for name, content in contents.items():
            member = tarfile.TarInfo(name)
            member.size = len(content)
            archive.addfile(member, io.BytesIO(content))
        if unsafe_member is not None:
            name, member_type = unsafe_member
            member = tarfile.TarInfo(name)
            member.type = member_type
            member.linkname = "../escaped"
            archive.addfile(member)
    return digests


def _invoke(
    tmp_path: Path,
    operation: str,
    *,
    archive_sha256: str | None = None,
    credential: str | None = None,
) -> subprocess.CompletedProcess[str]:
    archive = tmp_path / "deployment.tar"
    environment = {name: value for name, value in os.environ.items() if name != "OPENAI_API_KEY"}
    if credential is not None:
        environment["OPENAI_API_KEY"] = credential
    command = [
        sys.executable, "-I", "-S", str(WORKFLOW_HELPER), operation,
        "--archive", str(archive),
        "--archive-sha256", archive_sha256 or hashlib.sha256(archive.read_bytes()).hexdigest(),
        "--destination", str(tmp_path / "prepared"),
        "--repository", REPOSITORY,
        "--source-revision", REVISION,
        "--wheel-sha256", WHEEL,
    ]
    if operation == "run":
        command.extend([
            "--source-checkout", str(tmp_path / "source"),
            "--storage-root", str(tmp_path / "storage"),
            "--execution-identity-sha256", EXECUTION_IDENTITY,
            "--seed", "17",
            "--replicate", "1",
        ])
    return subprocess.run(command, check=False, capture_output=True, text=True, env=environment)


@pytest.mark.parametrize("extraction_model", ["gpt-6-luna", "gpt-5.6-luna"])
def test_protected_workflow_stages_and_dispatches_with_exact_pins(tmp_path: Path, extraction_model: str) -> None:
    digs = _write_capsule(tmp_path / "deployment.tar", extraction_model=extraction_model)
    stage = _invoke(tmp_path, "stage")
    assert stage.returncode == 0, stage.stderr
    assert stage.stdout == f"python_version={platform.python_version()}\n"
    prepared = tmp_path / "prepared"
    assert (prepared / "environment/bin/prepared").read_text() == "offline deployment\n"
    launch = _invoke(tmp_path, "run", credential="fake-test-credential")
    assert launch.returncode == 0, launch.stderr
    assert json.loads(launch.stdout) == [
        "--bootstrap", str(prepared / BOOTSTRAP), "--bootstrap-sha256", digs[BOOTSTRAP],
        "--configuration", str(prepared / CONFIGURATION), "--configuration-sha256", digs[CONFIGURATION],
        "--host", str(prepared / HOST), "--host-sha256", digs[HOST],
        "--", "run-replicate",
        "--source-checkout", str(tmp_path / "source"),
        "--source-revision", REVISION,
        "--expected-wheel-sha256", WHEEL,
        "--expected-execution-identity-sha256", EXECUTION_IDENTITY,
        "--extraction-model", extraction_model,
        "--extraction-model-release-sha256", MODEL_RELEASE,
        "--storage-root", str(tmp_path / "storage"),
        "--seed", "17",
        "--replicate", "1",
    ]

    (prepared / LAUNCHER).write_text("raise AssertionError('changed launcher executed')", encoding="utf-8")
    changed = _invoke(tmp_path, "run", credential="fake-test-credential")
    assert changed.returncode == 2
    assert f"module SHA-256 mismatch: {LAUNCHER}" in changed.stderr


@pytest.mark.parametrize(
    ("extraction_model", "duplicate_model", "reason"),
    [
        (None, False, "protected deployment manifest fields are invalid"),
        ("gpt-6-luna --override", False, "protected deployment extraction model is invalid"),
        ("gpt-6-luna", True, "duplicate protected deployment field: extraction_model"),
    ],
)
def test_protected_workflow_rejects_ambiguous_extraction_model_before_staging(
    tmp_path: Path, extraction_model: str | None, duplicate_model: bool, reason: str,
) -> None:
    _write_capsule(tmp_path / "deployment.tar", extraction_model=extraction_model, duplicate_model=duplicate_model)
    stage = _invoke(tmp_path, "stage")
    assert stage.returncode == 2
    assert reason in stage.stderr
    assert not (tmp_path / "prepared").exists()


@pytest.mark.parametrize("model_release", [None, "a" * 63, "z" * 64])
def test_protected_workflow_requires_a_model_release_pin_before_staging(
    tmp_path: Path, model_release: str | None,
) -> None:
    _write_capsule(tmp_path / "deployment.tar", model_release=model_release)
    stage = _invoke(tmp_path, "stage")
    assert stage.returncode == 2
    assert "protected deployment" in stage.stderr
    assert not (tmp_path / "prepared").exists()


@pytest.mark.parametrize(
    ("name", "member_type"),
    [
        ("../escaped", tarfile.REGTYPE),
        ("/escaped", tarfile.REGTYPE),
        ("linked", tarfile.SYMTYPE),
        ("linked", tarfile.LNKTYPE),
    ],
)
def test_protected_workflow_rejects_unsafe_archive_before_extraction(
    tmp_path: Path, name: str, member_type: bytes,
) -> None:
    _write_capsule(tmp_path / "deployment.tar", unsafe_member=(name, member_type))
    stage = _invoke(tmp_path, "stage")
    assert stage.returncode == 2
    assert "invalid protected deployment member" in stage.stderr
    assert not (tmp_path / "prepared").exists()


@pytest.mark.parametrize(
    "inputs",
    [{"repository": "wrong/memorii"}, {"revision": "c" * 40}, {"wheel": "c" * 64}],
)
def test_protected_workflow_requires_matching_lineage_and_wheel(tmp_path: Path, inputs: dict[str, str]) -> None:
    _write_capsule(tmp_path / "deployment.tar", **inputs)
    stage = _invoke(tmp_path, "stage")
    assert stage.returncode == 2
    assert "does not match the expected repository, source revision and wheel" in stage.stderr
    assert not (tmp_path / "prepared").exists()


def test_protected_workflow_rejects_wrong_archive_digest_and_credential_at_stage(tmp_path: Path) -> None:
    _write_capsule(tmp_path / "deployment.tar")
    unpinned = _invoke(tmp_path, "stage", archive_sha256="0" * 64)
    assert unpinned.returncode == 2
    assert "archive SHA-256 mismatch" in unpinned.stderr
    credential = _invoke(tmp_path, "stage", credential="fake-test-credential")
    assert credential.returncode == 2
    assert "OPENAI_API_KEY must be absent" in credential.stderr
    assert not (tmp_path / "prepared").exists()
