"""Owner-only SQLite control database for installation authority.

Holds current control state, the trust registry, finalized publication
tuples, pending publication intents and the append-only signed control
journal. Record updates and journal entries commit atomically; an unknown
format, a broken journal chain or an invalid signature rejects startup.
This database is never part of a replaceable application-data generation.
"""

from __future__ import annotations

import contextlib
import sqlite3
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from time import monotonic
from typing import TypeVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from memorii.core.memory_plane.file_lock import acquisition_deadline, locked_file
from memorii.core.persistence.contracts import (
    RUNTIME_CONTROL_JOURNAL_SIGNATURE_PURPOSE,
    InstallationControlJournalEntry,
    InstallationControlState,
    InstallationGenerationChangeIntent,
    InstalledManagedSpoolBinding,
    RuntimePublicationIntent,
    RuntimePublicationState,
    TrustRegistryEntry,
    canonical_json_digest,
    empty_chain_commitment,
)
from memorii.stores.sqlite.private_storage import prepare_private_sqlite

CONTROL_SCHEMA_VERSION = 1
_BUSY_TIMEOUT_MS = 5_000
_GENERATION_CHANGE_SCHEMA_VERSION = 2
_GENERATION_CHANGE_CATALOG = """
    CREATE TABLE generation_change_intents (
        repository_id TEXT PRIMARY KEY,
        journal_revision INTEGER NOT NULL REFERENCES control_journal(revision),
        intent_json TEXT NOT NULL
    )
"""
_MANAGED_SPOOL_BINDING_CATALOG = """
    CREATE TABLE IF NOT EXISTS managed_spool_binding (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        journal_revision INTEGER NOT NULL REFERENCES control_journal(revision),
        binding_json TEXT NOT NULL
    )
"""
_MAX_ORDINARY_SUFFIX_ENTRIES = 4096
JournalVerifier = Callable[[str, str, str, str], bool]

_ControlModel = TypeVar("_ControlModel", bound=BaseModel)

_REPLACEMENT_ACTIVATION_INDEX = """
    CREATE INDEX IF NOT EXISTS control_journal_replacement_activation ON control_journal(revision)
        WHERE json_extract(entry_json, '$.operation') = 'replacement_activated'
    """
_RECOVERY_REGISTRATION_INDEX = """
    CREATE INDEX IF NOT EXISTS control_journal_recovery_registration ON control_journal(revision)
        WHERE json_extract(entry_json, '$.operation') = 'mode_recovery_registered'
"""
_MODE_ACTIVATION_INDEX = """
    CREATE INDEX IF NOT EXISTS control_journal_mode_activation ON control_journal(revision)
        WHERE json_extract(entry_json, '$.operation') = 'mode_recovery_activated'
"""

_SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS control_schema (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS installation_control (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        state_json TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS trust_registry (
        key_id TEXT PRIMARY KEY,
        entry_json TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS publication_states (
        repository_id TEXT PRIMARY KEY,
        state_json TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS publication_intents (
        repository_id TEXT PRIMARY KEY,
        intent_json TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS control_journal (
        revision INTEGER PRIMARY KEY,
        entry_json TEXT NOT NULL
    )
    """,
    _RECOVERY_REGISTRATION_INDEX,
    _MODE_ACTIVATION_INDEX,
    _REPLACEMENT_ACTIVATION_INDEX,
)


class OrdinaryPublicationBudget(BaseModel):
    """Local admission allowance since the last authenticated mode activation."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    journal_entries_used: int = Field(ge=0)
    journal_entry_limit: int = Field(ge=0)
    publication_attempts_remaining: int = Field(ge=0)


class ControlStateError(RuntimeError):
    """Control records are inconsistent, unknown or fail validation."""


class ControlJournalChainError(RuntimeError):
    """The control journal chain or one of its signatures is invalid."""


class ControlDatabase:
    """Coordinate the independent installation-control authority."""

    def __init__(
        self,
        database_path: str | Path,
        *,
        journal_verifier: JournalVerifier | None = None,
    ) -> None:
        path = Path(database_path)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        prepare_private_sqlite(path)
        self._lock_path = path.parent / (path.name + ".lock")
        self._thread_lock = threading.RLock()
        self._transaction_deadline: ContextVar[float | None] = ContextVar("control_transaction_deadline", default=None)
        self._journal_verifier = journal_verifier
        timeout_ms = _BUSY_TIMEOUT_MS if acquisition_deadline() is None else 0
        self._connection = sqlite3.connect(
            path,
            timeout=timeout_ms / 1000,
            isolation_level=None,
            check_same_thread=False,
        )
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.execute("PRAGMA synchronous = FULL")
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute(f"PRAGMA busy_timeout = {timeout_ms}")
        self._initialize_schema()

    def close(self) -> None:
        with self._thread_lock, contextlib.suppress(sqlite3.ProgrammingError):
            self._connection.close()

    def __enter__(self) -> ControlDatabase:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def __del__(self) -> None:
        with contextlib.suppress(Exception):
            self.close()

    @contextmanager
    def bounded_transactions(self, deadline: float) -> Iterator[None]:
        """Deny contended control acquisition for a time-limited release."""
        token = self._transaction_deadline.set(deadline)
        try:
            yield
        finally:
            self._transaction_deadline.reset(token)

    @contextmanager
    def transaction(self, *, write: bool) -> Iterator[sqlite3.Connection]:
        deadline = self._transaction_deadline.get()
        operation = acquisition_deadline()
        if operation is not None:
            deadline = operation if deadline is None else min(deadline, operation)
        if deadline is not None and monotonic() >= deadline:
            raise TimeoutError("control transaction exceeded the release deadline")
        if not self._thread_lock.acquire(blocking=deadline is None):
            raise BlockingIOError("control transaction is busy")
        try:
            with locked_file(self._lock_path, exclusive=write, private=True, blocking=deadline is None):
                if deadline is not None:
                    self._connection.execute("PRAGMA busy_timeout = 0")
                    self._connection.set_progress_handler(lambda: int(monotonic() >= deadline), 1000)
                try:
                    self._connection.execute("BEGIN IMMEDIATE" if write else "BEGIN DEFERRED")
                    yield self._connection
                    self._connection.execute("COMMIT")
                except BaseException:
                    if deadline is not None:
                        self._connection.set_progress_handler(None, 0)
                    if self._connection.in_transaction:
                        self._connection.execute("ROLLBACK")
                    raise
                finally:
                    if deadline is not None:
                        self._connection.set_progress_handler(None, 0)
                        self._connection.execute(f"PRAGMA busy_timeout = {_BUSY_TIMEOUT_MS}")
        finally:
            self._thread_lock.release()

    # --- reading -------------------------------------------------------

    def read_control_state(self) -> InstallationControlState | None:
        with self.transaction(write=False) as connection:
            row = connection.execute(
                "SELECT state_json FROM installation_control WHERE id = 1"
            ).fetchone()
        return None if row is None else _decode(InstallationControlState, row["state_json"])

    def list_trust_entries(self) -> Sequence[TrustRegistryEntry]:
        with self.transaction(write=False) as connection:
            rows = connection.execute(
                "SELECT entry_json FROM trust_registry ORDER BY key_id"
            ).fetchall()
        return [_decode(TrustRegistryEntry, row["entry_json"]) for row in rows]

    def read_publication_state(
        self, repository_id: str
    ) -> RuntimePublicationState | None:
        with self.transaction(write=False) as connection:
            row = connection.execute(
                "SELECT state_json FROM publication_states WHERE repository_id = ?",
                (repository_id,),
            ).fetchone()
        return None if row is None else _decode(RuntimePublicationState, row["state_json"])

    def read_pending_intent(self, repository_id: str) -> RuntimePublicationIntent | None:
        with self.transaction(write=False) as connection:
            row = connection.execute(
                "SELECT intent_json FROM publication_intents WHERE repository_id = ?",
                (repository_id,),
            ).fetchone()
        if row is None:
            return None
        intent = _decode(RuntimePublicationIntent, row["intent_json"])
        return intent if intent.phase == "prepared" else None

    def read_generation_change(self, repository_id: str) -> InstallationGenerationChangeIntent | None:
        with self.transaction(write=False) as connection:
            return self._read_generation_change(connection, repository_id)

    def _read_generation_change(
        self, connection: sqlite3.Connection, repository_id: str,
    ) -> InstallationGenerationChangeIntent | None:
        if _control_schema_version(connection) == CONTROL_SCHEMA_VERSION:
            return None
        row = connection.execute(
            "SELECT change.intent_json, journal.entry_json FROM generation_change_intents change"
            " LEFT JOIN control_journal journal ON journal.revision = change.journal_revision"
            " WHERE change.repository_id = ?",
            (repository_id,),
        ).fetchone()
        if row is None:
            return None
        intent = _decode(InstallationGenerationChangeIntent, row["intent_json"])
        entry = _decode(InstallationControlJournalEntry, row["entry_json"])
        if (
            intent.old_publication.repository_id != repository_id
            or entry.operation != f"generation_change_{intent.phase}"
            or entry.after_digest != intent.binding_digest()
            or entry.entry_digest != _entry_digest(entry)
            or self._journal_verifier is None
            or not self._journal_verifier(
                entry.signer_key_id, RUNTIME_CONTROL_JOURNAL_SIGNATURE_PURPOSE, entry.entry_digest, entry.signature,
            )
        ):
            raise ControlJournalChainError("generation change does not match its signed control journal entry")
        return intent

    def read_journal(self) -> Sequence[InstallationControlJournalEntry]:
        with self.transaction(write=False) as connection:
            rows = connection.execute(
                "SELECT entry_json FROM control_journal ORDER BY revision"
            ).fetchall()
        return [_decode(InstallationControlJournalEntry, row["entry_json"]) for row in rows]

    def read_recovery_registration(self) -> InstallationControlJournalEntry | None:
        """Read the singleton authenticated installation recovery registration."""
        with self.transaction(write=False) as connection:
            rows = connection.execute(
                "SELECT revision, CASE WHEN length(CAST(entry_json AS BLOB)) <= 8192 THEN entry_json END AS entry_json"
                " FROM control_journal WHERE json_extract(entry_json, '$.operation') = 'mode_recovery_registered' LIMIT 2"
            ).fetchall()
        if len(rows) > 1:
            raise ControlJournalChainError("installation recovery has conflicting registrations")
        return self._authenticated_entry(rows[0], rows[0]["revision"]) if rows else None

    def read_latest_replacement_activation(self) -> InstallationControlJournalEntry | None:
        """Locate the authenticated activation for the latest replacement generation."""
        with self.transaction(write=False) as connection:
            row = connection.execute(
                "SELECT revision, CASE WHEN length(CAST(entry_json AS BLOB)) <= 8192 THEN entry_json END AS entry_json"
                " FROM control_journal WHERE json_extract(entry_json, '$.operation') = 'replacement_activated'"
                " ORDER BY revision DESC LIMIT 1"
            ).fetchone()
        if row is None:
            return None
        activation = self._authenticated_entry(row, row["revision"])
        if activation.operation != "replacement_activated":
            raise ControlJournalChainError("replacement activation journal operation differs from its index")
        return activation

    def require_ordinary_publication_suffix(
        self, *, prior_ordinal: int, prior_tip: str, prior_publication_digest: str,
        current_position: tuple[int, str], current_publication_digest: str,
        journal_verifier: JournalVerifier | None = None,
    ) -> None:
        """Prove a complete signed suffix of closed, authority-preserving publications."""
        entries = self.read_authenticated_journal_suffix(
            prior_ordinal=prior_ordinal, prior_tip=prior_tip, current_position=current_position,
            journal_verifier=journal_verifier, require_same_signer=True,
        )
        publication = prior_publication_digest
        prepared = None
        for entry in entries:
            if entry.before_digest != publication:
                raise ControlJournalChainError("ordinary publication suffix breaks its authenticated lineage")
            if prepared is None and entry.operation == "ordinary_publication_prepared" and entry.after_digest not in (None, publication):
                prepared = entry.after_digest
            elif prepared is not None and entry.after_digest == prepared and entry.operation in (
                "ordinary_publication_committed", "ordinary_publication_aborted",
            ):
                if entry.operation == "ordinary_publication_committed":
                    publication = prepared
                prepared = None
            else:
                raise ControlJournalChainError("ordinary publication suffix contains an unclassified or incomplete operation")
        if prepared is not None or publication != current_publication_digest:
            raise ControlJournalChainError("ordinary publication suffix does not settle at the exact current publication")

    def ordinary_publication_budget(self, *, next_revision: int) -> OrdinaryPublicationBudget:
        """Read local write headroom under the caller's publication fence."""
        with self.transaction(write=False) as connection:
            row = connection.execute(
                "SELECT revision, CASE WHEN length(CAST(entry_json AS BLOB)) <= 8192 THEN entry_json END AS entry_json"
                " FROM control_journal WHERE json_extract(entry_json, '$.operation') = 'mode_recovery_activated'"
                " ORDER BY revision DESC LIMIT 1",
            ).fetchone()
        if row is None:
            raise ControlJournalChainError("ordinary publication requires sealed active mode")
        active = self._authenticated_entry(row, row["revision"])
        used = next_revision - active.revision - 1
        if not 0 <= used <= _MAX_ORDINARY_SUFFIX_ENTRIES:
            raise ControlJournalChainError("ordinary publication budget has an invalid journal position")
        # Prepare and its committed or aborted terminal entry both need room.
        return OrdinaryPublicationBudget(
            journal_entries_used=used,
            journal_entry_limit=_MAX_ORDINARY_SUFFIX_ENTRIES,
            publication_attempts_remaining=(_MAX_ORDINARY_SUFFIX_ENTRIES - used) // 2,
        )

    def require_ordinary_publication_room(self, *, next_revision: int) -> None:
        """Keep the active-mode suffix within the verifier's maintenance budget."""
        if self.ordinary_publication_budget(next_revision=next_revision).publication_attempts_remaining == 0:
            raise ControlJournalChainError("ordinary publication proof budget is full; enter read-only maintenance")

    def read_authenticated_journal_suffix(
        self, *, prior_ordinal: int, prior_tip: str, current_position: tuple[int, str],
        journal_verifier: JournalVerifier | None = None, require_same_signer: bool = False,
    ) -> tuple[InstallationControlJournalEntry, ...]:
        """Read a bounded authenticated continuation from an independently held anchor through the exact tip."""
        next_revision, tip = current_position
        length = next_revision - prior_ordinal - 1
        if prior_ordinal < 1 or length < 0 or length > _MAX_ORDINARY_SUFFIX_ENTRIES:
            raise ControlJournalChainError("ordinary publication suffix is outside its bound")
        with self.transaction(write=False) as connection:
            rows = connection.execute(
                "SELECT revision, CASE WHEN length(CAST(entry_json AS BLOB)) <= 8192 THEN entry_json END AS entry_json"
                " FROM control_journal WHERE revision >= ? ORDER BY revision LIMIT ?",
                (prior_ordinal, length + 2),
            ).fetchall()
        if len(rows) != length + 1:
            raise ControlJournalChainError("ordinary publication suffix does not cover the exact journal tip")
        prior = self._authenticated_entry(rows[0], prior_ordinal, journal_verifier=journal_verifier)
        signer_key_id = prior.signer_key_id
        if prior.entry_digest != prior_tip:
            raise ControlJournalChainError("ordinary publication suffix lacks its retained journal anchor")
        entries = []
        for revision, row in enumerate(rows[1:], start=prior_ordinal + 1):
            entry = self._authenticated_entry(row, revision, journal_verifier=journal_verifier)
            if entry.prior_digest != prior.entry_digest or (require_same_signer and entry.signer_key_id != signer_key_id):
                raise ControlJournalChainError("ordinary publication suffix breaks its authenticated lineage")
            entries.append(entry)
            prior = entry
        if prior.entry_digest != tip:
            raise ControlJournalChainError("ordinary publication suffix differs from its expected journal tip")
        return tuple(entries)

    def _authenticated_entry(
        self, row: sqlite3.Row, revision: int, *, journal_verifier: JournalVerifier | None = None,
    ) -> InstallationControlJournalEntry:
        if row["revision"] != revision or row["entry_json"] is None:
            raise ControlJournalChainError("ordinary publication journal row has an invalid revision or size")
        try:
            entry = _decode(InstallationControlJournalEntry, row["entry_json"])
        except ControlStateError as exc:
            raise ControlJournalChainError("ordinary publication journal record is malformed") from exc
        verify = self._journal_verifier if journal_verifier is None else journal_verifier
        if entry.revision != revision or entry.entry_digest != _entry_digest(entry) or verify is None or not verify(
            entry.signer_key_id, RUNTIME_CONTROL_JOURNAL_SIGNATURE_PURPOSE, entry.entry_digest, entry.signature,
        ):
            raise ControlJournalChainError("ordinary publication journal signature or identity is invalid")
        return entry

    def read_ordinary_prepare(self, intent: RuntimePublicationIntent) -> InstallationControlJournalEntry | None:
        with self.transaction(write=False) as connection:
            return self._ordinary_prepare_unlocked(connection, intent)

    def _ordinary_prepare_unlocked(
        self, connection: sqlite3.Connection, intent: RuntimePublicationIntent,
    ) -> InstallationControlJournalEntry | None:
        row = connection.execute(
            "SELECT revision, CASE WHEN length(CAST(entry_json AS BLOB)) <= 8192 THEN entry_json END AS entry_json"
            " FROM control_journal ORDER BY revision DESC LIMIT 1"
        ).fetchone()
        if row is None:
            return None
        entry = self._authenticated_entry(row, row["revision"])
        if entry.operation != "ordinary_publication_prepared":
            return None
        if (entry.before_digest, entry.after_digest) != (
            intent.expected_old_discriminator, intent.candidate_state.payload_digest(),
        ):
            raise ControlJournalChainError("ordinary publication intent differs from its authenticated prepare")
        return entry

    def read_managed_spool_binding(self) -> InstalledManagedSpoolBinding | None:
        with self.transaction(write=False) as connection:
            catalog = connection.execute(
                "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'managed_spool_binding'",
            ).fetchone()
            row = None
            if catalog is not None:
                row = connection.execute(
                    "SELECT binding.binding_json, journal.entry_json FROM managed_spool_binding binding"
                    " LEFT JOIN control_journal journal ON journal.revision = binding.journal_revision"
                    " WHERE binding.id = 1",
                ).fetchone()
            if row is None:
                recorded = connection.execute(
                    "SELECT 1 FROM control_journal WHERE json_extract(entry_json, '$.operation') "
                    "= 'managed_spool_registered' LIMIT 1",
                ).fetchone()
                if recorded is not None:
                    raise ControlJournalChainError("registered managed spool binding is missing")
                return None
        binding = _decode(InstalledManagedSpoolBinding, row["binding_json"])
        if row["entry_json"] is None:
            raise ControlJournalChainError("registered managed spool journal entry is missing")
        entry = _decode(InstallationControlJournalEntry, row["entry_json"])
        if (
            entry.operation != "managed_spool_registered"
            or entry.after_digest != binding.digest()
            or entry.entry_digest != _entry_digest(entry)
            or self._journal_verifier is None
            or not self._journal_verifier(
                entry.signer_key_id, RUNTIME_CONTROL_JOURNAL_SIGNATURE_PURPOSE, entry.entry_digest, entry.signature,
            )
        ):
            raise ControlJournalChainError("managed spool binding does not match signed control authority")
        return binding

    def validate_journal(self) -> None:
        """Fail closed on a broken chain, unknown records or bad signatures."""
        entries = self.read_journal()
        prior_digest = empty_chain_commitment()
        for expected_revision, entry in enumerate(entries, start=1):
            if entry.revision != expected_revision:
                raise ControlJournalChainError(
                    f"control journal revision gap: expected {expected_revision},"
                    f" got {entry.revision}"
                )
            if entry.prior_digest != prior_digest:
                raise ControlJournalChainError(
                    f"control journal chain break at revision {entry.revision}"
                )
            if entry.entry_digest != _entry_digest(entry):
                raise ControlJournalChainError(
                    f"control journal entry digest mismatch at revision {entry.revision}"
                )
            if self._journal_verifier is not None and not self._journal_verifier(
                entry.signer_key_id,
                RUNTIME_CONTROL_JOURNAL_SIGNATURE_PURPOSE,
                entry.entry_digest,
                entry.signature,
            ):
                raise ControlJournalChainError(
                    f"control journal signature is invalid at revision {entry.revision}"
                )
            prior_digest = entry.entry_digest

    # --- writing -------------------------------------------------------

    def next_journal_position(self) -> tuple[int, str]:
        """Return the next journal revision and the current chain digest."""
        with self.transaction(write=False) as connection:
            row = connection.execute(
                "SELECT entry_json FROM control_journal ORDER BY revision DESC LIMIT 1"
            ).fetchone()
        if row is None:
            return 1, empty_chain_commitment()
        latest = _decode(InstallationControlJournalEntry, row["entry_json"])
        return latest.revision + 1, latest.entry_digest

    def initialize_installation(
        self,
        state: InstallationControlState,
        trust_entry: TrustRegistryEntry,
        intent: RuntimePublicationIntent,
        journal_entry: InstallationControlJournalEntry,
    ) -> None:
        """Create registry, state and prepared intent in one control transaction."""
        with self.transaction(write=True) as connection:
            if _read_control_state_unlocked(connection) is not None:
                raise ControlStateError("installation control state already exists")
            _append_journal_unlocked(connection, journal_entry)
            connection.execute(
                "INSERT INTO trust_registry (key_id, entry_json) VALUES (?, ?)",
                (trust_entry.key_id, trust_entry.model_dump_json()),
            )
            connection.execute(
                "INSERT INTO installation_control (id, state_json) VALUES (1, ?)",
                (state.model_dump_json(),),
            )
            connection.execute(
                "INSERT INTO publication_intents (repository_id, intent_json) VALUES (?, ?)",
                (intent.repository_id, intent.model_dump_json()),
            )

    def install_trust_entry(self, entry: TrustRegistryEntry) -> None:
        with self.transaction(write=True) as connection:
            connection.execute(
                "INSERT INTO trust_registry (key_id, entry_json) VALUES (?, ?)"
                " ON CONFLICT(key_id) DO UPDATE SET entry_json = excluded.entry_json",
                (entry.key_id, entry.model_dump_json()),
            )

    def write_control_state(
        self,
        next_state: InstallationControlState,
        journal_entry: InstallationControlJournalEntry,
    ) -> None:
        with self.transaction(write=True) as connection:
            current = _read_control_state_unlocked(connection)
            if current is not None and next_state.control_revision != current.control_revision + 1:
                raise ControlStateError(
                    "control revision must increase by exactly one: "
                    f"current {current.control_revision}, proposed {next_state.control_revision}"
                )
            if current is not None and next_state.installation_id != current.installation_id:
                raise ControlStateError("installation identity cannot change")
            _append_journal_unlocked(connection, journal_entry)
            connection.execute(
                "INSERT INTO installation_control (id, state_json) VALUES (1, ?)"
                " ON CONFLICT(id) DO UPDATE SET state_json = excluded.state_json",
                (next_state.model_dump_json(),),
            )

    def register_managed_spool(
        self, binding: InstalledManagedSpoolBinding, journal_entry: InstallationControlJournalEntry,
        *, initializing: bool = False,
    ) -> None:
        """Commit the spool identity atomically with its signed journal anchor."""
        if journal_entry.operation != "managed_spool_registered" or journal_entry.after_digest != binding.digest():
            raise ControlStateError("journal entry does not bind the managed spool")
        with self.transaction(write=True) as connection:
            state = _read_control_state_unlocked(connection)
            if state is None or state.installation_id != binding.installation_id:
                raise ControlStateError("managed spool registration requires the exact installation")
            if state.mode != "read_only":
                row = connection.execute(
                    "SELECT state_json FROM publication_states WHERE repository_id = ?", (binding.repository_id,),
                ).fetchone()
                if (
                    state.mode != "active" or not initializing or row is None
                    or RuntimePublicationState.model_validate_json(row[0]).vector.partition_ordinal != 0
                ):
                    raise ControlStateError("managed spool registration requires read-only mode or an unpublished root")
            connection.execute(_MANAGED_SPOOL_BINDING_CATALOG)
            _append_journal_unlocked(connection, journal_entry)
            connection.execute(
                "INSERT INTO managed_spool_binding VALUES (1, ?, ?)",
                (journal_entry.revision, binding.model_dump_json()),
            )
            next_state = state.model_copy(update={"control_revision": state.control_revision + 1})
            connection.execute(
                "UPDATE installation_control SET state_json = ? WHERE id = 1",
                (next_state.model_dump_json(),),
            )

    def write_publication_state(
        self,
        repository_id: str,
        state: RuntimePublicationState,
        journal_entry: InstallationControlJournalEntry,
    ) -> None:
        with self.transaction(write=True) as connection:
            _append_journal_unlocked(connection, journal_entry)
            connection.execute(
                "INSERT INTO publication_states (repository_id, state_json) VALUES (?, ?)"
                " ON CONFLICT(repository_id) DO UPDATE SET state_json = excluded.state_json",
                (repository_id, state.model_dump_json()),
            )

    def write_finalized_publication(
        self,
        repository_id: str,
        state: RuntimePublicationState,
        next_control: InstallationControlState,
        journal_entry: InstallationControlJournalEntry,
    ) -> None:
        """Finalize a tuple and advance control state in one transaction.

        Used when the finalized tuple carried pending eligibility-epoch
        increments: the base epoch advance and the pending decrement commit
        atomically with the tuple, so the Tier A equality between the
        finalized tuple and control state can never diverge at rest.
        """
        with self.transaction(write=True) as connection:
            current = _read_control_state_unlocked(connection)
            if current is None:
                raise ControlStateError("installation control state is absent")
            if next_control.installation_id != current.installation_id:
                raise ControlStateError("installation identity cannot change")
            if next_control.control_revision != current.control_revision + 1:
                raise ControlStateError(
                    "control revision must increase by exactly one: "
                    f"current {current.control_revision}, proposed {next_control.control_revision}"
                )
            consumed = state.eligibility_epoch - current.eligibility_epoch
            if consumed < 0 or consumed > current.pending_epoch_increments:
                raise ControlStateError(
                    "finalized tuple epoch does not ride the pending increments"
                )
            if (
                next_control.eligibility_epoch != state.eligibility_epoch
                or next_control.pending_epoch_increments
                != current.pending_epoch_increments - consumed
            ):
                raise ControlStateError(
                    "finalized tuple epoch advance is inconsistent with control state"
                )
            _append_journal_unlocked(connection, journal_entry)
            connection.execute(
                "INSERT INTO publication_states (repository_id, state_json) VALUES (?, ?)"
                " ON CONFLICT(repository_id) DO UPDATE SET state_json = excluded.state_json",
                (repository_id, state.model_dump_json()),
            )
            connection.execute(
                "INSERT INTO installation_control (id, state_json) VALUES (1, ?)"
                " ON CONFLICT(id) DO UPDATE SET state_json = excluded.state_json",
                (next_control.model_dump_json(),),
            )

    def write_intent(
        self,
        intent: RuntimePublicationIntent,
        journal_entry: InstallationControlJournalEntry,
    ) -> None:
        with self.transaction(write=True) as connection:
            existing = connection.execute(
                "SELECT intent_json FROM publication_intents WHERE repository_id = ?",
                (intent.repository_id,),
            ).fetchone()
            if existing is not None:
                existing_intent = _decode(RuntimePublicationIntent, existing["intent_json"])
                if (
                    existing_intent.phase == "prepared"
                    and intent.phase == "prepared"
                    and existing_intent.intent_id != intent.intent_id
                ):
                    raise ControlStateError(
                        "a prepared publication intent already exists for this repository"
                    )
            generation_change = self._read_generation_change(connection, intent.repository_id)
            if generation_change is not None and generation_change.phase == "prepared":
                raise ControlStateError("generation change must be resolved before ordinary publication")
            _append_journal_unlocked(connection, journal_entry)
            connection.execute(
                "INSERT INTO publication_intents (repository_id, intent_json) VALUES (?, ?)"
                " ON CONFLICT(repository_id) DO UPDATE SET intent_json = excluded.intent_json",
                (intent.repository_id, intent.model_dump_json()),
            )

    def finish_ordinary_publication(
        self, intent: RuntimePublicationIntent, entry: InstallationControlJournalEntry, *, committed: bool,
    ) -> None:
        """Commit the classified terminal edge, intent, and tuple in one control transaction."""
        repository = intent.repository_id
        phase = "finalized" if committed else "aborted"
        candidate = intent.candidate_state
        with self.transaction(write=True) as connection:
            prepare = self._ordinary_prepare_unlocked(connection, intent)
            state = _read_control_state_unlocked(connection)
            row = connection.execute(
                "SELECT state_json FROM publication_states WHERE repository_id = ?", (repository,),
            ).fetchone()
            pending = connection.execute(
                "SELECT intent_json FROM publication_intents WHERE repository_id = ?", (repository,),
            ).fetchone()
            if (
                prepare is None or state is None or state.quarantined_reason is not None or row is None
                or pending is None or _decode(RuntimePublicationIntent, pending["intent_json"]) != intent
                or state.eligibility_epoch != candidate.eligibility_epoch or state.pending_epoch_increments
                or entry.operation != ("ordinary_publication_committed" if committed else "ordinary_publication_aborted")
                or (entry.before_digest, entry.after_digest) != (prepare.before_digest, prepare.after_digest)
            ):
                raise ControlStateError("ordinary publication terminal does not match the exact prepared effect")
            prior = _decode(RuntimePublicationState, row["state_json"])
            if (
                prior.payload_digest() != prepare.before_digest
                or not candidate.is_ordinary_successor_of(prior)
            ):
                raise ControlStateError("ordinary publication cannot change authority or skip a partition ordinal")
            _append_journal_unlocked(connection, entry)
            if committed:
                connection.execute(
                    "UPDATE publication_states SET state_json = ? WHERE repository_id = ?",
                    (candidate.model_dump_json(), repository),
                )
            connection.execute(
                "UPDATE publication_intents SET intent_json = ? WHERE repository_id = ?",
                (intent.model_copy(update={"phase": phase}).model_dump_json(), repository),
            )

    def write_generation_change(
        self,
        intent: InstallationGenerationChangeIntent,
        journal_entry: InstallationControlJournalEntry,
    ) -> None:
        """Update the intent, signed control journal and selected tuple atomically."""
        repository_id = intent.old_publication.repository_id
        with self.transaction(write=True) as connection:
            current = _read_control_state_unlocked(connection)
            row = connection.execute(
                "SELECT state_json FROM publication_states WHERE repository_id = ?", (repository_id,),
            ).fetchone()
            ordinary = connection.execute(
                "SELECT intent_json FROM publication_intents WHERE repository_id = ?", (repository_id,),
            ).fetchone()
            if (
                current is None or current.mode != "read_only" or current.quarantined_reason is not None
                or current.installation_id != intent.old_publication.installation_id
                or current.eligibility_epoch != intent.old_publication.eligibility_epoch
                or row is None or _decode(RuntimePublicationState, row["state_json"]) != intent.old_publication
                or (ordinary is not None and _decode(RuntimePublicationIntent, ordinary["intent_json"]).phase == "prepared")
                or journal_entry.operation != f"generation_change_{intent.phase}"
                or journal_entry.after_digest != intent.binding_digest()
            ):
                raise ControlStateError("generation change no longer matches current publication authority")
            previous = self._read_generation_change(connection, repository_id)
            prepared = intent.model_copy(update={"phase": "prepared"})
            if intent.phase == "prepared":
                if (
                    current.control_revision != intent.expected_control_revision
                    or (previous is not None and previous.phase == "prepared")
                    or journal_entry.before_digest != intent.old_publication.payload_digest()
                ):
                    raise ControlStateError("generation change preparation does not match the reviewed control revision")
            elif (
                current.control_revision != intent.expected_control_revision + 1 or previous != prepared
                or journal_entry.before_digest != prepared.binding_digest()
            ):
                raise ControlStateError("generation change terminal record does not match the prepared intent")
            if _control_schema_version(connection) == CONTROL_SCHEMA_VERSION:
                connection.execute(_GENERATION_CHANGE_CATALOG)
                connection.execute(
                    "UPDATE control_schema SET value = ? WHERE key = 'schema_version'",
                    (str(_GENERATION_CHANGE_SCHEMA_VERSION),),
                )
            _append_journal_unlocked(connection, journal_entry)
            connection.execute(
                "INSERT INTO generation_change_intents (repository_id, journal_revision, intent_json) VALUES (?, ?, ?)"
                " ON CONFLICT(repository_id) DO UPDATE SET journal_revision = excluded.journal_revision,"
                " intent_json = excluded.intent_json",
                (repository_id, journal_entry.revision, intent.model_dump_json()),
            )
            if intent.phase == "finalized":
                connection.execute(
                    "UPDATE publication_states SET state_json = ? WHERE repository_id = ?",
                    (intent.candidate_publication.model_dump_json(), repository_id),
                )
            next_state = current.model_copy(update={
                "control_revision": current.control_revision + 1,
                "quarantined_reason": (
                    "generation change does not match either verified selector" if intent.phase == "quarantined" else None
                ),
            })
            connection.execute("UPDATE installation_control SET state_json = ? WHERE id = 1", (next_state.model_dump_json(),))

    def _initialize_schema(self) -> None:
        with self.transaction(write=True) as connection:
            catalog_row = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'control_schema'"
            ).fetchone()
            if catalog_row is not None:
                _control_schema_version(connection)
                connection.execute(_RECOVERY_REGISTRATION_INDEX)
                connection.execute(_MODE_ACTIVATION_INDEX)
                connection.execute(_REPLACEMENT_ACTIVATION_INDEX)
                return
            for statement in _SCHEMA_STATEMENTS:
                connection.execute(statement)
            connection.execute(
                "INSERT INTO control_schema (key, value) VALUES ('schema_version', ?)",
                (str(CONTROL_SCHEMA_VERSION),),
            )


def _control_schema_version(connection: sqlite3.Connection) -> int:
    row = connection.execute("SELECT value FROM control_schema WHERE key = 'schema_version'").fetchone()
    if row is None or str(row["value"]) not in (str(CONTROL_SCHEMA_VERSION), str(_GENERATION_CHANGE_SCHEMA_VERSION)):
        raise ControlStateError("unsupported or missing control schema version")
    version = int(row["value"])
    has_generation_catalog = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'generation_change_intents'",
    ).fetchone() is not None
    if has_generation_catalog != (version == _GENERATION_CHANGE_SCHEMA_VERSION):
        raise ControlStateError("generation change catalog does not match the declared control schema")
    return version


def _read_control_state_unlocked(
    connection: sqlite3.Connection,
) -> InstallationControlState | None:
    row = connection.execute(
        "SELECT state_json FROM installation_control WHERE id = 1"
    ).fetchone()
    return None if row is None else _decode(InstallationControlState, row["state_json"])


def _append_journal_unlocked(
    connection: sqlite3.Connection,
    entry: InstallationControlJournalEntry,
) -> None:
    row = connection.execute(
        "SELECT entry_json FROM control_journal ORDER BY revision DESC LIMIT 1"
    ).fetchone()
    expected_revision = 1
    prior_digest = empty_chain_commitment()
    if row is not None:
        latest = _decode(InstallationControlJournalEntry, row["entry_json"])
        expected_revision = latest.revision + 1
        prior_digest = latest.entry_digest
    if entry.revision != expected_revision or entry.prior_digest != prior_digest:
        raise ControlJournalChainError(
            "journal entry does not extend the chain: "
            f"expected revision {expected_revision}, got {entry.revision}"
        )
    if entry.entry_digest != _entry_digest(entry):
        raise ControlJournalChainError("journal entry digest does not match its payload")
    connection.execute(
        "INSERT INTO control_journal (revision, entry_json) VALUES (?, ?)",
        (entry.revision, entry.model_dump_json()),
    )


def _entry_digest(entry: InstallationControlJournalEntry) -> str:
    return canonical_json_digest(entry.unsigned_payload())


def _decode(model_cls: type[_ControlModel], payload: str) -> _ControlModel:
    try:
        return model_cls.model_validate_json(payload)
    except ValidationError as exc:
        raise ControlStateError(f"control record fails closed validation: {exc}") from exc


__all__ = [
    "CONTROL_SCHEMA_VERSION",
    "ControlDatabase",
    "ControlJournalChainError",
    "ControlStateError",
    "JournalVerifier",
    "OrdinaryPublicationBudget",
]
