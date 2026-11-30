"""Witness a populated replacement's committed fact through an installed host."""

from __future__ import annotations

import argparse
import json
from contextlib import closing
from hashlib import sha256
from http.client import HTTPConnection
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from loopback_model_observer import ChatCompletionWitness, observe_loopback_model
from memorii.core.harness_state.write_authority import NativeSourceScope
from memorii.stores.sqlite.private_storage import write_private_file
from native_committed_memory_journey import ActualHost, check_model, owner_question
from native_confirmed_preference_journey import _record_artifact_identity


def _require_loopback_url(value: str) -> str:
    parsed = urlsplit(value)
    if (
        parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or not parsed.port
        or parsed.username is not None or parsed.password is not None
        or parsed.path or parsed.query or parsed.fragment
    ):
        raise argparse.ArgumentTypeError("the replacement sidecar must use an explicit loopback port")
    return value


def _require_local_model(model_port: int, model: str, model_digest: str) -> None:
    with closing(HTTPConnection("127.0.0.1", model_port, timeout=10)) as connection:
        connection.request("GET", "/api/tags")
        response = connection.getresponse()
        assert response.status == 200
        body = response.read((1 << 20) + 1)
    assert len(body) <= 1 << 20
    observed, = (row["digest"] for row in json.loads(body)["models"] if row["name"] == model)
    assert observed == model_digest


def rehearse_recovered_model_recall(
    *, host: Literal["pi", "openclaw"], root: Path, evidence: Path, credential: Path,
    task_id: str, session_id: str, sidecar_url: str, model: str, model_digest: str, model_port: int,
    model_timeout: int, project: str, expected_owner: str, suppressed_owner: str, suppressed_project: str,
) -> None:
    """Check isolated model input and the visible reply using fresh host transcripts."""
    _require_local_model(model_port, model, model_digest)
    root.mkdir(mode=0o700)
    evidence.mkdir(mode=0o700)
    witnesses: list[ChatCompletionWitness] = []
    try:
        with observe_loopback_model(model_port, observe=witnesses.append, upstream_timeout=model_timeout) as witness_url:
            actual = ActualHost(root, host, task_id, witness_url, sidecar_url, model, automatic=host == "openclaw")
            try:
                actual.bind(NativeSourceScope(kind=host, session_id=session_id), credential)
                visible = check_model(actual, witnesses, expected_owner, suppressed_owner, project, owner_question(project))
            finally:
                actual.stop()
    finally:
        if witnesses:
            write_private_file(evidence / "model-request.json", witnesses[-1].request_body, exclusive=True)
            write_private_file(evidence / "model-response.sse", witnesses[-1].response_body, exclusive=True)
    witness = witnesses[-1]
    assert witness.requested_model == model
    messages = json.loads(witness.request_body)["messages"]
    contents = [str(item.get("content", "")) for item in messages]
    assert sum(content.count(expected_owner) for content in contents) == 1
    assert all(suppressed_project not in content for content in contents)
    visible_bytes = visible.encode("utf-8")
    write_private_file(evidence / "visible-reply.txt", visible_bytes, exclusive=True)
    record = {
        "host": host,
        "session_id": session_id,
        "model": witness.requested_model,
        "model_sha256": model_digest,
        "response_model": witness.response_model,
        "completion_id": witness.completion_id,
        "request_sha256": witness.request_sha256,
        "response_sha256": witness.response_sha256,
        "visible_reply_sha256": sha256(visible_bytes).hexdigest(),
        "matching_host_reply": True,
        "suppressed_fact_excluded": True,
    }
    write_private_file(evidence / "witness.json", json.dumps(record, sort_keys=True).encode(), exclusive=True)
    print(json.dumps(record, sort_keys=True), flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=("pi", "openclaw"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--evidence-root", type=Path, required=True)
    parser.add_argument("--credential-file", type=Path, required=True)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--sidecar-url", type=_require_loopback_url, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--model-sha256", required=True)
    parser.add_argument("--model-port", type=int, default=11434)
    parser.add_argument("--model-timeout", type=int, default=240)
    parser.add_argument("--project", required=True)
    parser.add_argument("--expected-owner", required=True)
    parser.add_argument("--suppressed-project", required=True)
    parser.add_argument("--suppressed-owner", required=True)
    parser.add_argument("--wheel-file", type=Path, required=True)
    parser.add_argument("--host-asset-manifest", type=Path, required=True)
    args = parser.parse_args()
    _record_artifact_identity(args.host, args.wheel_file, args.host_asset_manifest)
    rehearse_recovered_model_recall(
        host=args.host, root=args.root, evidence=args.evidence_root, credential=args.credential_file,
        task_id=args.task_id, session_id=args.session_id, sidecar_url=args.sidecar_url,
        model=args.model, model_digest=args.model_sha256, model_port=args.model_port, model_timeout=args.model_timeout,
        project=args.project, expected_owner=args.expected_owner,
        suppressed_project=args.suppressed_project, suppressed_owner=args.suppressed_owner,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
