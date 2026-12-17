"""Transactional synthetic-patient event store for a caller-controlled policy.

Not connected to the application or network. Callers must provide an encrypted
database, enrollment/consent/capability checks, and a transactional projector.
Device key storage, restore/epoch policy, and sync transport are not provided.
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Callable
from contextlib import contextmanager
from copy import deepcopy
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .causal_patient_event import STREAM, public_device_id, sign_event, verify_event
from .crypto import decrypt_json, encrypt_json

Policy = Callable[[dict[str, Any]], bool]
Project = Callable[[Any, dict[str, Any]], None]

_DDL = (
    """CREATE TABLE IF NOT EXISTS causal_patient_events (
        event_id TEXT PRIMARY KEY, resource_id TEXT NOT NULL, device_id TEXT NOT NULL,
        device_epoch TEXT NOT NULL, stream TEXT NOT NULL, sequence INTEGER NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('pending', 'accepted', 'quarantined')),
        payload BLOB NOT NULL,
        UNIQUE(device_id, device_epoch, stream, sequence))""",
    """CREATE TABLE IF NOT EXISTS causal_patient_parents (
        event_id TEXT NOT NULL REFERENCES causal_patient_events(event_id),
        parent_id TEXT NOT NULL, PRIMARY KEY(event_id, parent_id))""",
    "CREATE INDEX IF NOT EXISTS causal_patient_parent_idx ON causal_patient_parents(parent_id)",
    """CREATE TABLE IF NOT EXISTS causal_patient_outbox (
        event_id TEXT PRIMARY KEY REFERENCES causal_patient_events(event_id))""",
    """CREATE TABLE IF NOT EXISTS causal_patient_quarantine (
        event_id TEXT NOT NULL, digest TEXT NOT NULL, reason TEXT NOT NULL,
        PRIMARY KEY(event_id, digest, reason))""",
    """CREATE TABLE IF NOT EXISTS causal_patient_halted_streams (
        device_id TEXT NOT NULL, device_epoch TEXT NOT NULL, stream TEXT NOT NULL,
        reason TEXT NOT NULL, PRIMARY KEY(device_id, device_epoch, stream))""",
)


def _transaction_required(connection: Any) -> None:
    if not connection.in_transaction:
        raise RuntimeError("an active write transaction is required")


@contextmanager
def _savepoint(connection: Any):
    name = "causal_" + uuid.uuid4().hex
    connection.execute(f"SAVEPOINT {name}")
    try:
        yield
    except BaseException:
        connection.execute(f"ROLLBACK TO {name}")
        connection.execute(f"RELEASE {name}")
        raise
    else:
        connection.execute(f"RELEASE {name}")


def ensure_schema(connection: Any) -> None:
    _transaction_required(connection)
    for statement in _DDL:
        connection.execute(statement)


def _aad(event_id: str) -> bytes:
    return f"causal_patient_event:{event_id}".encode("ascii")


def event_envelope(connection: Any, key: bytes, event_id: str) -> dict[str, Any]:
    """Load and verify one stored accepted event without exposing decrypted storage."""
    _transaction_required(connection)
    row = connection.execute(
        "SELECT payload FROM causal_patient_events WHERE event_id = ?", (event_id,)
    ).fetchone()
    if row is None:
        raise KeyError(event_id)
    envelope = decrypt_json(key, row[0], _aad(event_id))
    verify_event(envelope)
    return envelope


def resource_heads(connection: Any, resource_id: str) -> list[str]:
    """Return accepted leaf event IDs; unresolved parents remain outside the set."""
    _transaction_required(connection)
    return [
        row[0] for row in connection.execute(
            """SELECT e.event_id FROM causal_patient_events e
               WHERE e.resource_id = ? AND e.state = 'accepted'
                 AND NOT EXISTS (
                   SELECT 1 FROM causal_patient_parents p
                   JOIN causal_patient_events child ON child.event_id = p.event_id
                   WHERE p.parent_id = e.event_id AND child.state = 'accepted'
                 )
               ORDER BY e.event_id""",
            (resource_id,),
        )
    ]


def _quarantine(connection: Any, event_id: str, canonical: bytes, reason: str) -> None:
    connection.execute(
        "INSERT OR IGNORE INTO causal_patient_quarantine(event_id, digest, reason) VALUES (?, ?, ?)",
        (event_id, hashlib.sha256(canonical).hexdigest(), reason),
    )


def _cycle(connection: Any, event_id: str) -> bool:
    return connection.execute(
        """WITH RECURSIVE ancestors(id) AS (
            SELECT parent_id FROM causal_patient_parents WHERE event_id = ?
            UNION
            SELECT p.parent_id FROM causal_patient_parents p JOIN ancestors a ON p.event_id = a.id
        ) SELECT 1 FROM ancestors WHERE id = ? LIMIT 1""",
        (event_id, event_id),
    ).fetchone() is not None


def _halt_stream(connection: Any, key: bytes, event: dict[str, Any], reason: str) -> None:
    scope = (event["device_id"], event["device_epoch"], event["stream"])
    connection.execute(
        "INSERT OR IGNORE INTO causal_patient_halted_streams"
        "(device_id, device_epoch, stream, reason) VALUES (?, ?, ?, ?)",
        (*scope, reason),
    )
    pending = connection.execute(
        "SELECT event_id, payload FROM causal_patient_events WHERE "
        "device_id = ? AND device_epoch = ? AND stream = ? AND state = 'pending'",
        scope,
    ).fetchall()
    for event_id, payload in pending:
        envelope = decrypt_json(key, payload, _aad(event_id))
        canonical = verify_event(envelope)
        _quarantine(connection, event_id, canonical, "halted_stream")
    connection.execute(
        "UPDATE causal_patient_events SET state = 'quarantined' WHERE "
        "device_id = ? AND device_epoch = ? AND stream = ? AND state = 'pending'",
        scope,
    )


def _drain(connection: Any, key: bytes, authorize: Policy, project: Project) -> None:
    while True:
        progressed = False
        rows = connection.execute(
            "SELECT event_id, resource_id, device_id, device_epoch, stream, sequence, payload "
            "FROM causal_patient_events "
            "WHERE state = 'pending' ORDER BY rowid"
        ).fetchall()
        for event_id, resource_id, device_id, device_epoch, stream, sequence, payload in rows:
            envelope = decrypt_json(key, payload, _aad(event_id))
            canonical = verify_event(envelope)
            event = envelope["event"]
            parents = connection.execute(
                """SELECT p.parent_id, e.resource_id, e.state
                   FROM causal_patient_parents p
                   LEFT JOIN causal_patient_events e ON e.event_id = p.parent_id
                   WHERE p.event_id = ?""",
                (event_id,),
            ).fetchall()
            if (
                event["event_id"] != event_id
                or event["resource_id"] != resource_id
                or event["device_id"] != device_id
                or event["device_epoch"] != device_epoch
                or event["stream"] != stream
                or event["device_sequence"] != sequence
                or event["parents"] != sorted(parent_id for parent_id, _, _ in parents)
            ):
                connection.execute(
                    "UPDATE causal_patient_events SET state = 'quarantined' WHERE event_id = ?",
                    (event_id,),
                )
                _quarantine(connection, event_id, canonical, "event_index_mismatch")
                progressed = True
                continue
            if any(state == "quarantined" or (parent_resource is not None and parent_resource != resource_id)
                   for _, parent_resource, state in parents):
                connection.execute(
                    "UPDATE causal_patient_events SET state = 'quarantined' WHERE event_id = ?",
                    (event_id,),
                )
                _quarantine(connection, event_id, canonical, "invalid_parent")
                progressed = True
                continue
            if any(state != "accepted" for _, _, state in parents):
                continue
            backwards = connection.execute(
                """WITH RECURSIVE ancestors(id) AS (
                    SELECT parent_id FROM causal_patient_parents WHERE event_id = ?
                    UNION
                    SELECT p.parent_id FROM causal_patient_parents p
                    JOIN ancestors a ON p.event_id = a.id
                )
                SELECT 1 FROM causal_patient_events e JOIN ancestors a ON e.event_id = a.id
                WHERE e.device_id = ? AND e.device_epoch = ? AND e.stream = ?
                  AND e.sequence >= ? LIMIT 1""",
                (event_id, device_id, device_epoch, stream, sequence),
            ).fetchone()
            if backwards:
                connection.execute(
                    "UPDATE causal_patient_events SET state = 'quarantined' WHERE event_id = ?",
                    (event_id,),
                )
                _quarantine(connection, event_id, canonical, "sequence_not_after_ancestor")
                progressed = True
                continue
            if not authorize(deepcopy(event)):
                continue
            project(connection, deepcopy(event))
            connection.execute(
                "UPDATE causal_patient_events SET state = 'accepted' WHERE event_id = ?",
                (event_id,),
            )
            progressed = True
        if not progressed:
            return


def receive(
    connection: Any, key: bytes, envelope: dict[str, Any], *,
    authorize: Policy, project: Project,
) -> str:
    """Store an incoming event once. Neither receipt nor replay creates outbox entries.

    The caller must commit only after this function returns. ``project`` must
    update only the supplied transaction's projection and audit data; it must
    not publish, create events, or perform external actions.
    """
    _transaction_required(connection)
    with _savepoint(connection):
        return _receive(connection, key, envelope, authorize=authorize, project=project)


def _receive(
    connection: Any, key: bytes, envelope: dict[str, Any], *,
    authorize: Policy, project: Project,
) -> str:
    canonical = verify_event(envelope)
    event = deepcopy(envelope["event"])
    if not authorize(deepcopy(event)):
        raise PermissionError("device or operation is not authorized")
    event_id = event["event_id"]
    row = connection.execute(
        "SELECT state, payload FROM causal_patient_events WHERE event_id = ?", (event_id,)
    ).fetchone()
    if row:
        previous = decrypt_json(key, row[1], _aad(event_id))
        if verify_event(previous) != canonical:
            _quarantine(connection, event_id, canonical, "event_id_reuse")
            _halt_stream(connection, key, event, "event_id_reuse")
            _drain(connection, key, authorize, project)
            return "quarantined"
        return "duplicate"
    collision = connection.execute(
        "SELECT event_id FROM causal_patient_events WHERE device_id = ? AND device_epoch = ? "
        "AND stream = ? AND sequence = ?",
        (event["device_id"], event["device_epoch"], event["stream"], event["device_sequence"]),
    ).fetchone()
    if collision:
        _quarantine(connection, event_id, canonical, "sequence_reuse")
        _halt_stream(connection, key, event, "sequence_reuse")
        _drain(connection, key, authorize, project)
        return "quarantined"
    if connection.execute(
        "SELECT 1 FROM causal_patient_halted_streams "
        "WHERE device_id = ? AND device_epoch = ? AND stream = ?",
        (event["device_id"], event["device_epoch"], event["stream"]),
    ).fetchone():
        _quarantine(connection, event_id, canonical, "halted_stream")
        return "quarantined"
    connection.execute(
        """INSERT INTO causal_patient_events
           (event_id, resource_id, device_id, device_epoch, stream, sequence, state, payload)
           VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)""",
        (event_id, event["resource_id"], event["device_id"], event["device_epoch"],
         event["stream"], event["device_sequence"], encrypt_json(key, envelope, _aad(event_id))),
    )
    for parent in event["parents"]:
        connection.execute(
            "INSERT INTO causal_patient_parents(event_id, parent_id) VALUES (?, ?)",
            (event_id, parent),
        )
    if _cycle(connection, event_id):
        connection.execute(
            "UPDATE causal_patient_events SET state = 'quarantined' WHERE event_id = ?", (event_id,)
        )
        _quarantine(connection, event_id, canonical, "cyclic_parents")
    _drain(connection, key, authorize, project)
    return connection.execute(
        "SELECT state FROM causal_patient_events WHERE event_id = ?", (event_id,)
    ).fetchone()[0]


def retry_pending(connection: Any, key: bytes, *, authorize: Policy, project: Project) -> None:
    """Recheck stored gaps and current policy without publishing any events."""
    _transaction_required(connection)
    with _savepoint(connection):
        _drain(connection, key, authorize, project)


def create_local(
    connection: Any, key: bytes, private_key: Ed25519PrivateKey, device_epoch: str,
    resource_id: str, parents: list[str], operation: str, changes: dict[str, Any], *,
    authorize: Policy, project: Project, created_at: str | None = None,
) -> dict[str, Any]:
    """Append one explicit user operation and its outbox item in the same transaction."""
    _transaction_required(connection)
    with _savepoint(connection):
        return _create_local(
            connection, key, private_key, device_epoch, resource_id, parents, operation, changes,
            authorize=authorize, project=project, created_at=created_at,
        )


def _create_local(
    connection: Any, key: bytes, private_key: Ed25519PrivateKey, device_epoch: str,
    resource_id: str, parents: list[str], operation: str, changes: dict[str, Any], *,
    authorize: Policy, project: Project, created_at: str | None = None,
) -> dict[str, Any]:
    device_id = public_device_id(private_key)
    row = connection.execute(
        "SELECT COALESCE(MAX(sequence), 0) FROM causal_patient_events "
        "WHERE device_id = ? AND device_epoch = ? AND stream = ?",
        (device_id, device_epoch, STREAM),
    ).fetchone()
    event = {
        "version": 1, "stream": STREAM, "event_id": str(uuid.uuid4()),
        "resource_id": resource_id, "device_id": device_id, "device_epoch": device_epoch,
        "device_sequence": row[0] + 1, "parents": parents, "operation": operation,
        "changes": changes, "synthetic": True,
    }
    if created_at is not None:
        event["created_at"] = created_at
    envelope = sign_event(event, private_key)
    outcome = receive(connection, key, envelope, authorize=authorize, project=project)
    if outcome != "accepted":
        raise ValueError(f"local event not accepted: {outcome}")
    connection.execute("INSERT INTO causal_patient_outbox(event_id) VALUES (?)", (event["event_id"],))
    return envelope
