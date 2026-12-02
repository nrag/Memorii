"""Fresh-process bootstrap mechanics; candidate-wheel certification is separate."""
from __future__ import annotations

import base64
import csv
import io
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest

_BOOTSTRAP = Path(__file__).resolve().parents[3] / "tools/observation_activation_bootstrap.py"
_LAUNCHER = _BOOTSTRAP.with_name("observation_activation_launch.py")


def _fixture_configuration(tmp_path: Path, *, additional_package_files: dict[str, bytes] | None = None) -> str:
    site, scripts = tmp_path / "site", tmp_path / "scripts"
    site.mkdir(parents=True)
    scripts.mkdir()
    distributions, installed = [], []
    for name, payload, roots in (
        ("dependency", {"dep.py": b"VALUE = 7\n", "ns/child.py": b"VALUE = 9\n", "../scripts/helper": b"do not execute\n"}, ("dep.py", "ns")),
        ("memorii", {"memorii/__init__.py": b"import dep\nfrom ns import child\nVALUE = dep.VALUE + child.VALUE\n", "memorii/empty.py": b""}, ("memorii",)),
    ):
        if name == "memorii" and additional_package_files:
            payload.update(additional_package_files)
        metadata = f"{name}-1.0.dist-info"
        payload[f"{metadata}/METADATA"] = f"Name: {name}\nVersion: 1.0\n".encode()
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        for path, raw in sorted(payload.items()):
            target = site / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            digest = sha256(raw).hexdigest()
            writer.writerow((path, "sha256=" + base64.urlsafe_b64encode(bytes.fromhex(digest)).decode().rstrip("="), str(len(raw))))
            installed.append((name, "scripts/helper" if path.startswith("../scripts/") else "site/" + path, digest, len(raw)))
        record_path = f"{metadata}/RECORD"
        writer.writerow((record_path, "", ""))
        raw = buffer.getvalue().encode()
        (site / record_path).write_bytes(raw)
        digest = sha256(raw).hexdigest()
        installed.append((name, "site/" + record_path, digest, len(raw)))
        distributions.append((name, "1.0", "a" * 64, digest, roots))
    return f"""
site = pathlib.Path({str(site)!r})
configuration = bootstrap.DeploymentConfiguration(
    site, pathlib.Path({str(scripts)!r}), platform.python_implementation(),
    platform.python_version(), sysconfig.get_platform(), "wheel-no-compile-v1",
    "fresh-private-prefix-v1", "selected-distribution-root-v1",
    tuple(bootstrap.DistributionRow(*row) for row in {distributions!r}),
    tuple(bootstrap.InstalledFileRow(*row) for row in {sorted(installed)!r}),
)
"""


def _launch(tmp_path: Path, mutation: str, *, retained: bool = False) -> subprocess.CompletedProcess[str]:
    declaration = _fixture_configuration(tmp_path)
    site, scripts, cache = (tmp_path / name for name in ("site", "scripts", "cache"))
    cache.mkdir()
    extra = ""
    changed_paths = {
        "changed": site / "dep.py", "extra": site / "unrecorded.py", "script": scripts / "helper",
        "record": site / "memorii-1.0.dist-info/RECORD", "metadata": site / "memorii-1.0.dist-info/METADATA",
        "package_bytecode": site / "memorii/stale.pyc",
    }
    if mutation in changed_paths:
        changed_paths[mutation].write_bytes(b"changed")
    elif mutation == "missing":
        (site / "memorii/empty.py").unlink()
    elif mutation == "symlink":
        (site / "memorii/empty.py").unlink()
        (site / "memorii/empty.py").symlink_to(site / "dep.py")
    elif mutation == "cached_bytecode":
        (cache / "memorii").mkdir()
        (cache / "memorii/stale.pyc").write_bytes(b"stale")
    elif mutation == "preloaded":
        extra = "sys.modules['memorii'] = types.ModuleType('memorii')"
    elif mutation == "preloaded_dependency":
        extra = "sys.modules['dep'] = types.ModuleType('dep')"
    elif mutation == "shadow":
        shadow = tmp_path / "shadow"
        (shadow / "memorii").mkdir(parents=True)
        (shadow / "memorii/__init__.py").write_bytes(b"raise AssertionError('shadow executed')\n")
        extra = f"sys.path.insert(0, {str(shadow)!r})"
    elif mutation == "prefix":
        extra = "sys.pycache_prefix = None"
    verify = f"""
facts = bootstrap.verify_deployment(configuration, private_pycache_prefix=pathlib.Path({str(cache)!r}))
guard = bootstrap.install_selected_distribution_origin_guard(configuration)
"""
    success = f"""
import memorii
assert memorii.VALUE == 16
pathlib.Path({str(tmp_path / 'imported')!r}).write_text("imported")
"""
    if retained:
        verify = """
sys.path.remove(str(site))
current = types.ModuleType("memorii")
sys.modules["memorii"] = current
facts = bootstrap.verify_retained_deployment(configuration)
assert type(facts) is bootstrap.RetainedDeploymentVerificationFacts
"""
        success = """
assert sys.modules["memorii"] is current
assert not any(name.startswith("memorii.") for name in sys.modules)
"""
    runner = tmp_path / "runner.py"
    runner.write_text(f'''
import importlib.util, pathlib, platform, sys, sysconfig, types
spec = importlib.util.spec_from_file_location("trusted_bootstrap", {_BOOTSTRAP.as_posix()!r})
bootstrap = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = bootstrap
spec.loader.exec_module(bootstrap)
{declaration}
sys.path.insert(0, str(site))
{extra}
try:
{''.join(f'    {line}' for line in verify.splitlines(keepends=True))}
except bootstrap.BootstrapVerificationError as exc:
    print("REJECT", str(exc))
    raise SystemExit(3)
assert facts.configuration_identity_digest == bootstrap.deployment_configuration_identity(configuration)
{success}
print("VERIFIED")
''')
    return subprocess.run(
        [sys.executable, "-I", "-X", f"pycache_prefix={cache}", str(runner)],
        capture_output=True, text=True, timeout=30, check=False,
    )


def test_fresh_bootstrap_accepts_pinned_scripts_empty_files_and_namespace_imports(tmp_path: Path) -> None:
    result = _launch(tmp_path, "valid")
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == "VERIFIED"
    assert (tmp_path / "imported").read_text() == "imported"


@pytest.mark.parametrize("mutation", [
    "changed", "extra", "missing", "script", "record", "metadata", "symlink",
    "package_bytecode", "cached_bytecode", "preloaded", "preloaded_dependency", "shadow", "prefix",
])
def test_fresh_bootstrap_rejects_before_import(tmp_path: Path, mutation: str) -> None:
    result = _launch(tmp_path, mutation)
    assert result.returncode == 3, result.stdout + result.stderr
    assert result.stdout.startswith("REJECT bootstrap.")
    assert not (tmp_path / "imported").exists()


@pytest.mark.parametrize("mutation", ["valid", "changed", "script", "symlink", "extra"])
def test_retained_deployment_measures_files_without_importing_prior_package(tmp_path: Path, mutation: str) -> None:
    result = _launch(tmp_path, mutation, retained=True)
    if mutation == "valid":
        assert result.returncode == 0 and result.stdout.strip() == "VERIFIED", result.stdout + result.stderr
    else:
        assert result.returncode == 3 and result.stdout.startswith("REJECT bootstrap."), result.stdout + result.stderr
    assert not (tmp_path / "imported").exists()


@pytest.mark.parametrize("tampered", [False, True])
def test_protected_launcher_passes_only_verified_retained_deployment_and_operator_args(
    tmp_path: Path, tampered: bool,
) -> None:
    live, historical, cache = (tmp_path / name for name in ("live", "historical", "cache"))
    cache.mkdir(mode=0o700)
    preamble = "import pathlib, platform, sysconfig\nimport observation_activation_bootstrap as bootstrap\n"
    live_deployment = tmp_path / "live_configuration.py"
    historical_deployment = tmp_path / "historical_configuration.py"
    live_deployment.write_text(preamble + _fixture_configuration(live))
    historical_deployment.write_text(preamble + _fixture_configuration(historical))
    if tampered:
        (historical / "site" / "dep.py").write_text("VALUE = 8\n")
    host = tmp_path / "host.py"
    host.write_text(f"""
import pathlib
def main(configuration, facts, *, retained_configuration, retained_facts, argv):
    import memorii
    assert pathlib.Path(memorii.__file__).is_relative_to(configuration.installation_root)
    assert retained_configuration.installation_root != configuration.installation_root
    assert type(retained_facts).__name__ == "RetainedDeploymentVerificationFacts"
    assert argv == ["--installation-root", "/reviewed", "serve", "--port", "0"]
    pathlib.Path({str(tmp_path / "host-opened")!r}).touch()
    return 0
""")
    arguments: list[str] = []
    for name, path in (
        ("bootstrap", _BOOTSTRAP), ("configuration", live_deployment),
        ("retained-configuration", historical_deployment), ("host", host),
    ):
        arguments.extend((f"--{name}", str(path), f"--{name}-sha256", sha256(path.read_bytes()).hexdigest()))
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-X", f"pycache_prefix={cache}", str(_LAUNCHER),
         *arguments, "--", "--installation-root", "/reviewed", "serve", "--port", "0"],
        capture_output=True, text=True, timeout=30, check=False,
    )
    if tampered:
        assert result.returncode != 0 and "bootstrap.record_file_mismatch" in result.stderr
    else:
        assert result.returncode == 0, result.stderr
    assert (tmp_path / "host-opened").exists() is not tampered


@pytest.mark.parametrize("failure", [
    None, "changed_install", "wrong_host_pin", "wrong_command", "missing_authority", "wrong_receipt", "wrong_wheel",
])
def test_protected_directory_checkpoint_host_hands_off_measured_inputs(tmp_path: Path, failure: str | None) -> None:
    live, cache = (tmp_path / name for name in ("live", "cache"))
    cache.mkdir(mode=0o700)
    sentinel = tmp_path / "checkpoint-invoked"
    cli = f"""
from pathlib import Path

def main(argv, *, directory_checkpoint):
    assert argv == ["prove-directory-checkpoint", "--storage-root", "scratch", "--authority-root", "authority"]
    assert directory_checkpoint.capability.observation_activation_target_configuration.deployment_configuration == Path({str(live / 'site')!r})
    Path({str(sentinel)!r}).touch()
    return 0
"""
    conversion = """
def deployment_configuration_from_bootstrap(configuration):
    return configuration.installation_root

def deployment_verification_receipt_from_bootstrap(facts):
    assert type(facts).__name__ == "DeploymentVerificationFacts"
    assert facts.distributions[-1].normalized_name == "memorii"
    return facts
"""
    runtime = """
from dataclasses import dataclass

@dataclass
class DirectoryCheckpointRuntimeInputs:
    authority: object
    capability: object
"""
    target = """
from dataclasses import dataclass

@dataclass
class ObservationActivationTargetConfiguration:
    deployment_configuration: object
    deployment_verification_receipt: object
"""
    preamble = "import pathlib, platform, sysconfig\nimport observation_activation_bootstrap as bootstrap\n"
    deployment = tmp_path / "deployment.py"
    deployment.write_text(preamble + _fixture_configuration(live, additional_package_files={
        "memorii/tools/live_certification_policy.py": cli.encode(),
        "memorii/core/benchmark/directory_checkpoint.py": runtime.encode(),
        "memorii/core/memory_evolution/observation_activation_configuration.py": target.encode(),
        "memorii/core/memory_evolution/observation_activation_preparation.py": conversion.encode(),
    }))
    host_template = _BOOTSTRAP.with_name("directory_checkpoint_host.py")
    host = tmp_path / "host.py"
    provision = f"""

def authority(configuration, receipt):
    from types import SimpleNamespace
    from memorii.core.benchmark.directory_checkpoint import DirectoryCheckpointRuntimeInputs
    from memorii.core.memory_evolution.observation_activation_configuration import ObservationActivationTargetConfiguration

    assert len(receipt.configuration_identity_digest) == 64
    target = ObservationActivationTargetConfiguration(configuration, {'None' if failure == 'wrong_receipt' else 'receipt'})
    return DirectoryCheckpointRuntimeInputs(
        SimpleNamespace(verified_wheel_sha256={'"b"' if failure == 'wrong_wheel' else '"a"'} * 64),
        SimpleNamespace(observation_activation_target_configuration=target),
    )
"""
    host.write_text(host_template.read_text() + ("" if failure == "missing_authority" else provision))
    options = []
    for name, path in (("bootstrap", _BOOTSTRAP), ("configuration", deployment), ("host", host)):
        digest = sha256(path.read_bytes()).hexdigest()
        if name == "host" and failure == "wrong_host_pin":
            digest = "0" * 64
        options.extend((f"--{name}", str(path), f"--{name}-sha256", digest))
    if failure == "changed_install":
        (live / "site" / "memorii" / "tools" / "live_certification_policy.py").write_text("raise RuntimeError()")
    command = "run-replicate" if failure == "wrong_command" else "prove-directory-checkpoint"
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-X", f"pycache_prefix={cache}", str(_LAUNCHER), *options,
         "--", command, "--storage-root", "scratch", "--authority-root", "authority"],
        cwd=tmp_path, capture_output=True, text=True, timeout=30, check=False,
    )
    if failure is None:
        assert result.returncode == 0, result.stderr
        assert sentinel.is_file()
    else:
        expected = {
            "changed_install": "bootstrap.file_size_mismatch",
            "wrong_host_pin": "protected_module_digest_mismatch",
            "wrong_command": "directory_checkpoint_command_required",
            "missing_authority": "directory_checkpoint_protected_authority_required",
            "wrong_receipt": "directory_checkpoint_protected_deployment_mismatch",
            "wrong_wheel": "directory_checkpoint_protected_deployment_mismatch",
        }
        assert result.returncode != 0 and expected[failure] in result.stderr, result.stderr
        assert not sentinel.exists()
