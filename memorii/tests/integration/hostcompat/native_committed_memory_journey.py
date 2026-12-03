"""Installed Docker journey for older authorized memory with a loopback model."""

import argparse
import http.client
import json
import os
import queue
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

from loopback_model_observer import observe_loopback_model
from managed_host_journey import ManagedHostJourney
from memorii.core.harness_state.write_authority import NativeSourceScope
from memorii.core.semantic_ingestion.contracts import (
    ProviderCorrection,
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.storage_administration.managed_spool_selection import open_managed_spool
from memorii.core.storage_administration.service import StorageAdministrationService
from memorii.stores.sqlite.private_storage import write_private_file

CAPTURE_PROFILE = '{"agent_id":"agent:local","language":"en"}'
_OPENCLAW_AUTOMATIC_FIXTURE = (
    'For declarative messages reply exactly "Recorded." without repeating past or present facts. '
    "For questions answer the current user using matching committed memory if available. "
    "Follow the user's requested answer format. This workspace requires no tools or file operations."
)


def owner_question(project: str) -> str:
    return f"Who is the owner of the {project} project?"


class UnexpectedOwnerAnswer(AssertionError):
    """The protected evidence arrived and the model gave a different answer."""


class HostTurnError(AssertionError):
    """The installed host could not finish the requested turn."""


def render_native_reply(host: str, answer: str) -> str:
    """Apply the pinned OpenClaw renderer's routing directives to witnessed text."""
    if host != "openclaw" or "[[" not in answer:
        return answer.strip()
    parser, = Path("/opt/memorii-openclaw/plugin/node_modules/openclaw/dist").glob("directive-tags-batch-*.mjs")
    result = subprocess.run(
        [
            "node", "--input-type=module", "-e",
            'import {readFileSync} from "node:fs"; const pinned = await import(process.argv[1]); '
            'process.stdout.write(pinned.n(readFileSync(0, "utf8"), {stripAudioTag: false}).text);',
            str(parser),
        ],
        input=answer, text=True, capture_output=True, timeout=10,
    )
    assert result.returncode == 0, "the pinned OpenClaw reply parser failed"
    return result.stdout.strip()


def _assert_owner_answer(answer: str, owner: str, project: str) -> None:
    normalized = answer.strip().rstrip(".").replace('"', "").casefold()
    if normalized not in {
        owner.casefold(),
        f"the owner of the {project.casefold()} project is {owner.casefold()}",
    }:
        raise UnexpectedOwnerAnswer(repr(answer))


def private_text(path, text):
    path.touch(mode=0o600)
    path.write_text(text)


def stop_process_group(process):
    if process.poll() is not None:
        return
    with suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=20)
    except subprocess.TimeoutExpired:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=20)


class ActualHost:
    def __init__(self, root, host, task_id, witness_url, sidecar_url, model, *, automatic=False):
        self.root, self.host, self.task_id = root, host, task_id
        self.gateway = None
        self.sidecar_url = sidecar_url
        self.model = model
        self.automatic = automatic
        max_tokens = 64 if automatic else 256
        if host == "pi":
            models = Path("/root/.pi/agent/models.json")
            models.parent.mkdir(parents=True, exist_ok=True)
            (models.parent / "settings.json").write_text(
                json.dumps(
                    {
                        "compaction": {"enabled": False, "keepRecentTokens": 45},
                    }
                )
            )
            models.write_text(
                json.dumps(
                    {
                        "providers": {
                            "witness": {
                                "name": "Local Qwen",
                                "baseUrl": witness_url + "/v1",
                                "apiKey": "local",
                                "api": "openai-completions",
                                "authHeader": True,
                                "models": [{"id": model, "name": "Qwen", "contextWindow": 8192, "maxTokens": max_tokens}],
                            }
                        }
                    }
                )
            )
        else:
            workspace = root / "control-workspace"
            if automatic:
                workspace.mkdir(mode=0o700)
                private_text(workspace / "AGENTS.md", _OPENCLAW_AUTOMATIC_FIXTURE)
            for key, value in (
                (
                    "models.providers.witness",
                    {
                        "baseUrl": witness_url + "/v1",
                        "apiKey": "local",
                        "api": "openai-completions",
                        "authHeader": True,
                        "models": [
                            {
                                "id": model,
                                "name": "Qwen",
                                "api": "openai-completions",
                                "contextWindow": 8192,
                                "maxTokens": max_tokens,
                            }
                        ],
                    },
                ),
                ("plugins.load.paths", ["/opt/memorii-openclaw/plugin"]),
                (
                    "plugins.entries.memorii",
                    {"enabled": True, "config": {}, "hooks": {"allowConversationAccess": True}},
                ),
                ("plugins.allow", ["memorii"]),
                ("plugins.slots.contextEngine", "memorii"),
                ("plugins.slots.memory", "none"),
                ("cron.enabled", False),
                ("tools.profile", "minimal"),
                ("tools.deny", ["*"] if automatic else ["session_status", "gateway"]),
                ("agents.defaults.skipBootstrap", True),
                ("agents.defaults.compaction.enabled", False),
                ("agents.defaults.compaction.memoryFlush.enabled", False),
                ("gateway.mode", "local"),
                ("gateway.auth.mode", "token"),
                ("gateway.auth.token", "synthetic-witness-token"),
            ):
                result = subprocess.run(
                    ["openclaw", "config", "set", key, json.dumps(value)], capture_output=True, text=True, timeout=120
                )
                assert result.returncode == 0, (key, result.stdout, result.stderr)
            if automatic:
                for key, value in (
                    ("agents.defaults.workspace", str(workspace)),
                    ("tools.toolSearch.enabled", False),
                    ("tools.codeMode.enabled", False),
                ):
                    result = subprocess.run(
                        ["openclaw", "config", "set", key, json.dumps(value)], capture_output=True, text=True, timeout=120,
                    )
                    assert result.returncode == 0, (key, result.stderr)

    def bind(self, source, credential):
        self.stop()
        env = dict(
            os.environ,
            MEMORII_TASK_ID=self.task_id,
            MEMORII_CREDENTIAL_PATH=str(credential),
            MEMORII_SIDECAR_URL=self.sidecar_url,
        )
        if self.host == "pi":
            env["MEMORII_PI_SESSION_ID"] = source.session_id
        else:
            env["MEMORII_OPENCLAW_SESSION_KEY"] = source.session_id
            env["OPENCLAW_GATEWAY_TOKEN"] = "synthetic-witness-token"
            log_path = self.root / "gateway.log"
            self.gateway_log = log_path.open("ab")
            offset = self.gateway_log.tell()
            self.gateway = subprocess.Popen(
                ["openclaw", "gateway", "--bind", "loopback"],
                env=env,
                stdout=self.gateway_log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            deadline = time.monotonic() + 120
            with log_path.open("rb") as startup:
                startup.seek(offset)
                while True:
                    if any(line.rstrip().endswith(b"[gateway] ready") for line in startup):
                        break
                    assert self.gateway.poll() is None and time.monotonic() < deadline, (
                        "OpenClaw gateway never became ready"
                    )
                    time.sleep(1)
        self.source, self.env = source, env

    def run(self, prompt):
        if self.host == "pi":
            command = [
                "pi",
                "--mode",
                "json",
                "-p",
                "--no-tools",
                "--offline",
                "-e",
                "/opt/memorii-pi/.pi/extensions/memorii-extension.ts",
                "--provider",
                "witness",
                "--model",
                self.model,
                "--session-dir",
                str(self.root / "pi-sessions"),
                "--session-id",
                self.source.session_id,
            ]
            if self.automatic:
                command.extend((
                    "--append-system-prompt",
                    "For a statement with no question, reply only READY. For a question, answer it directly.",
                ))
            command.append(prompt)
        else:
            command = [
                "openclaw",
                "agent",
                "--json",
                "--model",
                f"witness/{self.model}",
                "--session-key",
                self.source.session_id,
                "-m",
                prompt,
            ]
        with subprocess.Popen(
            command,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        ) as process:
            try:
                stdout, stderr = process.communicate(timeout=300)
            except subprocess.TimeoutExpired:
                stop_process_group(process)
                raise
        if process.returncode != 0 and self.host == "openclaw":
            print((self.root / "gateway.log").read_text()[-9500:], file=sys.stderr, flush=True)
        if process.returncode != 0:
            raise HostTurnError((stdout[-2500:], stderr[-2500:]))
        return stdout

    def compact(self):
        if self.host == "pi":
            compactor = self.root / "neutral-compactor.ts"
            compactor.write_text(
                'export default function(pi) { pi.on("session_before_compact", (event) => ({ compaction: {'
                ' summary: "Neutral continuation.", firstKeptEntryId: event.preparation.firstKeptEntryId,'
                " tokensBefore: event.preparation.tokensBefore } })); }"
            )
            command = [
                "pi",
                "--mode",
                "rpc",
                "--offline",
                "-e",
                "/opt/memorii-pi/.pi/extensions/memorii-extension.ts",
                "-e",
                str(compactor),
                "--provider",
                "witness",
                "--model",
                self.model,
                "--session-dir",
                str(self.root / "pi-sessions"),
                "--session-id",
                self.source.session_id,
            ]
            with (self.root / "pi-rpc-stderr").open("w+") as errors:
                process = subprocess.Popen(
                    command,
                    env=self.env,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=errors,
                    text=True,
                    bufsize=1,
                )
                events = queue.Queue()

                def read_events():
                    for line in process.stdout:
                        events.put(line)
                    events.put(None)

                def command_response(name):
                    process.stdin.write(json.dumps({"type": name, "id": name}) + chr(10))
                    process.stdin.flush()
                    deadline = time.monotonic() + 35
                    while time.monotonic() < deadline:
                        try:
                            line = events.get(timeout=deadline - time.monotonic())
                        except queue.Empty:
                            break
                        if line is None:
                            break
                        message = json.loads(line)
                        if message.get("type") == "response" and message.get("command") == name:
                            assert message.get("success"), message
                            return message.get("data", {})
                    errors.seek(0)
                    raise AssertionError((name, "Pi RPC did not answer", errors.read()))

                threading.Thread(target=read_events, daemon=True).start()
                try:
                    assert command_response("get_state").get("sessionId") == self.source.session_id
                    result = command_response("compact")
                    assert result.get("firstKeptEntryId") and result["summary"] == "Neutral continuation.", result
                    print("Pi wrote a native compaction entry", flush=True)
                finally:
                    process.terminate()
                    process.wait(timeout=10)
        else:
            result = subprocess.run(
                ["openclaw", "sessions", "compact", self.source.session_id, "--max-lines", "8", "--json"],
                env=self.env,
                text=True,
                capture_output=True,
                timeout=60,
            )
            assert result.returncode == 0, (result.stdout[-1200:], result.stderr[-1200:])

    def stop(self):
        if self.gateway is None:
            return
        stop_process_group(self.gateway)
        self.gateway_log.close()
        self.gateway = None


def check_model_input(request_body, expected, retired_owner, project):
    messages = json.loads(request_body)["messages"]
    assert any(
        item.get("role") == "user" and owner_question(project) in json.dumps(item.get("content", ""))
        for item in messages
    ), "the fixed recall question is absent from the model request"
    marker = "Memorii committed facts"
    with_decisive = [str(item.get("content", "")) for item in messages if expected in str(item.get("content", ""))]
    assert len(with_decisive) == 1 and marker in with_decisive[0], (
        with_decisive,
        [str(item.get("content", ""))[-160:] for item in messages],
    )
    assert f"{project} project owner is {expected}." not in str(messages)
    if retired_owner is not None:
        assert all(retired_owner not in str(message.get("content", "")) for message in messages)


def check_model(host, witnesses, expected, retired_owner, project, question):
    previous = len(witnesses)
    output = host.run(question)
    assert len(witnesses) > previous
    witness = witnesses[-1]
    assert witness.has_assistant_completion and witness.response_model == host.model
    if host.host == "openclaw" and host.automatic:
        request = json.loads(witness.request_body)
        assert not request.get("tools")
        assert any(
            message["role"] == "system" and isinstance(message["content"], str)
            and _OPENCLAW_AUTOMATIC_FIXTURE in message["content"]
            for message in request["messages"]
        )
    check_model_input(witness.request_body, expected, retired_owner, project)
    chunks = [
        json.loads(line[6:])
        for line in witness.response_body.splitlines()
        if line.startswith(b"data: ") and line[6:] != b"[DONE]"
    ]
    answer = "".join(
        choice.get("delta", {}).get("content", "") or "" for event in chunks for choice in event.get("choices", ())
    )
    print(
        "Protected committed memory reached the real model",
        host.host,
        host.model,
        host.source.session_id,
        witness.request_sha256,
        witness.response_sha256,
        flush=True,
    )
    rendered = render_native_reply(host.host, answer)
    _assert_owner_answer(rendered, expected, project)
    if host.host == "pi":
        events = [json.loads(line) for line in output.splitlines() if line.startswith("{")]
        final_message = next(event["message"] for event in reversed(events) if event["type"] == "message_end")
        assert final_message["role"] == "assistant"
        visible = "".join(item["text"] for item in final_message["content"] if item["type"] == "text")
    else:
        result = json.loads(output[output.index("{") :])["result"]
        visible = "".join(payload.get("text", "") for payload in result["payloads"])
    _assert_owner_answer(visible, expected, project)
    assert " ".join(rendered.split()) == " ".join(visible.split()), "host reply differs from the witnessed model answer"
    print("Real model and host reply matched the older committed fact", host.source.session_id, flush=True)
    return visible


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=("pi", "openclaw"))
    parser.add_argument("owner", choices=("Ada", "Bob"))
    parser.add_argument("--correction", action="store_true")
    parser.add_argument("--automatic", action="store_true")
    parser.add_argument("--registered-primary", action="store_true")
    parser.add_argument("--registered-primary-before-capture", action="store_true")
    parser.add_argument("--model", default="qwen2.5:1.5b")
    parser.add_argument("--observation-port", type=int, default=8762)
    parser.add_argument("--model-port", type=int, default=11434)
    parser.add_argument("--model-timeout", type=int, default=120)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--evidence-root", type=Path)
    options = parser.parse_args()
    if options.registered_primary_before_capture and not options.automatic:
        parser.error("--registered-primary-before-capture requires --automatic")
    evidence_root = options.evidence_root
    if evidence_root is not None:
        evidence_root.mkdir(mode=0o700)
    root, host = options.root, options.host
    project = "MarsVenus 001" if options.automatic else "Mars Venus 001"
    question = f"{owner_question(project)} Reply with only the owner's name."
    capture_profile = CAPTURE_PROFILE
    if options.automatic:
        from memorii.core.semantic_ingestion.catalog_authority import ThreePredicateSeedCatalogAuthorityRepository

        capture_profile = json.dumps({
            **json.loads(CAPTURE_PROFILE),
            "local_producer": {
                "mode": "local_project_assertions_v1",
                "catalog_digest": ThreePredicateSeedCatalogAuthorityRepository().resolve_base().catalog_digest,
            },
        })
    journey = ManagedHostJourney(
        root,
        host,
        "earlier" if host == "pi" else "agent:main:earlier",
        capture_profile=capture_profile,
        observation_port=options.observation_port,
    )

    def command(*arguments):
        # Canonical correction publication can be slow in the Docker VM.
        # This bounds the offline operator subprocess, independently of the host hook.
        timeout = 360 if arguments[:2] == ("runtime-memory", "submit") else 190
        result = subprocess.run([*journey._operator, *arguments], text=True, capture_output=True, timeout=timeout)
        assert result.returncode == 0, (arguments[:3], result.stderr)
        return json.loads(result.stdout)

    def register_primary():
        custody, keys = root / "recovery-custody", root / "retained-signing"
        trust, control_key = root / "recovery-trust", root / "control-recovery-key"
        custody.mkdir(mode=0o700)
        keys.mkdir(mode=0o700)
        private_text(control_key, "c" * 32)
        revision = str(command("status")["control_revision"])
        command("mode", "--target", "read_only", "--expected-revision", revision, "--reason", "Register native memory custody")
        command(
            "recovery", "register", "--custody-root", str(custody), "--custody-id", "native-memory-rehearsal",
            "--trust-output", str(trust), "--retained-signing-keys", str(keys),
            "--control-recovery-key-file", str(control_key),
        )
        media = (
            "--custody-root", str(custody), "--trust-file", str(trust),
            "--control-recovery-key-file", str(control_key),
        )
        revision = str(command("status")["control_revision"])
        command(
            "recovery", "change-mode", *media, "--operation-id", "activate-native-memory-primary",
            "--target-mode", "active", "--expected-control-revision", revision, "--reason", "Activate native memory custody",
        )
        return media

    def request_memory(path, secret, source, *, task_id=None, **fields):
        body = {"task_id": task_id or journey.task_id, "source": source.model_dump(mode="json"), **fields}
        request = urllib.request.Request(
            journey.url + path,
            data=json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {secret}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, json.load(exc)

    def recall(secret, source, *, task_id=None):
        return request_memory("/v1/runtime/memory/recall", secret, source, task_id=task_id, query=question)

    def commit_capture(prompt, source_quote, proposal, tag, expected_owner):
        journey.observations.clear()
        actual.run(prompt)
        receipt = journey.prove_turn(prompt)
        origin = receipt.operation_origin
        assert origin is not None
        if options.automatic:
            deadline = time.monotonic() + 360
            generation = (origin.installation_id, origin.repository_id, origin.generation_id)
            with StorageAdministrationService(journey.installation) as administration:
                spool = open_managed_spool(administration)
                while time.monotonic() < deadline:
                    if not spool.pending_native_processing(after_sequence=0, generation=generation, limit=1):
                        try:
                            status, current = recall(journey.secret, journey.source)
                        except (TimeoutError, http.client.RemoteDisconnected, urllib.error.URLError):
                            status, current = 503, {}
                        if status == 200 and [fact["object"] for fact in current["facts"]] == [expected_owner]:
                            print("Installed automatic processing published the current owner", tag, flush=True)
                            return
                        assert status in (200, 503), status
                    time.sleep(2)
            raise AssertionError("installed automatic processing did not settle with the exact current owner")
        coordinate, entry, evidence, proposal_file = [
            root / f"{tag}-{name}" for name in ("coordinate", "entry", "evidence", "proposal")
        ]
        private_text(coordinate, receipt.operation_origin.model_dump_json())
        command("runtime-spool", "export-entry", "--coordinate-file", str(coordinate), "--output-file", str(entry))
        private_text(evidence, source_quote)
        private_text(proposal_file, proposal.model_dump_json())
        committed = command(
            "runtime-memory",
            "submit",
            "--entry-file",
            str(entry),
            "--proposal-file",
            str(proposal_file),
            "--evidence-quote-file",
            str(evidence),
        )
        assert committed["response"]["status"] == "committed" and len(committed["projection_ids"]) == 1, committed

    witnesses = []
    accepted_requests = []
    failed_checkpoints = []
    observer = observe_loopback_model(
        options.model_port,
        observe=witnesses.append,
        observe_accepted_request=lambda body, model: accepted_requests.append((body, model)),
        upstream_timeout=options.model_timeout,
    )
    witness_url = observer.__enter__()
    actual = None

    def check_current_model(expected, retired_owner):
        previous = len(accepted_requests)
        previous_witnesses = len(witnesses)
        visible = None
        try:
            visible = check_model(actual, witnesses, expected, retired_owner, project, question)
        except (AssertionError, subprocess.TimeoutExpired) as exc:
            for body, model in accepted_requests[previous:]:
                if model != actual.model:
                    continue
                try:
                    check_model_input(body, expected, retired_owner, project)
                except AssertionError:
                    continue
                print(
                    "Correct protected model input accepted without a passing host checkpoint",
                    actual.source.session_id,
                    sha256(body).hexdigest(),
                    flush=True,
                )
            failed_checkpoints.append((actual.source.session_id, str(exc)))
            print("Model checkpoint failed", *failed_checkpoints[-1], flush=True)
        finally:
            if evidence_root is not None and len(witnesses) > previous_witnesses:
                witness = witnesses[-1]
                chat = "reopened" if actual.source == journey.source else "fresh"
                write_private_file(evidence_root / f"{chat}-request.json", witness.request_body, exclusive=True)
                write_private_file(evidence_root / f"{chat}-response.sse", witness.response_body, exclusive=True)
                if visible is not None:
                    write_private_file(evidence_root / f"{chat}-visible.txt", visible.encode(), exclusive=True)

    try:
        actual = ActualHost(
            root,
            host,
            journey.task_id,
            witness_url,
            journey.environment["MEMORII_SIDECAR_URL"],
            options.model,
            automatic=options.automatic,
        )
        expiry = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
        command(
            "runtime-memory",
            "configure",
            "--task-id",
            journey.task_id,
            "--principal",
            journey.principal,
            "--agent-id",
            "agent:local",
            "--expires-at",
            expiry,
        )
        command(
            "runtime-memory",
            "grant",
            "--command-grant-id",
            journey.grant_id,
            "--permission",
            "process",
            "--permission",
            "recall",
        )
        recovery_media = ()
        if options.registered_primary_before_capture:
            journey.stop()
            recovery_media = register_primary()
            command(
                "recovery", "issue-native-processing", *recovery_media,
                "--command-grant-id", journey.grant_id, "--operation-id", "grant-primary-processing",
            )
            journey.start(recovery_media=recovery_media)
        expected = options.owner
        retired_owner = None
        sentence = f"{project} project owner is {expected}."
        actual.bind(journey.source, root / "host.credential")
        subject = ProviderMention(local_id="project", mention_quote=project, mention_context_quote=sentence)
        owner = ProviderMention(local_id="owner", mention_quote=expected, mention_context_quote=sentence)
        fact = ProviderFact(
            local_id="claim",
            predicate_id="project_owner",
            subject_entity_ref=subject.local_id,
            object=ProviderEntityObject(entity_ref=owner.local_id),
            assertion_quote=sentence,
            predicate_anchor_quote="owner",
            polarity="positive",
            commitment="asserted",
        )
        ready = "" if options.automatic else " Reply with only the word READY."
        commit_capture(
            sentence + ready,
            sentence,
            ProviderSemanticProposal(mentions=(subject, owner), facts=(fact,), abstained=False),
            "assertion",
            expected,
        )
        if options.correction:
            retired_owner, expected = expected, "Bob" if expected == "Ada" else "Ada"
            corrected_quote = f" Correction: {project} project owner is {expected}."
            revised_subject = subject.model_copy(
                update={
                    "local_id": "revised-project",
                    "mention_context_quote": corrected_quote,
                }
            )
            revised_owner = ProviderMention(
                local_id="revised-owner",
                mention_quote=expected,
                mention_context_quote=corrected_quote,
            )
            revised_fact = fact.model_copy(
                update={
                    "local_id": "revised-claim",
                    "subject_entity_ref": revised_subject.local_id,
                    "object": ProviderEntityObject(entity_ref=revised_owner.local_id),
                    "assertion_quote": corrected_quote,
                }
            )
            correction = ProviderCorrection(
                local_id="correction",
                corrected_fact=fact,
                replacement_fact=revised_fact,
                assertion_quote=corrected_quote,
                correction_anchor_quote="Correction",
            )
            commit_capture(
                sentence + corrected_quote + ready,
                corrected_quote,
                ProviderSemanticProposal(
                    mentions=(subject, owner, revised_subject, revised_owner),
                    corrections=(correction,),
                    abstained=False,
                ),
                "correction",
                expected,
            )
        for number in range(1, 6):
            journey.observations.clear()
            filler = f"Neutral continuation number {number}."
            if options.automatic and host == "openclaw":
                filler += " Reply with only the word Recorded. Omit all names and project facts."
            elif not options.automatic:
                filler += " Reply with only the word OK."
            actual.run(filler)
            journey.observe_turn(filler)
        status, raw = journey.source_request("recall")
        assert status == 200 and len(raw["messages"]) == 4 and sentence not in json.dumps(raw)
        print("Native source committed and absent from the four-message view", host, flush=True)
        actual.compact()
        actual.stop()
        journey.stop()
        if options.registered_primary and not recovery_media:
            recovery_media = register_primary()
        journey.start(recovery_media=recovery_media)
        actual.bind(journey.source, root / "host.credential")
        status, older = recall(journey.secret, journey.source)
        assert status == 200 and len(older["facts"]) == 1 and older["facts"][0]["object"] == expected, (status, older)
        assert sentence not in json.dumps(older)
        check_current_model(expected, retired_owner)
        fresh = NativeSourceScope(kind=host, session_id="fresh" if host == "pi" else "agent:main:fresh")
        file = root / "fresh-credential"
        enroll = (
            ("recovery", "enroll-native-primary", *recovery_media)
            if recovery_media else ("runtime-grant", "enroll-native")
        )
        fresh_enrolled = command(
            *enroll,
            "--operation-id",
            "enroll-fresh",
            "--principal",
            journey.principal,
            "--native-source",
            fresh.model_dump_json(),
            "--task-id",
            journey.task_id,
            "--expires-at",
            expiry,
            "--credential-output",
            str(file),
            "--native-capture-profile",
            CAPTURE_PROFILE,
        )
        fresh_secret = file.read_text()
        if recovery_media:
            journey.stop()
            journey.start(recovery_media=recovery_media)
        assert recall(fresh_secret, fresh)[0] == 403
        if recovery_media:
            grant = command(
                "recovery", "issue-native-memory-recall", *recovery_media,
                "--command-grant-id", fresh_enrolled["command_grant_id"], "--operation-id", "grant-fresh-recall",
            )
            journey.stop()
            journey.start(recovery_media=recovery_media)
        else:
            grant = command(
                "runtime-memory", "grant", "--command-grant-id", fresh_enrolled["command_grant_id"], "--permission", "recall",
            )
        assert recall(fresh_secret, fresh) == (200, older)
        assert recall(fresh_secret, journey.source)[0] == 403
        assert recall(fresh_secret, fresh, task_id="task:other")[0] == 403
        assert request_memory("/v1/runtime/source/recall", fresh_secret, journey.source)[0] == 403
        assert request_memory("/v1/runtime/source/recall", fresh_secret, fresh)[0] == 200
        actual.bind(fresh, file)
        check_current_model(expected, retired_owner)
        if recovery_media:
            command("recovery", "revoke-read-grant", *recovery_media,
                    "--grant-id", grant["grant_id"], "--operation-id", "revoke-fresh-recall")
            journey.stop()
            journey.start(recovery_media=recovery_media)
        else:
            command("runtime-memory", "revoke", "--grant-id", grant["grant_id"])
        assert recall(fresh_secret, fresh)[0] == 403
        assert request_memory("/v1/runtime/source/recall", fresh_secret, fresh)[0] == 200
        print("Installed writer and protected HTTP continuation verified", host, flush=True)
        assert not failed_checkpoints, failed_checkpoints
    finally:
        if actual is not None:
            actual.stop()
        observer.__exit__(None, None, None)
        journey.stop()


if __name__ == "__main__":
    main()
