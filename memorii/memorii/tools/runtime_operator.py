"""``memorii-operator``: owner CLI over the operator control surface.

Commands bind the implemented operator owners: status, mode, export,
backup create/verify, restore plan, forget plan, erasure plan, retention
plan, doctor. Every destructive command requires the owner capability
(principal + digest) and prints its plan for review before apply flags
are accepted. Machine JSON and readable output carry the same status.
"""
from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from argparse import ArgumentParser, Namespace
from collections.abc import Callable
from contextlib import ExitStack, nullcontext
from pathlib import Path
from time import monotonic
from typing import TYPE_CHECKING

from pydantic import TypeAdapter, ValidationError

from memorii.stores.sqlite.private_storage import (
    finish_private_handoff,
    read_private_file,
    repair_installation_permissions,
    require_private_directory,
    write_private_file,
)
from memorii.tools.cli_diagnostics import SafeArgumentParser, diagnostic_code
from memorii.tools.historical_replay_cli import (
    add_historical_replay_options,
    load_native_historical_replay,
    load_selected_historical_replay,
)

if TYPE_CHECKING:
    from memorii.core.harness_state.native_search_socket import SearchConfiguration
    from memorii.core.semantic_ingestion.preference_topic import PinnedNativePreferenceTopic
    from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority
    from memorii.core.storage_administration.operator import OwnerCapability, StorageAdministrationOperator
    from memorii.core.storage_administration.replacement_restore import HistoricalReplayConfiguration
    from memorii.core.storage_administration.replacement_semantics import ReplacementSemanticConfiguration
    from memorii.core.storage_administration.service import StorageAdministrationService

_LOGGER = logging.getLogger(__name__)


class _CliError(RuntimeError):
    """Static, operator-facing diagnostic from this adapter."""

    def __init__(self, message: str, *, exit_status: int = 3) -> None:
        super().__init__(message)
        self.exit_status = exit_status


def _read_secret(path: Path, *, size: int, label: str) -> bytes:
    try:
        value = read_private_file(path, limit=size + 1)
    except OSError as exc:
        raise _CliError(f"denied: {label} must be a readable, regular owner-only file") from exc
    if len(value) != size:
        raise _CliError(f"invalid_request: {label} has an invalid length")
    return value


def _recovery_media(parser: ArgumentParser, *, required: bool = True) -> None:
    parser.add_argument("--custody-root", type=Path, required=required)
    parser.add_argument("--trust-file", type=Path, required=required)
    parser.add_argument("--control-recovery-key-file", type=Path, required=required)


def _semantic_target_options(parser: ArgumentParser) -> None:
    parser.add_argument("--semantic-target-file", type=Path, help="Signed semantic successor target")
    parser.add_argument("--semantic-target-public-key-file", type=Path, help="Independently retained 32-byte target public key")


def _reviewed_replacement(parser: ArgumentParser) -> None:
    parser.add_argument("--plan-file", type=Path, required=True)
    parser.add_argument("--plan-digest", required=True)


def main(
    argv: list[str] | None = None,
    *,
    historical_replay: HistoricalReplayConfiguration | None = None,
    semantic_recovery: ReplacementSemanticConfiguration | None = None,
) -> int:
    """Run the operator with optional independently verified deployment material."""
    started = monotonic()
    parser = SafeArgumentParser(
        prog="memorii-operator",
        description="Owner-only operator controls over one installation.",
        allow_abbrev=False,
    )
    parser.add_argument("--installation-root", type=Path, required=True)
    commands = parser.add_subparsers(dest="command", required=True)

    status = commands.add_parser("status", help="Content-free installation status")
    status.add_argument("--backup-archive", type=Path, help="Verify the selected backup and report its age")
    commands.add_parser("doctor", help="Read-only health checks")
    commands.add_parser("repair-permissions", help="Restrict an offline installation to its filesystem owner")
    init = commands.add_parser("init", help="Initialize private managed storage")
    init.add_argument("--capability-output", type=Path, required=True, help="New private owner capability file")
    serve = commands.add_parser("serve", help="Serve verified native host requests on loopback")
    serve.add_argument("--port", type=int, default=8762)
    serve.add_argument("--native-preference-topic-file", type=Path, help="Private canonical holder-scoped topic selection")
    _recovery_media(serve, required=False)
    add_historical_replay_options(serve)

    mode = commands.add_parser("mode", help="Change the installation mode")
    mode.add_argument("--target", choices=("active", "read_only", "bypass"), required=True)
    mode.add_argument("--expected-revision", type=int, required=True)
    mode.add_argument("--reason", required=True)

    backup = commands.add_parser("backup", help="Backup operations")
    backup_sub = backup.add_subparsers(dest="backup_command", required=True)
    create = backup_sub.add_parser("create", help="Create a backup archive")
    _recovery_media(create, required=False)
    create.add_argument("--archive-root", type=Path, required=True)
    create.add_argument("--reason", required=True)
    create.add_argument(
        "--recovery-key-file",
        type=Path,
        required=True,
        help="Owner-only file with the 32-byte raw recovery key",
    )
    verify = backup_sub.add_parser("verify", help="Verify an archive")
    verify.add_argument("--archive-root", type=Path, required=True)
    issue_receipt = backup_sub.add_parser("issue-historical-receipt", help="Verify staged history and write a signed receipt")
    _recovery_media(issue_receipt)
    add_historical_replay_options(issue_receipt, allow_hermes=True)
    issue_receipt.add_argument("--plan-file", type=Path, required=True)
    issue_receipt.add_argument("--staging-root", type=Path, required=True)
    issue_receipt.add_argument("--receipt-signer-directory", type=Path, required=True)
    issue_receipt.add_argument("--output-file", type=Path, required=True)
    restore = backup_sub.add_parser("restore-plan", help="Plan a restore")
    restore.add_argument("--archive-root", type=Path, required=True)
    restore.add_argument("--data-loss-acknowledged", action="store_true")
    replacement_plan = backup_sub.add_parser("replacement-plan", help="Review an exact offline replacement")
    _recovery_media(replacement_plan)
    add_historical_replay_options(replacement_plan, allow_hermes=True)
    _semantic_target_options(replacement_plan)
    replacement_plan.add_argument("--archive-root", type=Path, required=True)
    replacement_plan.add_argument("--isolation-evidence-file", type=Path, required=True)
    replacement_plan.add_argument("--data-loss-acknowledged", action="store_true", required=True)
    replacement_plan.add_argument("--historical-receipt-file", type=Path)
    replacement_plan.add_argument("--semantic-suppression-id", help="Exact independently sealed suppression ID")
    replacement_stage = backup_sub.add_parser("replacement-stage", help="Publish a reviewed inert replacement")
    _recovery_media(replacement_stage)
    add_historical_replay_options(replacement_stage, allow_hermes=True)
    _semantic_target_options(replacement_stage)
    _reviewed_replacement(replacement_stage)
    replacement_stage.add_argument("--archive-root", type=Path, required=True)
    replacement_stage.add_argument("--isolation-evidence-file", type=Path, required=True)
    replacement_stage.add_argument("--retained-signing-keys", type=Path, required=True)
    replacement_stage.add_argument("--data-recovery-key-file", type=Path, required=True)
    replacement_stage.add_argument("--historical-receipt-file", type=Path)
    replacement_seal = backup_sub.add_parser("replacement-seal", help="Retain the exact replacement authority")
    _recovery_media(replacement_seal)
    add_historical_replay_options(replacement_seal, allow_hermes=True)
    replacement_activate = backup_sub.add_parser("replacement-activate", help="Open a sealed replacement read-only")
    _recovery_media(replacement_activate)
    add_historical_replay_options(replacement_activate, allow_hermes=True)
    replacement_activate.add_argument("--capability-output", type=Path)
    replacement_abort = backup_sub.add_parser("replacement-abort", help="Abort an unpublished pending replacement")
    _recovery_media(replacement_abort)
    _reviewed_replacement(replacement_abort)
    stage = backup_sub.add_parser("restore-stage", help="Verify and stage a reviewed restore without activating it")
    stage.add_argument("--plan-file", type=Path, required=True)
    stage.add_argument("--staging-root", type=Path, required=True)
    stage.add_argument("--recovery-key-file", type=Path, required=True, help="Owner-only file with the 32-byte raw key")
    verify_stage = backup_sub.add_parser("restore-verify-stage", help="Reverify an inert restore stage against the reviewed plan")
    verify_stage.add_argument("--plan-file", type=Path, required=True)
    verify_stage.add_argument("--staging-root", type=Path, required=True)
    preview_stage = backup_sub.add_parser(
        "restore-preview-stage", help="Compare signed command and delivery inventories before restore",
    )
    preview_stage.add_argument("--plan-file", type=Path, required=True)
    preview_stage.add_argument("--staging-root", type=Path, required=True)
    preview_stage.add_argument(
        "--raw-payloads", action="store_true", help="Review a raw payload upgrade or v8 read selector backfill",
    )
    activate_current = backup_sub.add_parser(
        "restore-activate-current", help="Select a verified staged backup at the exact live watermark",
    )
    activate_current.add_argument("--plan-file", type=Path, required=True)
    activate_current.add_argument("--staging-root", type=Path, required=True)
    activate_older = backup_sub.add_parser(
        "restore-activate-older", help="Select a reviewed older backup with a durable delivery hold",
    )
    activate_older.add_argument("--plan-file", type=Path, required=True)
    activate_older.add_argument("--staging-root", type=Path, required=True)
    activate_older.add_argument("--preview-digest", required=True)
    upgrade = backup_sub.add_parser(
        "upgrade-runtime", help="Upgrade an exact-current staged runtime and hold prior-generation deliveries",
    )
    upgrade.add_argument("--plan-file", type=Path, required=True)
    upgrade.add_argument("--staging-root", type=Path, required=True)
    upgrade.add_argument("--preview-digest", required=True)
    upgrade.add_argument(
        "--raw-payloads", action="store_true", help="Apply a reviewed raw payload upgrade or v8 read selector backfill",
    )
    reconcile = commands.add_parser("reconcile-delivery", help="Review a held delivery from a restored generation")
    reconcile_sub = reconcile.add_subparsers(dest="reconcile_command", required=True)
    reject_plan = reconcile_sub.add_parser("plan-reject", help="Plan to permanently decline a held delivery")
    reject_plan.add_argument("--delivery-id", required=True)
    reject = reconcile_sub.add_parser("reject", help="Record the reviewed decision without resending the delivery")
    reject.add_argument("--plan-file", type=Path, required=True)
    reject.add_argument("--plan-digest", required=True)

    forget = commands.add_parser("forget", help="Logical forget planning and apply")
    forget_sub = forget.add_subparsers(dest="forget_command", required=True)
    forget_plan = forget_sub.add_parser("plan", help="Resolve typed selectors into a closure")
    forget_plan.add_argument("--scope-note", required=True)
    forget_plan.add_argument(
        "--entity", action="append", default=[],
        help="opaque logical entity id (repeatable)",
    )
    forget_plan.add_argument(
        "--claim", action="append", default=[],
        help="opaque claim assertion id (repeatable)",
    )
    forget_plan.add_argument(
        "--source", action="append", default=[],
        help="opaque source id (repeatable)",
    )
    forget_plan.add_argument(
        "--record", action="append", default=[],
        help="opaque record coordinate kind=id (repeatable)",
    )
    forget_apply = forget_sub.add_parser("apply", help="Apply a reviewed plan")
    forget_apply.add_argument("--plan-json", required=True)
    forget_sub.add_parser(
        "enforce",
        help="Drain pending forget enforcements (directive + tombstones)",
    )

    erasure = commands.add_parser("erasure", help="Whole-partition erasure planning")
    erasure.add_argument("--offline-copies", default="")

    retention = commands.add_parser("retention", help="Retention planning")
    retention.add_argument("--older-than-days", type=int, required=True)

    grant = commands.add_parser("runtime-grant", help="Provision finite host command and writeback authority")
    grant_sub = grant.add_subparsers(dest="grant_command", required=True)
    grant_issue = grant_sub.add_parser("issue", help="Issue one finite host command grant")
    grant_issue.add_argument("--grant-id", required=True)
    grant_issue.add_argument("--credential-id", required=True)
    grant_issue.add_argument("--principal", required=True)
    grant_issue.add_argument("--client-namespace", required=True)
    grant_issue.add_argument("--kind", action="append", default=[])
    grant_issue.add_argument("--task-id", action="append", default=[])
    grant_issue.add_argument("--operation-id", action="append", default=[])
    grant_issue.add_argument(
        "--writeback-scope", action="append", default=[],
        help="closed writeback target scope JSON with kind, partition_id, and task_id (repeatable)",
    )
    grant_issue.add_argument("--expires-at", required=True, help="ISO-8601 timestamp with offset")
    grant_issue.add_argument(
        "--native-source", help="Exact dedicated native source as JSON with kind and session_id",
    )
    grant_revoke = grant_sub.add_parser("revoke", help="Revoke one host command grant")
    grant_revoke.add_argument("--grant-id", required=True)
    enroll = grant_sub.add_parser("enroll-native", help="Provision an exact native host binding")
    enroll.add_argument("--operation-id", required=True)
    enroll.add_argument("--principal", required=True)
    enroll.add_argument("--native-source", required=True, help="Exact native scope JSON with kind and session_id")
    _native_capture_profile_argument(enroll)
    enroll.add_argument("--expires-at", required=True, help="ISO-8601 timestamp with offset")
    enroll.add_argument("--credential-output", type=Path, required=True, help="New owner-only host credential file")
    enroll.add_argument("--replaces-grant-id", help="Rotate the prior exact binding to a fresh credential")
    task = enroll.add_mutually_exclusive_group(required=True)
    task.add_argument("--task-id")
    task.add_argument("--goal")

    spool = commands.add_parser("runtime-spool", help="Inspect or select the private managed intake store")
    spool_sub = spool.add_subparsers(dest="spool_command", required=True)
    spool_sub.add_parser("register", help="Select a verified SQLite spool for a stopped read-only installation")
    export_entry = spool_sub.add_parser("export-entry", help="Write one exact committed original signed entry")
    export_entry.add_argument("--coordinate-file", type=Path, required=True)
    export_entry.add_argument("--output-file", type=Path, required=True)

    source = commands.add_parser("runtime-source", help="Read enrolled originals on one private operator connection")
    search = source.add_subparsers(dest="source_command", required=True).add_parser(
        "search", help="Perform one deterministic local search", allow_abbrev=False,
    )
    search.add_argument("--credential-file", type=Path, required=True, help="Owner-only native enrollment credential")
    search.add_argument("--profile-file", type=Path, required=True, help="Private local search profile for that enrollment")
    search.add_argument("--request-file", type=Path, required=True, help="Private JSON request with task, source and query")
    search.add_argument("--response-fd", type=int, required=True, help="Inherited endpoint of the operator's Unix socketpair")
    _recovery_media(search, required=False)
    add_historical_replay_options(search)

    source_grant = commands.add_parser("runtime-source-grant", help="Manage durable provider source release")
    source_grant_sub = source_grant.add_subparsers(dest="source_grant_command", required=True)
    source_grant_issue = source_grant_sub.add_parser(
        "issue-native", help="Release one committed native observation for runtime lifecycle use",
    )
    source_grant_issue.add_argument("--entry-file", type=Path, required=True, help="Original committed managed spool entry")
    source_grant_revoke = source_grant_sub.add_parser("revoke", help="Revoke one exact task/source release grant")
    source_grant_revoke.add_argument("--grant-id", required=True)

    memory = commands.add_parser("runtime-memory", help="Authorize and commit typed native memory")
    memory_sub = memory.add_subparsers(dest="memory_command", required=True)
    memory_config = memory_sub.add_parser("configure", help="Bind a dedicated task to the installed local semantic profile")
    memory_config.add_argument("--task-id", required=True)
    memory_config.add_argument("--principal", required=True)
    memory_config.add_argument("--agent-id", required=True)
    memory_config.add_argument("--expires-at", required=True)
    memory_grant = memory_sub.add_parser("grant", help="Authorize derived memory for one enrolled chat")
    memory_grant.add_argument("--command-grant-id", required=True)
    memory_grant.add_argument("--permission", action="append", choices=("process", "recall"), required=True)
    memory_revoke = memory_sub.add_parser("revoke", help="Revoke one chat's derived memory authorization")
    memory_revoke.add_argument("--grant-id", required=True)
    memory_submit = memory_sub.add_parser("submit", help="Commit a typed fact against a signed native observation")
    memory_submit.add_argument("--entry-file", type=Path, required=True)
    memory_submit.add_argument("--proposal-file", type=Path, required=True)
    memory_submit.add_argument("--evidence-quote-file", type=Path, required=True)
    preference_grant = memory_sub.add_parser("grant-preference", help="Authorize one holder's exact native chat")
    preference_grant.add_argument("--command-grant-id", required=True)
    preference_grant.add_argument("--holder-id", required=True)
    preference_grant.add_argument("--primary-agent-id", required=True)
    preference_grant.add_argument(
        "--permission", action="append", choices=("preference_candidate", "preference_confirm", "preference_read"), required=True,
    )
    preference_revoke = memory_sub.add_parser("revoke-preference-grant", help="Revoke one exact native preference grant")
    preference_revoke.add_argument("--grant-id", required=True)
    for action, description in (
        ("submit-preference", "Create a candidate from a signed holder observation"),
        ("confirm-preference", "Confirm a candidate from a separate signed holder observation"),
    ):
        preference_write = memory_sub.add_parser(action, help=description)
        preference_write.add_argument("--entry-file", type=Path, required=True)
        preference_write.add_argument("--request-file", type=Path, required=True)
        preference_write.add_argument("--native-preference-topic-file", type=Path, required=True)
        _recovery_media(preference_write, required=False)
        add_historical_replay_options(preference_write)

    recovery = commands.add_parser("recovery", help="Maintain physically independent offline authority")
    maintenance = recovery.add_subparsers(dest="recovery_command", required=True)
    register = maintenance.add_parser("register", help="Retain an independent read-only maintenance snapshot")
    register.add_argument("--custody-root", type=Path, required=True)
    register.add_argument("--custody-id", required=True)
    register.add_argument("--trust-output", type=Path, required=True)
    register.add_argument("--retained-signing-keys", type=Path, required=True)
    register.add_argument("--control-recovery-key-file", type=Path, required=True)
    register.add_argument("--historical-receipt-issuer-file", type=Path)
    verify_ordinary = maintenance.add_parser("verify-ordinary", help="Prove authority-preserving publication history")
    _recovery_media(verify_ordinary)
    recover_mode = maintenance.add_parser("change-mode", help="Seal an exact storage mode change")
    _recovery_media(recover_mode)
    recover_mode.add_argument("--target-mode", choices=("active", "read_only"), required=True)
    recover_mode.add_argument("--expected-control-revision", type=int, required=True)
    recover_mode.add_argument("--reason", required=True)
    recover_mode.add_argument("--operation-id", required=True)
    revoke_read = maintenance.add_parser("revoke-read-grant", help="Seal one exact read-grant revocation")
    _recovery_media(revoke_read)
    revoke_read.add_argument("--grant-id", required=True)
    revoke_read.add_argument("--operation-id", required=True)
    issue_native_memory = maintenance.add_parser(
        "issue-native-memory-recall", help="Seal recall permission for one enrolled native chat",
    )
    _recovery_media(issue_native_memory)
    issue_native_memory.add_argument("--command-grant-id", required=True)
    issue_native_memory.add_argument("--operation-id", required=True)
    issue_native_preference = maintenance.add_parser(
        "issue-native-preference-recall", help="Seal confirmed preference recall for one enrolled native chat",
    )
    _recovery_media(issue_native_preference)
    issue_native_preference.add_argument("--grant-request-file", type=Path, required=True)
    issue_native_preference.add_argument("--operation-id", required=True)
    issue_native_preference_writer = maintenance.add_parser(
        "issue-native-preference-writer", help="Seal preference write permissions for one enrolled holder chat",
    )
    _recovery_media(issue_native_preference_writer)
    issue_native_preference_writer.add_argument("--grant-request-file", type=Path, required=True)
    issue_native_preference_writer.add_argument("--operation-id", required=True)
    recover_native_memory = maintenance.add_parser(
        "configure-recovered-native-memory", help="Seal a native recall deployment on a stopped semantic replacement",
    )
    _recovery_media(recover_native_memory)
    add_historical_replay_options(recover_native_memory)
    recover_native_memory.add_argument("--deployment-file", type=Path, required=True)
    recover_native_memory.add_argument("--operation-id", required=True)
    issue_processing_source = maintenance.add_parser(
        "issue-native-processing-source", help="Seal one canonical processing source on a stopped semantic replacement",
    )
    _recovery_media(issue_processing_source)
    add_historical_replay_options(issue_processing_source)
    issue_processing_source.add_argument("--command-grant-id", required=True)
    issue_processing_source.add_argument("--operation-id", required=True)
    issue_processing = maintenance.add_parser(
        "issue-native-processing", help="Seal local processing permission for one enrolled native chat under custody",
    )
    _recovery_media(issue_processing)
    issue_processing.add_argument("--command-grant-id", required=True)
    issue_processing.add_argument("--operation-id", required=True)
    revoke_command = maintenance.add_parser("revoke-command-grant", help="Seal one exact command-grant revocation")
    _recovery_media(revoke_command)
    revoke_command.add_argument("--grant-id", required=True)
    revoke_command.add_argument("--operation-id", required=True)
    revoke_source = maintenance.add_parser("revoke-source-release", help="Seal one exact source-release revocation")
    _recovery_media(revoke_source)
    revoke_source.add_argument("--grant-id", required=True)
    revoke_source.add_argument("--operation-id", required=True)
    issue_source = maintenance.add_parser("issue-source-release", help="Seal release of one current native observation")
    _recovery_media(issue_source)
    issue_source.add_argument("--entry-file", type=Path, required=True)
    issue_source.add_argument("--operation-id", required=True)
    revoke_structured = maintenance.add_parser("revoke-structured-grant", help="Seal one exact structured grant revocation")
    _recovery_media(revoke_structured)
    revoke_structured.add_argument("--grant-kind", choices=("source", "fact", "catalog_visibility"), required=True)
    revoke_structured.add_argument("--grant-id", required=True)
    revoke_structured.add_argument("--operation-id", required=True)
    for name, description in (
        ("enroll-native", "Seal fresh native enrollment on a stopped replacement"),
        ("enroll-native-primary", "Seal native enrollment for an existing task on the registered active primary"),
    ):
        recovery_enrollment = maintenance.add_parser(name, help=description)
        _recovery_media(recovery_enrollment)
        recovery_enrollment.add_argument("--operation-id", required=True)
        recovery_enrollment.add_argument("--task-id", required=True)
        recovery_enrollment.add_argument("--principal", required=True)
        recovery_enrollment.add_argument("--native-source", required=True)
        _native_capture_profile_argument(recovery_enrollment)
        recovery_enrollment.add_argument("--expires-at", required=True)
        recovery_enrollment.add_argument("--credential-output", type=Path, required=True)
        recovery_enrollment.add_argument("--replaces-grant-id")
    recover_forget = maintenance.add_parser("apply-forget", help="Seal one exact reviewed suppression")
    _recovery_media(recover_forget)
    recover_forget.add_argument("--plan-file", type=Path, required=True)
    recover_forget.add_argument("--operation-id", required=True)
    enforce_suppression = maintenance.add_parser(
        "enforce-suppression", help="Seal one transcript or legacy-task suppression directive",
    )
    _recovery_media(enforce_suppression)
    enforce_suppression.add_argument("--suppression-id", required=True)
    enforce_suppression.add_argument("--operation-id", required=True)

    common = parser.add_argument_group("owner capability")
    common.add_argument("--owner-principal", default="")
    common.add_argument("--capability-file", type=Path, help="Owner-only file with the 64-character hex digest")

    arguments = parser.parse_args(argv)
    search = None
    with ExitStack() as resources:
        if arguments.command == "runtime-source":
            import os
            import stat

            from memorii.core.harness_state.native_search_socket import SearchConfiguration
            from memorii.core.memory_plane.file_lock import bounded_acquisitions
            from memorii.core.storage_administration.service import StorageAdministrationError

            try:
                fd = arguments.response_fd
                if not 3 <= fd < 1 << 31 or not stat.S_ISSOCK(os.fstat(fd).st_mode):
                    _LOGGER.error("denied: private operator socketpair required")
                    return 3
                search = SearchConfiguration.load(arguments.profile_file, started=started)
            except ValueError:
                _LOGGER.error("invalid_request: operator input is invalid")
                return 2
            except (OSError, StorageAdministrationError):
                _LOGGER.error("unavailable: operator search could not be opened")
                return 3
            resources.enter_context(bounded_acquisitions(search.deadline))
        return _dispatch(
            parser, arguments, historical_replay=historical_replay, semantic_recovery=semantic_recovery, search=search,
        )


def _dispatch(
    parser: ArgumentParser, arguments: Namespace, *, historical_replay: HistoricalReplayConfiguration | None,
    semantic_recovery: ReplacementSemanticConfiguration | None, search: SearchConfiguration | None,
) -> int:

    from memorii.core.storage_administration.operator import (
        ModeChangeRequest,
        OperatorError,
        OwnerCapability,
        StorageAdministrationOperator,
    )
    from memorii.core.storage_administration.recovery_authority import RecoveryAuthorityError
    from memorii.core.storage_administration.service import (
        InstallationPermissionsError,
        StorageAdministrationError,
        StorageAdministrationService,
    )
    from memorii.core.storage_administration.writer_enrollment import WriterEnrollmentError

    if arguments.command == "repair-permissions":
        try:
            repair_installation_permissions(arguments.installation_root)
        except OSError:
            _LOGGER.error("denied: could not restrict all managed storage; check its ownership and file types")
            return 3
        print(json.dumps({"status": "permissions_repaired"}))
        return 0
    if arguments.command == "backup" and arguments.backup_command.startswith("replacement-"):
        try:
            return _run_replacement_operator(
                arguments, historical_replay=historical_replay, semantic_recovery=semantic_recovery,
            )
        except _CliError as error:
            _LOGGER.error("%s", error)
            return error.exit_status
        except (RecoveryAuthorityError, OperatorError) as error:
            _LOGGER.error("%s: replacement request failed", diagnostic_code(error))
            return 3
        except (OSError, ValueError, sqlite3.DatabaseError, StorageAdministrationError):
            _LOGGER.error("unavailable: replacement request could not be verified or completed")
            return 3
    try:
        administration = StorageAdministrationService(
            arguments.installation_root, use_registered_writers=True,
        )
    except InstallationPermissionsError:
        _LOGGER.error("denied: unsafe installation permissions; run memorii-operator repair-permissions")
        return 3
    except (OSError, sqlite3.DatabaseError, StorageAdministrationError):
        _LOGGER.error("unavailable: installation could not be opened")
        return 3
    operator = StorageAdministrationOperator(administration)

    def require_capability() -> OwnerCapability:
        if not arguments.owner_principal or arguments.capability_file is None:
            raise _CliError(
                "invalid_request: --owner-principal and --capability-file are required",
                exit_status=2,
            )
        digest = _read_secret(arguments.capability_file, size=64, label="owner capability")
        try:
            return OwnerCapability(owner_principal=arguments.owner_principal, capability_digest=digest.decode("ascii"))
        except (UnicodeError, ValidationError) as exc:
            raise _CliError("invalid_request: owner capability is malformed") from exc

    try:
        if arguments.command == "recovery":
            return _run_recovery_maintenance(
                arguments, administration, require_capability(), historical_replay=historical_replay,
            )
        if arguments.command == "runtime-spool":
            return _run_spool_operator(arguments, administration, require_capability())
        if arguments.command == "runtime-memory":
            return _run_native_memory_operator(
                arguments, administration, require_capability(), historical_replay=historical_replay,
            )
        if arguments.command in {"init", "serve", "runtime-source"} or (
            arguments.command == "runtime-grant" and arguments.grant_command == "enroll-native"
        ):
            return _run_native_operator(
                arguments, administration, require_capability, historical_replay=historical_replay, search=search,
            )
        if arguments.command == "status":
            print(operator.status(backup_archive=arguments.backup_archive).model_dump_json())
            return 0
        if arguments.command == "doctor":
            from memorii.core.storage_administration.operator_governance import (
                GovernanceOperator,
            )

            findings = GovernanceOperator(operator).doctor()
            print(json.dumps([f.model_dump() for f in findings], sort_keys=True))
            return 0
        if arguments.command == "mode":
            status = operator.change_mode(
                ModeChangeRequest(
                    target_mode=arguments.target,
                    expected_control_revision=arguments.expected_revision,
                    reason=arguments.reason,
                ),
                capability=require_capability(),
            )
            print(status.model_dump_json())
            return 0
        if arguments.command == "backup":
            return _run_backup(arguments, operator, require_capability, historical_replay=historical_replay)
        if arguments.command == "reconcile-delivery":
            from memorii.core.persistence.runtime_repository import RuntimeStateError
            from memorii.core.storage_administration.delivery_reconciliation import (
                DeliveryReconciliationOperator,
                DeliveryRejectionPlan,
            )
            from memorii.core.storage_administration.service import StorageAdministrationError
            from memorii.stores.sqlite.control import ControlStateError

            owner = require_capability()
            reconciliation = DeliveryReconciliationOperator(administration)
            try:
                if arguments.reconcile_command == "plan-reject":
                    plan = reconciliation.plan_rejection(capability=owner, delivery_id=arguments.delivery_id)
                    print(json.dumps({"plan": plan.model_dump(mode="json"), "plan_digest": plan.digest()}))
                    return 0
                plan = DeliveryRejectionPlan.model_validate_json(arguments.plan_file.read_bytes())
                decision = reconciliation.reject(capability=owner, plan=plan, plan_digest=arguments.plan_digest)
            except (RuntimeStateError, StorageAdministrationError, ControlStateError) as exc:
                raise _CliError("unavailable: held delivery could not be reconciled") from exc
            except (OSError, ValidationError) as exc:
                raise _CliError("invalid_request: delivery rejection plan could not be read") from exc
            print(decision.model_dump_json())
            return 0
        if arguments.command == "runtime-source-grant":
            from memorii.core.persistence.runtime_api import RuntimeCommandError
            from memorii.core.persistence.runtime_repository import RuntimeStateError
            from memorii.core.provider.runtime_source_authority import RuntimeSourceAuthorityError
            from memorii.core.provider.runtime_source_release import RuntimeSourceReleaseAuthority
            from memorii.core.storage_administration.service import StorageAdministrationError

            try:
                owner = require_capability()
                if arguments.source_grant_command == "issue-native":
                    from memorii.core.harness_state.consumer import ManagedSpoolEntry
                    from memorii.core.harness_state.native_source_release import issue_native_source_release

                    try:
                        entry = ManagedSpoolEntry.model_validate_json(arguments.entry_file.read_bytes())
                    except (OSError, ValidationError) as exc:
                        raise _CliError("invalid_request: committed native observation entry could not be read") from exc
                    release = issue_native_source_release(administration, capability=owner, entry=entry)
                else:
                    release = RuntimeSourceReleaseAuthority(administration).revoke(
                        capability=owner, grant_id=arguments.grant_id,
                    )
            except (RuntimeCommandError, RuntimeSourceAuthorityError, RuntimeStateError, StorageAdministrationError) as exc:
                raise _CliError(f"{diagnostic_code(exc)}: native source grant request failed") from exc
            print(json.dumps({"grant_id": release.grant_id, "status": release.status}, sort_keys=True))
            return 0
        if arguments.command == "runtime-grant":
            from datetime import datetime

            from memorii.core.harness_state.write_authority import (
                HostCommandAuthorityError,
                HostCommandGrantRequest,
                ManagedHostCommandAuthority,
                NativeSourceScope,
            )
            from memorii.core.persistence.writeback_decisions import CandidateScope

            authority = ManagedHostCommandAuthority(administration)
            if arguments.grant_command == "revoke":
                try:
                    epoch = authority.revoke(
                        arguments.grant_id, capability=require_capability()
                    )
                except HostCommandAuthorityError as exc:
                    raise _CliError(f"{diagnostic_code(exc)}: runtime grant revocation failed") from exc
                print(
                    json.dumps(
                        {"grant_id": arguments.grant_id, "epoch": epoch},
                        sort_keys=True,
                    )
                )
                return 0
            try:
                expires_at = datetime.fromisoformat(arguments.expires_at)
            except ValueError as exc:
                raise _CliError(
                    "invalid_request: --expires-at must be ISO-8601"
                ) from exc
            scope_parser = TypeAdapter[CandidateScope](CandidateScope)
            try:
                grant_request = HostCommandGrantRequest(
                    grant_id=arguments.grant_id,
                    credential_id=arguments.credential_id,
                    principal=arguments.principal,
                    client_namespace=arguments.client_namespace,
                    allowed_kinds=tuple(arguments.kind),
                    allowed_task_ids=tuple(arguments.task_id),
                    allowed_operation_ids=tuple(arguments.operation_id),
                    allowed_writeback_scopes=tuple(
                        scope_parser.validate_json(raw) for raw in arguments.writeback_scope
                    ),
                    native_source=(
                        None if arguments.native_source is None
                        else NativeSourceScope.model_validate_json(arguments.native_source)
                    ),
                    expires_at=expires_at,
                )
            except ValidationError as exc:
                raise _CliError("invalid_request: runtime grant scope is invalid") from exc
            try:
                if grant_request.native_source is None:
                    issued = authority.issue(grant_request, capability=require_capability())
                else:
                    from memorii.core.harness_state.native_sources import enroll_native_source

                    issued = enroll_native_source(administration, grant_request, capability=require_capability())
            except HostCommandAuthorityError as exc:
                raise _CliError(f"{diagnostic_code(exc)}: runtime grant issuance failed") from exc
            print(issued.model_dump_json())
            return 0
        if arguments.command == "forget":
            from memorii.core.storage_administration.operator_governance import (
                ForgetPlan,
                ForgetTargetSelector,
                GovernanceOperator,
            )

            governance = GovernanceOperator(operator)
            if arguments.forget_command == "plan":
                selectors: list[ForgetTargetSelector] = [
                    *(ForgetTargetSelector(selector_kind="entity", selector_id=item)
                      for item in arguments.entity),
                    *(ForgetTargetSelector(selector_kind="claim", selector_id=item)
                      for item in arguments.claim),
                    *(ForgetTargetSelector(selector_kind="source", selector_id=item)
                      for item in arguments.source),
                    *(
                        ForgetTargetSelector(
                            selector_kind="record",
                            selector_id=item.split("=", 1)[1],
                            record_kind=item.split("=", 1)[0] or None,
                        )
                        for item in arguments.record
                        if "=" in item
                    ),
                ]
                plan = governance.plan_forget(
                    capability=require_capability(),
                    selectors=tuple(selectors),
                    scope_note=arguments.scope_note,
                )
                print(plan.model_dump_json())
                return 0
            if arguments.forget_command != "apply":
                raise ValueError(
                    f"unsupported forget command: {arguments.forget_command}"
                )
            plan = ForgetPlan.model_validate(json.loads(arguments.plan_json))
            receipt = governance.apply_forget(
                capability=require_capability(), plan=plan
            )
            print(receipt.model_dump_json())
            return 0
        if arguments.command == "forget" and arguments.forget_command == "enforce":
            # Drains every journal entry that lacks its directive through
            # the governance publication entry (same path the mode-resume
            # drain uses when a composed runtime is live).
            from memorii.core.memory_evolution.atomic_store import (
                SemanticIngestionAtomicStore,
            )
            from memorii.core.memory_evolution.graph_records import (
                canonical_graph_codec_manifest,
            )
            from memorii.core.memory_evolution.writer_admission import (
                SemanticWriterAdmissionStore,
                bounded_preplanning_ownership_manifest,
            )
            from memorii.core.memory_plane.service import MemoryPlaneService
            from memorii.core.memory_plane.sqlite_store import SqliteMemoryPlaneStore
            from memorii.core.persistence.factory import PublishedMemoryPlaneStore
            from memorii.core.storage_administration.operator_governance import (
                GovernanceOperator,
            )

            governance = GovernanceOperator(operator)
            plane = MemoryPlaneService(
                record_store=PublishedMemoryPlaneStore(
                    administration, SqliteMemoryPlaneStore(administration.partition())
                )
            )
            fingerprint = canonical_graph_codec_manifest().manifest_fingerprint
            writers = SemanticWriterAdmissionStore(
                plane, bounded_preplanning_ownership_manifest()
            )
            from memorii.core.memory_evolution.writer_admission import (
                writer_admission_memory_id,
            )

            if plane.get_record(writer_admission_memory_id()) is None:
                writers.create_initial_evidence_only(
                    admission_id="runtime-operator-enforce",
                    writer_implementation_fingerprint=fingerprint,
                    graph_schema_fingerprint=fingerprint,
                )
            store = SemanticIngestionAtomicStore(plane, writers)
            enforced = governance.enforce_forget(store=store)
            remaining = administration.drain_pending_forget_enforcement()
            print(
                json.dumps(
                    {"enforced": list(enforced), "pending": remaining}
                )
            )
            return 0
        if arguments.command == "erasure":
            from memorii.core.storage_administration.operator_governance import (
                GovernanceOperator,
            )

            plan = GovernanceOperator(operator).plan_erasure(
                capability=require_capability(),
                offline_copies_accounted=tuple(
                    item.strip()
                    for item in arguments.offline_copies.split(",")
                    if item.strip()
                ),
            )
            print(plan.model_dump_json())
            return 0
        if arguments.command == "retention":
            from memorii.core.storage_administration.operator_governance import (
                GovernanceOperator,
            )

            plan = GovernanceOperator(operator).plan_retention(
                capability=require_capability(),
                older_than_days=arguments.older_than_days,
            )
            print(plan.model_dump_json())
            return 0
        parser.error(f"unknown command {arguments.command}")
        return 2
    except _CliError as error:
        _LOGGER.error("%s", error)
        return error.exit_status
    except (OperatorError, RecoveryAuthorityError, WriterEnrollmentError) as error:
        _LOGGER.error("%s: operator request failed", diagnostic_code(error))
        return 3
    except ValueError:
        _LOGGER.error("invalid_request: operator input is invalid")
        return 2
    except InstallationPermissionsError:
        _LOGGER.error("denied: unsafe installation permissions; run memorii-operator repair-permissions")
        return 3
    except (OSError, sqlite3.DatabaseError, StorageAdministrationError):
        _LOGGER.error("unavailable: installation could not complete the operation")
        return 3
    finally:
        administration.close()


def _private_recovery_input(path: Path, *, limit: int) -> bytes:
    contents = read_private_file(path, limit=limit + 1)
    if not 0 < len(contents) <= limit:
        raise _CliError("invalid_request: recovery input is empty or over its byte limit")
    return contents


def _open_native_preference_topic(
    administration: StorageAdministrationService, path: Path, *, live_recovery: LiveRecoveryAuthority | None = None,
) -> PinnedNativePreferenceTopic:
    from pydantic import BaseModel, ConfigDict

    from memorii.core.persistence.runtime_api import RuntimeCommandError
    from memorii.core.semantic_ingestion.catalog_authority import StructuredFactReadAuthority
    from memorii.core.semantic_ingestion.preference_topic import PreferenceTopicSelection, pin_native_preference_topic
    from memorii.core.storage_administration.recovery_authority import decode_recovery_json

    class TopicConfiguration(BaseModel):
        model_config = ConfigDict(extra="forbid", frozen=True)
        selection: PreferenceTopicSelection
        authority: StructuredFactReadAuthority

    try:
        configuration = TopicConfiguration.model_validate(decode_recovery_json(_private_recovery_input(path, limit=64 << 10)))
        return pin_native_preference_topic(
            administration, selection=configuration.selection, authority=configuration.authority, live_recovery=live_recovery,
        )
    except RuntimeCommandError as exc:
        raise _CliError("unavailable: native preference topic could not be verified") from exc
    except (ValueError, UnicodeError) as exc:
        raise _CliError("invalid_request: native preference topic inputs are invalid", exit_status=2) from exc


def _run_native_memory_operator(
    arguments: Namespace, administration: StorageAdministrationService, capability: OwnerCapability,
    *, historical_replay: HistoricalReplayConfiguration | None,
) -> int:
    from memorii.core.harness_state.consumer import ConsumerDeliveryError, ManagedSpoolEntry
    from memorii.core.harness_state.credentials import IssuedCredential
    from memorii.core.harness_state.grant_registry import GrantRegistryError
    from memorii.core.harness_state.native_memory_authority import (
        NativeMemoryAuthority,
        NativeMemoryAuthorityError,
        NativeMemoryDeploymentRequest,
    )
    from memorii.core.harness_state.native_memory_preferences import (
        NativePreferenceCandidateRequest,
        NativePreferenceConfirmationRequest,
        NativePreferenceService,
    )
    from memorii.core.harness_state.native_memory_submission import (
        activate_native_memory_processing,
        submit_native_observation_fact,
    )
    from memorii.core.harness_state.native_preference_authority import (
        NativePreferenceAuthority,
        NativePreferenceAuthorityError,
        NativePreferenceGrantRequest,
    )
    from memorii.core.harness_state.write_authority import HostCommandAuthorityError
    from memorii.core.memory_evolution.atomic_store import PreplanningStoreError
    from memorii.core.persistence.runtime_api import RuntimeCommandError
    from memorii.core.provider.native_committed_writer import NativeStructuredWriteError
    from memorii.core.semantic_ingestion.contracts import ProviderSemanticProposal
    from memorii.core.user_context.preferences import PreferenceHolderAuthority

    authority = NativeMemoryAuthority(administration)
    try:
        if arguments.memory_command == "configure":
            request = NativeMemoryDeploymentRequest.model_validate({
                "task_id": arguments.task_id, "principal": arguments.principal,
                "agent_id": arguments.agent_id, "expires_at": arguments.expires_at,
            })
            result = authority.configure(request, capability=capability)
        elif arguments.memory_command == "grant":
            result = authority.issue(arguments.command_grant_id, tuple(arguments.permission), capability=capability)
            if "process" in result.permissions:
                activate_native_memory_processing(administration, capability=capability, grant=result)
        elif arguments.memory_command == "revoke":
            result = authority.revoke(arguments.grant_id, capability=capability)
        elif arguments.memory_command == "grant-preference":
            result = NativePreferenceAuthority(administration).issue(
                NativePreferenceGrantRequest(
                    command_grant_id=arguments.command_grant_id,
                    holder=PreferenceHolderAuthority(
                        holder_user_id=arguments.holder_id, primary_agent_id=arguments.primary_agent_id,
                    ),
                    permissions=tuple(arguments.permission),
                ),
                capability=capability,
            )
        elif arguments.memory_command == "revoke-preference-grant":
            epoch = NativePreferenceAuthority(administration).revoke(arguments.grant_id, capability=capability)
            print(json.dumps({"grant_id": arguments.grant_id, "grant_epoch": epoch}))
            return 0
        elif arguments.memory_command in ("submit-preference", "confirm-preference"):
            live = _open_live_recovery(arguments, administration, capability, historical_replay=historical_replay)
            topic = _open_native_preference_topic(administration, arguments.native_preference_topic_file, live_recovery=live)
            preference_authority = NativePreferenceAuthority(
                administration, live_recovery=live, write_capability=None if live is None else capability,
            )
            service = NativePreferenceService(
                administration, resolve_permission=preference_authority.resolve_in_fence, resolve_topic=topic,
                live_recovery=live,
            )
            entry = ManagedSpoolEntry.model_validate_json(_private_recovery_input(arguments.entry_file, limit=128 << 10))
            origin = entry.operation_origin.coordinate
            credential = IssuedCredential(principal=origin.principal, credential_id=origin.client_namespace)
            body = _private_recovery_input(arguments.request_file, limit=16 << 10)
            if arguments.memory_command == "submit-preference":
                preference = service.create_candidate(credential, entry, NativePreferenceCandidateRequest.model_validate_json(body))
            else:
                preference = service.confirm(credential, entry, NativePreferenceConfirmationRequest.model_validate_json(body))
            if preference is None:
                raise _CliError("denied: native preference operation was not admitted")
            print(json.dumps({"preference_id": preference.preference_id, "state": preference.state}))
            return 0
        else:
            entry = ManagedSpoolEntry.model_validate_json(_private_recovery_input(arguments.entry_file, limit=128 << 10))
            proposal = ProviderSemanticProposal.model_validate_json(_private_recovery_input(arguments.proposal_file, limit=64 << 10))
            quote = _private_recovery_input(arguments.evidence_quote_file, limit=16 << 10).decode("utf-8")
            committed = submit_native_observation_fact(
                administration, capability=capability, entry=entry, proposal=proposal, evidence_quote=quote,
            )
            print(json.dumps({
                "response": committed.response.model_dump(mode="json"), "projection_ids": committed.projection_ids,
            }))
            return 0 if committed.response.status == "committed" else 3
    except (
        NativeMemoryAuthorityError, NativePreferenceAuthorityError, HostCommandAuthorityError,
        GrantRegistryError, ConsumerDeliveryError, RuntimeCommandError,
    ) as exc:
        raise _CliError(f"{diagnostic_code(exc)}: native memory operation failed") from exc
    except (NativeStructuredWriteError, PreplanningStoreError) as exc:
        raise _CliError("unavailable: native structured source or writer could not be verified") from exc
    except (ValidationError, UnicodeError) as exc:
        raise _CliError("invalid_request: native memory input is invalid", exit_status=2) from exc
    print(result.model_dump_json())
    return 0


def _handoff_private_bytes(path: Path, contents: bytes) -> None:
    finish_private_handoff(path)
    try:
        previous = read_private_file(path, limit=len(contents) + 1)
    except FileNotFoundError:
        write_private_file(path, contents, exclusive=True)
    else:
        if previous != contents:
            raise _CliError("conflict: recovery output already exists")


def _native_capture_profile_argument(parser: ArgumentParser) -> None:
    parser.add_argument(
        "--native-capture-profile",
        help='Owner-attested capture metadata as JSON with agent_id and language "en"',
    )


def _run_recovery_maintenance(
    arguments: Namespace, administration: StorageAdministrationService, capability: OwnerCapability,
    *, historical_replay: HistoricalReplayConfiguration | None,
) -> int:
    from memorii.core.harness_state.consumer import ConsumerDeliveryError
    from memorii.core.harness_state.grant_registry import GrantRegistryError
    from memorii.core.harness_state.managed_enrollment import HostEnrollmentRequest
    from memorii.core.harness_state.native_memory_authority import NativeMemoryAuthorityError
    from memorii.core.harness_state.native_preference_authority import NativePreferenceAuthorityError
    from memorii.core.harness_state.write_authority import NativeCaptureProfile, NativeSourceScope
    from memorii.core.storage_administration.command_grant_recovery import revoke_command_grant_with_recovery
    from memorii.core.storage_administration.managed_spool_selection import managed_spool_lease
    from memorii.core.storage_administration.native_enrollment_recovery import (
        enroll_registered_primary_native,
        enroll_replacement_native,
    )
    from memorii.core.storage_administration.operator import require_owner_capability
    from memorii.core.storage_administration.operator_governance import ForgetPlan
    from memorii.core.storage_administration.read_grant_recovery import ReadGrantRecoveryOwner
    from memorii.core.storage_administration.recovery_authority import (
        RetainedRecoveryTrust,
        decode_recovery_json,
        require_separate_recovery_media,
    )

    require_owner_capability(administration, capability)
    registering = arguments.recovery_command == "register"
    verifying = arguments.recovery_command == "verify-ordinary"
    shares_spool = verifying or arguments.recovery_command in (
        "revoke-read-grant", "issue-native-memory-recall", "issue-native-preference-recall",
        "issue-native-preference-writer", "issue-native-processing", "enroll-native-primary",
    )
    trust_path = arguments.trust_output if registering else arguments.trust_file
    media = [administration.installation_root, arguments.custody_root, trust_path, arguments.control_recovery_key_file]
    if registering:
        media.append(arguments.retained_signing_keys)
        if arguments.historical_receipt_issuer_file is not None:
            media.append(arguments.historical_receipt_issuer_file)
    require_separate_recovery_media(*media)
    key = _read_secret(arguments.control_recovery_key_file, size=32, label="control recovery key")
    try:
        with managed_spool_lease(administration, selecting=not shares_spool):
            if registering:
                require_private_directory(arguments.retained_signing_keys)
                require_private_directory(trust_path.parent)
                signer = administration._signer_key_id
                with administration.verified_operation_context() as (state, finalized):
                    if state.mode != "read_only":
                        raise _CliError("conflict: independent maintenance requires read-only mode")
                    trust = RetainedRecoveryTrust(
                        custody_id=arguments.custody_id, installation_id=state.installation_id,
                        repository_id=finalized.repository_id, signer_key_id=signer,
                        public_key_hex=administration._signing.public_key_bytes(signer).hex(),
                    )
            else:
                trust = RetainedRecoveryTrust.model_validate(
                    decode_recovery_json(_private_recovery_input(trust_path, limit=8192)),
                )
            custody = trust.open_custody(arguments.custody_root)
            owner = ReadGrantRecoveryOwner(administration, custody=custody, public_key=trust.public_key, recovery_key=key)
            if verifying:
                print(owner.verify_ordinary_publications(capability=capability).model_dump_json())
                return 0
            if registering:
                from memorii.core.storage_administration.historical_semantic_receipt import (
                    HistoricalSemanticReceiptIssuer,
                )

                issuer = None
                if arguments.historical_receipt_issuer_file is not None:
                    issuer = HistoricalSemanticReceiptIssuer.model_validate(decode_recovery_json(
                        _private_recovery_input(arguments.historical_receipt_issuer_file, limit=8192),
                    ))
                require_private_directory(arguments.custody_root)
                key_name = f"{trust.signer_key_id}.key"
                signer_material = _private_recovery_input(
                    administration.installation_root / "control" / "keys" / key_name, limit=8192,
                )
                _handoff_private_bytes(arguments.retained_signing_keys / key_name, signer_material)
                _handoff_private_bytes(trust_path, trust.model_dump_json().encode("utf-8"))
                head = owner.register(capability=capability, receipt_issuer=issuer)
            elif arguments.recovery_command == "revoke-read-grant":
                head = owner.revoke(
                    arguments.grant_id, operation_id=arguments.operation_id, capability=capability, allow_active=True,
                )
            elif arguments.recovery_command == "issue-native-memory-recall":
                from memorii.core.storage_administration.native_memory_recovery import (
                    issue_native_memory_recall_with_recovery,
                )

                grant = issue_native_memory_recall_with_recovery(
                    owner, arguments.command_grant_id, operation_id=arguments.operation_id, capability=capability,
                )
                print(grant.model_dump_json())
                return 0
            elif arguments.recovery_command in ("issue-native-preference-recall", "issue-native-preference-writer"):
                from memorii.core.harness_state.native_preference_authority import NativePreferenceGrantRequest
                from memorii.core.storage_administration.native_memory_recovery import (
                    issue_native_preference_recall_with_recovery,
                    issue_native_preference_writer_with_recovery,
                )

                request = NativePreferenceGrantRequest.model_validate_json(
                    _private_recovery_input(arguments.grant_request_file, limit=16 << 10),
                )
                issue_preference = (
                    issue_native_preference_recall_with_recovery
                    if arguments.recovery_command == "issue-native-preference-recall"
                    else issue_native_preference_writer_with_recovery
                )
                preference_grant = issue_preference(
                    owner, request, operation_id=arguments.operation_id, capability=capability,
                )
                print(preference_grant.model_dump_json())
                return 0
            elif arguments.recovery_command == "configure-recovered-native-memory":
                from memorii.core.harness_state.native_memory_authority import NativeMemoryDeploymentRequest
                from memorii.core.storage_administration.native_memory_recovery import configure_recovered_native_memory

                replay = _open_historical_native_replay(arguments, administration, trust.public_key, historical_replay)
                if replay is None:
                    raise _CliError("unsupported_configuration: recovered native memory requires the retained semantic verifier")
                deployment_request = NativeMemoryDeploymentRequest.model_validate_json(
                    _private_recovery_input(arguments.deployment_file, limit=16 << 10),
                )
                deployment = configure_recovered_native_memory(
                    owner, deployment_request, operation_id=arguments.operation_id,
                    capability=capability, historical_replay=replay,
                )
                print(deployment.model_dump_json())
                return 0
            elif arguments.recovery_command == "issue-native-processing-source":
                from memorii.core.storage_administration.native_processing_source_recovery import (
                    issue_recovered_native_processing_source_grant,
                )

                replay = _open_historical_native_replay(arguments, administration, trust.public_key, historical_replay)
                if replay is None:
                    raise _CliError("unsupported_configuration: native processing source requires the retained semantic verifier")
                source_grant = issue_recovered_native_processing_source_grant(
                    owner, arguments.command_grant_id, operation_id=arguments.operation_id,
                    capability=capability, historical_replay=replay,
                )
                print(source_grant.model_dump_json())
                return 0
            elif arguments.recovery_command == "issue-native-processing":
                from memorii.core.storage_administration.native_memory_recovery import (
                    issue_native_processing_with_recovery,
                )

                processing_grant = issue_native_processing_with_recovery(
                    owner, arguments.command_grant_id, operation_id=arguments.operation_id, capability=capability,
                )
                print(processing_grant.model_dump_json())
                return 0
            elif arguments.recovery_command == "change-mode":
                from memorii.core.storage_administration.mode_recovery import change_mode_with_recovery
                from memorii.core.storage_administration.operator import ModeChangeRequest

                request = ModeChangeRequest(
                    target_mode=arguments.target_mode, expected_control_revision=arguments.expected_control_revision,
                    reason=arguments.reason,
                )
                head = change_mode_with_recovery(owner, request, operation_id=arguments.operation_id, capability=capability)
            elif arguments.recovery_command == "revoke-command-grant":
                head = revoke_command_grant_with_recovery(
                    owner, arguments.grant_id, operation_id=arguments.operation_id, capability=capability,
                )
            elif arguments.recovery_command == "revoke-source-release":
                from memorii.core.storage_administration.source_release_recovery import (
                    revoke_source_release_with_recovery,
                )

                head = revoke_source_release_with_recovery(
                    owner, arguments.grant_id, operation_id=arguments.operation_id, capability=capability,
                )
            elif arguments.recovery_command == "issue-source-release":
                from memorii.core.harness_state.consumer import ManagedSpoolEntry
                from memorii.core.storage_administration.source_release_recovery import (
                    issue_native_source_release_with_recovery,
                )

                entry = ManagedSpoolEntry.model_validate_json(_private_recovery_input(arguments.entry_file, limit=1 << 20))
                grant = issue_native_source_release_with_recovery(
                    owner, entry, operation_id=arguments.operation_id, capability=capability,
                )
                print(grant.model_dump_json())
                return 0
            elif arguments.recovery_command == "revoke-structured-grant":
                from memorii.core.storage_administration.structured_grant_recovery import (
                    revoke_structured_grant_with_recovery,
                )

                head = revoke_structured_grant_with_recovery(
                    owner, grant_kind=arguments.grant_kind, grant_id=arguments.grant_id,
                    operation_id=arguments.operation_id, capability=capability,
                )
            elif arguments.recovery_command in ("enroll-native", "enroll-native-primary"):
                enrollment = HostEnrollmentRequest.model_validate({
                    "operation_id": arguments.operation_id, "task_id": arguments.task_id,
                    "principal": arguments.principal,
                    "source": NativeSourceScope.model_validate_json(arguments.native_source),
                    "native_capture_profile": (
                        None if arguments.native_capture_profile is None
                        else NativeCaptureProfile.model_validate_json(arguments.native_capture_profile)
                    ),
                    "expires_at": arguments.expires_at,
                    "replaces_grant_id": arguments.replaces_grant_id,
                })
                enroll = (
                    enroll_registered_primary_native if arguments.recovery_command == "enroll-native-primary"
                    else enroll_replacement_native
                )
                receipt = enroll(
                    owner, enrollment, capability=capability, credential_file=arguments.credential_output,
                )
                print(receipt.model_dump_json())
                return 0
            elif arguments.recovery_command == "enforce-suppression":
                from memorii.core.storage_administration.suppression_recovery import (
                    enforce_nonsemantic_suppression_with_recovery,
                )

                head = enforce_nonsemantic_suppression_with_recovery(
                    owner, arguments.suppression_id, operation_id=arguments.operation_id, capability=capability,
                )
            else:
                from memorii.core.storage_administration.suppression_recovery import apply_suppression_with_recovery

                plan = ForgetPlan.model_validate(
                    decode_recovery_json(_private_recovery_input(arguments.plan_file, limit=1 << 20)),
                )
                head = apply_suppression_with_recovery(owner, plan, operation_id=arguments.operation_id, capability=capability)
    except ConsumerDeliveryError as exc:
        raise _CliError("conflict: stop the installed sidecar and drain before changing recovery authority") from exc
    except (GrantRegistryError, NativeMemoryAuthorityError, NativePreferenceAuthorityError) as exc:
        raise _CliError(f"{diagnostic_code(exc)}: native recovery authority could not be verified") from exc
    print(head.model_dump_json())
    return 0


def _run_replacement_operator(
    arguments: Namespace, *, historical_replay: HistoricalReplayConfiguration | None,
    semantic_recovery: ReplacementSemanticConfiguration | None,
) -> int:
    from memorii.core.memory_evolution.observation_recovery import (
        SignedObservationRecoveryTarget,
        verify_observation_recovery_target,
    )
    from memorii.core.storage_administration.historical_semantic_receipt import (
        MAX_HISTORICAL_SEMANTIC_RECEIPT_BYTES,
        decode_historical_semantic_receipt,
    )
    from memorii.core.storage_administration.operator import mint_owner_capability
    from memorii.core.storage_administration.recovery_authority import (
        PendingRecoveryHead,
        RetainedRecoveryTrust,
        decode_recovery_json,
        require_separate_recovery_media,
    )
    from memorii.core.storage_administration.replacement_restore import (
        PriorHostIsolationAttestation,
        ReplacementRestorePlan,
        abort_unpublished_replacement,
        activate_sealed_replacement,
        plan_replacement_restore,
        read_staged_replacement_archive,
        seal_staged_replacement,
        stage_replacement_restore,
    )
    from memorii.core.storage_administration.replacement_semantics import ReplacementSemanticConfiguration
    from memorii.core.storage_administration.service import StorageAdministrationService

    command = arguments.backup_command
    destination = arguments.installation_root.parent.resolve() / arguments.installation_root.name
    media = [destination, arguments.custody_root, arguments.trust_file, arguments.control_recovery_key_file]
    deployment_file = getattr(arguments, "historical_native_deployment_file", None)
    hermes_profile_file = getattr(arguments, "historical_hermes_profile_file", None)
    historical_source = deployment_file or hermes_profile_file
    if historical_source is not None and historical_replay is not None:
        raise _CliError("invalid_request: select one historical replay configuration", exit_status=2)
    target_file = getattr(arguments, "semantic_target_file", None)
    target_key_file = getattr(arguments, "semantic_target_public_key_file", None)
    media.extend(file for file in (historical_source, target_file, target_key_file) if file is not None)
    historical_receipt_file = None
    if command in ("replacement-plan", "replacement-stage"):
        media.extend((arguments.archive_root, arguments.isolation_evidence_file))
        historical_receipt_file = arguments.historical_receipt_file
        if historical_receipt_file is not None:
            media.append(historical_receipt_file)
    if command == "replacement-stage":
        media.extend((arguments.retained_signing_keys, arguments.data_recovery_key_file))
    require_separate_recovery_media(*media)
    historical_receipt = (
        None if historical_receipt_file is None else decode_historical_semantic_receipt(
            _private_recovery_input(historical_receipt_file, limit=MAX_HISTORICAL_SEMANTIC_RECEIPT_BYTES),
        )
    )
    trust = RetainedRecoveryTrust.model_validate(
        decode_recovery_json(_private_recovery_input(arguments.trust_file, limit=8192)),
    )
    custody = trust.open_custody(arguments.custody_root)
    control_key = _read_secret(arguments.control_recovery_key_file, size=32, label="control recovery key")
    if deployment_file is not None:
        if command in ("replacement-plan", "replacement-stage"):
            if historical_receipt is None:
                raise _CliError("invalid_request: native replacement requires its historical receipt", exit_status=2)
            archive = historical_receipt.archive
        else:
            archive = read_staged_replacement_archive(destination, public_key=trust.public_key)
        historical_replay = load_native_historical_replay(deployment_file, public_key=trust.public_key, archive=archive)
    elif hermes_profile_file is not None:
        from memorii.integrations.hermes_recovery import load_historical_hermes_replay

        if command in ("replacement-plan", "replacement-stage") and historical_receipt is None:
            raise _CliError("invalid_request: Hermes replacement requires its historical receipt", exit_status=2)
        historical_replay = load_historical_hermes_replay(installation_root=destination, profile_file=hermes_profile_file)
    if target_file is not None or target_key_file is not None:
        if (
            semantic_recovery is not None or target_file is None or target_key_file is None
            or historical_source is None or historical_replay is None or historical_receipt is None
        ):
            raise _CliError("invalid_request: semantic successor requires its signed target, public key and verified history", exit_status=2)
        target = SignedObservationRecoveryTarget.model_validate_json(_private_recovery_input(target_file, limit=64 << 10))
        target_key = _read_secret(target_key_file, size=32, label="semantic target public key")
        if command == "replacement-plan":
            if arguments.semantic_suppression_id is None:
                raise _CliError("invalid_request: semantic successor requires an exact suppression id", exit_status=2)
            verify_observation_recovery_target(
                target, trusted_public_key=target_key, expected_target_digest=target.digest(),
                installation_id=historical_receipt.archive.installation_id, repository_id=historical_receipt.archive.repository_id,
                prior_registry_publication_digest=historical_replay.activation_target.publication.publication_manifest.publication_digest,
                graph_schema_fingerprint=target.manifest.graph_schema_fingerprint,
            )
        semantic_recovery = ReplacementSemanticConfiguration(target, target_key, policy=None)
    isolation = None
    if command in ("replacement-plan", "replacement-stage"):
        isolation = PriorHostIsolationAttestation.model_validate(
            decode_recovery_json(_private_recovery_input(arguments.isolation_evidence_file, limit=64 << 10)),
        )
    if command == "replacement-plan":
        assert isolation is not None
        suppression = arguments.semantic_suppression_id
        if suppression is not None and (historical_replay is None or semantic_recovery is None):
            raise _CliError("denied: semantic recovery requires the protected deployment")
        semantic = None if suppression is None else semantic_recovery
        preview = plan_replacement_restore(
            archive=arguments.archive_root, destination=destination, custody=custody, trust_key=trust.public_key,
            isolation_attestation=isolation, data_loss_acknowledged=True, control_recovery_key=control_key,
            historical_receipt=historical_receipt,
            require_historical_replay=historical_replay is not None,
            semantic_target_digest=None if semantic is None else semantic.target.digest(),
            semantic_target_key_fingerprint=(
                None if semantic is None else hashlib.sha256(semantic.target_public_key).hexdigest()
            ),
            semantic_suppression_id=suppression,
        )
        print(preview.model_dump_json())
        return 0
    if command in ("replacement-stage", "replacement-abort"):
        plan = ReplacementRestorePlan.model_validate(
            decode_recovery_json(_private_recovery_input(arguments.plan_file, limit=64 << 10)),
        )
        if plan.digest() != arguments.plan_digest:
            raise _CliError("conflict: recovery plan differs from the reviewed digest")
        if command == "replacement-abort":
            head = abort_unpublished_replacement(
                plan, destination=destination, custody=custody, trust_key=trust.public_key,
                control_recovery_key=control_key,
            )
            print(head.model_dump_json())
            return 0
        if target_file is not None and plan.semantic_suppression_id is None:
            raise _CliError("invalid_request: semantic successor is outside the reviewed replacement plan", exit_status=2)
        if isolation is None or plan.isolation_attestation != isolation:
            raise _CliError("conflict: prior-host isolation evidence differs from review")
        current = custody.current()
        payload = current.payload
        anchor = payload.prior_anchor if isinstance(payload, PendingRecoveryHead) else payload.anchor
        marker = stage_replacement_restore(
            plan, custody=custody, archive=arguments.archive_root, bundle=custody.bundle_path(anchor),
            destination=destination, trust_key=trust.public_key, retained_signing_keys=arguments.retained_signing_keys,
            data_recovery_key=_read_secret(arguments.data_recovery_key_file, size=32, label="data recovery key"),
            control_recovery_key=control_key, historical_receipt=historical_receipt,
            historical_replay=historical_replay, semantic_recovery=(
                None if plan.semantic_suppression_id is None else semantic_recovery
            ),
        )
        print(json.dumps({
            "status": "staged", "plan_digest": marker.plan.digest(), "generation_id": marker.publication.data_generation_id,
        }, sort_keys=True))
        return 0
    if command == "replacement-seal":
        head = seal_staged_replacement(
            destination, custody=custody, trust_key=trust.public_key, control_recovery_key=control_key,
            historical_replay=historical_replay,
        )
        print(head.model_dump_json())
        return 0
    output = arguments.capability_output
    if output is not None:
        require_separate_recovery_media(*media, output)
        require_private_directory(output.parent)
        if not arguments.owner_principal or arguments.capability_file is not None:
            raise _CliError("invalid_request: a fresh handoff requires --owner-principal", exit_status=2)
    activate_sealed_replacement(
        destination, custody=custody, trust_key=trust.public_key, control_recovery_key=control_key,
        historical_replay=historical_replay,
    )
    if output is not None:
        with StorageAdministrationService(destination, signer_key_id=trust.signer_key_id) as administration:
            capability = mint_owner_capability(administration, arguments.owner_principal)
            _handoff_private_bytes(output, capability.capability_digest.encode("ascii"))
    print(json.dumps({"status": "ready", "mode": "read_only"}, sort_keys=True))
    return 0


def _run_spool_operator(
    arguments: Namespace, administration: StorageAdministrationService, capability: OwnerCapability,
) -> int:
    from memorii.core.harness_state.consumer import ConsumerDeliveryError
    from memorii.core.persistence.runtime_contracts import OperationOriginCoordinate
    from memorii.core.storage_administration.managed_spool_selection import open_managed_spool, register_managed_spool
    from memorii.core.storage_administration.operator import require_owner_capability

    require_owner_capability(administration, capability)
    try:
        if arguments.spool_command == "register":
            binding = register_managed_spool(administration, capability=capability)
            print(binding.model_dump_json())
            return 0

        coordinate = OperationOriginCoordinate.model_validate_json(
            read_private_file(arguments.coordinate_file, limit=64 * 1024),
        )
        with administration.verified_operation_context() as (_, publication):
            if (
                coordinate.installation_id != publication.installation_id
                or coordinate.repository_id != publication.repository_id
                or coordinate.generation_id != publication.data_generation_id
            ):
                raise _CliError("denied: managed spool coordinate belongs to a different generation")
            entry = open_managed_spool(administration).find(coordinate)
            if entry is None or entry.state != "committed":
                raise _CliError("denied: no matching committed managed spool entry")
        write_private_file(arguments.output_file, entry.model_dump_json().encode(), exclusive=True)
        print(json.dumps({"status": "exported"}))
        return 0
    except ConsumerDeliveryError as exc:
        raise _CliError(f"{diagnostic_code(exc)}: managed intake store is unavailable") from exc


def _open_historical_native_replay(
    arguments: Namespace, administration: StorageAdministrationService, public_key: bytes,
    historical_replay: HistoricalReplayConfiguration | None,
) -> HistoricalReplayConfiguration | None:
    path = arguments.historical_native_deployment_file
    if path is None:
        return historical_replay
    if historical_replay is not None:
        raise _CliError("invalid_request: select one historical replay configuration", exit_status=2)
    return load_selected_historical_replay(
        administration, custody_root=arguments.custody_root, public_key=public_key, native_deployment_file=path,
    )


def _open_live_recovery(
    arguments: Namespace, administration: StorageAdministrationService, capability: OwnerCapability,
    *, historical_replay: HistoricalReplayConfiguration | None,
) -> LiveRecoveryAuthority | None:
    from memorii.core.storage_administration.live_recovery import LiveRecoveryAuthority
    from memorii.core.storage_administration.read_grant_recovery import open_live_recovery_owner

    custody_path, trust_path, key_file = arguments.custody_root, arguments.trust_file, arguments.control_recovery_key_file
    if custody_path is None and trust_path is None and key_file is None:
        if arguments.historical_native_deployment_file is not None:
            raise _CliError("invalid_request: a historical deployment requires recovery media", exit_status=2)
        administration.require_unregistered_recovery()
        return None
    if custody_path is None or trust_path is None or key_file is None:
        raise _CliError("invalid_request: serving requires all three recovery media inputs", exit_status=2)
    owner = open_live_recovery_owner(
        administration, custody_path=custody_path, trust_path=trust_path, key_file=key_file,
    )
    replay = _open_historical_native_replay(arguments, administration, owner._public_key, historical_replay)
    return LiveRecoveryAuthority.acquire(owner, capability=capability, historical_replay=replay)


def _run_native_operator(
    arguments: Namespace, administration: StorageAdministrationService,
    require_capability: Callable[[], OwnerCapability], *, historical_replay: HistoricalReplayConfiguration | None,
    search: SearchConfiguration | None,
) -> int:
    import threading
    from dataclasses import asdict
    from datetime import datetime

    from memorii.core.harness_state.consumer import ConsumerDeliveryError
    from memorii.core.harness_state.credentials import CredentialError
    from memorii.core.harness_state.grant_registry import GrantRegistryError
    from memorii.core.harness_state.managed_enrollment import (
        HostEnrollmentError,
        HostEnrollmentRequest,
        ManagedHostEnrollment,
    )
    from memorii.core.harness_state.native_processing import run_native_processing
    from memorii.core.harness_state.sidecar import RuntimeSidecar, serve_loopback
    from memorii.core.harness_state.write_authority import (
        HostCommandAuthorityError,
        NativeCaptureProfile,
        NativeSourceScope,
    )
    from memorii.core.persistence.runtime_api import RuntimeCommandError
    from memorii.core.storage_administration.managed_spool_selection import (
        managed_spool_lease,
        open_managed_spool,
        register_managed_spool,
    )
    from memorii.core.storage_administration.operator import mint_owner_capability, require_owner_capability

    if arguments.command == "init":
        if not arguments.owner_principal or arguments.capability_file is not None:
            raise _CliError("invalid_request: --owner-principal is required for initialization", exit_status=2)
        output = arguments.capability_output
        require_private_directory(output.parent)
        finish_private_handoff(output)
        receipt = administration.initialize()
        capability = mint_owner_capability(administration, arguments.owner_principal)
        try:
            register_managed_spool(administration, capability=capability, initializing=True)
        except ConsumerDeliveryError as exc:
            raise _CliError(f"{diagnostic_code(exc)}: managed intake registration failed") from exc
        contents = capability.capability_digest.encode("ascii")
        try:
            prior = read_private_file(output, limit=65)
        except FileNotFoundError:
            write_private_file(output, contents, exclusive=True)
        else:
            if prior != contents:
                raise _CliError("conflict: capability destination already exists")
        print(json.dumps(asdict(receipt)))
        return 0
    capability = require_capability()
    require_owner_capability(administration, capability)
    if arguments.command in {"serve", "runtime-source"}:
        if arguments.command == "serve" and not 0 <= arguments.port < 65_536:
            raise _CliError("invalid_request: sidecar port is invalid", exit_status=2)
        try:
            with ExitStack() as inputs, managed_spool_lease(administration):
                invocation = None
                secret = ""
                if arguments.command == "runtime-source":
                    import os
                    import socket

                    from memorii.core.harness_state.native_search_socket import MAX_FRAME, OperatorSearch

                    if search is None:
                        raise _CliError("unavailable: missing operator search configuration")
                    peer = inputs.enter_context(socket.socket(fileno=os.dup(arguments.response_fd)))
                    invocation = OperatorSearch.bind(
                        capability, search, read_private_file(arguments.request_file, limit=MAX_FRAME + 1), peer,
                    )
                    secret = read_private_file(arguments.credential_file, limit=1025).decode("ascii")
                    if not 0 < len(secret) <= 1024:
                        raise _CliError("denied: native credential unavailable")
                live = _open_live_recovery(arguments, administration, capability, historical_replay=historical_replay)
                with (nullcontext() if live is None else live.lease()), administration.verified_operation_context() as (state, finalized):
                    if live is not None:
                        live.validate_in_fence(state, finalized)
                    if state.mode == "bypass":
                        raise _CliError("unavailable: installation is in bypass mode")
                    partition = administration.partition()
                    with partition.transaction(write=False) as connection:
                        if not partition.uses_raw_memory_payloads(connection) or partition.needs_verified_read_selectors(connection):
                            raise _CliError("unavailable: managed native service requires verified v8 read selectors")
                    publication_digest = finalized.payload_digest()
                    spool = open_managed_spool(administration)
                enrollment = ManagedHostEnrollment(administration)
                preference_topic = (
                    None if invocation is not None or arguments.native_preference_topic_file is None else
                    _open_native_preference_topic(administration, arguments.native_preference_topic_file, live_recovery=live)
                )
                sidecar = RuntimeSidecar.for_managed_installation(
                    administration, credentials=enrollment.credentials, enrollment=enrollment, spool=spool,
                    live_recovery=live,
                    preference_topics=preference_topic, operator_search=invocation,
                )
                if invocation is not None:
                    return 0 if sidecar.handle_operator_search(secret) else 3
                processing = (
                    run_native_processing(
                        administration, capability=capability, spool=spool, publication=finalized, live_recovery=live,
                    )
                    if live is None or live.has_native_processing_writer else nullcontext()
                )
                with processing:
                    url, server = serve_loopback(sidecar, port=arguments.port)
                    try:
                        print(json.dumps({
                            "status": "ready", "url": url, "publication_digest": publication_digest,
                        }), flush=True)
                        if live is None:
                            threading.Event().wait()
                        else:
                            live.wait_until_retired()
                            raise _CliError("unavailable: custody advanced; restart the native listener against the current seal")
                    except KeyboardInterrupt:
                        return 0
                    finally:
                        server.shutdown()
                        server.server_close()
        except ConsumerDeliveryError as exc:
            raise _CliError(f"{diagnostic_code(exc)}: managed intake store is unavailable") from exc
        except (CredentialError, GrantRegistryError, HostEnrollmentError, HostCommandAuthorityError) as exc:
            raise _CliError("denied: installed native authority unavailable") from exc
    try:
        request = HostEnrollmentRequest(
            operation_id=arguments.operation_id, principal=arguments.principal,
            source=NativeSourceScope.model_validate_json(arguments.native_source),
            native_capture_profile=(
                None if arguments.native_capture_profile is None
                else NativeCaptureProfile.model_validate_json(arguments.native_capture_profile)
            ),
            expires_at=datetime.fromisoformat(arguments.expires_at), task_id=arguments.task_id, goal=arguments.goal,
            replaces_grant_id=arguments.replaces_grant_id,
        )
        receipt = ManagedHostEnrollment(administration).enroll(
            request, capability=capability, credential_file=arguments.credential_output,
        )
    except ValidationError as exc:
        raise _CliError("invalid_request: native enrollment scope is invalid", exit_status=2) from exc
    except (CredentialError, HostCommandAuthorityError, HostEnrollmentError, RuntimeCommandError) as exc:
        raise _CliError(f"{diagnostic_code(exc)}: native enrollment failed") from exc
    print(receipt.model_dump_json())
    return 0


def _run_backup(
    arguments: Namespace,
    operator: StorageAdministrationOperator,
    require_capability: Callable[[], OwnerCapability],
    *,
    historical_replay: HistoricalReplayConfiguration | None,
) -> int:
    from memorii.core.storage_administration.operator_backup import (
        BackupRestoreOperator,
        RestorePlan,
    )

    backups = BackupRestoreOperator(operator)
    if arguments.backup_command == "create":
        from memorii.core.storage_administration.read_grant_recovery import open_live_recovery_owner
        from memorii.core.storage_administration.recovery_authority import require_separate_recovery_media

        custody, trust, control_key = arguments.custody_root, arguments.trust_file, arguments.control_recovery_key_file
        owner = None
        if any(path is not None for path in (custody, trust, control_key)):
            if custody is None or trust is None or control_key is None:
                raise _CliError("invalid_request: backup requires all three recovery media inputs", exit_status=2)
            administration = operator._administration
            require_separate_recovery_media(
                administration.installation_root, custody, trust, control_key,
                arguments.archive_root, arguments.recovery_key_file,
            )
            owner = open_live_recovery_owner(administration, custody_path=custody, trust_path=trust, key_file=control_key)
        manifest = backups.create_backup(
            capability=require_capability(),
            archive_root=arguments.archive_root,
            reason=arguments.reason,
            recovery_key=_read_secret(arguments.recovery_key_file, size=32, label="recovery key"),
            recovery_owner=owner,
        )
        print(manifest.model_dump_json())
        return 0
    if arguments.backup_command == "verify":
        manifest = backups.verify_backup(archive_root=arguments.archive_root)
        print(manifest.model_dump_json())
        return 0
    if arguments.backup_command == "issue-historical-receipt":
        from memorii.core.persistence.key_owner import LocalSigningKeyOwner
        from memorii.core.storage_administration.read_grant_recovery import open_live_recovery_owner
        from memorii.core.storage_administration.recovery_authority import require_separate_recovery_media

        deployment_file = arguments.historical_native_deployment_file
        hermes_profile_file = arguments.historical_hermes_profile_file
        historical_source = deployment_file or hermes_profile_file
        if historical_replay is not None and historical_source is not None:
            raise _CliError("invalid_request: select one historical replay configuration", exit_status=2)
        if historical_replay is None and historical_source is None:
            raise _CliError("unsupported_configuration: receipt issuance requires protected historical replay")
        administration = operator._administration
        require_separate_recovery_media(
            administration.installation_root, arguments.custody_root, arguments.trust_file,
            arguments.control_recovery_key_file, arguments.staging_root, arguments.plan_file,
            arguments.receipt_signer_directory, arguments.output_file,
            *((historical_source,) if historical_source is not None else ()),
        )
        capability = require_capability()
        receipt_owner = open_live_recovery_owner(
            administration, custody_path=arguments.custody_root, trust_path=arguments.trust_file,
            key_file=arguments.control_recovery_key_file,
        )
        require_private_directory(arguments.receipt_signer_directory)
        require_private_directory(arguments.output_file.parent)
        if hermes_profile_file is not None:
            from memorii.integrations.hermes_recovery import load_historical_hermes_replay

            historical_replay = load_historical_hermes_replay(
                installation_root=administration.installation_root, profile_file=hermes_profile_file,
            )
        plan = RestorePlan.model_validate_json(_private_recovery_input(arguments.plan_file, limit=192 << 10))
        receipt = backups.issue_historical_semantic_receipt(
            capability=capability, plan=plan, staging_root=arguments.staging_root,
            registry_history=None if historical_replay is None else historical_replay.registry_history,
            activation_target=None if historical_replay is None else historical_replay.activation_target,
            custody=receipt_owner._custody, trust_key=receipt_owner._public_key,
            control_recovery_key=receipt_owner._key, signer=LocalSigningKeyOwner(arguments.receipt_signer_directory),
            include_checkpoint_membership=True,
            native_deployment_envelope=None if deployment_file is None else _private_recovery_input(deployment_file, limit=16 << 10),
        )
        _handoff_private_bytes(arguments.output_file, receipt.model_dump_json().encode("utf-8"))
        print(json.dumps({"status": "issued", "receipt_digest": receipt.digest()}))
        return 0
    if arguments.backup_command in {
        "restore-verify-stage", "restore-preview-stage", "restore-activate-current", "restore-activate-older",
        "upgrade-runtime",
    }:
        owner = require_capability()
        try:
            plan = RestorePlan.model_validate_json(arguments.plan_file.read_bytes())
        except (ValidationError, OSError) as exc:
            raise _CliError("invalid_request: restore plan could not be read") from exc
        if arguments.backup_command == "restore-preview-stage":
            preview = backups.preview_staged_restore(
                capability=owner, plan=plan, staging_root=arguments.staging_root,
                raw_payloads=arguments.raw_payloads,
            )
            print(json.dumps({**preview.model_dump(mode="json"), "preview_digest": preview.digest()}))
            return 0
        if arguments.backup_command in {"restore-activate-older", "upgrade-runtime"}:
            from memorii.core.storage_administration.service import StorageAdministrationError
            from memorii.stores.sqlite.control import ControlStateError
            from memorii.stores.sqlite.partition import RAW_MEMORY_PAYLOAD_SCHEMA_VERSION

            try:
                if arguments.backup_command == "upgrade-runtime":
                    intent = backups.upgrade_current_runtime(
                        capability=owner, plan=plan, staging_root=arguments.staging_root,
                        preview_digest=arguments.preview_digest, raw_payloads=arguments.raw_payloads,
                    )
                else:
                    intent = backups.activate_older_restore(
                        capability=owner, plan=plan, staging_root=arguments.staging_root,
                        preview_digest=arguments.preview_digest,
                    )
            except (StorageAdministrationError, ControlStateError) as exc:
                raise _CliError("unavailable: generation change could not be published") from exc
            result: dict[str, str | int | bool] = {
                "status": "selected", "generation_id": intent.candidate_publication.data_generation_id,
                "delivery_status": "needs_reconciliation", "reopen_required": True,
            }
            if arguments.backup_command == "upgrade-runtime" and arguments.raw_payloads:
                result["previous_generation_id"] = intent.old_publication.data_generation_id
                result["storage_schema_version"] = RAW_MEMORY_PAYLOAD_SCHEMA_VERSION
            print(json.dumps(result, sort_keys=True))
            return 0
        if arguments.backup_command == "restore-activate-current":
            try:
                selector = backups.activate_exact_current_restore(
                    capability=owner, plan=plan, staging_root=arguments.staging_root,
                )
            except OSError as exc:
                raise _CliError("unavailable: exact-current restore selection could not be published") from exc
            print(json.dumps({
                "status": "selected", "generation_id": selector.generation_id, "reopen_required": True,
            }, sort_keys=True))
            return 0
        attestation = backups.verify_staged_restore(
            capability=owner, plan=plan, staging_root=arguments.staging_root,
        )
        print(attestation.model_dump_json())
        return 0
    if arguments.backup_command == "restore-stage":
        from cryptography.exceptions import InvalidTag
        owner = require_capability()
        try:
            plan = RestorePlan.model_validate_json(arguments.plan_file.read_bytes())
        except (ValidationError, OSError) as exc:
            raise _CliError("invalid_request: restore plan could not be read") from exc
        recovery_key = _read_secret(arguments.recovery_key_file, size=32, label="recovery key")
        try:
            staged = backups.apply_restore(
                capability=owner, plan=plan, staging_root=arguments.staging_root,
                recovery_key=recovery_key,
            )
        except InvalidTag as exc:
            raise _CliError("denied: recovery key did not authenticate the archive") from exc
        except OSError as exc:
            raise _CliError("unavailable: restore staging could not be published") from exc
        print(json.dumps({"status": "staged", "path": str(staged)}, sort_keys=True))
        return 0
    plan = backups.plan_restore(
        capability=require_capability(),
        archive_root=arguments.archive_root,
        data_loss_acknowledged=arguments.data_loss_acknowledged,
    )
    print(plan.model_dump_json())
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
