"""Transactional projection for the experimental synthetic patient store."""

from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from heapq import heappop, heappush
from typing import Any

from .causal_patient_event import verify_event
from .causal_patient_store import Policy, _aad, _savepoint, _transaction_required
from .crypto import decrypt_json, encrypt_json

_DDL = (
    """CREATE TABLE IF NOT EXISTS causal_patient_field_variants (
        resource_id TEXT NOT NULL, field TEXT NOT NULL, event_id TEXT NOT NULL,
        payload BLOB NOT NULL, PRIMARY KEY(resource_id, field, event_id),
        FOREIGN KEY(event_id) REFERENCES causal_patient_events(event_id))""",
    """CREATE TABLE IF NOT EXISTS causal_patient_tombstones (
        resource_id TEXT NOT NULL, event_id TEXT NOT NULL,
        PRIMARY KEY(resource_id, event_id),
        FOREIGN KEY(event_id) REFERENCES causal_patient_events(event_id))""",
)


def ensure_projection_schema(connection: Any) -> None:
    _transaction_required(connection)
    for statement in _DDL:
        connection.execute(statement)


def _field_aad(resource_id: str, field: str, event_id: str) -> bytes:
    return f"causal_patient_field:{resource_id}:{field}:{event_id}".encode("ascii")


def apply_patient_event(connection: Any, key: bytes, event: dict[str, Any]) -> None:
    """Apply a store-verified event in its existing transaction, without publishing.

    The store must verify the signature, policy, resource and accepted parents.
    No restoration operation exists: any tombstone keeps the resource hidden.
    Audit and authorization are the caller's responsibility.
    """
    _transaction_required(connection)
    resource_id, event_id = event["resource_id"], event["event_id"]
    if event["operation"] == "tombstone":
        connection.execute(
            "INSERT INTO causal_patient_tombstones(resource_id, event_id) VALUES (?, ?)",
            (resource_id, event_id),
        )
        return
    for field, value in event["changes"].items():
        connection.execute(
            """WITH RECURSIVE ancestors(id) AS (
                SELECT parent_id FROM causal_patient_parents WHERE event_id = ?
                UNION
                SELECT p.parent_id FROM causal_patient_parents p JOIN ancestors a ON p.event_id = a.id
            )
            DELETE FROM causal_patient_field_variants
            WHERE resource_id = ? AND field = ? AND event_id IN (SELECT id FROM ancestors)""",
            (event_id, resource_id, field),
        )
        connection.execute(
            "INSERT INTO causal_patient_field_variants(resource_id, field, event_id, payload) "
            "VALUES (?, ?, ?, ?)",
            (resource_id, field, event_id,
             encrypt_json(key, {"value": value}, _field_aad(resource_id, field, event_id))),
        )


def read_patient_projection(connection: Any, key: bytes, resource_id: str) -> dict[str, Any]:
    """Return variants without choosing a winner. Deleted resources remain hidden."""
    pending = connection.execute(
        "SELECT COUNT(*) FROM causal_patient_events WHERE resource_id = ? AND state = 'pending'",
        (resource_id,),
    ).fetchone()[0]
    missing = [
        row[0] for row in connection.execute(
            """SELECT DISTINCT p.parent_id FROM causal_patient_parents p
               JOIN causal_patient_events e ON e.event_id = p.event_id
               LEFT JOIN causal_patient_events parent ON parent.event_id = p.parent_id
               WHERE e.resource_id = ? AND e.state = 'pending' AND parent.event_id IS NULL
               ORDER BY p.parent_id""", (resource_id,),
        )
    ]
    deleted = connection.execute(
        "SELECT 1 FROM causal_patient_tombstones WHERE resource_id = ? LIMIT 1", (resource_id,)
    ).fetchone() is not None
    if deleted:
        return {"deleted": True, "values": {}, "conflicts": {}, "pending": pending, "missing_parents": missing}
    variants: dict[str, list[dict[str, Any]]] = defaultdict(list)
    rows = connection.execute(
        "SELECT field, event_id, payload FROM causal_patient_field_variants "
        "WHERE resource_id = ? ORDER BY field, event_id", (resource_id,),
    ).fetchall()
    for field, event_id, payload in rows:
        value = decrypt_json(key, payload, _field_aad(resource_id, field, event_id))["value"]
        variants[field].append({"event_id": event_id, "value": value})
    return {
        "deleted": False,
        "values": {
            field: items[0]["value"] for field, items in variants.items()
            if all(item["value"] == items[0]["value"] for item in items)
        },
        "conflicts": {
            field: items for field, items in variants.items()
            if any(item["value"] != items[0]["value"] for item in items)
        },
        "pending": pending,
        "missing_parents": missing,
    }


def rebuild_patient_projection(
    connection: Any, key: bytes, resource_id: str, *, authorize_historical: Policy
) -> None:
    """Rebuild after historical authorization, without events or outbox changes."""
    _transaction_required(connection)
    rows = connection.execute(
        "SELECT event_id, device_id, device_epoch, stream, sequence, payload FROM causal_patient_events "
        "WHERE resource_id = ? AND state = 'accepted'", (resource_id,),
    ).fetchall()
    payloads = {
        event_id: (device_id, epoch, stream, sequence, payload)
        for event_id, device_id, epoch, stream, sequence, payload in rows
    }
    parents: dict[str, list[str]] = {event_id: [] for event_id in payloads}
    children: dict[str, list[str]] = defaultdict(list)
    for event_id, parent_id in connection.execute(
        """SELECT p.event_id, p.parent_id FROM causal_patient_parents p
           JOIN causal_patient_events e ON p.event_id = e.event_id
           WHERE e.resource_id = ? AND e.state = 'accepted'""",
        (resource_id,),
    ):
        if parent_id not in payloads:
            raise ValueError("accepted event has an unavailable parent")
        parents[event_id].append(parent_id)
        children[parent_id].append(event_id)
    remaining = {event_id: len(ancestors) for event_id, ancestors in parents.items()}
    queue: list[str] = []
    for event_id, count in remaining.items():
        if not count:
            heappush(queue, event_id)
    with _savepoint(connection):
        connection.execute("DELETE FROM causal_patient_field_variants WHERE resource_id = ?", (resource_id,))
        connection.execute("DELETE FROM causal_patient_tombstones WHERE resource_id = ?", (resource_id,))
        visited = 0
        while queue:
            event_id = heappop(queue)
            device_id, epoch, stream, sequence, payload = payloads[event_id]
            envelope = decrypt_json(key, payload, _aad(event_id))
            verify_event(envelope)
            event = envelope["event"]
            if (
                event["event_id"] != event_id or event["resource_id"] != resource_id
                or event["device_id"] != device_id or event["device_epoch"] != epoch
                or event["stream"] != stream or event["device_sequence"] != sequence
            ):
                raise ValueError("stored event identity mismatch")
            if event["parents"] != sorted(parents[event_id]):
                raise ValueError("stored event parents do not match signed event")
            if not authorize_historical(deepcopy(event)):
                raise PermissionError("historical event is not authorized")
            apply_patient_event(connection, key, event)
            visited += 1
            for child in children[event_id]:
                remaining[child] -= 1
                if remaining[child] == 0:
                    heappush(queue, child)
        if visited != len(payloads):
            raise ValueError("accepted event graph contains a cycle")
