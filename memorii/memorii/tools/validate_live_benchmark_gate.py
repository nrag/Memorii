"""Evaluate a multi-seed live memory-evolution benchmark gate."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from memorii.core.benchmark.calibration.gates import (
    evaluate_live_gate_with_policy,
    load_live_reports,
)
from memorii.core.benchmark.calibration.policy import DEFAULT_LIVE_CERTIFICATION_POLICY
from memorii.core.benchmark.reproducibility import (
    LiveInstallationSource,
    build_release_package_fingerprint,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--source-revision", required=True)
    parser.add_argument("--source-checkout", type=Path, required=True)
    parser.add_argument("--baseline-root", type=Path)
    parser.add_argument("--output", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    policy = DEFAULT_LIVE_CERTIFICATION_POLICY
    try:
        key_hex = os.environ.get("MEMORII_LIVE_DIRECTORY_ENROLLMENT_PUBLIC_KEY", "")
        if re.fullmatch(r"[0-9a-f]{64}", key_hex) is None:
            raise ValueError("live benchmark gate requires a trusted directory enrollment public key")
        enrollment_key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(key_hex))
        execution_digest = os.environ.get("MEMORII_LIVE_EXECUTION_IDENTITY_SHA256", "")
        if re.fullmatch(r"[0-9a-f]{64}", execution_digest) is None:
            raise ValueError("live benchmark gate requires a pinned production execution identity")
        query_model = os.environ.get("MEMORII_LLM_MODEL", "")
        if re.fullmatch(r"[a-zA-Z0-9._:/-]{1,80}", query_model) is None:
            raise ValueError("live benchmark gate requires the selected structured query model")
        installation_source = LiveInstallationSource(
            revision=args.source_revision,
            source_tree_digest=build_release_package_fingerprint(checkout=args.source_checkout, revision=args.source_revision),
            wheel_sha256=os.environ.get("MEMORII_LIVE_WHEEL_SHA256", ""),
        )
        reports = load_live_reports(
            args.root,
            suite=policy.suite,
            mode=policy.mode,
            profile=policy.profile,
            directory_policy=policy,
            directory_enrollment_key=enrollment_key,
            installation_source=installation_source,
            expected_query_model=query_model,
            expected_execution_identity_digest=execution_digest,
        )
        baseline_reports = (
            load_live_reports(
                args.baseline_root,
                suite=policy.suite,
                mode=policy.mode,
                profile=policy.profile,
            )
            if args.baseline_root is not None
            else []
        )
        summary = evaluate_live_gate_with_policy(
            reports,
            policy=policy,
            baseline_reports=baseline_reports,
            source_revision=args.source_revision,
        )
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"live benchmark gate error: {exc}")
        return 1
    payload = summary.model_dump(mode="json")
    if args.output:
        args.output.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(payload, sort_keys=True))
    return 0 if summary.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
