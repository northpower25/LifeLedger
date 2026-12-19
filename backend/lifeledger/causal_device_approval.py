"""Local, explicit approval of a causal signing key and device epoch."""

import hashlib
import re
import uuid
from typing import Any


_KEY = re.compile(r"^[0-9a-f]{64}$")
_CONTEXT = b"LifeLedger causal device approval v1\x00"


def fingerprint(device_id: str, device_epoch: str) -> str:
    if not isinstance(device_id, str) or not _KEY.fullmatch(device_id):
        raise ValueError("invalid device public key")
    try:
        epoch = uuid.UUID(device_epoch)
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("invalid device epoch") from exc
    if epoch.version != 4 or str(epoch) != device_epoch:
        raise ValueError("invalid device epoch")
    return hashlib.sha256(_CONTEXT + bytes.fromhex(device_id) + epoch.bytes).hexdigest()


def ensure_schema(connection: Any) -> None:
    if not connection.in_transaction:
        raise RuntimeError("an active write transaction is required")
    connection.execute(
        """CREATE TABLE IF NOT EXISTS causal_device_approvals (
            owner_id TEXT NOT NULL, device_id TEXT NOT NULL, device_epoch TEXT NOT NULL,
            label TEXT NOT NULL, approved_at TEXT NOT NULL, revoked_at TEXT,
            PRIMARY KEY(owner_id, device_id, device_epoch))"""
    )
    connection.execute(
        """CREATE TABLE IF NOT EXISTS causal_local_device (
            owner_id TEXT PRIMARY KEY, device_id TEXT NOT NULL, device_epoch TEXT NOT NULL)"""
    )
    columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(causal_device_approvals)")
    }
    additions = {
        "status": "TEXT NOT NULL DEFAULT 'approved'",
        "created_at": "TEXT",
        "last_seen_at": "TEXT",
        "capabilities": "BLOB",
        "slot_id_hex": "TEXT",
        "hidden_at": "TEXT",
        "superseded_by_device_id": "TEXT",
        "superseded_by_device_epoch": "TEXT",
    }
    for name, declaration in additions.items():
        if name not in columns:
            connection.execute(
                f"ALTER TABLE causal_device_approvals ADD COLUMN {name} {declaration}"
            )
    connection.execute(
        "UPDATE causal_device_approvals SET created_at = approved_at "
        "WHERE created_at IS NULL"
    )
    connection.execute(
        "UPDATE causal_device_approvals SET status = 'revoked' WHERE revoked_at IS NOT NULL"
    )
    connection.execute(
        """CREATE TABLE IF NOT EXISTS causal_authorization_tombstones (
            owner_id TEXT NOT NULL, device_id TEXT NOT NULL, device_epoch TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('REVOKED')),
            event_id TEXT NOT NULL, revoked_at TEXT NOT NULL,
            PRIMARY KEY(owner_id, device_id, device_epoch))"""
    )


def is_approved(connection: Any, owner_id: str, event: dict[str, Any]) -> bool:
    """Check current approval only; historical authorization is a separate policy."""
    row = connection.execute(
        "SELECT revoked_at, status FROM causal_device_approvals "
        "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
        (owner_id, event["device_id"], event["device_epoch"]),
    ).fetchone()
    return row is not None and row[0] is None and row[1] == "approved"
