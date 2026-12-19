"""NOSTR/Marmot integration: identity, relays, device linking and patient sync.

Security boundary: every identity, relay and pairing mutation requires a fresh
reauthentication with all configured MFA factors (``verify_reauth``). The
``nsec`` lives only in the Marmot host's platform credential store; it is never
written to the LifeLedger database, audit log, backups or event bus.
Sync objects are versioned, idempotent and carry synthetic patients only.
"""

import json
import hashlib
import hmac
import base64
import os
import re
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .crypto import decrypt_json, encrypt_json
from . import causal_device_approval
from . import device_management_event
from . import fhir_resource_event
from . import targeted_chat_event
from .causal_device_identity import CausalDeviceIdentityError, CausalDeviceIdentityStore
from .causal_patient_event import FIELDS
from .causal_patient_projection import (
    apply_patient_event, ensure_projection_schema, read_patient_projection,
)
from .causal_patient_store import (
    create_local, ensure_schema as ensure_causal_schema, event_envelope,
    receive as receive_causal, resource_heads, retry_pending,
)
from .document_blobs import (
    TransferBlob, blob_path, export_transfer_blob, import_transfer_blob,
)
from .document_transfer_event import KIND as DOCUMENT_KIND
from .document_transfer_event import sign as sign_document_event
from .document_transfer_event import verify as verify_document_event
from .marmot_bridge import MarmotBridge, MarmotHostError
from .sync_protocol import APP_VERSION, PROTOCOL_MAX, PROTOCOL_MIN, compatibility, local_manifest
from .windows_key_wrapper import WindowsKeyWrapperError

DDL = """
CREATE TABLE IF NOT EXISTS nostr_relays (
    url TEXT PRIMARY KEY, builtin INTEGER NOT NULL DEFAULT 0, added_at TEXT NOT NULL,
    last_status TEXT NOT NULL DEFAULT 'unknown', last_checked TEXT,
    last_latency_ms INTEGER, last_error TEXT);
CREATE TABLE IF NOT EXISTS nostr_state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS nostr_sync_outbox (
    event_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, patient_id TEXT NOT NULL,
    created_at TEXT NOT NULL, sent_at TEXT, payload BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS nostr_sync_inbox (
    event_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, applied_at TEXT NOT NULL,
    outcome TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS patient_sync (
    owner_id TEXT NOT NULL, patient_id TEXT NOT NULL, rev INTEGER NOT NULL,
    PRIMARY KEY (owner_id, patient_id));
CREATE TABLE IF NOT EXISTS nostr_sync_conflicts (
    conflict_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, patient_id TEXT NOT NULL,
    created_at TEXT NOT NULL, payload BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS nostr_sync_rejections (
    owner_id TEXT NOT NULL, group_id TEXT NOT NULL, insert_order INTEGER NOT NULL,
    recorded_at TEXT NOT NULL, reason TEXT NOT NULL DEFAULT 'sync_event_rejected',
    event_kind TEXT, event_id TEXT,
    PRIMARY KEY (owner_id, group_id, insert_order));
CREATE TABLE IF NOT EXISTS nostr_chat_messages (
    event_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, direction TEXT NOT NULL,
    created_at TEXT NOT NULL, sent_at TEXT, payload BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS causal_patient_sent (
    event_id TEXT PRIMARY KEY, sent_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS nostr_document_outbox (
    event_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, document_id TEXT NOT NULL,
    created_at TEXT NOT NULL, sent_at TEXT, payload BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS nostr_document_inbox (
    event_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, document_id TEXT NOT NULL,
    received_at TEXT NOT NULL, payload BLOB NOT NULL,
    authorized_for_import INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS nostr_document_seen (
    event_id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS nostr_management_outbox (
    event_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, kind TEXT NOT NULL,
    created_at TEXT NOT NULL, sent_at TEXT, payload BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS nostr_management_seen (
    event_id TEXT PRIMARY KEY, event_hash TEXT NOT NULL, received_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS nostr_management_chain (
    owner_id TEXT NOT NULL, device_id TEXT NOT NULL, device_epoch TEXT NOT NULL,
    last_sequence INTEGER NOT NULL, last_hash TEXT NOT NULL,
    PRIMARY KEY(owner_id, device_id, device_epoch));
CREATE TABLE IF NOT EXISTS nostr_pending_host_removals (
    slot_id_hex TEXT PRIMARY KEY, requested_at TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
    completed_at TEXT);
CREATE TABLE IF NOT EXISTS nostr_full_import_items (
    manifest_id TEXT NOT NULL, item_type TEXT NOT NULL, item_id TEXT NOT NULL,
    status TEXT NOT NULL, queued_at TEXT NOT NULL,
    PRIMARY KEY(manifest_id, item_type, item_id));
CREATE TABLE IF NOT EXISTS nostr_import_resource_inbox (
    event_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, manifest_id TEXT NOT NULL,
    resource_type TEXT NOT NULL, resource_id TEXT NOT NULL, patient_id TEXT,
    created_at TEXT NOT NULL, received_at TEXT NOT NULL, payload BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS nostr_fhir_resource_outbox (
    event_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, resource_type TEXT NOT NULL,
    resource_id TEXT NOT NULL, created_at TEXT NOT NULL, sent_at TEXT, payload BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS nostr_fhir_resource_seen (
    event_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, received_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS nostr_pairing_offers_seen (
    nonce TEXT PRIMARY KEY, device_id TEXT NOT NULL, device_epoch TEXT NOT NULL,
    used_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS nostr_pairing_invites_seen (
    owner_id TEXT NOT NULL, group_id_hex TEXT NOT NULL,
    welcomer_account_id_hex TEXT, first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL, resolved_at TEXT, resolution TEXT,
    PRIMARY KEY(owner_id, group_id_hex, welcomer_account_id_hex));
CREATE TABLE IF NOT EXISTS nostr_import_manifests (
    manifest_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, direction TEXT NOT NULL,
    source_device_id TEXT, source_device_epoch TEXT, target_device_id TEXT NOT NULL,
    target_device_epoch TEXT NOT NULL, payload BLOB NOT NULL, status TEXT NOT NULL,
    decision_mode TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
"""

DEFAULT_RELAYS = (
    "wss://relay.damus.io",
    "wss://nos.lol",
    "wss://relay.primal.net",
    "wss://nostr.mom",
)
RELAY_PATTERN = re.compile(r"^wss://[A-Za-z0-9.-]+(:\d{1,5})?(/[A-Za-z0-9._~/-]*)?$")
LOOPBACK_PATTERN = re.compile(r"^ws://(127\.0\.0\.1|localhost)(:\d{1,5})?$")
ID_PATTERN = re.compile(r"^[A-Za-z0-9-]{8,64}$")
SYNC_KIND = "lifeledger.patient.v1"
CAUSAL_KIND = "lifeledger.causal.patient.v1"
CAUSAL_IMPORT_KIND = "lifeledger.import.patient.v1"
CHAT_KIND = targeted_chat_event.KIND
DOCUMENT_IMPORT_KIND = "lifeledger.import.document.v1"
MAX_SYNC_BYTES = 60_000
MAX_CHAT_BYTES = 4_096
DEFAULT_DOCUMENT_MAX_MIB = 4
MAX_DOCUMENT_MAX_MIB = 16
PAIRING_OFFER_LIFETIME = timedelta(minutes=10)
PAIRING_OFFER_DOMAIN = b"LifeLedger pairing offer v1\x00"
PAIRING_REPLACEMENT_DOMAIN = b"LifeLedger pairing replacement v1\x00"

_deps: SimpleNamespace | None = None


def _local_causal_identity(session: Any, database_path: Path | None = None):
    assert _deps is not None
    selected = database_path or _deps.db_path
    store = CausalDeviceIdentityStore(Path(f"{selected}.causal-device"), session.owner_id)
    try:
        return store.load()
    except (OSError, ValueError, CausalDeviceIdentityError, WindowsKeyWrapperError) as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "causal_identity_required") from exc


def _patient_changes(resource: dict[str, Any]) -> dict[str, Any]:
    names = resource.get("name") if isinstance(resource.get("name"), list) else []
    official = next(
        (item.get("text") for item in names
         if isinstance(item, dict) and item.get("use") == "official"),
        None,
    )
    result = {
        "current_name": official,
        "previous_names": [
            item.get("text") for item in names
            if isinstance(item, dict) and item.get("use") == "old"
        ],
        "birth_date": resource.get("birthDate"),
        "gender": resource.get("gender"),
        "telecom": resource.get("telecom") or [],
        "addresses": resource.get("address") or [],
    }
    return {field: result[field] for field in FIELDS}


def _project_patient(session: Any):
    assert _deps is not None

    def project(connection: Any, event: dict[str, Any]) -> None:
        apply_patient_event(connection, session.key, event)
        projection = read_patient_projection(connection, session.key, event["resource_id"])
        if projection["deleted"]:
            existing = connection.execute(
                "SELECT payload FROM patients WHERE owner_id = ? AND resource_id = ?",
                (session.owner_id, event["resource_id"]),
            ).fetchone()
            if existing:
                resource = _deps.open_resource(
                    session.key, "patients", event["resource_id"], existing["payload"]
                )
                resource["active"] = False
                connection.execute(
                    "UPDATE patients SET payload = ? WHERE owner_id = ? AND resource_id = ?",
                    (_deps.seal_resource(
                        session.key, "patients", event["resource_id"], resource
                    ), session.owner_id, event["resource_id"]),
                )
            return
        if projection["conflicts"]:
            return
        values = projection["values"]
        if set(values) != FIELDS:
            return
        request = _deps.PatientCreate(
            current_name=values["current_name"], previous_names=values["previous_names"],
            birth_date=values["birth_date"], gender=values["gender"],
            telecom=values["telecom"], addresses=values["addresses"], synthetic=True,
        )
        resource = _deps.build_patient_resource(request, event["resource_id"])
        sealed = _deps.seal_resource(session.key, "patients", event["resource_id"], resource)
        cursor = connection.execute(
            "UPDATE patients SET payload = ? WHERE owner_id = ? AND resource_id = ?",
            (sealed, session.owner_id, event["resource_id"]),
        )
        if cursor.rowcount == 0:
            connection.execute(
                "INSERT INTO patients(resource_id, owner_id, created_at, payload) VALUES (?, ?, ?, ?)",
                (
                    event["resource_id"], session.owner_id,
                    event.get("created_at") or _now(), sealed,
                ),
            )
    return project


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ensure_tables(connection: Any) -> None:
    for statement in DDL.split(";"):
        if statement.strip():
            connection.execute(statement)
    causal_device_approval.ensure_schema(connection)
    ensure_causal_schema(connection)
    ensure_projection_schema(connection)
    causal_device_approval.ensure_schema(connection)
    rejection_columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(nostr_sync_rejections)")
    }
    if "reason" not in rejection_columns:
        connection.execute(
            "ALTER TABLE nostr_sync_rejections ADD COLUMN reason "
            "TEXT NOT NULL DEFAULT 'sync_event_rejected'"
        )
    if "event_kind" not in rejection_columns:
        connection.execute(
            "ALTER TABLE nostr_sync_rejections ADD COLUMN event_kind TEXT"
        )
    if "event_id" not in rejection_columns:
        connection.execute(
            "ALTER TABLE nostr_sync_rejections ADD COLUMN event_id TEXT"
        )
    document_inbox_columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(nostr_document_inbox)")
    }
    if "authorized_for_import" not in document_inbox_columns:
        connection.execute(
            "ALTER TABLE nostr_document_inbox "
            "ADD COLUMN authorized_for_import INTEGER NOT NULL DEFAULT 0"
        )
    import_resource_columns = {
        row["name"]
        for row in connection.execute(
            "PRAGMA table_info(nostr_import_resource_inbox)"
        )
    }
    if "created_at" not in import_resource_columns:
        connection.execute(
            "ALTER TABLE nostr_import_resource_inbox "
            "ADD COLUMN created_at TEXT NOT NULL DEFAULT ''"
        )


def management_gate(connection: Any, owner_id: str) -> str:
    if _state_get(connection, "pairing_rotation_pending") == "1":
        return "REVOKED"
    local = connection.execute(
        "SELECT device_id, device_epoch FROM causal_local_device WHERE owner_id = ?",
        (owner_id,),
    ).fetchone()
    if local is None:
        return "UNKNOWN"
    tombstone = connection.execute(
        "SELECT 1 FROM causal_authorization_tombstones "
        "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
        (owner_id, local["device_id"], local["device_epoch"]),
    ).fetchone()
    if tombstone:
        return "REVOKED"
    return "AUTHORIZED" if causal_device_approval.is_approved(connection, owner_id, local) else "REVOKED"


def revocation_marker_path(db_path: Path) -> Path:
    return Path(f"{db_path}.revocation.json")


def persist_revocation_marker(
    db_path: Path, owner_id: str, device_id: str, device_epoch: str,
    event_id: str, event_hash: str, revoked_at: str,
) -> None:
    marker = revocation_marker_path(db_path)
    temporary = Path(f"{marker}.tmp")
    payload = {
        "version": 1, "owner_id": owner_id, "device_id": device_id,
        "device_epoch": device_epoch, "event_id": event_id,
        "event_hash": event_hash, "revoked_at": revoked_at,
    }
    marker.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(
        temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as target:
            json.dump(payload, target, sort_keys=True, separators=(",", ":"))
            target.flush()
            os.fsync(target.fileno())
        os.replace(temporary, marker)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def peer_compatibility(connection: Any, owner_id: str) -> list[dict[str, Any]]:
    result = []
    for row in connection.execute(
        "SELECT device_id, device_epoch, label, status, approved_at, revoked_at, "
        "last_seen_at, capabilities FROM causal_device_approvals "
        "WHERE owner_id = ? AND hidden_at IS NULL "
        "ORDER BY created_at, device_id", (owner_id,)
    ):
        details = json.loads(row["capabilities"]) if row["capabilities"] else None
        state = "warning" if details is None else compatibility(
            details.get("protocol_min"), details.get("protocol_max"),
            details.get("features"),
        )
        result.append({
            "device_id": row["device_id"], "device_epoch": row["device_epoch"],
            "label": row["label"], "status": row["status"], "approved_at": row["approved_at"],
            "revoked_at": row["revoked_at"], "last_seen_at": row["last_seen_at"],
            "app_version": None if details is None else details.get("app_version"),
            "protocol_min": None if details is None else details.get("protocol_min"),
            "protocol_max": None if details is None else details.get("protocol_max"),
            "features": [] if details is None else details.get("features", []),
            "observed_at": None if details is None else details.get("observed_at"),
            "compatibility": state,
        })
    return result


def compatible_active_devices(connection: Any, owner_id: str) -> list[str]:
    rows = peer_compatibility(connection, owner_id)
    incompatible = [
        row for row in rows if row["status"] == "approved" and row["compatibility"] == "incompatible"
    ]
    if incompatible:
        raise HTTPException(status.HTTP_409_CONFLICT, "incompatible_peer_protocol")
    return [row["device_id"] for row in rows if row["status"] == "approved"]


def source_is_compatible(connection: Any, owner_id: str, device_id: str) -> bool:
    row = connection.execute(
        "SELECT capabilities FROM causal_device_approvals "
        "WHERE owner_id = ? AND device_id = ? AND status = 'approved'",
        (owner_id, device_id),
    ).fetchone()
    if row is None or row["capabilities"] is None:
        return True
    capabilities = json.loads(row["capabilities"])
    return compatibility(
        capabilities.get("protocol_min"), capabilities.get("protocol_max"),
        capabilities.get("features"),
    ) != "incompatible"


def _state_get(connection: Any, key: str) -> str | None:
    row = connection.execute("SELECT value FROM nostr_state WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def _state_set(connection: Any, key: str, value: str) -> None:
    connection.execute(
        "INSERT INTO nostr_state(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def _state_delete(connection: Any, key: str) -> None:
    connection.execute("DELETE FROM nostr_state WHERE key = ?", (key,))


def _device_id(connection: Any) -> str:
    value = _state_get(connection, "device_id")
    if value is None:
        value = str(uuid.uuid4())
        _state_set(connection, "device_id", value)
    return value


def record_local_change(
    connection: Any, session: Any, patient_id: str, op: str,
    resource: dict[str, Any] | None, *, database_path: Path | None = None,
) -> None:
    """Create a signed causal event and outbox item in the current transaction."""
    ensure_tables(connection)
    if _state_get(connection, "sync_enabled") != "1":
        return
    identity = _local_causal_identity(session, database_path)
    if not causal_device_approval.is_approved(connection, session.owner_id, {
        "device_id": identity.device_id, "device_epoch": identity.device_epoch,
    }):
        raise HTTPException(status.HTTP_409_CONFLICT, "local_causal_device_not_approved")
    projection = read_patient_projection(connection, session.key, patient_id)
    before = projection["values"]
    parents = resource_heads(connection, patient_id)
    if op == "tombstone":
        operation, changes = "tombstone", {}
    elif not parents:
        operation = "create"
        changes = _patient_changes(resource or {})
    else:
        operation = "update"
        current = _patient_changes(resource or {})
        changes = {field: value for field, value in current.items() if before.get(field) != value}
    if operation == "update" and not changes:
        return
    create_local(
        connection, session.key, identity.private_key, identity.device_epoch,
        patient_id, parents, operation, changes,
        authorize=lambda event: causal_device_approval.is_approved(
            connection, session.owner_id, event
        ),
        project=_project_patient(session),
        created_at=(
            connection.execute(
                "SELECT created_at FROM patients "
                "WHERE owner_id = ? AND resource_id = ?",
                (session.owner_id, patient_id),
            ).fetchone() or {"created_at": None}
        )["created_at"],
    )


def record_document_change(
    connection: Any, session: Any, resource: dict[str, Any], patient_id: str,
    blobs_dir: Path, *, database_path: Path | None = None,
) -> bool:
    """Re-encrypt and queue one local document within the configured transport limit."""
    ensure_tables(connection)
    if (
        _state_get(connection, "sync_enabled") != "1"
        or _state_get(connection, "document_sync_enabled") != "1"
    ):
        return False
    max_bytes = int(_state_get(connection, "document_sync_max_mib") or DEFAULT_DOCUMENT_MAX_MIB) * 1024 * 1024
    attachment = resource["content"][0]["attachment"]
    url = attachment.get("url")
    if not isinstance(url, str) or not url.startswith("urn:lifeledger:blob:"):
        raise HTTPException(status.HTTP_409_CONFLICT, "document_blob_reference_required")
    identity = _local_causal_identity(session, database_path)
    if not causal_device_approval.is_approved(connection, session.owner_id, {
        "device_id": identity.device_id, "device_epoch": identity.device_epoch,
    }):
        raise HTTPException(status.HTTP_409_CONFLICT, "local_causal_device_not_approved")
    if attachment["size"] > max_bytes:
        _state_set(connection, "document_sync_last_error", "document_exceeds_configured_limit")
        return False
    transfer_directory = Path(f"{blobs_dir}.transfer")
    transfer = export_transfer_blob(
        blobs_dir, session.key, url.removeprefix("urn:lifeledger:blob:"),
        transfer_directory,
    )
    transfer_path = blob_path(transfer_directory, transfer.object_id)
    try:
        ciphertext = transfer_path.read_bytes()
    finally:
        transfer_path.unlink(missing_ok=True)
    metadata = json.loads(json.dumps(resource))
    metadata_attachment = metadata["content"][0]["attachment"]
    metadata_attachment.pop("url", None)
    metadata_attachment.pop("data", None)
    event = {
        "version": 1, "kind": DOCUMENT_KIND, "event_id": str(uuid.uuid4()),
        "device_id": identity.device_id, "device_epoch": identity.device_epoch,
        "document_id": resource["id"], "patient_id": patient_id, "resource": metadata,
        "object_id": transfer.object_id, "size": transfer.size, "sha256": transfer.sha256,
        "transfer_key": base64.b64encode(transfer.key).decode("ascii"),
        "ciphertext": base64.b64encode(ciphertext).decode("ascii"), "synthetic": True,
        "created_at": resource.get("date") or _now(),
    }
    envelope = sign_document_event(event, identity.private_key)
    event_id = event["event_id"]
    connection.execute(
        "INSERT INTO nostr_document_outbox(event_id, owner_id, document_id, created_at, payload) "
        "VALUES (?, ?, ?, ?, ?)",
        (event_id, session.owner_id, resource["id"], _now(),
         encrypt_json(session.key, envelope, f"nostr_document_outbox:{event_id}".encode())),
    )
    _state_set(connection, "document_sync_last_error", "")
    return True


def record_fhir_resource_change(
    connection: Any, session: Any, resource_type: str, resource_id: str,
    patient_id: str | None, resource: dict[str, Any], created_at: str, *,
    operation: str = "upsert", database_path: Path | None = None,
) -> bool:
    """Queue one signed live FHIR resource change for every approved peer."""
    ensure_tables(connection)
    if _state_get(connection, "sync_enabled") != "1":
        return False
    identity = _local_causal_identity(session, database_path)
    if not causal_device_approval.is_approved(connection, session.owner_id, {
        "device_id": identity.device_id, "device_epoch": identity.device_epoch,
    }):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "local_causal_device_not_approved"
        )
    event = {
        "version": 1, "kind": fhir_resource_event.KIND,
        "event_id": str(uuid.uuid4()), "device_id": identity.device_id,
        "device_epoch": identity.device_epoch, "resource_type": resource_type,
        "resource_id": resource_id, "patient_id": patient_id,
        "created_at": created_at, "operation": operation,
        "resource": resource, "synthetic": True,
    }
    envelope = fhir_resource_event.sign(event, identity.private_key)
    connection.execute(
        "INSERT INTO nostr_fhir_resource_outbox"
        "(event_id, owner_id, resource_type, resource_id, created_at, payload) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            event["event_id"], session.owner_id, resource_type, resource_id,
            _now(), encrypt_json(
                session.key, envelope,
                f"nostr_fhir_resource:{event['event_id']}".encode(),
            ),
        ),
    )
    return True


def _validate_event(event: Any) -> dict[str, Any]:
    if not isinstance(event, dict):
        raise ValueError("not_an_object")
    if event.get("v") != 1 or event.get("kind") != SYNC_KIND or event.get("synthetic") is not True:
        raise ValueError("unsupported_event")
    for key in ("event_id", "origin", "patient_id"):
        if not isinstance(event.get(key), str) or not ID_PATTERN.fullmatch(event[key]):
            raise ValueError("invalid_identifier")
    if event.get("op") not in {"upsert", "tombstone"}:
        raise ValueError("invalid_operation")
    rev, base = event.get("rev"), event.get("base_rev")
    if not (isinstance(rev, int) and isinstance(base, int)) or isinstance(rev, bool):
        raise ValueError("invalid_revision")
    if rev < 1 or base < 0 or rev != base + 1:
        raise ValueError("invalid_revision")
    if event["op"] == "upsert" and not isinstance(event.get("resource"), dict):
        raise ValueError("resource_required")
    return event


def _rebuild_patient(event: dict[str, Any]) -> dict[str, Any]:
    """Re-derive the stored resource from validated fields, never trusting raw JSON."""
    assert _deps is not None
    resource = event["resource"]
    names = resource.get("name") if isinstance(resource.get("name"), list) else []
    official = next((n.get("text") for n in names if isinstance(n, dict) and n.get("use") == "official"), None)
    previous = [n.get("text") for n in names if isinstance(n, dict) and n.get("use") == "old"]
    request = _deps.PatientCreate(
        current_name=official,
        previous_names=previous,
        birth_date=resource.get("birthDate"),
        gender=resource.get("gender"),
        telecom=resource.get("telecom") or [],
        addresses=resource.get("address") or [],
        synthetic=True,
    )
    rebuilt = _deps.build_patient_resource(request, event["patient_id"])
    rebuilt["active"] = resource.get("active", True) is not False
    return rebuilt


def apply_event(connection: Any, session: Any, event: dict[str, Any]) -> str:
    """Apply one validated sync event idempotently; returns the outcome."""
    assert _deps is not None
    if _state_get(connection, "device_id") == event["origin"]:
        return "own"
    seen = connection.execute(
        "SELECT outcome FROM nostr_sync_inbox WHERE event_id = ?", (event["event_id"],)
    ).fetchone()
    if seen:
        return "duplicate"
    patient_id = event["patient_id"]
    row = connection.execute(
        "SELECT rev FROM patient_sync WHERE owner_id = ? AND patient_id = ?",
        (session.owner_id, patient_id),
    ).fetchone()
    local_rev = row["rev"] if row else 0
    existing = connection.execute(
        "SELECT payload FROM patients WHERE owner_id = ? AND resource_id = ?",
        (session.owner_id, patient_id),
    ).fetchone()
    current = (
        _deps.open_resource(session.key, "patients", patient_id, existing["payload"])
        if existing else None
    )
    equivalent = (
        event["base_rev"] != local_rev
        and event["rev"] <= local_rev
        and current is not None
        and (
            (event["op"] == "tombstone" and current.get("active") is False)
            or (event["op"] == "upsert" and current == _rebuild_patient(event))
        )
    )
    if equivalent:
        outcome = "equivalent"
    elif event["base_rev"] != local_rev:
        # A gap or a concurrent edit (an unseen event never matches our history):
        # keep both variants instead of last-writer-wins.
        conflict_id = str(uuid.uuid4())
        connection.execute(
            "INSERT INTO nostr_sync_conflicts(conflict_id, owner_id, patient_id, created_at, payload) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                conflict_id,
                session.owner_id,
                patient_id,
                _now(),
                encrypt_json(session.key, event, f"nostr_conflict:{conflict_id}".encode()),
            ),
        )
        outcome = "conflict"
    else:
        if event["op"] == "tombstone":
            if existing:
                resource = current
                resource["active"] = False
                connection.execute(
                    "UPDATE patients SET payload = ? WHERE owner_id = ? AND resource_id = ?",
                    (_deps.seal_resource(session.key, "patients", patient_id, resource),
                     session.owner_id, patient_id),
                )
        else:
            resource = _rebuild_patient(event)
            sealed = _deps.seal_resource(session.key, "patients", patient_id, resource)
            if existing:
                connection.execute(
                    "UPDATE patients SET payload = ? WHERE owner_id = ? AND resource_id = ?",
                    (sealed, session.owner_id, patient_id),
                )
            else:
                connection.execute(
                    "INSERT INTO patients(resource_id, owner_id, created_at, payload) VALUES (?, ?, ?, ?)",
                    (patient_id, session.owner_id, _now(), sealed),
                )
        connection.execute(
            "INSERT INTO patient_sync(owner_id, patient_id, rev) VALUES (?, ?, ?) "
            "ON CONFLICT(owner_id, patient_id) DO UPDATE SET rev = excluded.rev",
            (session.owner_id, patient_id, event["rev"]),
        )
        outcome = "applied"
    connection.execute(
        "INSERT INTO nostr_sync_inbox(event_id, owner_id, applied_at, outcome) VALUES (?, ?, ?, ?)",
        (event["event_id"], session.owner_id, _now(), outcome),
    )
    if outcome in {"applied", "conflict"}:
        _deps.audit(connection, session.owner_id, session.key, "NOSTR_SYNC_" + outcome.upper(), {
            "resource_type": "Patient", "resource_id": patient_id, "revision": event["rev"],
        })
    return outcome


def _allow_loopback() -> bool:
    import os

    return os.environ.get("LIFELEDGER_ALLOW_LOOPBACK_RELAYS") == "1"


def normalize_relay(url: str) -> str:
    url = url.strip()
    if len(url) > 512 or not (
        RELAY_PATTERN.fullmatch(url) or (_allow_loopback() and LOOPBACK_PATTERN.fullmatch(url))
    ):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_relay_url")
    return url.rstrip("/")


def mask_npub(npub: str | None) -> str | None:
    return None if not npub else f"{npub[:9]}…{npub[-4:]}"


def install_nostr(app: FastAPI, deps: SimpleNamespace) -> None:
    """Register the /api/v1/nostr routes. ``deps`` carries app-level helpers."""
    global _deps
    _deps = deps
    SessionDependency = deps.SessionDependency
    ReauthBase = deps.SecurityReauthRequest
    db_path: Path = deps.db_path
    transaction = deps.transaction
    run_lock = threading.Lock()
    pairing_lock = threading.Lock()
    bridge = MarmotBridge(Path(f"{db_path}.marmot"))
    app.state.marmot_bridge = bridge

    class IdentityCreate(ReauthBase):
        pass

    class IdentityExport(ReauthBase):
        export_passphrase: Annotated[str, StringConstraints(min_length=12, max_length=256)]

    class IdentityImport(ReauthBase):
        ncryptsec: Annotated[str, StringConstraints(min_length=20, max_length=256)]
        export_passphrase: Annotated[str, StringConstraints(min_length=12, max_length=256)]

    class RelayChange(ReauthBase):
        url: Annotated[str, StringConstraints(min_length=8, max_length=512)]

    class LinkApprove(ReauthBase):
        prompt_id: Annotated[str, StringConstraints(min_length=1, max_length=256)]
        label: Annotated[str, StringConstraints(min_length=1, max_length=64)] = "LifeLedger Windows"

    class DeviceRemove(ReauthBase):
        slot_id_hex: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
        device_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")] | None = None
        device_epoch: Annotated[str, StringConstraints(min_length=36, max_length=36)] | None = None

    class CausalDeviceApproval(ReauthBase):
        device_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
        device_epoch: Annotated[str, StringConstraints(min_length=36, max_length=36)]
        fingerprint: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
        label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
        slot_id_hex: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")] | None = None
        status: Literal["pending", "approved"] = "approved"

    class CausalDeviceRevoke(ReauthBase):
        device_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
        device_epoch: Annotated[str, StringConstraints(min_length=36, max_length=36)]
        slot_id_hex: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")] | None = None

    class CausalDeviceRename(ReauthBase):
        device_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
        device_epoch: Annotated[str, StringConstraints(min_length=36, max_length=36)]
        label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]

    class CausalDeviceRestore(ReauthBase):
        device_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
        device_epoch: Annotated[str, StringConstraints(min_length=36, max_length=36)]

    class SyncEnable(BaseModel):
        model_config = ConfigDict(extra="forbid")
        mode: Annotated[str, StringConstraints(pattern=r"^(create|join)$")]
        group_id_hex: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")] | None = None

    class DocumentSyncSettings(ReauthBase):
        enabled: bool
        max_mib: Annotated[int, Field(ge=1, le=MAX_DOCUMENT_MAX_MIB)]

    class DiagnosticSettings(ReauthBase):
        enabled: bool

    class ChatMessage(BaseModel):
        model_config = ConfigDict(extra="forbid")
        text: Annotated[str, StringConstraints(min_length=1, max_length=MAX_CHAT_BYTES)]
        target_device_ids: Annotated[list[Annotated[str, StringConstraints(
            pattern=r"^[0-9a-f]{64}$"
        )]], Field(max_length=256)] | None = None

    class SyncImportConfirm(ReauthBase):
        manifest_id: Annotated[str, StringConstraints(min_length=36, max_length=36)]
        mode: Literal["FULL", "NEW_ONLY"]

    class SyncImportRequest(ReauthBase):
        manifest_id: Annotated[str, StringConstraints(min_length=36, max_length=36)]
        source_device_id: Annotated[
            str, StringConstraints(pattern=r"^[0-9a-f]{64}$")
        ] | None = None
        source_device_epoch: Annotated[
            str, StringConstraints(min_length=36, max_length=36)
        ] | None = None

    class PairingOfferRequest(ReauthBase):
        model_config = ConfigDict(extra="forbid")
        creator: bool = False

    class PairingOffer(BaseModel):
        model_config = ConfigDict(extra="forbid")
        version: Literal[1]
        nonce: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
        npub: Annotated[str, StringConstraints(min_length=59, max_length=80)]
        verification_code: Annotated[
            str, StringConstraints(pattern=r"^[A-F0-9]{6}$")
        ]
        group_id_hex: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")] | None = None
        device_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
        device_epoch: Annotated[str, StringConstraints(min_length=36, max_length=36)]
        replaces_device_id: Annotated[
            str, StringConstraints(pattern=r"^[0-9a-f]{64}$")
        ] | None = None
        replaces_device_epoch: Annotated[
            str, StringConstraints(min_length=36, max_length=36)
        ] | None = None
        replaces_signature: Annotated[
            str, StringConstraints(pattern=r"^[0-9a-f]{128}$")
        ] | None = None
        fingerprint: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
        app_version: Annotated[str, StringConstraints(min_length=1, max_length=64)]
        protocol_min: int
        protocol_max: int
        created_at: datetime
        expires_at: datetime
        signature: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{128}$")]

    class PairingInvite(ReauthBase):
        offer: dict[str, Any]
        fingerprint: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
        label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
        approval: Literal["approved"] = "approved"
        accept_undelivered: bool = False

    class PairingAccept(ReauthBase):
        group_id_hex: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
        expected_welcomer: Annotated[str, StringConstraints(min_length=59, max_length=80)]
        verification_code: Annotated[
            str, StringConstraints(pattern=r"^[A-F0-9]{6}$")
        ]

    class PairingDecline(ReauthBase):
        group_id_hex: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]

    class PairingBootstrap(ReauthBase):
        pass

    def no_store(response: Response) -> None:
        response.headers["Cache-Control"] = "no-store"

    def relays(connection: Any) -> list[str]:
        ensure_tables(connection)
        if _state_get(connection, "relays_seeded") != "1":
            for url in DEFAULT_RELAYS:
                connection.execute(
                    "INSERT OR IGNORE INTO nostr_relays(url, builtin, added_at) VALUES (?, 1, ?)",
                    (url, _now()),
                )
            _state_set(connection, "relays_seeded", "1")
        return [r["url"] for r in connection.execute("SELECT url FROM nostr_relays ORDER BY added_at, url")]

    def active_relays() -> list[str]:
        with transaction(db_path) as connection:
            return relays(connection)

    def host(cmd: str, args: dict[str, Any] | None = None, *, timeout: float = 150.0) -> Any:
        try:
            return bridge.call(cmd, args, relays=active_relays(), timeout=timeout)
        except MarmotHostError as exc:
            code = exc.code
            http = status.HTTP_503_SERVICE_UNAVAILABLE if code.startswith("marmot_host") else status.HTTP_409_CONFLICT
            raise HTTPException(http, code) from exc

    def diagnostic(event: str, **fields: Any) -> None:
        bridge.diagnostics.write(event, **fields)

    def audit(session: Any, event: str, details: dict[str, Any] | None = None) -> None:
        with transaction(db_path) as connection:
            deps.audit(connection, session.owner_id, session.key, event, details or {})

    def reauth(session: Any, request: Any) -> None:
        identity = deps.IdentityStore(deps.identity_path, session.owner_id)
        deps.verify_session_reauthentication(session, request, identity)

    def reauth_revoked(session: Any, request: Any) -> None:
        identity = deps.IdentityStore(deps.identity_path, session.owner_id)
        deps.verify_session_reauthentication(
            session, request, identity, allow_revoked=True
        )

    def authorize(session: Any) -> None:
        with transaction(db_path) as connection:
            deps.check_session(connection, session)

    def cached_npub(session: Any, npub: str | None = None) -> str | None:
        with transaction(db_path) as connection:
            ensure_tables(connection)
            if npub is not None:
                _state_set(connection, "npub", npub)
            return _state_get(connection, "npub")

    def causal_identity_store(session: Any) -> CausalDeviceIdentityStore:
        return CausalDeviceIdentityStore(Path(f"{db_path}.causal-device"), session.owner_id)

    def ensure_pairing_identities(session: Any):
        try:
            identity = causal_identity_store(session).load()
        except FileNotFoundError:
            with transaction(db_path) as connection:
                deps.check_session(connection, session)
                causal_device_approval.ensure_schema(connection)
                existing = connection.execute(
                    "SELECT 1 FROM causal_local_device WHERE owner_id = ?",
                    (session.owner_id,),
                ).fetchone()
                if existing:
                    raise HTTPException(
                        status.HTTP_409_CONFLICT, "causal_identity_unavailable"
                    )
                identity = causal_identity_store(session).create()
                connection.execute(
                    "INSERT INTO causal_local_device"
                    "(owner_id, device_id, device_epoch) VALUES (?, ?, ?)",
                    (session.owner_id, identity.device_id, identity.device_epoch),
                )
                connection.execute(
                    "INSERT INTO causal_device_approvals"
                    "(owner_id, device_id, device_epoch, label, status, "
                    "created_at, approved_at, capabilities) "
                    "VALUES (?, ?, ?, ?, 'approved', ?, ?, ?)",
                    (session.owner_id, identity.device_id, identity.device_epoch,
                     "Local device", _now(), _now(),
                     json.dumps({**local_manifest(), "observed_at": _now()})),
                )
                deps.audit(connection, session.owner_id, session.key, "CAUSAL_DEVICE_CREATED", {
                    "device_id": identity.device_id, "device_epoch": identity.device_epoch,
                })
        except (OSError, ValueError, CausalDeviceIdentityError, WindowsKeyWrapperError) as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, "causal_identity_required") from exc
        with transaction(db_path) as connection:
            ensure_tables(connection)
            if connection.execute(
                "SELECT 1 FROM causal_authorization_tombstones "
                "WHERE owner_id = ? AND device_id = ? AND device_epoch = ? "
                "AND status = 'REVOKED'",
                (session.owner_id, identity.device_id, identity.device_epoch),
            ).fetchone():
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "device_epoch_revoked"
                )
        status_result = host("status")
        npub = status_result.get("npub")
        if not isinstance(npub, str) or not npub:
            npub = host("identity.create", {"relays": active_relays()})["npub"]
            cached_npub(session, npub)
            audit(session, "NOSTR_IDENTITY_CREATED")
        host("sync.publish_key_package")
        return identity, npub

    def queue_management(
        connection: Any, session: Any, kind: str, payload: dict[str, Any],
        *, event_id: str | None = None,
    ) -> dict[str, Any]:
        ensure_tables(connection)
        if event_id is not None:
            existing = connection.execute(
                "SELECT kind, payload FROM nostr_management_outbox "
                "WHERE event_id = ? AND owner_id = ?",
                (event_id, session.owner_id),
            ).fetchone()
            if existing is not None:
                if existing["kind"] != kind:
                    raise HTTPException(
                        status.HTTP_409_CONFLICT,
                        "management_event_id_conflict",
                    )
                stored = decrypt_json(
                    session.key, existing["payload"],
                    f"nostr_management_outbox:{event_id}".encode(),
                )
                if (
                    not isinstance(stored, dict)
                    or stored.get("event", {}).get("event_id") != event_id
                ):
                    raise HTTPException(
                        status.HTTP_409_CONFLICT,
                        "management_event_invalid",
                    )
                return stored
        identity = causal_identity_store(session).load()
        if not causal_device_approval.is_approved(
            connection, session.owner_id, {
                "device_id": identity.device_id, "device_epoch": identity.device_epoch,
            }
        ):
            raise HTTPException(status.HTTP_409_CONFLICT, "local_causal_device_not_approved")
        row = connection.execute(
            "SELECT last_sequence, last_hash FROM nostr_management_chain "
            "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
            (session.owner_id, identity.device_id, identity.device_epoch),
        ).fetchone()
        sequence = (row["last_sequence"] if row else 0) + 1
        previous = row["last_hash"] if row else "0" * 64
        event = {
            "version": 1, "kind": kind, "event_id": event_id or str(uuid.uuid4()),
            "device_id": identity.device_id, "device_epoch": identity.device_epoch,
            "sequence": sequence, "previous_hash": previous,
            "created_at": _now(), "payload": payload,
        }
        envelope = device_management_event.sign(event, identity.private_key)
        event_hash = device_management_event.event_hash(envelope)
        connection.execute(
            "INSERT INTO nostr_management_outbox"
            "(event_id, owner_id, kind, created_at, payload) VALUES (?, ?, ?, ?, ?)",
            (event["event_id"], session.owner_id, kind, event["created_at"],
             encrypt_json(
                 session.key, envelope,
                 f"nostr_management_outbox:{event['event_id']}".encode(),
             )),
        )
        connection.execute(
            "INSERT INTO nostr_management_chain"
            "(owner_id, device_id, device_epoch, last_sequence, last_hash) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT(owner_id, device_id, device_epoch) "
            "DO UPDATE SET last_sequence = excluded.last_sequence, last_hash = excluded.last_hash",
            (session.owner_id, identity.device_id, identity.device_epoch, sequence, event_hash),
        )
        return envelope

    def import_summary(connection: Any, session: Any) -> tuple[list[dict], list[dict], int, int]:
        events = connection.execute(
            "SELECT event_id, payload FROM causal_patient_events WHERE state = 'accepted' "
            "ORDER BY rowid"
        ).fetchall()
        roots = [
            row["event_id"] for row in events
            if not connection.execute(
                "SELECT 1 FROM causal_patient_parents WHERE event_id = ? LIMIT 1",
                (row["event_id"],),
            ).fetchone()
        ]
        documents = connection.execute(
            "SELECT resource_id, payload FROM document_references WHERE owner_id = ?",
            (session.owner_id,),
        ).fetchall()
        document_bytes = sum(
            int(deps.open_resource(
                session.key, "document_references", row["resource_id"], row["payload"]
            )["content"][0]["attachment"].get("size") or 0)
            for row in documents
        )
        return events, roots, len(documents), document_bytes

    def queue_pairing_material(
        connection: Any, session: Any, *,
        target_device_id: str, target_device_epoch: str,
        label: str,
    ) -> str:
        enrollment_payload = {
            "target_device_id": target_device_id,
            "target_device_epoch": target_device_epoch,
            "label": label,
        }
        pairing_nonce = _state_get(
            connection,
            f"pairing_scanned_nonce:{target_device_id}:{target_device_epoch}",
        )
        if pairing_nonce:
            enrollment_payload["pairing_nonce"] = pairing_nonce
        queue_management(
            connection, session, device_management_event.ENROLLMENT,
            enrollment_payload,
        )
        queue_management(connection, session, device_management_event.CAPABILITY, {
            **local_manifest(), "observed_at": _now(),
        })
        materialize_existing_patient_roots(connection, session, db_path)
        events, roots, document_count, document_bytes = import_summary(connection, session)
        manifest = queue_management(
            connection, session, device_management_event.IMPORT_MANIFEST, {
                "patient_event_count": len(events),
                "patient_total_bytes": sum(len(row["payload"]) for row in events),
                "document_count": document_count,
                "document_total_bytes": document_bytes,
                "root_event_ids": roots,
                "target_device_id": target_device_id,
                "target_device_epoch": target_device_epoch,
            },
        )
        manifest_id = manifest["event"]["event_id"]
        _state_set(connection, "sync_import_manifest_id", manifest_id)
        _state_set(connection, "sync_import_status", "awaiting_decision")
        connection.execute(
            "INSERT INTO nostr_import_manifests"
            "(manifest_id, owner_id, direction, source_device_id, source_device_epoch, "
            "target_device_id, target_device_epoch, payload, status, created_at, updated_at) "
            "VALUES (?, ?, 'outbound', NULL, NULL, ?, ?, ?, 'awaiting_decision', ?, ?)",
            (manifest_id, session.owner_id, target_device_id, target_device_epoch,
             encrypt_json(
                 session.key, manifest["event"]["payload"],
                 f"nostr_import_manifest:{manifest_id}".encode(),
             ), _now(), _now()),
        )
        return manifest_id

    def queue_full_import(
        connection: Any, session: Any, manifest_id: str,
        *, include_resources: bool = True,
    ) -> tuple[int, int]:
        queued_patients = queued_documents = 0
        manifest = connection.execute(
            "SELECT target_device_id, target_device_epoch "
            "FROM nostr_import_manifests WHERE owner_id = ? AND manifest_id = ? "
            "AND direction = 'outbound'",
            (session.owner_id, manifest_id),
        ).fetchone()
        for row in connection.execute(
            "SELECT event_id FROM causal_patient_events WHERE state = 'accepted'"
        ).fetchall():
            cursor = connection.execute(
                "INSERT OR IGNORE INTO causal_patient_outbox(event_id) VALUES (?)",
                (row["event_id"],),
            )
            queued_patients += cursor.rowcount
            connection.execute(
                "DELETE FROM causal_patient_sent WHERE event_id = ?", (row["event_id"],)
            )
            connection.execute(
                "INSERT INTO nostr_full_import_items"
                "(manifest_id, item_type, item_id, status, queued_at) "
                "VALUES (?, 'patient_event', ?, 'queued', ?) "
                "ON CONFLICT(manifest_id, item_type, item_id) DO UPDATE SET "
                "status = 'queued', queued_at = excluded.queued_at",
                (manifest_id, row["event_id"], _now()),
            )
        for row in connection.execute(
            "SELECT resource_id, patient_id, payload FROM document_references "
            "WHERE owner_id = ?", (session.owner_id,)
        ).fetchall():
            existing = connection.execute(
                "SELECT event_id FROM nostr_document_outbox "
                "WHERE document_id = ? AND owner_id = ?",
                (row["resource_id"], session.owner_id),
            ).fetchone()
            if existing:
                connection.execute(
                    "UPDATE nostr_document_outbox SET sent_at = NULL "
                    "WHERE event_id = ?", (existing["event_id"],)
                )
                queued = True
            else:
                resource = deps.open_resource(
                    session.key, "document_references",
                    row["resource_id"], row["payload"],
                )
                queued = record_document_change(
                    connection, session, resource, row["patient_id"],
                    deps.blobs_dir, database_path=db_path,
                )
            if queued:
                queued_documents += 1
            connection.execute(
                "INSERT INTO nostr_full_import_items"
                "(manifest_id, item_type, item_id, status, queued_at) "
                "VALUES (?, 'document', ?, ?, ?) "
                "ON CONFLICT(manifest_id, item_type, item_id) DO UPDATE SET "
                "status = excluded.status, queued_at = excluded.queued_at",
                (manifest_id, row["resource_id"],
                 "queued" if queued else "skipped_limit", _now()),
            )
        if include_resources and manifest is not None:
            queue_import_resources(connection, session, manifest_id, manifest)
        return queued_patients, queued_documents

    def queue_import_resources(
        connection: Any, session: Any, manifest_id: str, manifest: Any,
    ) -> None:
        for row in connection.execute(
            "SELECT resource_id, created_at, payload FROM patients "
            "WHERE owner_id = ?", (session.owner_id,)
        ).fetchall():
            queue_import_resource_row(
                connection, session, manifest_id, manifest, "Patient",
                row, None, row["created_at"],
            )
        resource_tables = (
            ("Coverage", "coverages"),
            ("MedicationStatement", "medication_statements"),
        )
        for resource_type, table in resource_tables:
            for row in connection.execute(
                f"SELECT resource_id, patient_id, created_at, payload FROM {table} "
                "WHERE owner_id = ?", (session.owner_id,)
            ).fetchall():
                queue_import_resource_row(
                    connection, session, manifest_id, manifest, resource_type,
                    row, row["patient_id"], row["created_at"],
                )
        for row in connection.execute(
            "SELECT resource_id, patient_id, created_at, payload "
            "FROM document_references WHERE owner_id = ?",
            (session.owner_id,),
        ).fetchall():
            queue_import_resource_row(
                connection, session, manifest_id, manifest,
                "DocumentReference", row, row["patient_id"], row["created_at"],
            )

    def queue_import_resource_row(
        connection: Any, session: Any, manifest_id: str, manifest: Any,
        resource_type: str, row: Any, patient_id: str | None, created_at: str,
    ) -> None:
        table = {
            "Patient": "patients",
            "Coverage": "coverages",
            "MedicationStatement": "medication_statements",
            "DocumentReference": "document_references",
        }[resource_type]
        resource = deps.open_resource(
            session.key, table, row["resource_id"], row["payload"]
        )
        queue_management(
            connection, session, device_management_event.IMPORT_RESOURCE, {
                "manifest_id": manifest_id,
                "target_device_id": manifest["target_device_id"],
                "target_device_epoch": manifest["target_device_epoch"],
                "resource_type": resource_type,
                "resource_id": row["resource_id"],
                "patient_id": patient_id,
                "created_at": created_at,
                "resource": resource,
            }
        )
        connection.execute(
            "INSERT INTO nostr_full_import_items"
            "(manifest_id, item_type, item_id, status, queued_at) "
            "VALUES (?, ?, ?, 'queued', ?) "
            "ON CONFLICT(manifest_id, item_type, item_id) DO UPDATE SET "
            "status = 'queued', queued_at = excluded.queued_at",
            (manifest_id, resource_type, row["resource_id"], _now()),
        )

    def materialize_existing_patient_roots(
        connection: Any, session: Any, database_path: Path,
    ) -> None:
        previous = _state_get(connection, "sync_enabled")
        _state_set(connection, "sync_enabled", "1")
        for row in connection.execute(
            "SELECT resource_id, payload FROM patients WHERE owner_id = ?",
            (session.owner_id,),
        ).fetchall():
            if resource_heads(connection, row["resource_id"]):
                continue
            resource = deps.open_resource(
                session.key, "patients", row["resource_id"], row["payload"]
            )
            record_local_change(
                connection, session, row["resource_id"], "upsert", resource,
                database_path=database_path,
            )
            connection.execute(
                "DELETE FROM causal_patient_outbox WHERE event_id IN "
                "(SELECT event_id FROM causal_patient_events WHERE resource_id = ?)",
                (row["resource_id"],),
            )
        if previous is None:
            connection.execute(
                "DELETE FROM nostr_state WHERE key = 'sync_enabled'"
            )
        else:
            _state_set(connection, "sync_enabled", previous)

    def pairing_verification_code(identifier: str) -> str:
        return hashlib.sha256(identifier.encode("utf-8")).hexdigest()[:6].upper()

    def pairing_offer_payload(offer: PairingOffer) -> dict[str, Any]:
        data = {
            "version": offer.version, "nonce": offer.nonce, "npub": offer.npub,
            "verification_code": offer.verification_code,
            "group_id_hex": offer.group_id_hex, "device_id": offer.device_id,
            "device_epoch": offer.device_epoch, "fingerprint": offer.fingerprint,
            "app_version": offer.app_version, "protocol_min": offer.protocol_min,
            "protocol_max": offer.protocol_max,
            "created_at": offer.created_at.isoformat(),
            "expires_at": offer.expires_at.isoformat(),
        }
        if offer.replaces_device_id is not None:
            data["replaces_device_id"] = offer.replaces_device_id
        if offer.replaces_device_epoch is not None:
            data["replaces_device_epoch"] = offer.replaces_device_epoch
        if offer.replaces_signature is not None:
            data["replaces_signature"] = offer.replaces_signature
        return data

    def verify_pairing_offer(offer: PairingOffer) -> None:
        try:
            if offer.created_at.tzinfo is None or offer.expires_at.tzinfo is None:
                raise ValueError("timezone")
            expected = causal_device_approval.fingerprint(
                offer.device_id, offer.device_epoch
            )
            if not hmac.compare_digest(expected, offer.fingerprint):
                raise ValueError("fingerprint")
            replacement_fields = (
                offer.replaces_device_id,
                offer.replaces_device_epoch,
                offer.replaces_signature,
            )
            if any(replacement_fields) and not all(replacement_fields):
                raise ValueError("replacement")
            if all(replacement_fields):
                replacement = json.dumps(
                    {
                        "nonce": offer.nonce,
                        "device_id": offer.device_id,
                        "device_epoch": offer.device_epoch,
                        "replaces_device_id": offer.replaces_device_id,
                        "replaces_device_epoch": offer.replaces_device_epoch,
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=True,
                ).encode("ascii")
                Ed25519PublicKey.from_public_bytes(
                    bytes.fromhex(offer.replaces_device_id)
                ).verify(
                    bytes.fromhex(offer.replaces_signature),
                    PAIRING_REPLACEMENT_DOMAIN + replacement,
                )
            if not hmac.compare_digest(
                pairing_verification_code(offer.npub), offer.verification_code
            ):
                raise ValueError("verification_code")
            now = datetime.now(timezone.utc)
            created = offer.created_at.astimezone(timezone.utc)
            expires = offer.expires_at.astimezone(timezone.utc)
            if (
                created > now + timedelta(seconds=30)
                or created < now - PAIRING_OFFER_LIFETIME
                or expires <= now
                or expires > created + PAIRING_OFFER_LIFETIME
            ):
                raise ValueError("expiry")
            canonical = json.dumps(
                pairing_offer_payload(offer), sort_keys=True,
                separators=(",", ":"), ensure_ascii=True,
            ).encode("ascii")
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(offer.device_id)).verify(
                bytes.fromhex(offer.signature), PAIRING_OFFER_DOMAIN + canonical
            )
        except (InvalidSignature, ValueError, TypeError, OverflowError) as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_pairing_offer"
            ) from exc

    @app.post("/api/v1/nostr/pairing/offer", tags=["NOSTR"])
    def pairing_offer(
        request: PairingOfferRequest, session: SessionDependency, response: Response,
    ) -> dict[str, Any]:
        no_store(response)
        with transaction(db_path) as connection:
            deps.check_pairing_session(connection, session)
            ensure_tables(connection)
            if (
                management_gate(connection, session.owner_id) == "REVOKED"
                and _state_get(connection, "pairing_rotation_pending") != "1"
            ):
                raise HTTPException(
                    status.HTTP_403_FORBIDDEN, "device_authorization_revoked"
                )
        identity, npub = ensure_pairing_identities(session)
        group = None
        if request.creator:
            with transaction(db_path) as connection:
                ensure_tables(connection)
                group = _state_get(connection, "sync_group")
            group = host(
                "sync.ensure_group", {"group_id_hex": group} if group else {}
            )["group_id_hex"]
            with transaction(db_path) as connection:
                _state_set(connection, "sync_group", group)
                _state_set(connection, "sync_mode", "create")
        now = datetime.now(timezone.utc).replace(microsecond=0)
        payload = {
            "version": 1, "nonce": uuid.uuid4().hex[:32], "npub": npub,
            "verification_code": pairing_verification_code(npub),
            "group_id_hex": group, "device_id": identity.device_id,
            "device_epoch": identity.device_epoch,
            "fingerprint": causal_device_approval.fingerprint(
                identity.device_id, identity.device_epoch
            ),
            "app_version": APP_VERSION, "protocol_min": PROTOCOL_MIN,
            "protocol_max": PROTOCOL_MAX,
            "created_at": now.isoformat(), "expires_at": (
                now + PAIRING_OFFER_LIFETIME
            ).isoformat(),
        }
        previous = None
        identity_store = causal_identity_store(session)
        previous_paths = sorted(
            identity_store.path.parent.glob(
                f"{identity_store.path.name}.revoked.*"
            ),
            key=lambda path: path.stat().st_mtime_ns,
            reverse=True,
        )
        for previous_path in previous_paths:
            archived_store = causal_identity_store(session)
            archived_store.path = previous_path
            try:
                previous = archived_store.load()
            except (
                OSError,
                ValueError,
                CausalDeviceIdentityError,
                WindowsKeyWrapperError,
            ):
                continue
            break
        if previous is not None:
            payload["replaces_device_id"] = previous.device_id
            payload["replaces_device_epoch"] = previous.device_epoch
            replacement = json.dumps(
                {
                    "nonce": payload["nonce"],
                    "device_id": payload["device_id"],
                    "device_epoch": payload["device_epoch"],
                    "replaces_device_id": previous.device_id,
                    "replaces_device_epoch": previous.device_epoch,
                },
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=True,
            ).encode("ascii")
            payload["replaces_signature"] = previous.private_key.sign(
                PAIRING_REPLACEMENT_DOMAIN + replacement
            ).hex()
        canonical = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
        ).encode("ascii")
        payload["signature"] = identity.private_key.sign(
            PAIRING_OFFER_DOMAIN + canonical
        ).hex()
        with transaction(db_path) as connection:
            _state_set(connection, "pairing_active_offer_nonce", payload["nonce"])
            _state_set(connection, "pairing_active_offer_expires_at", payload["expires_at"])
        diagnostic(
            "pairing.offer.created",
            creator=request.creator,
            group_id_hex=group,
            device_id=identity.device_id,
            device_epoch=identity.device_epoch,
            protocol_min=payload["protocol_min"],
            protocol_max=payload["protocol_max"],
            offer_version=payload["version"],
        )
        return payload

    @app.post("/api/v1/nostr/pairing/rotate", tags=["NOSTR"])
    def pairing_rotate(request: PairingBootstrap, session: SessionDependency) -> dict[str, str]:
        """Issue a fresh local signing epoch, or resume an in-progress rotation."""
        reauth_revoked(session, request)
        identity_store = causal_identity_store(session)
        with transaction(db_path) as connection:
            ensure_tables(connection)
            local = connection.execute(
                "SELECT device_id, device_epoch FROM causal_local_device "
                "WHERE owner_id = ?", (session.owner_id,)
            ).fetchone()
            if local is None:
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "causal_identity_required"
                )
            if _state_get(connection, "pairing_rotation_pending") == "1":
                identity = identity_store.load()
                if (
                    identity.device_id != local["device_id"]
                    or identity.device_epoch != local["device_epoch"]
                ):
                    raise HTTPException(
                        status.HTTP_409_CONFLICT, "causal_identity_mismatch"
                    )
                diagnostic(
                    "pairing.rotate.resumed",
                    previous_device_id=identity.device_id,
                    previous_device_epoch=identity.device_epoch,
                )
                return {
                    "device_id": identity.device_id,
                    "device_epoch": identity.device_epoch,
                    "fingerprint": causal_device_approval.fingerprint(
                        identity.device_id, identity.device_epoch
                    ),
                }
            revoked = local and connection.execute(
                "SELECT 1 FROM causal_authorization_tombstones "
                "WHERE owner_id = ? AND device_id = ? AND device_epoch = ? "
                "AND status = 'REVOKED'",
                (session.owner_id, local["device_id"], local["device_epoch"]),
            ).fetchone()
            if not revoked and management_gate(
                connection, session.owner_id
            ) != "AUTHORIZED":
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "device_epoch_not_rotatable"
                )
            active_rotation_revocation = None
            active_rotation_group = _state_get(connection, "sync_group")
            if not revoked:
                if active_rotation_group is None:
                    raise HTTPException(
                        status.HTTP_409_CONFLICT, "sync_group_not_ready"
                    )
                event_id = _state_get(
                    connection, "pairing_rotation_revocation_event_id"
                )
                active_rotation_revocation = queue_management(
                    connection,
                    session,
                    device_management_event.REVOCATION,
                    {
                        "target_device_id": local["device_id"],
                        "target_device_epoch": local["device_epoch"],
                        "reason": "local_pairing_rotation",
                    },
                    event_id=event_id,
                )
                _state_set(
                    connection,
                    "pairing_rotation_revocation_event_id",
                    active_rotation_revocation["event"]["event_id"],
                )
        if active_rotation_revocation is not None:
            event_id = active_rotation_revocation["event"]["event_id"]
            with transaction(db_path) as connection:
                published = connection.execute(
                    "SELECT sent_at FROM nostr_management_outbox "
                    "WHERE event_id = ? AND owner_id = ?",
                    (event_id, session.owner_id),
                ).fetchone()
            if published is None:
                raise HTTPException(
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                    "pairing_rotation_revocation_unavailable",
                )
            if published["sent_at"] is None:
                sent = host("sync.send", {
                    "group_id_hex": active_rotation_group,
                    "payload": json.dumps(
                        active_rotation_revocation,
                        separators=(",", ":"),
                        sort_keys=True,
                    ),
                })
                if not sent.get("published"):
                    raise HTTPException(
                        status.HTTP_503_SERVICE_UNAVAILABLE,
                        "pairing_rotation_revocation_publish_failed",
                    )
                with transaction(db_path) as connection:
                    connection.execute(
                        "UPDATE nostr_management_outbox SET sent_at = ? "
                        "WHERE event_id = ? AND owner_id = ?",
                        (_now(), event_id, session.owner_id),
                    )
            with transaction(db_path) as connection:
                now = _now()
                event = active_rotation_revocation["event"]
                event_hash = device_management_event.event_hash(
                    active_rotation_revocation
                )
                connection.execute(
                    "UPDATE causal_device_approvals "
                    "SET status = 'revoked', revoked_at = ? "
                    "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                    (
                        now, session.owner_id, event["payload"]["target_device_id"],
                        event["payload"]["target_device_epoch"],
                    ),
                )
                connection.execute(
                    "INSERT INTO causal_authorization_tombstones"
                    "(owner_id, device_id, device_epoch, status, event_id, revoked_at) "
                    "VALUES (?, ?, ?, 'REVOKED', ?, ?) "
                    "ON CONFLICT(owner_id, device_id, device_epoch) DO UPDATE SET "
                    "event_id = excluded.event_id, revoked_at = excluded.revoked_at",
                    (
                        session.owner_id,
                        event["payload"]["target_device_id"],
                        event["payload"]["target_device_epoch"],
                        event["event_id"],
                        now,
                    ),
                )
                persist_revocation_marker(
                    db_path,
                    session.owner_id,
                    event["payload"]["target_device_id"],
                    event["payload"]["target_device_epoch"],
                    event["event_id"],
                    event_hash,
                    now,
                )
                _state_delete(
                    connection, "pairing_rotation_revocation_event_id"
                )
        with transaction(db_path) as connection:
            local = connection.execute(
                "SELECT device_id, device_epoch FROM causal_local_device "
                "WHERE owner_id = ?", (session.owner_id,)
            ).fetchone()
            if local is None:
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "causal_identity_required"
                )
            old_path = identity_store.path
            archived_path = Path(f"{old_path}.revoked.{local['device_epoch']}")
            if archived_path.exists():
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "device_epoch_archive_exists"
                )
            identity_store.path = archived_path
            if old_path.exists():
                os.replace(old_path, identity_store.path)
            identity_store.path = old_path
            try:
                identity = identity_store.create()
                connection.execute(
                    "UPDATE causal_local_device SET device_id = ?, device_epoch = ? "
                    "WHERE owner_id = ?",
                    (identity.device_id, identity.device_epoch, session.owner_id),
                )
                connection.execute(
                    "INSERT INTO causal_device_approvals"
                    "(owner_id, device_id, device_epoch, label, status, created_at, "
                    "approved_at, capabilities) VALUES (?, ?, ?, ?, 'pending', ?, '', ?)",
                    (session.owner_id, identity.device_id, identity.device_epoch,
                     "Re-paired local device", _now(),
                     json.dumps({**local_manifest(), "observed_at": _now()})),
                )
                deps.audit(
                    connection, session.owner_id, session.key, "CAUSAL_DEVICE_ROTATED", {
                        "previous_device_id": local["device_id"],
                        "previous_device_epoch": local["device_epoch"],
                        "device_id": identity.device_id,
                        "device_epoch": identity.device_epoch,
                    }
                )
                _state_set(connection, "pairing_rotation_pending", "1")
                _state_set(connection, "sync_import_status", "awaiting_remote_manifest")
                _state_set(connection, "sync_import_manifest_id", "")
                _state_delete(connection, "pairing_resumed_invite")
            except BaseException:
                old_path.unlink(missing_ok=True)
                if archived_path.exists():
                    os.replace(archived_path, old_path)
                raise
        return {
            "device_id": identity.device_id,
            "device_epoch": identity.device_epoch,
            "fingerprint": causal_device_approval.fingerprint(
                identity.device_id, identity.device_epoch
            ),
        }

    @app.post("/api/v1/nostr/pairing/bootstrap", tags=["NOSTR"])
    def pairing_bootstrap(
        request: PairingBootstrap, session: SessionDependency
    ) -> dict[str, Any]:
        reauth(session, request)
        identity, npub = ensure_pairing_identities(session)
        with transaction(db_path) as connection:
            deps.check_session(connection, session)
            ensure_tables(connection)
            existing = _state_get(connection, "sync_group")
        group = host(
            "sync.ensure_group",
            {"group_id_hex": existing} if existing else {},
        )["group_id_hex"]
        with transaction(db_path) as connection:
            ensure_tables(connection)
            _state_set(connection, "sync_group", group)
            _state_set(connection, "sync_mode", "create")
            _state_set(connection, "sync_enabled", "1")
            _state_set(connection, "document_sync_enabled", "1")
            if _state_get(connection, "sync_import_status") is None:
                _state_set(connection, "sync_import_status", "completed")
                _state_set(connection, "sync_import_mode", "NEW_ONLY")
            deps.audit(connection, session.owner_id, session.key, "NOSTR_FIRST_DEVICE_READY", {
                "group_id_hex": group,
            })
        return {
            "npub": npub, "group_id_hex": group,
            "device_id": identity.device_id, "device_epoch": identity.device_epoch,
            "fingerprint": causal_device_approval.fingerprint(
                identity.device_id, identity.device_epoch
            ),
            "sync_enabled": True,
        }

    @app.post("/api/v1/nostr/pairing/invite", tags=["NOSTR"])
    def pairing_invite(request: PairingInvite, session: SessionDependency) -> dict[str, Any]:
        diagnostic("pairing.invite.requested")
        reauth(session, request)
        ensure_pairing_identities(session)
        try:
            offer = PairingOffer.model_validate(request.offer)
        except ValueError as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_pairing_offer"
            ) from exc
        verify_pairing_offer(offer)
        if not hmac.compare_digest(request.fingerprint, offer.fingerprint):
            raise HTTPException(status.HTTP_409_CONFLICT, "pairing_fingerprint_mismatch")
        if offer.protocol_max < PROTOCOL_MIN or offer.protocol_min > PROTOCOL_MAX:
            raise HTTPException(status.HTTP_409_CONFLICT, "incompatible_pairing_protocol")
        group_id = offer.group_id_hex
        with transaction(db_path) as connection:
            deps.check_session(connection, session)
            ensure_tables(connection)
            persisted = _state_get(connection, "sync_group")
            if group_id and persisted and group_id != persisted:
                raise HTTPException(status.HTTP_409_CONFLICT, "sync_group_mismatch")
            if persisted:
                group_id = persisted
        with transaction(db_path) as connection:
            cursor = connection.execute(
                "INSERT OR IGNORE INTO nostr_pairing_offers_seen"
                "(nonce, device_id, device_epoch, used_at) VALUES (?, ?, ?, ?)",
                (offer.nonce, offer.device_id, offer.device_epoch, _now()),
            )
            if cursor.rowcount != 1:
                raise HTTPException(status.HTTP_409_CONFLICT, "pairing_offer_already_used")
        try:
            result = host(
                "sync.ensure_group",
                {"group_id_hex": group_id} if group_id else {},
            )
            group_id = result["group_id_hex"]
            invited = host("sync.invite_member", {
                "group_id_hex": group_id, "member_npub": offer.npub,
                "accept_undelivered": request.accept_undelivered,
            })
            if invited.get("operation") is None:
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "pairing_invite_unavailable"
                )
            diagnostic(
                "pairing.invite.host_succeeded",
                group_id_hex=group_id,
                target_device_id=offer.device_id,
                target_device_epoch=offer.device_epoch,
                resumed=bool(invited.get("resumed")),
            )
        except BaseException as exc:
            diagnostic(
                "pairing.invite.host_failed",
                group_id_hex=group_id,
                target_device_id=offer.device_id,
                code=exc.detail if isinstance(exc, HTTPException) else type(exc).__name__,
                message=str(getattr(exc, "message", exc)),
            )
            with transaction(db_path) as connection:
                connection.execute(
                    "DELETE FROM nostr_pairing_offers_seen WHERE nonce = ?",
                    (offer.nonce,),
                )
            raise
        with transaction(db_path) as connection:
            deps.check_session(connection, session)
            ensure_tables(connection)
            _state_set(connection, "sync_group", group_id)
            _state_set(connection, "sync_mode", "create")
            existing = connection.execute(
                "SELECT status, hidden_at FROM causal_device_approvals "
                "WHERE owner_id = ? "
                "AND device_id = ? AND device_epoch = ?",
                (session.owner_id, offer.device_id, offer.device_epoch),
            ).fetchone()
            if existing is None:
                connection.execute(
                    "INSERT INTO causal_device_approvals"
                    "(owner_id, device_id, device_epoch, label, status, created_at, approved_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (session.owner_id, offer.device_id, offer.device_epoch,
                     request.label, request.approval, _now(),
                     _now() if request.approval == "approved" else ""),
                )
            else:
                connection.execute(
                    "UPDATE causal_device_approvals "
                    "SET label = ?, status = ?, approved_at = ?, "
                    "revoked_at = NULL, hidden_at = NULL "
                    "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                    (
                        request.label,
                        request.approval,
                        datetime.now(timezone.utc).isoformat(timespec="microseconds")
                        if request.approval == "approved" else "",
                        session.owner_id,
                        offer.device_id,
                        offer.device_epoch,
                    ),
                )
            connection.execute(
                "DELETE FROM causal_authorization_tombstones "
                "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                (
                    session.owner_id,
                    offer.device_id,
                    offer.device_epoch,
                ),
            )
            if (
                offer.replaces_device_id is not None
                and offer.replaces_device_epoch is not None
                and offer.replaces_signature is not None
            ):
                superseded = queue_management(
                    connection,
                    session,
                    device_management_event.REVOCATION,
                    {
                        "target_device_id": offer.replaces_device_id,
                        "target_device_epoch": offer.replaces_device_epoch,
                        "reason": "superseded_device_epoch",
                    },
                )
                previous = connection.execute(
                    "SELECT 1 FROM causal_device_approvals "
                    "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                    (
                        session.owner_id,
                        offer.replaces_device_id,
                        offer.replaces_device_epoch,
                    ),
                ).fetchone()
                if previous is not None:
                    connection.execute(
                        "UPDATE causal_device_approvals "
                        "SET status = 'revoked', revoked_at = ?, "
                        "superseded_by_device_id = ?, superseded_by_device_epoch = ? "
                        "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                        (
                            _now(),
                            offer.device_id,
                            offer.device_epoch,
                            session.owner_id,
                            offer.replaces_device_id,
                            offer.replaces_device_epoch,
                        ),
                    )
                    connection.execute(
                        "INSERT INTO causal_authorization_tombstones"
                        "(owner_id, device_id, device_epoch, status, event_id, revoked_at) "
                        "VALUES (?, ?, ?, 'REVOKED', ?, ?) "
                        "ON CONFLICT(owner_id, device_id, device_epoch) DO UPDATE SET "
                        "event_id = excluded.event_id, revoked_at = excluded.revoked_at",
                        (
                            session.owner_id,
                            offer.replaces_device_id,
                            offer.replaces_device_epoch,
                            superseded["event"]["event_id"],
                            _now(),
                        ),
                    )
                else:
                    connection.execute(
                        "INSERT INTO causal_device_approvals"
                        "(owner_id, device_id, device_epoch, label, status, "
                        "created_at, approved_at, revoked_at, superseded_by_device_id, "
                        "superseded_by_device_epoch) "
                        "VALUES (?, ?, ?, 'Superseded local device', 'revoked', ?, ?, ?, ?, ?)",
                        (
                            session.owner_id,
                            offer.replaces_device_id,
                            offer.replaces_device_epoch,
                            _now(),
                            _now(),
                            _now(),
                            offer.device_id,
                            offer.device_epoch,
                        ),
                    )
            _state_set(
                connection,
                f"pairing_scanned_nonce:{offer.device_id}:{offer.device_epoch}",
                offer.nonce,
            )
            manifest_id = queue_pairing_material(
                connection, session,
                target_device_id=offer.device_id,
                target_device_epoch=offer.device_epoch,
                label=request.label,
            )
            if invited.get("resumed"):
                recovery_order = connection.execute(
                    "SELECT MIN(insert_order) AS n FROM nostr_sync_rejections "
                    "WHERE owner_id = ? AND group_id = ?",
                    (session.owner_id, group_id),
                ).fetchone()["n"]
                if recovery_order:
                    _state_set(
                        connection, "pairing_replay_from",
                        str(max(0, recovery_order - 1)),
                    )
            deps.audit(connection, session.owner_id, session.key, "NOSTR_PAIRING_INVITED", {
                "device_id": offer.device_id, "group_id_hex": group_id,
                "marmot_resumed": bool(invited.get("resumed")),
            })
            diagnostic(
                "pairing.invite.persisted",
                group_id_hex=group_id,
                target_device_id=offer.device_id,
                manifest_id=manifest_id,
                resumed=bool(invited.get("resumed")),
            )
        return {
            "group_id_hex": group_id,
            "device_status": request.approval,
            "manifest_id": manifest_id,
            "invite": invited,
        }

    @app.post("/api/v1/nostr/causal/devices/restore", tags=["NOSTR"])
    def causal_device_restore(
        request: CausalDeviceRestore, session: SessionDependency
    ) -> dict[str, str]:
        reauth(session, request)
        if is_superseded_local_epoch(
            session, request.device_id, request.device_epoch
        ):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "superseded_local_device_epoch",
            )
        with transaction(db_path) as connection:
            ensure_tables(connection)
            deps.check_session(connection, session)
            row = connection.execute(
                "SELECT status, revoked_at, superseded_by_device_id "
                "FROM causal_device_approvals "
                "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                (session.owner_id, request.device_id, request.device_epoch),
            ).fetchone()
            if row is None or row["status"] != "revoked":
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "device_not_revoked"
                )
            if row["superseded_by_device_id"] is not None:
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    "superseded_device_epoch",
                )
            envelope = queue_management(
                connection, session, device_management_event.RESTORATION, {
                    "target_device_id": request.device_id,
                    "target_device_epoch": request.device_epoch,
                    "reason": "owner_restored",
                },
            )
            diagnostic(
                "pairing.restore.queued",
                target_device_id=request.device_id,
                target_device_epoch=request.device_epoch,
                sequence=envelope["event"]["sequence"],
            )
        return {"status": "restore_queued"}

    @app.get("/api/v1/nostr/pairing/invites", tags=["NOSTR"])
    def pairing_invites(session: SessionDependency, response: Response) -> dict[str, Any]:
        no_store(response)
        with transaction(db_path) as connection:
            deps.check_pairing_session(connection, session)
            ensure_tables(connection)
            rotation_pending = (
                _state_get(connection, "pairing_rotation_pending") == "1"
            )
        if rotation_pending and run_lock.acquire(blocking=False):
            try:
                _sync_once(session)
            finally:
                run_lock.release()
        result = host("sync.pending_invites")
        invitations = result.get("invites") if isinstance(result, dict) else None
        if not isinstance(invitations, list):
            invitations = []
        unique = {
            (item.get("group_id_hex"), item.get("welcomer_account_id_hex"))
            : item for item in invitations
            if isinstance(item, dict)
            and isinstance(item.get("group_id_hex"), str)
            and len(item["group_id_hex"]) == 32
            and all(char in "0123456789abcdef" for char in item["group_id_hex"])
            and isinstance(item.get("welcomer_account_id_hex"), str)
            and isinstance(item.get("welcomer_npub"), str)
        }
        enriched = []
        with transaction(db_path) as connection:
            ensure_tables(connection)
            for item in unique.values():
                now = _now()
                welcomer = item.get("welcomer_account_id_hex")
                row = connection.execute(
                    "SELECT first_seen_at FROM nostr_pairing_invites_seen "
                    "WHERE owner_id = ? AND group_id_hex = ? "
                    "AND welcomer_account_id_hex IS ?",
                    (session.owner_id, item["group_id_hex"], welcomer),
                ).fetchone()
                if row is None:
                    connection.execute(
                        "INSERT INTO nostr_pairing_invites_seen"
                        "(owner_id, group_id_hex, welcomer_account_id_hex, "
                        "first_seen_at, last_seen_at) VALUES (?, ?, ?, ?, ?)",
                        (session.owner_id, item["group_id_hex"], welcomer, now, now),
                    )
                    first_seen = now
                else:
                    first_seen = row["first_seen_at"]
                    connection.execute(
                        "UPDATE nostr_pairing_invites_seen SET last_seen_at = ? "
                        "WHERE owner_id = ? AND group_id_hex = ? "
                        "AND welcomer_account_id_hex IS ?",
                        (now, session.owner_id, item["group_id_hex"], welcomer),
                    )
                welcomer_code = pairing_verification_code(item["welcomer_npub"])
                enriched.append({
                    **item,
                    "verification_code": welcomer_code,
                    "first_seen_at": first_seen,
                    "last_seen_at": now,
                })
        enriched.sort(key=lambda item: item["first_seen_at"], reverse=True)
        if rotation_pending:
            with transaction(db_path) as connection:
                resumed_raw = _state_get(connection, "pairing_resumed_invite")
            if resumed_raw:
                try:
                    resumed = json.loads(resumed_raw)
                except (TypeError, ValueError):
                    resumed = None
                if (
                    isinstance(resumed, dict)
                    and all(
                        not (
                            item.get("group_id_hex") == resumed.get("group_id_hex")
                            and item.get("welcomer_account_id_hex")
                            == resumed.get("welcomer_account_id_hex")
                        )
                        for item in enriched
                    )
                ):
                    enriched.append(resumed)
                    enriched.sort(
                        key=lambda item: item.get("first_seen_at", ""),
                        reverse=True,
                    )
        return {"invites": enriched}

    def is_superseded_local_epoch(session: Any, device_id: str, device_epoch: str) -> bool:
        local = causal_identity_store(session)
        current = local.load()
        if (
            current.device_id == device_id
            and current.device_epoch == device_epoch
        ):
            return False
        archived = Path(f"{local.path}.revoked.{device_epoch}")
        if not archived.is_file():
            return False
        local.path = archived
        try:
            identity = local.load()
        except (
            OSError,
            ValueError,
            CausalDeviceIdentityError,
            WindowsKeyWrapperError,
        ):
            return True
        return identity.device_id == device_id and identity.device_epoch == device_epoch

    @app.post("/api/v1/nostr/pairing/accept", tags=["NOSTR"])
    def pairing_accept(request: PairingAccept, session: SessionDependency) -> dict[str, Any]:
        diagnostic(
            "pairing.accept.requested",
            group_id_hex=request.group_id_hex,
            welcomer=request.expected_welcomer,
        )
        reauth_revoked(session, request)
        if not hmac.compare_digest(
            pairing_verification_code(request.expected_welcomer),
            request.verification_code,
        ):
            raise HTTPException(
                status.HTTP_409_CONFLICT, "pairing_verification_code_mismatch"
            )
        if not pairing_lock.acquire(blocking=False):
            raise HTTPException(status.HTTP_409_CONFLICT, "pairing_in_progress")
        try:
            with transaction(db_path) as connection:
                deps.check_pairing_session(connection, session)
                ensure_tables(connection)
                persisted = _state_get(connection, "sync_group")
                rotation_pending = (
                    _state_get(connection, "pairing_rotation_pending") == "1"
                )
                if (
                    management_gate(connection, session.owner_id) == "REVOKED"
                    and not rotation_pending
                ):
                    raise HTTPException(
                        status.HTTP_403_FORBIDDEN,
                        "device_authorization_revoked",
                    )
                if (
                    persisted
                    and persisted != request.group_id_hex
                    and not rotation_pending
                ):
                    raise HTTPException(status.HTTP_409_CONFLICT, "sync_group_mismatch")
                resumed_raw = _state_get(connection, "pairing_resumed_invite")
            resumed = None
            if resumed_raw:
                try:
                    candidate = json.loads(resumed_raw)
                    if (
                        candidate.get("group_id_hex") == request.group_id_hex
                        and candidate.get("welcomer_npub") == request.expected_welcomer
                    ):
                        resumed = candidate
                except (AttributeError, TypeError, ValueError):
                    resumed = None
            if resumed is not None:
                result = {
                    "group_id_hex": request.group_id_hex,
                    "welcomer_account_id_hex": resumed["welcomer_account_id_hex"],
                    "welcomer_npub": resumed["welcomer_npub"],
                }
            else:
                result = host("sync.accept_invite", {
                    "group_id_hex": request.group_id_hex,
                    "expected_welcomer": request.expected_welcomer,
                })
            with transaction(db_path) as connection:
                ensure_tables(connection)
                persisted = _state_get(connection, "sync_group")
                if (
                    persisted
                    and persisted != request.group_id_hex
                    and not rotation_pending
                ):
                    raise HTTPException(status.HTTP_409_CONFLICT, "sync_group_changed")
                _state_set(connection, "sync_group", request.group_id_hex)
                _state_set(connection, "sync_mode", "join")
                _state_set(connection, "sync_enabled", "1")
                _state_set(connection, "document_sync_enabled", "1")
                if _state_get(connection, "sync_import_status") is None:
                    _state_set(connection, "sync_import_status", "awaiting_remote_manifest")
                _state_set(connection, "pairing_welcomer_npub", result["welcomer_npub"])
                _state_set(
                    connection, "pairing_welcomer_account_id_hex",
                    result["welcomer_account_id_hex"],
                )
                _state_set(
                    connection,
                    "pairing_bootstrap_pending",
                    "0" if resumed is not None else "1",
                )
                if resumed is not None:
                    message_order = int(resumed["insert_order"])
                    _state_set(
                        connection, "pairing_replay_from", str(max(0, message_order - 1))
                    )
                    _state_delete(connection, "pairing_resumed_invite")
                if rotation_pending:
                    _state_set(connection, "pairing_rotation_pending", "0")
                    local = connection.execute(
                        "SELECT device_id, device_epoch FROM causal_local_device "
                        "WHERE owner_id = ?", (session.owner_id,)
                    ).fetchone()
                    if local is not None:
                        connection.execute(
                            "UPDATE causal_device_approvals "
                            "SET status = 'approved', approved_at = ?, revoked_at = NULL "
                            "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                            (_now(), session.owner_id, local["device_id"],
                             local["device_epoch"]),
                        )
                queue_management(connection, session, device_management_event.CAPABILITY, {
                    **local_manifest(), "observed_at": _now(),
                })
                deps.audit(connection, session.owner_id, session.key, "NOSTR_PAIRING_ACCEPTED", {
                    "group_id_hex": request.group_id_hex,
                    "welcomer": result["welcomer_account_id_hex"],
                })
                connection.execute(
                    "UPDATE nostr_pairing_invites_seen SET resolved_at = ?, "
                    "resolution = 'accepted' WHERE owner_id = ? AND group_id_hex = ? "
                    "AND welcomer_account_id_hex IS ?",
                    (_now(), session.owner_id, request.group_id_hex,
                     result["welcomer_account_id_hex"]),
                )
            diagnostic(
                "pairing.accept.completed",
                group_id_hex=request.group_id_hex,
                welcomer=request.expected_welcomer,
                bootstrap_pending=resumed is None,
            )
            return {
                "group_id_hex": request.group_id_hex,
                "welcomer": result["welcomer_npub"],
                "bootstrap_pending": resumed is None,
                "sync_enabled": True,
            }
        finally:
            pairing_lock.release()

    @app.post("/api/v1/nostr/pairing/decline", tags=["NOSTR"])
    def pairing_decline(
        request: PairingDecline, session: SessionDependency
    ) -> dict[str, Any]:
        reauth(session, request)
        with transaction(db_path) as connection:
            resumed_raw = _state_get(connection, "pairing_resumed_invite")
        resumed = None
        if resumed_raw:
            try:
                candidate = json.loads(resumed_raw)
                if candidate.get("group_id_hex") == request.group_id_hex:
                    resumed = candidate
            except (AttributeError, TypeError, ValueError):
                resumed = None
        if resumed is not None:
            result = {"declined": True, "group_id_hex": request.group_id_hex}
            with transaction(db_path) as connection:
                _state_delete(connection, "pairing_resumed_invite")
        else:
            result = host("sync.decline_invite", {"group_id_hex": request.group_id_hex})
        with transaction(db_path) as connection:
            ensure_tables(connection)
            connection.execute(
                "UPDATE nostr_pairing_invites_seen SET resolved_at = ?, "
                "resolution = 'declined' WHERE owner_id = ? AND group_id_hex = ?",
                (_now(), session.owner_id, request.group_id_hex),
            )
        audit(session, "NOSTR_PAIRING_DECLINED", {"group_id_hex": request.group_id_hex})
        return result

    @app.get("/api/v1/nostr/causal/devices", tags=["NOSTR"])
    def causal_devices(session: SessionDependency, response: Response) -> dict[str, Any]:
        no_store(response)
        with transaction(db_path) as connection:
            deps.check_session(connection, session)
            causal_device_approval.ensure_schema(connection)
            local = connection.execute(
                "SELECT device_id, device_epoch FROM causal_local_device WHERE owner_id = ?",
                (session.owner_id,),
            ).fetchone()
            protected = None
            try:
                protected = causal_identity_store(session).load()
            except FileNotFoundError:
                if local is not None:
                    raise HTTPException(
                        status.HTTP_409_CONFLICT, "causal_identity_unavailable"
                    )
            except (OSError, ValueError, CausalDeviceIdentityError, WindowsKeyWrapperError) as exc:
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "causal_identity_unavailable"
                ) from exc
            if protected:
                if local and (
                    protected.device_id != local["device_id"]
                    or protected.device_epoch != local["device_epoch"]
                ):
                    raise HTTPException(status.HTTP_409_CONFLICT, "causal_identity_mismatch")
                if local is None:
                    connection.execute(
                        "INSERT INTO causal_local_device"
                        "(owner_id, device_id, device_epoch) VALUES (?, ?, ?)",
                        (session.owner_id, protected.device_id, protected.device_epoch),
                    )
                    connection.execute(
                        "INSERT OR IGNORE INTO causal_device_approvals"
                        "(owner_id, device_id, device_epoch, label, status, "
                        "created_at, approved_at, capabilities) VALUES (?, ?, ?, ?, 'approved', ?, ?, ?)",
                        (session.owner_id, protected.device_id, protected.device_epoch,
                         "Local device", _now(), _now(),
                         json.dumps({**local_manifest(), "observed_at": _now()})),
                    )
                    local = {
                        "device_id": protected.device_id,
                        "device_epoch": protected.device_epoch,
                    }
            rows = connection.execute(
                "SELECT device_id, device_epoch, label, status, created_at, approved_at, "
                "revoked_at, last_seen_at, capabilities, superseded_by_device_id, "
                "superseded_by_device_epoch "
                "FROM causal_device_approvals WHERE owner_id = ? AND hidden_at IS NULL "
                "ORDER BY approved_at, device_id",
                (session.owner_id,),
            ).fetchall()
            devices = [
                {
                    "device_id": row["device_id"], "device_epoch": row["device_epoch"],
                    "fingerprint": causal_device_approval.fingerprint(row["device_id"], row["device_epoch"]),
                    "label": row["label"], "status": row["status"],
                    "created_at": row["created_at"] or row["approved_at"] or None,
                    "approved_at": row["approved_at"] or None, "revoked_at": row["revoked_at"],
                    "last_seen_at": row["last_seen_at"],
                    "capabilities": json.loads(row["capabilities"]) if row["capabilities"] else None,
                    "superseded": bool(
                        row["superseded_by_device_id"]
                        and row["superseded_by_device_epoch"]
                    ) or is_superseded_local_epoch(
                        session, row["device_id"], row["device_epoch"]
                    ),
                }
                for row in rows
            ]
            identity = None if local is None else {
                "device_id": local["device_id"], "device_epoch": local["device_epoch"],
                "fingerprint": causal_device_approval.fingerprint(local["device_id"], local["device_epoch"]),
            }
        return {"local": identity, "devices": devices}

    @app.post("/api/v1/nostr/causal/identity", tags=["NOSTR"])
    def causal_identity_create(request: ReauthBase, session: SessionDependency) -> dict[str, Any]:
        reauth(session, request)
        with transaction(db_path) as connection:
            deps.check_session(connection, session)
            causal_device_approval.ensure_schema(connection)
            existing = connection.execute(
                "SELECT 1 FROM causal_local_device WHERE owner_id = ?", (session.owner_id,)
            ).fetchone()
            if existing:
                try:
                    identity = causal_identity_store(session).load()
                except (OSError, ValueError, CausalDeviceIdentityError, WindowsKeyWrapperError) as exc:
                    raise HTTPException(
                        status.HTTP_409_CONFLICT, "causal_identity_unavailable"
                    ) from exc
                return {
                    "device_id": identity.device_id,
                    "device_epoch": identity.device_epoch,
                    "fingerprint": causal_device_approval.fingerprint(
                        identity.device_id, identity.device_epoch
                    ),
                    "existing": True,
                }
            try:
                identity = causal_identity_store(session).create()
            except FileExistsError:
                identity = causal_identity_store(session).load()
            connection.execute(
                "INSERT INTO causal_local_device(owner_id, device_id, device_epoch) VALUES (?, ?, ?)",
                (session.owner_id, identity.device_id, identity.device_epoch),
            )
            connection.execute(
                "INSERT INTO causal_device_approvals"
                "(owner_id, device_id, device_epoch, label, status, created_at, "
                "approved_at, capabilities) VALUES (?, ?, ?, ?, 'approved', ?, ?, ?)",
                (session.owner_id, identity.device_id, identity.device_epoch, "Local device",
                 _now(), _now(),
                 json.dumps({**local_manifest(), "observed_at": _now()})),
            )
            deps.audit(connection, session.owner_id, session.key, "CAUSAL_DEVICE_CREATED", {
                "device_id": identity.device_id, "device_epoch": identity.device_epoch,
            })
        return {
            "device_id": identity.device_id, "device_epoch": identity.device_epoch,
            "fingerprint": causal_device_approval.fingerprint(identity.device_id, identity.device_epoch),
        }

    @app.post("/api/v1/nostr/causal/devices/rename", tags=["NOSTR"])
    def causal_device_rename(
        request: CausalDeviceRename, session: SessionDependency
    ) -> dict[str, str]:
        reauth(session, request)
        with transaction(db_path) as connection:
            deps.check_session(connection, session)
            causal_device_approval.ensure_schema(connection)
            cursor = connection.execute(
                "UPDATE causal_device_approvals SET label = ? "
                "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                (request.label, session.owner_id, request.device_id, request.device_epoch),
            )
            if cursor.rowcount != 1:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "causal_device_not_found")
            deps.audit(connection, session.owner_id, session.key, "CAUSAL_DEVICE_RENAMED", {
                "device_id": request.device_id,
                "device_epoch": request.device_epoch,
                "label": request.label,
            })
        return {"status": "renamed", "label": request.label}

    @app.post("/api/v1/nostr/causal/devices/approve", tags=["NOSTR"])
    def causal_device_approve(request: CausalDeviceApproval, session: SessionDependency) -> dict[str, str]:
        reauth(session, request)
        try:
            expected = causal_device_approval.fingerprint(request.device_id, request.device_epoch)
        except ValueError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_causal_device") from exc
        if not hmac.compare_digest(expected, request.fingerprint):
            raise HTTPException(status.HTTP_409_CONFLICT, "causal_fingerprint_mismatch")
        with transaction(db_path) as connection:
            deps.check_session(connection, session)
            causal_device_approval.ensure_schema(connection)
            previous = connection.execute(
                "SELECT status, revoked_at FROM causal_device_approvals "
                "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                (session.owner_id, request.device_id, request.device_epoch),
            ).fetchone()
            if previous:
                if previous["status"] == "pending" and request.status == "approved":
                    connection.execute(
                        "UPDATE causal_device_approvals SET status = 'approved', approved_at = ?, "
                        "label = ?, slot_id_hex = ? WHERE owner_id = ? AND device_id = ? "
                        "AND device_epoch = ?",
                        (_now(), request.label, request.slot_id_hex, session.owner_id,
                         request.device_id, request.device_epoch),
                    )
                else:
                    raise HTTPException(
                        status.HTTP_409_CONFLICT, "causal_device_already_registered"
                    )
            else:
                connection.execute(
                    "INSERT INTO causal_device_approvals"
                    "(owner_id, device_id, device_epoch, label, status, created_at, approved_at, "
                    "slot_id_hex) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (session.owner_id, request.device_id, request.device_epoch, request.label,
                     request.status, _now(), _now() if request.status == "approved" else "",
                     request.slot_id_hex),
                )
            if request.status == "approved":
                queue_management(connection, session, device_management_event.ENROLLMENT, {
                    "target_device_id": request.device_id,
                    "target_device_epoch": request.device_epoch,
                    "label": request.label,
                })
            deps.audit(connection, session.owner_id, session.key, "CAUSAL_DEVICE_APPROVED", {
                "device_id": request.device_id, "device_epoch": request.device_epoch,
            })
        return {"fingerprint": expected, "status": request.status}

    @app.post("/api/v1/nostr/causal/devices/revoke", tags=["NOSTR"])
    def causal_device_revoke(request: CausalDeviceRevoke, session: SessionDependency) -> dict[str, str]:
        reauth(session, request)
        try:
            causal_device_approval.fingerprint(request.device_id, request.device_epoch)
        except ValueError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_causal_device") from exc
        with transaction(db_path) as connection:
            deps.check_session(connection, session)
            causal_device_approval.ensure_schema(connection)
            local = connection.execute(
                "SELECT 1 FROM causal_local_device WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                (session.owner_id, request.device_id, request.device_epoch),
            ).fetchone()
            if local:
                raise HTTPException(status.HTTP_409_CONFLICT, "cannot_revoke_local_causal_device")
            cursor = connection.execute(
                "UPDATE causal_device_approvals SET revoked_at = ? WHERE owner_id = ? "
                "AND device_id = ? AND device_epoch = ? AND revoked_at IS NULL",
                (_now(), session.owner_id, request.device_id, request.device_epoch),
            )
            if cursor.rowcount != 1:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "causal_device_not_approved")
            connection.execute(
                "UPDATE causal_device_approvals SET status = 'revoked' "
                "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                (session.owner_id, request.device_id, request.device_epoch),
            )
            queue_management(connection, session, device_management_event.REVOCATION, {
                "target_device_id": request.device_id,
                "target_device_epoch": request.device_epoch,
                "reason": "owner_revoked",
            })
            slot = request.slot_id_hex or connection.execute(
                "SELECT slot_id_hex FROM causal_device_approvals "
                "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                (session.owner_id, request.device_id, request.device_epoch),
            ).fetchone()["slot_id_hex"]
            if slot:
                connection.execute(
                    "INSERT OR IGNORE INTO nostr_pending_host_removals(slot_id_hex, requested_at) "
                    "VALUES (?, ?)", (slot, _now())
                )
            deps.audit(connection, session.owner_id, session.key, "CAUSAL_DEVICE_REVOKED", {
                "device_id": request.device_id, "device_epoch": request.device_epoch,
            })
        return {"status": "revoked"}

    @app.get("/api/v1/nostr/causal/management-gate", tags=["NOSTR"])
    def causal_management_gate(session: SessionDependency, response: Response) -> dict[str, str]:
        no_store(response)
        with transaction(db_path) as connection:
            ensure_tables(connection)
            return {"status": management_gate(connection, session.owner_id)}

    @app.get("/api/v1/nostr/capabilities", tags=["NOSTR"])
    def sync_capabilities(session: SessionDependency, response: Response) -> dict[str, Any]:
        no_store(response)
        with transaction(db_path) as connection:
            ensure_tables(connection)
            deps.check_session(connection, session)
            local = connection.execute(
                "SELECT device_id, device_epoch FROM causal_local_device WHERE owner_id = ?",
                (session.owner_id,),
            ).fetchone()
            peers = peer_compatibility(connection, session.owner_id)
            local_capability = {
                **local_manifest(),
                "compatibility": "compatible",
                "observed_at": _now(),
                "device_id": None if local is None else local["device_id"],
                "device_epoch": None if local is None else local["device_epoch"],
            }
            return {"local": local_capability, "peers": peers}

    @app.get("/api/v1/nostr/status", tags=["NOSTR"])
    def nostr_status(session: SessionDependency) -> dict[str, Any]:
        authorize(session)
        with transaction(db_path) as connection:
            ensure_tables(connection)
            npub = _state_get(connection, "npub")
            sync_enabled = _state_get(connection, "sync_enabled") == "1"
            mode = _state_get(connection, "sync_mode")
            group = _state_get(connection, "sync_group")
            pending = connection.execute(
                "SELECT COUNT(*) FROM causal_patient_outbox o LEFT JOIN causal_patient_sent s "
                "ON s.event_id = o.event_id WHERE s.event_id IS NULL"
            ).fetchone()[0]
            conflicts = sum(
                1 for row in connection.execute(
                    "SELECT DISTINCT resource_id FROM causal_patient_events "
                    "WHERE state = 'accepted'"
                )
                if read_patient_projection(connection, session.key, row[0])["conflicts"]
            )
            rejected = connection.execute(
                "SELECT COUNT(*) AS n FROM nostr_sync_rejections WHERE owner_id = ?",
                (session.owner_id,),
            ).fetchone()["n"]
            last_error = _state_get(connection, "sync_last_error")
            last_run = _state_get(connection, "sync_last_run")
            document_enabled = _state_get(connection, "document_sync_enabled") == "1"
            document_max_mib = int(
                _state_get(connection, "document_sync_max_mib") or DEFAULT_DOCUMENT_MAX_MIB
            )
            document_pending = connection.execute(
                "SELECT COUNT(*) FROM nostr_document_outbox WHERE sent_at IS NULL "
                "AND owner_id = ?", (session.owner_id,)
            ).fetchone()[0]
            document_last_error = _state_get(connection, "document_sync_last_error")
            authorization = management_gate(connection, session.owner_id)
            import_status = _state_get(connection, "sync_import_status")
            import_manifest_id = _state_get(connection, "sync_import_manifest_id")
        return {
            "host_available": bridge.available(),
            "identity_configured": npub is not None,
            "npub_hint": mask_npub(npub),
            "sync": {
                "enabled": sync_enabled,
                "mode": mode,
                "group_id": group,
                "group_ready": group is not None,
                "pending_outbound": pending,
                "conflicts": conflicts,
                "rejected": rejected,
                "last_run": last_run,
                "last_error": last_error,
                "authorization": authorization,
                "import_status": import_status,
                "import_manifest_id": import_manifest_id,
            },
            "documents": {
                "enabled": document_enabled,
                "max_mib": document_max_mib,
                "pending": document_pending,
                "last_error": document_last_error,
            },
        }

    @app.post("/api/v1/nostr/documents/settings", tags=["NOSTR"])
    def document_settings(request: DocumentSyncSettings, session: SessionDependency) -> dict[str, Any]:
        reauth(session, request)
        with transaction(db_path) as connection:
            deps.check_session(connection, session)
            ensure_tables(connection)
            _state_set(connection, "document_sync_enabled", "1")
            _state_set(connection, "document_sync_max_mib", str(request.max_mib))
            deps.audit(connection, session.owner_id, session.key, "NOSTR_DOCUMENT_SETTINGS", {
                "enabled": request.enabled, "max_mib": request.max_mib,
            })
        return {"enabled": True, "max_mib": request.max_mib}

    @app.get("/api/v1/nostr/diagnostics", tags=["NOSTR"])
    def diagnostic_status(session: SessionDependency) -> dict[str, Any]:
        with transaction(db_path) as connection:
            deps.check_pairing_session(connection, session)
        path = bridge.diagnostics.path
        return {
            "enabled": bridge.diagnostics.enabled(),
            "path": str(path),
            "size": path.stat().st_size if path.exists() else 0,
        }

    @app.post("/api/v1/nostr/diagnostics/settings", tags=["NOSTR"])
    def diagnostic_settings(
        request: DiagnosticSettings, session: SessionDependency
    ) -> dict[str, Any]:
        reauth_revoked(session, request)
        bridge.diagnostics.set_enabled(request.enabled)
        bridge.diagnostics.write(
            "diagnostics.setting.changed",
            enabled=request.enabled,
        )
        return {
            "enabled": request.enabled,
            "path": str(bridge.diagnostics.path),
        }

    @app.post("/api/v1/nostr/identity/create", tags=["NOSTR"])
    def identity_create(request: IdentityCreate, session: SessionDependency, response: Response) -> dict[str, Any]:
        reauth(session, request)
        result = host("identity.create", {"relays": active_relays()})
        cached_npub(session, result["npub"])
        audit(session, "NOSTR_IDENTITY_CREATED")
        no_store(response)
        return {"npub_hint": mask_npub(result["npub"])}

    @app.post("/api/v1/nostr/identity/reveal", tags=["NOSTR"])
    def identity_reveal(request: ReauthBase, session: SessionDependency, response: Response) -> dict[str, Any]:
        reauth(session, request)
        status_result = host("status")
        if not status_result.get("identity"):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no_identity")
        secret = host("identity.reveal_nsec")
        audit(session, "NOSTR_IDENTITY_REVEALED")
        no_store(response)
        return {"npub": status_result["npub"], "nsec": secret["nsec"]}

    @app.post("/api/v1/nostr/identity/export", tags=["NOSTR"])
    def identity_export(request: IdentityExport, session: SessionDependency, response: Response) -> dict[str, Any]:
        reauth(session, request)
        result = host("identity.export_nip49", {"passphrase": request.export_passphrase})
        audit(session, "NOSTR_IDENTITY_EXPORTED")
        no_store(response)
        return {"ncryptsec": result["ncryptsec"]}

    @app.post("/api/v1/nostr/identity/import", tags=["NOSTR"])
    def identity_import(request: IdentityImport, session: SessionDependency, response: Response) -> dict[str, Any]:
        reauth(session, request)
        result = host(
            "identity.import_nip49",
            {"encrypted": request.ncryptsec, "passphrase": request.export_passphrase,
             "relays": active_relays()},
        )
        cached_npub(session, result["npub"])
        audit(session, "NOSTR_IDENTITY_IMPORTED")
        no_store(response)
        return {"npub_hint": mask_npub(result["npub"])}

    def relay_rows() -> list[dict[str, Any]]:
        with transaction(db_path) as connection:
            relays(connection)
            return [
                {
                    "url": r["url"], "builtin": bool(r["builtin"]), "status": r["last_status"],
                    "last_checked": r["last_checked"], "latency_ms": r["last_latency_ms"],
                    "error": r["last_error"],
                }
                for r in connection.execute("SELECT * FROM nostr_relays ORDER BY added_at, url")
            ]

    @app.get("/api/v1/nostr/relays", tags=["NOSTR"])
    def list_relays(session: SessionDependency) -> list[dict[str, Any]]:
        authorize(session)
        return relay_rows()

    @app.post("/api/v1/nostr/relays", status_code=status.HTTP_201_CREATED, tags=["NOSTR"])
    def add_relay(request: RelayChange, session: SessionDependency) -> list[dict[str, Any]]:
        reauth(session, request)
        url = normalize_relay(request.url)
        with transaction(db_path) as connection:
            relays(connection)
            connection.execute(
                "INSERT OR IGNORE INTO nostr_relays(url, builtin, added_at) VALUES (?, 0, ?)",
                (url, _now()),
            )
            deps.audit(connection, session.owner_id, session.key, "NOSTR_RELAY_ADDED", {"relay": url})
        return relay_rows()

    @app.post("/api/v1/nostr/relays/remove", tags=["NOSTR"])
    def remove_relay(request: RelayChange, session: SessionDependency) -> list[dict[str, Any]]:
        reauth(session, request)
        url = normalize_relay(request.url)
        with transaction(db_path) as connection:
            current = relays(connection)
            if url not in current:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "relay_not_found")
            if len(current) == 1:
                raise HTTPException(status.HTTP_409_CONFLICT, "last_relay_cannot_be_removed")
            connection.execute("DELETE FROM nostr_relays WHERE url = ?", (url,))
            deps.audit(connection, session.owner_id, session.key, "NOSTR_RELAY_REMOVED", {"relay": url})
        return relay_rows()

    @app.post("/api/v1/nostr/relays/check", tags=["NOSTR"])
    def check_relays(session: SessionDependency) -> list[dict[str, Any]]:
        authorize(session)
        urls = active_relays()
        try:
            results = bridge.probe(urls)
        except MarmotHostError as exc:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, exc.code) from exc
        with transaction(db_path) as connection:
            for item in results:
                connection.execute(
                    "UPDATE nostr_relays SET last_status = ?, last_checked = ?, "
                    "last_latency_ms = ?, last_error = ? WHERE url = ?",
                    (item.get("status", "offline"), _now(), item.get("latency_ms"),
                     (item.get("error") or "")[:200] or None, item["url"]),
                )
        return relay_rows()

    @app.post("/api/v1/nostr/devices/link/start", tags=["NOSTR"])
    def link_start(request: ReauthBase, session: SessionDependency) -> dict[str, Any]:
        reauth(session, request)
        result = host("device.link.start")
        audit(session, "NOSTR_DEVICE_LINK_STARTED")
        return result

    @app.get("/api/v1/nostr/devices/link", tags=["NOSTR"])
    def link_snapshot(session: SessionDependency) -> dict[str, Any]:
        authorize(session)
        return host("device.link.snapshot")

    @app.post("/api/v1/nostr/devices/link/approve", tags=["NOSTR"])
    def link_approve(request: LinkApprove, session: SessionDependency) -> dict[str, Any]:
        reauth(session, request)
        result = host("device.link.approve", {"prompt_id": request.prompt_id, "label": request.label})
        audit(session, "NOSTR_DEVICE_LINK_APPROVED")
        return result

    @app.post("/api/v1/nostr/devices/link/confirm", tags=["NOSTR"])
    def link_confirm(session: SessionDependency) -> dict[str, Any]:
        authorize(session)
        result = host("device.link.confirm")
        audit(session, "NOSTR_DEVICE_LINK_CONFIRMED")
        return result

    @app.post("/api/v1/nostr/devices/link/cancel", tags=["NOSTR"])
    def link_cancel(session: SessionDependency) -> dict[str, Any]:
        authorize(session)
        return host("device.link.cancel")

    @app.get("/api/v1/nostr/devices", tags=["NOSTR"])
    def list_devices(session: SessionDependency) -> dict[str, Any]:
        authorize(session)
        return host("device.list")

    @app.post("/api/v1/nostr/devices/remove", tags=["NOSTR"])
    def remove_device(request: DeviceRemove, session: SessionDependency) -> dict[str, Any]:
        reauth(session, request)
        result: dict[str, Any] | None = None
        with transaction(db_path) as connection:
            ensure_tables(connection)
            deps.check_session(connection, session)
            match = connection.execute(
                "SELECT device_id, device_epoch, revoked_at FROM causal_device_approvals "
                "WHERE owner_id = ? AND (slot_id_hex = ? OR "
                "(device_id = ? AND device_epoch = ?))",
                (session.owner_id, request.slot_id_hex,
                 request.device_id or "", request.device_epoch or ""),
            ).fetchone()
            if match:
                if match["revoked_at"] is None:
                    cursor = connection.execute(
                        "UPDATE causal_device_approvals SET status = 'revoked', revoked_at = ? "
                        "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                        (_now(), session.owner_id, match["device_id"], match["device_epoch"]),
                    )
                    if cursor.rowcount:
                        queue_management(connection, session, device_management_event.REVOCATION, {
                            "target_device_id": match["device_id"],
                            "target_device_epoch": match["device_epoch"],
                            "reason": "owner_revoked",
                        })
                connection.execute(
                    "INSERT OR IGNORE INTO nostr_pending_host_removals(slot_id_hex, requested_at) "
                    "VALUES (?, ?)", (request.slot_id_hex, _now())
                )
                result = {"removal_pending": True}
            else:
                result = None
        if result is None:
            result = host("device.remove", {"slot_id_hex": request.slot_id_hex})
        audit(session, "NOSTR_DEVICE_REMOVAL_REQUESTED", {"slot_id_hex": request.slot_id_hex})
        return result

    @app.get("/api/v1/nostr/chat/messages", tags=["NOSTR"])
    def list_chat_messages(session: SessionDependency, response: Response) -> list[dict[str, Any]]:
        authorize(session)
        no_store(response)
        with transaction(db_path) as connection:
            ensure_tables(connection)
            rows = connection.execute(
                "SELECT event_id, direction, created_at, sent_at, payload FROM nostr_chat_messages "
                "WHERE owner_id = ? ORDER BY rowid", (session.owner_id,)
            ).fetchall()
            result = []
            for row in rows:
                stored = decrypt_json(
                    session.key, row["payload"],
                    f"nostr_chat:{row['event_id']}".encode(),
                )
                event = stored.get("event") if isinstance(stored.get("event"), dict) else stored
                result.append({
                    "event_id": row["event_id"], "direction": row["direction"],
                    "created_at": row["created_at"], "sent_at": row["sent_at"],
                    "text": event["text"],
                    "recipient_device_ids": event.get("recipient_device_ids", []),
                })
            return result

    @app.post("/api/v1/nostr/chat/messages", status_code=status.HTTP_201_CREATED, tags=["NOSTR"])
    def queue_chat_message(request: ChatMessage, session: SessionDependency) -> dict[str, str]:
        authorize(session)
        if not request.text.strip() or len(request.text.encode("utf-8")) > MAX_CHAT_BYTES:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_chat_message")
        with transaction(db_path) as connection:
            ensure_tables(connection)
            if _state_get(connection, "sync_enabled") != "1":
                raise HTTPException(status.HTTP_409_CONFLICT, "sync_not_enabled")
            identity = causal_identity_store(session).load()
            approved = compatible_active_devices(connection, session.owner_id)
            recipients = request.target_device_ids or approved
            if not recipients or any(item not in approved for item in recipients):
                raise HTTPException(status.HTTP_409_CONFLICT, "chat_recipient_not_approved")
            event = targeted_chat_event.sign({
                "v": 2, "kind": CHAT_KIND, "event_id": str(uuid.uuid4()),
                "origin": identity.device_id, "device_epoch": identity.device_epoch,
                "text": request.text, "recipient_device_ids": recipients,
                "synthetic": True, "created_at": _now(),
            }, identity.private_key)
            connection.execute(
                "INSERT INTO nostr_chat_messages(event_id, owner_id, direction, created_at, payload) "
                "VALUES (?, ?, 'sent', ?, ?)",
                (event["event"]["event_id"], session.owner_id, event["event"]["created_at"],
                 encrypt_json(
                     session.key, event,
                     f"nostr_chat:{event['event']['event_id']}".encode(),
                 )),
            )
        return {"event_id": event["event"]["event_id"]}

    @app.post("/api/v1/nostr/sync/enable", tags=["NOSTR"])
    def sync_enable(request: SyncEnable, session: SessionDependency) -> dict[str, Any]:
        authorize(session)
        try:
            identity = causal_identity_store(session).load()
        except (OSError, ValueError, CausalDeviceIdentityError, WindowsKeyWrapperError) as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, "causal_identity_required") from exc
        with transaction(db_path) as connection:
            deps.authorize_resource(connection, session, "Patient", "read")
            ensure_tables(connection)
            local = connection.execute(
                "SELECT device_id, device_epoch FROM causal_local_device WHERE owner_id = ?",
                (session.owner_id,),
            ).fetchone()
            if local is None:
                connection.execute(
                    "INSERT INTO causal_local_device(owner_id, device_id, device_epoch) VALUES (?, ?, ?)",
                    (session.owner_id, identity.device_id, identity.device_epoch),
                )
                connection.execute(
                    "INSERT OR IGNORE INTO causal_device_approvals"
                    "(owner_id, device_id, device_epoch, label, approved_at) VALUES (?, ?, ?, ?, ?)",
                    (session.owner_id, identity.device_id, identity.device_epoch, "Local device", _now()),
                )
            elif local["device_id"] != identity.device_id or local["device_epoch"] != identity.device_epoch:
                raise HTTPException(status.HTTP_409_CONFLICT, "causal_identity_mismatch")
            persisted_group = _state_get(connection, "sync_group")
        if persisted_group and request.group_id_hex and persisted_group != request.group_id_hex:
            raise HTTPException(status.HTTP_409_CONFLICT, "sync_group_mismatch")
        if request.mode == "join":
            if not request.group_id_hex:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY, "group_reference_required"
                )
            group = request.group_id_hex
            found = host("sync.find_group", {"group_id_hex": group})["group_id_hex"]
            if found != group:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "sync_group_not_found")
        else:
            group = host(
                "sync.ensure_group",
                {"group_id_hex": persisted_group or request.group_id_hex},
            )["group_id_hex"]
        with transaction(db_path) as connection:
            deps.authorize_resource(connection, session, "Patient", "read")
            ensure_tables(connection)
            if management_gate(connection, session.owner_id) != "AUTHORIZED":
                raise HTTPException(status.HTTP_403_FORBIDDEN, "device_authorization_revoked")
            _device_id(connection)
            _state_set(connection, "sync_enabled", "1")
            _state_set(connection, "sync_mode", request.mode)
            _state_set(connection, "document_sync_enabled", "1")
            if group:
                _state_set(connection, "sync_group", group)
            # Materialize existing patients as causal roots, but do not transport
            # them until FULL import is explicitly confirmed.
            materialize_existing_patient_roots(connection, session, db_path)
            manifest_id = _state_get(connection, "sync_import_manifest_id")
            if request.mode == "join":
                if manifest_id is None:
                    _state_set(connection, "sync_import_status", "awaiting_remote_manifest")
            elif manifest_id is None:
                local = connection.execute(
                    "SELECT device_id, device_epoch FROM causal_local_device WHERE owner_id = ?",
                    (session.owner_id,),
                ).fetchone()
                events, roots, document_count, document_bytes = import_summary(
                    connection, session
                )
                capability = {**local_manifest(), "observed_at": _now()}
                queue_management(connection, session, device_management_event.CAPABILITY, capability)
                envelope = queue_management(
                    connection, session, device_management_event.IMPORT_MANIFEST, {
                        "patient_event_count": len(events),
                        "patient_total_bytes": sum(len(row["payload"]) for row in events),
                        "document_count": document_count,
                        "document_total_bytes": document_bytes,
                        "root_event_ids": roots,
                        "target_device_id": local["device_id"],
                        "target_device_epoch": local["device_epoch"],
                    },
                )
                manifest_id = envelope["event"]["event_id"]
                _state_set(connection, "sync_import_manifest_id", manifest_id)
                _state_set(connection, "sync_import_status", "confirmation_required")
            deps.audit(connection, session.owner_id, session.key, "NOSTR_SYNC_ENABLED", {"mode": request.mode})
        return {
            "enabled": True, "mode": request.mode, "group_ready": group is not None,
            "manifest_id": manifest_id,
            "import_status": (
                "awaiting_remote_manifest" if request.mode == "join" and manifest_id is None
                else "confirmation_required"
            ),
        }

    @app.post("/api/v1/nostr/sync/import/request", tags=["NOSTR"])
    def sync_import_request(
        request: SyncImportRequest, session: SessionDependency
    ) -> dict[str, str]:
        reauth(session, request)
        with transaction(db_path) as connection:
            deps.check_session(connection, session)
            ensure_tables(connection)
            if _state_get(connection, "sync_mode") != "join":
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "sync_import_request_requires_joiner"
                )
            connection.execute(
                "DELETE FROM nostr_sync_rejections WHERE owner_id = ? "
                "AND (event_kind IN (?, ?) OR reason = 'management_sequence_invalid')",
                (
                    session.owner_id,
                    device_management_event.IMPORT_MANIFEST,
                    device_management_event.IMPORT_RESOURCE,
                ),
            )
            approved_sources = compatible_active_devices(connection, session.owner_id)
            source_device_id = request.source_device_id
            source_device_epoch = request.source_device_epoch
            if source_device_id is None or source_device_epoch is None:
                manifest_source = connection.execute(
                    "SELECT source_device_id, source_device_epoch "
                    "FROM nostr_import_manifests WHERE owner_id = ? AND manifest_id = ? "
                    "AND direction = 'inbound'",
                    (session.owner_id, request.manifest_id),
                ).fetchone()
                if manifest_source is not None:
                    source_device_id = manifest_source["source_device_id"]
                    source_device_epoch = manifest_source["source_device_epoch"]
                elif len(approved_sources) == 1:
                    peer = connection.execute(
                        "SELECT device_id, device_epoch FROM causal_device_approvals "
                        "WHERE owner_id = ? AND device_id = ? AND status = 'approved' "
                        "AND revoked_at IS NULL",
                        (session.owner_id, approved_sources[0]),
                    ).fetchone()
                    if peer is not None:
                        source_device_id = peer["device_id"]
                        source_device_epoch = peer["device_epoch"]
            if (
                source_device_id is None
                or source_device_epoch is None
                or source_device_id not in approved_sources
                or not causal_device_approval.is_approved(connection, session.owner_id, {
                    "device_id": source_device_id,
                    "device_epoch": source_device_epoch,
                })
            ):
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "sync_import_source_required"
                )
            manifest = connection.execute(
                "SELECT source_device_id, source_device_epoch, status "
                "FROM nostr_import_manifests WHERE owner_id = ? AND manifest_id = ? "
                "AND direction = 'inbound'",
                (session.owner_id, request.manifest_id),
            ).fetchone()
            if manifest is None:
                local = connection.execute(
                    "SELECT device_id, device_epoch FROM causal_local_device "
                    "WHERE owner_id = ?", (session.owner_id,)
                ).fetchone()
                placeholder = {
                    "patient_event_count": 0, "patient_total_bytes": 0,
                    "document_count": 0, "document_total_bytes": 0,
                    "root_event_ids": [], "target_device_id": local["device_id"],
                    "target_device_epoch": local["device_epoch"],
                }
                connection.execute(
                    "INSERT INTO nostr_import_manifests"
                    "(manifest_id, owner_id, direction, source_device_id, "
                    "source_device_epoch, target_device_id, target_device_epoch, "
                    "payload, status, created_at, updated_at) "
                    "VALUES (?, ?, 'inbound', ?, ?, ?, ?, ?, 'request_sent', ?, ?)",
                    (
                        request.manifest_id, session.owner_id,
                        source_device_id, source_device_epoch,
                        local["device_id"], local["device_epoch"],
                        encrypt_json(
                            session.key, placeholder,
                            f"nostr_import_manifest:{request.manifest_id}".encode(),
                        ), _now(), _now(),
                    ),
                )
            queue_management(
                connection, session, device_management_event.IMPORT_REQUEST, {
                    "manifest_id": request.manifest_id,
                    "source_device_id": source_device_id,
                    "source_device_epoch": source_device_epoch,
                }
            )
            connection.execute(
                "UPDATE nostr_import_manifests SET status = 'request_sent', "
                "decision_mode = 'FULL', updated_at = ? WHERE manifest_id = ?",
                (_now(), request.manifest_id),
            )
            _state_set(connection, "sync_import_manifest_id", request.manifest_id)
            _state_set(connection, "sync_import_status", "request_sent")
            _state_set(connection, "sync_import_mode", "FULL")
            deps.audit(connection, session.owner_id, session.key, "NOSTR_IMPORT_REQUESTED", {
                "manifest_id": request.manifest_id,
            })
        return {"manifest_id": request.manifest_id, "status": "request_sent"}

    @app.post("/api/v1/nostr/sync/import/approve", tags=["NOSTR"])
    def sync_import_approve(
        request: SyncImportRequest, session: SessionDependency
    ) -> dict[str, Any]:
        reauth(session, request)
        with transaction(db_path) as connection:
            deps.check_session(connection, session)
            ensure_tables(connection)
            manifest = connection.execute(
                "SELECT target_device_id, target_device_epoch, status "
                "FROM nostr_import_manifests WHERE owner_id = ? AND manifest_id = ? "
                "AND direction = 'outbound'",
                (session.owner_id, request.manifest_id),
            ).fetchone()
            if manifest is None or manifest["status"] != "request_pending":
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "sync_import_request_not_pending"
                )
            if not causal_device_approval.is_approved(connection, session.owner_id, {
                "device_id": manifest["target_device_id"],
                "device_epoch": manifest["target_device_epoch"],
            }):
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "import_target_not_approved"
                )
            queued_patients, queued_documents = queue_full_import(
                connection, session, request.manifest_id, include_resources=False
            )
            events, roots, document_count, document_bytes = import_summary(
                connection, session
            )
            authorized_event_ids = [
                row["event_id"]
                for row in connection.execute(
                    "SELECT i.item_id AS event_id FROM nostr_full_import_items i "
                    "WHERE i.manifest_id = ? AND i.item_type = 'patient_event'",
                    (request.manifest_id,),
                )
            ]
            authorized_event_ids.extend(
                row["event_id"]
                for row in connection.execute(
                    "SELECT o.event_id FROM nostr_full_import_items i "
                    "JOIN nostr_document_outbox o ON o.document_id = i.item_id "
                    "WHERE i.manifest_id = ? AND i.item_type = 'document' "
                    "AND o.owner_id = ?",
                    (request.manifest_id, session.owner_id),
                )
            )
            authorized_payload = {
                "patient_event_count": len(events),
                "patient_total_bytes": sum(len(row["payload"]) for row in events),
                "document_count": document_count,
                "document_total_bytes": document_bytes,
                "root_event_ids": roots,
                "authorized_event_ids": sorted(set(authorized_event_ids)),
                "target_device_id": manifest["target_device_id"],
                "target_device_epoch": manifest["target_device_epoch"],
            }
            try:
                queue_management(
                    connection, session, device_management_event.IMPORT_MANIFEST,
                    authorized_payload,
                    event_id=request.manifest_id,
                )
                queue_import_resources(
                    connection, session, request.manifest_id, manifest
                )
            except (TypeError, ValueError) as exc:
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "sync_import_payload_invalid"
                ) from exc
            connection.execute(
                "UPDATE nostr_import_manifests SET payload = ?, "
                "status = 'decided', decision_mode = 'FULL', updated_at = ? "
                "WHERE manifest_id = ?",
                (
                    encrypt_json(
                        session.key, authorized_payload,
                        f"nostr_import_manifest:{request.manifest_id}".encode(),
                    ), _now(), request.manifest_id,
                ),
            )
            connection.execute(
                "UPDATE nostr_import_manifests SET status = 'decided', "
                "decision_mode = 'FULL', updated_at = ? WHERE manifest_id = ?",
                (_now(), request.manifest_id),
            )
            _state_set(connection, "sync_import_manifest_id", request.manifest_id)
            _state_set(connection, "sync_import_status", "queued")
            _state_set(connection, "sync_import_mode", "FULL")
            deps.audit(connection, session.owner_id, session.key, "NOSTR_IMPORT_APPROVED", {
                "manifest_id": request.manifest_id,
            })
        return {
            "manifest_id": request.manifest_id, "status": "queued",
            "queued_patient_events": queued_patients,
            "queued_documents": queued_documents,
        }

    @app.post("/api/v1/nostr/sync/import/confirm", tags=["NOSTR"])
    def sync_import_confirm(request: SyncImportConfirm, session: SessionDependency) -> dict[str, Any]:
        reauth(session, request)
        queued_patients = queued_documents = 0
        with transaction(db_path) as connection:
            deps.check_session(connection, session)
            ensure_tables(connection)
            manifest_id = _state_get(connection, "sync_import_manifest_id")
            if manifest_id != request.manifest_id:
                raise HTTPException(status.HTTP_409_CONFLICT, "sync_import_manifest_mismatch")
            state = _state_get(connection, "sync_import_status")
            if state in {"completed", "queued"}:
                return {
                    "manifest_id": manifest_id, "mode": _state_get(connection, "sync_import_mode"),
                    "status": state, "queued_patient_events": 0, "queued_documents": 0,
                }
            if state != "confirmation_required":
                raise HTTPException(status.HTTP_409_CONFLICT, "sync_import_not_ready")
            mode = _state_get(connection, "sync_mode")
            if mode == "join":
                manifest = connection.execute(
                    "SELECT source_device_id, source_device_epoch FROM nostr_import_manifests "
                    "WHERE owner_id = ? AND manifest_id = ? AND direction = 'inbound'",
                    (session.owner_id, manifest_id),
                ).fetchone()
                if manifest is None or not causal_device_approval.is_approved(
                    connection, session.owner_id, {
                        "device_id": manifest["source_device_id"],
                        "device_epoch": manifest["source_device_epoch"],
                    },
                ):
                    raise HTTPException(
                        status.HTTP_409_CONFLICT, "pairing_fingerprint_required"
                    )
                queue_management(
                    connection, session, device_management_event.IMPORT_DECISION, {
                        "manifest_id": manifest_id, "mode": request.mode,
                    }
                )
                connection.execute(
                    "UPDATE nostr_import_manifests SET decision_mode = ?, "
                    "status = 'decision_queued', updated_at = ? WHERE manifest_id = ?",
                    (request.mode, _now(), manifest_id),
                )
                queued_patients = queued_documents = 0
            elif request.mode == "FULL":
                queued_patients, queued_documents = queue_full_import(
                    connection, session, manifest_id
                )
            _state_set(connection, "sync_import_mode", request.mode)
            _state_set(connection, "sync_import_status", "queued")
            deps.audit(connection, session.owner_id, session.key, "NOSTR_IMPORT_CONFIRMED", {
                "manifest_id": manifest_id, "mode": request.mode,
            })
        return {
            "manifest_id": request.manifest_id, "mode": request.mode, "status": "queued",
            "queued_patient_events": queued_patients, "queued_documents": queued_documents,
        }

    @app.get("/api/v1/nostr/sync/import/status", tags=["NOSTR"])
    def sync_import_status(session: SessionDependency, response: Response) -> dict[str, Any]:
        no_store(response)
        authorize(session)
        with transaction(db_path) as connection:
            ensure_tables(connection)
            pending_patients = connection.execute(
                "SELECT COUNT(*) FROM causal_patient_outbox o "
                "LEFT JOIN causal_patient_sent s ON s.event_id = o.event_id "
                "WHERE s.event_id IS NULL"
            ).fetchone()[0]
            pending_documents = connection.execute(
                "SELECT COUNT(*) FROM nostr_document_outbox WHERE owner_id = ? AND sent_at IS NULL",
                (session.owner_id,),
            ).fetchone()[0]
            state = _state_get(connection, "sync_import_status") or "not_started"
            if state == "queued" and pending_patients == 0 and pending_documents == 0:
                state = "completed"
                _state_set(connection, "sync_import_status", state)
            item_counts = {
                row["status"]: row["n"] for row in connection.execute(
                    "SELECT status, COUNT(*) AS n FROM nostr_full_import_items "
                    "WHERE manifest_id = ? GROUP BY status",
                    (_state_get(connection, "sync_import_manifest_id") or "",),
                )
            }
            manifest_row = connection.execute(
                "SELECT payload, direction, status, target_device_id, target_device_epoch "
                "FROM nostr_import_manifests "
                "WHERE owner_id = ? AND manifest_id = ?",
                (session.owner_id, _state_get(connection, "sync_import_manifest_id") or ""),
            ).fetchone()
            manifest = None if manifest_row is None else decrypt_json(
                session.key, manifest_row["payload"],
                f"nostr_import_manifest:{_state_get(connection, 'sync_import_manifest_id')}".encode(),
            )
            return {
                "manifest_id": _state_get(connection, "sync_import_manifest_id"),
                "mode": _state_get(connection, "sync_import_mode"), "status": state,
                "pending_patient_events": pending_patients,
                "pending_documents": pending_documents,
                "item_counts": item_counts,
                "manifest": manifest,
                "direction": None if manifest_row is None else manifest_row["direction"],
                "request_status": None if manifest_row is None else manifest_row["status"],
                "target_device_id": (
                    None if manifest_row is None else manifest_row["target_device_id"]
                ),
                "target_device_epoch": (
                    None if manifest_row is None else manifest_row["target_device_epoch"]
                ),
            }

    @app.post("/api/v1/nostr/sync/run", tags=["NOSTR"])
    def sync_run(session: SessionDependency) -> dict[str, Any]:
        with transaction(db_path) as connection:
            deps.check_pairing_session(connection, session)
        if not run_lock.acquire(blocking=False):
            raise HTTPException(status.HTTP_409_CONFLICT, "sync_in_progress")
        try:
            return _sync_once(session)
        finally:
            run_lock.release()

    @app.get("/api/v1/nostr/sync/rejections", tags=["NOSTR"])
    def sync_rejections(
        session: SessionDependency, response: Response
    ) -> list[dict[str, Any]]:
        no_store(response)
        authorize(session)
        with transaction(db_path) as connection:
            ensure_tables(connection)
            rows = connection.execute(
                "SELECT group_id, insert_order, recorded_at, reason, event_kind, event_id "
                "FROM nostr_sync_rejections WHERE owner_id = ? "
                "ORDER BY recorded_at DESC, insert_order DESC LIMIT 100",
                (session.owner_id,),
            ).fetchall()
            return [dict(row) for row in rows]

    @app.delete("/api/v1/nostr/sync/rejections", tags=["NOSTR"])
    def clear_sync_rejections(
        session: SessionDependency
    ) -> dict[str, int]:
        authorize(session)
        with transaction(db_path) as connection:
            ensure_tables(connection)
            cursor = connection.execute(
                "DELETE FROM nostr_sync_rejections WHERE owner_id = ?",
                (session.owner_id,),
            )
            deps.audit(
                connection, session.owner_id, session.key,
                "NOSTR_SYNC_REJECTIONS_CLEARED",
                {"count": cursor.rowcount},
            )
            return {"cleared": cursor.rowcount}

    @app.post("/api/v1/nostr/causal/devices/hide", tags=["NOSTR"])
    def hide_revoked_device(
        request: CausalDeviceRevoke, session: SessionDependency
    ) -> dict[str, str]:
        reauth(session, request)
        with transaction(db_path) as connection:
            ensure_tables(connection)
            local = connection.execute(
                "SELECT device_id, device_epoch FROM causal_local_device "
                "WHERE owner_id = ?", (session.owner_id,)
            ).fetchone()
            if local and (
                local["device_id"] == request.device_id
                and local["device_epoch"] == request.device_epoch
            ):
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "cannot_hide_local_causal_device"
                )
            cursor = connection.execute(
                "UPDATE causal_device_approvals SET hidden_at = ? "
                "WHERE owner_id = ? AND device_id = ? AND device_epoch = ? "
                "AND status = 'revoked'",
                (
                    _now(), session.owner_id, request.device_id,
                    request.device_epoch,
                ),
            )
            if cursor.rowcount != 1:
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "only_revoked_device_can_be_hidden"
                )
            deps.audit(
                connection, session.owner_id, session.key,
                "CAUSAL_DEVICE_HIDDEN", {
                    "device_id": request.device_id,
                    "device_epoch": request.device_epoch,
                },
            )
        return {"status": "hidden"}

    def rejection_reason(cause: Exception) -> str:
        if isinstance(cause, HTTPException):
            reason = str(cause.detail)
        elif isinstance(cause, KeyError):
            reason = f"missing_field_{cause.args[0]}"
        elif isinstance(cause, TypeError):
            reason = "invalid_sync_type"
        else:
            reason = str(cause)
        if not reason or len(reason) > 120 or not all(
            char.isalnum() or char in "._-" for char in reason
        ):
            return "invalid_sync_event"
        return reason

    def event_id_of(event: Any) -> str | None:
        if not isinstance(event, dict):
            return None
        candidate = event.get("event_id")
        if candidate is None and isinstance(event.get("event"), dict):
            candidate = event["event"].get("event_id")
        if candidate is None and isinstance(event.get("payload"), dict):
            candidate = event_id_of(event["payload"])
        return candidate if isinstance(candidate, str) and len(candidate) <= 64 else None

    def event_already_applied(session: Any, event_id: str | None) -> bool:
        if event_id is None:
            return False
        with transaction(db_path) as connection:
            return any((
                connection.execute(
                    "SELECT 1 FROM causal_patient_events "
                    "WHERE event_id = ? AND state = 'accepted'",
                    (event_id,),
                ).fetchone(),
                connection.execute(
                    "SELECT 1 FROM nostr_management_seen WHERE event_id = ?",
                    (event_id,),
                ).fetchone(),
                connection.execute(
                    "SELECT 1 FROM nostr_document_seen WHERE event_id = ?",
                    (event_id,),
                ).fetchone(),
                connection.execute(
                    "SELECT 1 FROM nostr_chat_messages WHERE event_id = ?",
                    (event_id,),
                ).fetchone(),
                connection.execute(
                    "SELECT 1 FROM nostr_fhir_resource_seen WHERE event_id = ?",
                    (event_id,),
                ).fetchone(),
            ))

    def record_rejection(
        session: Any, group: str, message_order: int, cause: Exception,
        event: Any = None,
    ) -> None:
        kind = event.get("event", {}).get("kind") if isinstance(event, dict) else None
        if kind is None and isinstance(event, dict):
            kind = event.get("kind")
        event_id = event_id_of(event)
        if kind is not None and (
            not isinstance(kind, str) or len(kind) > 160
        ):
            kind = None
        if event_id is not None and (
            not isinstance(event_id, str) or len(event_id) > 64
        ):
            event_id = None
        reason = rejection_reason(cause)
        diagnostic(
            "sync.event.rejected",
            group_id_hex=group,
            message_order=message_order,
            reason=reason,
            event_kind=kind,
            event_id=event_id,
            exception_type=type(cause).__name__,
        )
        with transaction(db_path) as connection:
            ensure_tables(connection)
            connection.execute(
                "INSERT OR IGNORE INTO nostr_sync_rejections"
                "(owner_id, group_id, insert_order, recorded_at, reason, event_kind, event_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (session.owner_id, group, message_order, _now(),
                 reason, kind, event_id),
            )

    def clear_rejection(session: Any, group: str, message_order: int) -> None:
        with transaction(db_path) as connection:
            connection.execute(
                "DELETE FROM nostr_sync_rejections WHERE owner_id = ? "
                "AND group_id = ? AND insert_order = ?",
                (session.owner_id, group, message_order),
            )

    def clear_rejection_for_event(session: Any, event_id: str | None) -> None:
        if not event_id:
            return
        with transaction(db_path) as connection:
            connection.execute(
                "DELETE FROM nostr_sync_rejections WHERE owner_id = ? "
                "AND event_id = ?", (session.owner_id, event_id),
            )

    def apply_fhir_resource_event(
        connection: Any, session: Any, event: dict[str, Any]
    ) -> None:
        table_by_type = {
            "Patient": "patients",
            "Coverage": "coverages",
            "MedicationStatement": "medication_statements",
            "DocumentReference": "document_references",
        }
        table = table_by_type[event["resource_type"]]
        existing = connection.execute(
            f"SELECT 1 FROM {table} WHERE owner_id = ? AND resource_id = ?",
            (session.owner_id, event["resource_id"]),
        ).fetchone()
        if event["operation"] == "tombstone":
            if existing and event["resource_type"] == "Coverage":
                connection.execute(
                    "UPDATE coverages SET payload = ? "
                    "WHERE owner_id = ? AND resource_id = ?",
                    (
                        deps.seal_resource(
                            session.key, table, event["resource_id"],
                            event["resource"],
                        ), session.owner_id, event["resource_id"],
                    ),
                )
            elif existing and event["resource_type"] == "MedicationStatement":
                connection.execute(
                    "UPDATE medication_statements SET payload = ? "
                    "WHERE owner_id = ? AND resource_id = ?",
                    (
                        deps.seal_resource(
                            session.key, table, event["resource_id"],
                            event["resource"],
                        ), session.owner_id, event["resource_id"],
                    ),
                )
            return
        if existing:
            assignments = ["created_at = ?"]
            values = [event["created_at"]]
            if event["resource_type"] != "DocumentReference":
                assignments.append("payload = ?")
                values.append(
                    deps.seal_resource(
                        session.key, table, event["resource_id"],
                        event["resource"],
                    )
                )
            if event["patient_id"] is not None and event["resource_type"] != "Patient":
                assignments.insert(1, "patient_id = ?")
                values.insert(1, event["patient_id"])
            values.extend((session.owner_id, event["resource_id"]))
            connection.execute(
                f"UPDATE {table} SET {', '.join(assignments)} "
                "WHERE owner_id = ? AND resource_id = ?",
                tuple(values),
            )
            return
        deps.record_resource(
            connection, session, event["resource_type"], event["resource_id"],
            event["patient_id"], event["resource"],
            created_at=event["created_at"],
        )

    def apply_pending_import_resources(session: Any) -> int:
        applied = 0
        with transaction(db_path) as connection:
            ensure_tables(connection)
            rows = connection.execute(
                "SELECT event_id, resource_type, resource_id, patient_id, "
                "CASE WHEN created_at = '' THEN received_at ELSE created_at END "
                "AS created_at, payload "
                "FROM nostr_import_resource_inbox WHERE owner_id = ? ORDER BY rowid",
                (session.owner_id,),
            ).fetchall()
            for row in rows:
                if row["patient_id"] is not None and connection.execute(
                    "SELECT 1 FROM patients WHERE owner_id = ? AND resource_id = ?",
                    (session.owner_id, row["patient_id"]),
                ).fetchone() is None:
                    continue
                resource = decrypt_json(
                    session.key, row["payload"],
                    f"nostr_import_resource:{row['event_id']}".encode(),
                )
                table = {
                    "Patient": "patients",
                    "Coverage": "coverages",
                    "MedicationStatement": "medication_statements",
                    "DocumentReference": "document_references",
                }[row["resource_type"]]
                existing = connection.execute(
                    f"SELECT 1 FROM {table} WHERE owner_id = ? AND resource_id = ?",
                    (session.owner_id, row["resource_id"]),
                ).fetchone()
                if row["resource_type"] == "DocumentReference" and existing is None:
                    continue
                if existing is None:
                    deps.record_resource(
                        connection, session, row["resource_type"],
                        row["resource_id"], row["patient_id"], resource,
                        created_at=row["created_at"],
                    )
                else:
                    if row["resource_type"] == "DocumentReference":
                        connection.execute(
                            "UPDATE document_references SET created_at = ? "
                            "WHERE owner_id = ? AND resource_id = ?",
                            (
                                row["created_at"], session.owner_id,
                                row["resource_id"],
                            ),
                        )
                    elif row["resource_type"] == "Patient":
                        connection.execute(
                            "UPDATE patients SET created_at = ?, payload = ? "
                            "WHERE owner_id = ? AND resource_id = ?",
                            (
                                row["created_at"],
                                deps.seal_resource(
                                    session.key, "patients",
                                    row["resource_id"], resource,
                                ),
                                session.owner_id, row["resource_id"],
                            ),
                        )
                    else:
                        sealed = deps.seal_resource(
                            session.key, table, row["resource_id"], resource
                        )
                        connection.execute(
                            f"UPDATE {table} SET created_at = ?, patient_id = ?, "
                            "payload = ? WHERE owner_id = ? AND resource_id = ?",
                            (
                                row["created_at"], row["patient_id"], sealed,
                                session.owner_id, row["resource_id"],
                            ),
                        )
                connection.execute(
                    "DELETE FROM nostr_import_resource_inbox WHERE event_id = ?",
                    (row["event_id"],),
                )
                applied += 1
        return applied

    def finish_import_manifests(session: Any) -> bool:
        finished = False
        with transaction(db_path) as connection:
            ensure_tables(connection)
            retry_pending(
                connection, session.key,
                authorize=lambda item: causal_device_approval.is_approved(
                    connection, session.owner_id, item
                ),
                project=_project_patient(session),
            )
            manifests = connection.execute(
                "SELECT manifest_id, payload, status FROM nostr_import_manifests "
                "WHERE owner_id = ? AND direction = 'inbound' "
                "AND status IN ('request_sent', 'decided', 'queued')",
                (session.owner_id,),
            ).fetchall()
            for manifest in manifests:
                payload = decrypt_json(
                    session.key, manifest["payload"],
                    f"nostr_import_manifest:{manifest['manifest_id']}".encode(),
                )
                authorized = payload.get("authorized_event_ids", [])
                if (
                    "authorized_event_ids" not in payload
                    or not isinstance(authorized, list)
                ):
                    continue
                if not authorized:
                    accepted_patients = set()
                    accepted_documents = set()
                else:
                    placeholders = ",".join("?" for _ in authorized)
                    accepted_patients = {
                        row["event_id"] for row in connection.execute(
                            f"SELECT event_id FROM causal_patient_events "
                            f"WHERE state = 'accepted' AND event_id IN ({placeholders})",
                            tuple(authorized),
                        )
                    }
                    accepted_documents = {
                        row["event_id"] for row in connection.execute(
                            f"SELECT event_id FROM nostr_document_seen "
                            f"WHERE event_id IN ({placeholders})",
                            tuple(authorized),
                        )
                    }
                pending_resources = connection.execute(
                    "SELECT 1 FROM nostr_import_resource_inbox "
                    "WHERE owner_id = ? AND manifest_id = ? LIMIT 1",
                    (session.owner_id, manifest["manifest_id"]),
                ).fetchone()
                if set(authorized) <= accepted_patients | accepted_documents and not pending_resources:
                    connection.execute(
                        "UPDATE nostr_import_manifests SET status = 'completed', "
                        "updated_at = ? WHERE manifest_id = ?",
                        (_now(), manifest["manifest_id"]),
                    )
                    _state_set(connection, "sync_import_manifest_id", manifest["manifest_id"])
                    _state_set(connection, "sync_import_status", "completed")
                    _state_set(connection, "sync_import_mode", "FULL")
                    finished = True
        return finished

    def apply_pending_documents(session: Any) -> int:
        applied = 0
        transfer_directory = Path(f"{deps.blobs_dir}.received")
        transfer_directory.mkdir(parents=True, exist_ok=True)
        with transaction(db_path) as connection:
            ensure_tables(connection)
            rows = connection.execute(
                "SELECT event_id, payload, authorized_for_import "
                "FROM nostr_document_inbox WHERE owner_id = ? "
                "ORDER BY received_at, rowid", (session.owner_id,)
            ).fetchall()
            for row in rows:
                envelope = decrypt_json(
                    session.key, row["payload"],
                    f"nostr_document_inbox:{row['event_id']}".encode(),
                )
                event = verify_document_event(envelope)
                deps.authorize_resource(connection, session, "DocumentReference", "write")
                if not row["authorized_for_import"] and not causal_device_approval.is_approved(
                    connection, session.owner_id, event
                ):
                    connection.execute(
                        "DELETE FROM nostr_document_inbox WHERE event_id = ?",
                        (row["event_id"],),
                    )
                    continue
                patient = connection.execute(
                    "SELECT 1 FROM patients WHERE owner_id = ? AND resource_id = ?",
                    (session.owner_id, event["patient_id"]),
                ).fetchone()
                if patient is None:
                    continue
                existing = connection.execute(
                    "SELECT 1 FROM document_references WHERE owner_id = ? AND resource_id = ?",
                    (session.owner_id, event["document_id"]),
                ).fetchone()
                if existing:
                    connection.execute(
                        "DELETE FROM nostr_document_inbox WHERE event_id = ?", (row["event_id"],)
                    )
                    continue
                ciphertext = base64.b64decode(event["ciphertext"], validate=True)
                transfer = TransferBlob(
                    event["object_id"], event["size"], event["sha256"],
                    base64.b64decode(event["transfer_key"], validate=True),
                )
                transfer_path = blob_path(transfer_directory, transfer.object_id)
                transfer_path.write_bytes(ciphertext)
                local_id: str | None = None
                try:
                    local_id, digest = import_transfer_blob(
                        transfer_path, transfer, deps.blobs_dir, session.key
                    )
                    if digest != event["sha256"]:
                        raise ValueError("document_digest_mismatch")
                    resource = json.loads(json.dumps(event["resource"]))
                    resource["content"][0]["attachment"]["url"] = (
                        "urn:lifeledger:blob:" + local_id
                    )
                    deps.record_resource(
                        connection, session, "DocumentReference", event["document_id"],
                        event["patient_id"], resource,
                        created_at=event.get("created_at"),
                    )
                    connection.execute(
                        "DELETE FROM nostr_document_inbox WHERE event_id = ?",
                        (row["event_id"],),
                    )
                    deps.audit(connection, session.owner_id, session.key, "NOSTR_DOCUMENT_APPLIED", {
                        "resource_id": event["document_id"], "event_id": event["event_id"],
                    })
                    applied += 1
                except BaseException:
                    if local_id:
                        blob_path(deps.blobs_dir, local_id).unlink(missing_ok=True)
                    raise
                finally:
                    transfer_path.unlink(missing_ok=True)
        return applied

    def apply_management(
        session: Any, envelope: dict[str, Any], *, marmot_sender: str | None = None,
    ) -> str:
        event = device_management_event.verify(envelope)
        digest = device_management_event.event_hash(envelope)
        with transaction(db_path) as connection:
            ensure_tables(connection)
            seen = connection.execute(
                "SELECT 1 FROM nostr_management_seen WHERE event_id = ?",
                (event["event_id"],),
            ).fetchone()
            if seen:
                return "duplicate"
            authority = connection.execute(
                "SELECT status, revoked_at, approved_at, label "
                "FROM causal_device_approvals "
                "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                (session.owner_id, event["device_id"], event["device_epoch"]),
            ).fetchone()
            bootstrap = False
            first_enrollment = False
            if authority is None or authority["status"] != "approved" or authority["revoked_at"]:
                marker = _state_get(
                    connection, "pairing_welcomer_account_id_hex"
                )
                marker_npub = _state_get(connection, "pairing_welcomer_npub")
                bootstrap_pending = _state_get(connection, "pairing_bootstrap_pending") == "1"
                local = connection.execute(
                    "SELECT device_id, device_epoch FROM causal_local_device "
                    "WHERE owner_id = ?", (session.owner_id,)
                ).fetchone()
                inviter_pending = (
                    authority is not None
                    and authority["status"] == "pending"
                    and not authority["revoked_at"]
                    and _state_get(connection, "pairing_inviter_device_id")
                    == event["device_id"]
                    and _state_get(connection, "pairing_inviter_device_epoch")
                    == event["device_epoch"]
                    and event["kind"] in {
                        device_management_event.ENROLLMENT,
                        device_management_event.CAPABILITY,
                        device_management_event.IMPORT_MANIFEST,
                    }
                )
                first_enrollment = (
                    bootstrap_pending
                    and marmot_sender in {
                        value for value in (marker, marker_npub) if value is not None
                    }
                    and event["kind"] == device_management_event.ENROLLMENT
                    and local is not None
                    and event["payload"].get("target_device_id") == local["device_id"]
                    and event["payload"].get("target_device_epoch") == local["device_epoch"]
                )
                self_revocation = (
                    authority is not None
                    and event["kind"] == device_management_event.REVOCATION
                    and event["payload"].get("target_device_id") == event["device_id"]
                    and event["payload"].get("target_device_epoch")
                    == event["device_epoch"]
                )
                if (
                    not inviter_pending
                    and not first_enrollment
                    and not self_revocation
                ):
                    raise PermissionError("management_device_not_approved")
                existing_chain = connection.execute(
                    "SELECT 1 FROM nostr_management_chain "
                    "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                    (session.owner_id, event["device_id"], event["device_epoch"]),
                ).fetchone()
                bootstrap = first_enrollment
            elif (
                _state_get(connection, "pairing_bootstrap_pending") == "1"
                and event["kind"] == device_management_event.ENROLLMENT
                and marmot_sender in {
                    value for value in (
                        _state_get(connection, "pairing_welcomer_account_id_hex"),
                        _state_get(connection, "pairing_welcomer_npub"),
                    ) if value is not None
                }
            ):
                local = connection.execute(
                    "SELECT device_id, device_epoch FROM causal_local_device "
                    "WHERE owner_id = ?", (session.owner_id,)
                ).fetchone()
                if (
                    local
                    and event["payload"].get("target_device_id") == local["device_id"]
                    and event["payload"].get("target_device_epoch") == local["device_epoch"]
                ):
                    first_enrollment = True
                    bootstrap = True
            payload = event["payload"]
            authorized_manifest = False
            if event["kind"] == device_management_event.IMPORT_RESOURCE:
                local_manifest_row = connection.execute(
                    "SELECT payload, status FROM nostr_import_manifests "
                    "WHERE owner_id = ? AND manifest_id = ? AND direction = 'inbound'",
                    (session.owner_id, payload["manifest_id"]),
                ).fetchone()
                if local_manifest_row is None or local_manifest_row["status"] not in {
                    "request_sent", "decided"
                }:
                    return "ignored"
                import_payload = decrypt_json(
                    session.key, local_manifest_row["payload"],
                    f"nostr_import_manifest:{payload['manifest_id']}".encode(),
                )
                authorized_manifest = bool(import_payload.get("authorized_event_ids"))
                if not authorized_manifest:
                    return "ignored"
            elif (
                event["kind"] == device_management_event.IMPORT_MANIFEST
                and "authorized_event_ids" in payload
            ):
                local = connection.execute(
                    "SELECT device_id, device_epoch FROM causal_local_device "
                    "WHERE owner_id = ?", (session.owner_id,)
                ).fetchone()
                authorized_manifest = bool(
                    authority
                    and authority["status"] == "approved"
                    and not authority["revoked_at"]
                    and local
                    and local["device_id"] == payload["target_device_id"]
                    and local["device_epoch"] == payload["target_device_epoch"]
                )
            chain = connection.execute(
                "SELECT last_sequence, last_hash FROM nostr_management_chain "
                "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                (session.owner_id, event["device_id"], event["device_epoch"]),
            ).fetchone()
            anchor_device = _state_get(
                connection, "pairing_bootstrap_anchor_device"
            )
            anchor_epoch = _state_get(
                connection, "pairing_bootstrap_anchor_epoch"
            )
            anchor_sequence = _state_get(
                connection, "pairing_bootstrap_anchor_sequence"
            )
            if (
                anchor_sequence
                and anchor_device == event["device_id"]
                and anchor_epoch == event["device_epoch"]
                and event["sequence"] < int(anchor_sequence)
            ):
                connection.execute(
                    "INSERT OR IGNORE INTO nostr_management_seen"
                    "(event_id, event_hash, received_at) VALUES (?, ?, ?)",
                    (event["event_id"], digest, _now()),
                )
                return "ignored"
            resume_anchor = False
            if (
                event["kind"] == device_management_event.ENROLLMENT
                and authority
                and authority["status"] == "approved"
                and not authority["revoked_at"]
                and chain
                and event["sequence"] > chain["last_sequence"] + 1
                and payload.get("pairing_nonce") == _state_get(
                    connection, "pairing_active_offer_nonce"
                )
                and datetime.fromisoformat(
                    _state_get(connection, "pairing_active_offer_expires_at") or "1970-01-01+00:00"
                ) > datetime.now(timezone.utc)
            ):
                local = connection.execute(
                    "SELECT device_id, device_epoch FROM causal_local_device "
                    "WHERE owner_id = ?", (session.owner_id,)
                ).fetchone()
                resume_anchor = bool(
                    local
                    and payload["target_device_id"] == local["device_id"]
                    and payload["target_device_epoch"] == local["device_epoch"]
                )
            if (
                resume_anchor
                or bootstrap
                or authorized_manifest
            ):
                expected_sequence = event["sequence"]
                expected_hash = event["previous_hash"]
            else:
                expected_sequence = (chain["last_sequence"] if chain else 0) + 1
                expected_hash = chain["last_hash"] if chain else "0" * 64
            if event["sequence"] != expected_sequence or not hmac.compare_digest(
                event["previous_hash"], expected_hash
            ):
                raise ValueError("management_sequence_invalid")
            if event["kind"] == device_management_event.ENROLLMENT:
                existing = connection.execute(
                    "SELECT status FROM causal_device_approvals WHERE owner_id = ? "
                    "AND device_id = ? AND device_epoch = ?",
                    (session.owner_id, payload["target_device_id"], payload["target_device_epoch"]),
                ).fetchone()
                if existing and existing["status"] == "revoked":
                    raise PermissionError("revoked_device_cannot_reenroll")
                if bootstrap:
                    enrolled_device_id = event["device_id"]
                    enrolled_device_epoch = event["device_epoch"]
                    enrolled_label = "Pairing inviter"
                    enrollment_status = "approved"
                else:
                    enrolled_device_id = payload["target_device_id"]
                    enrolled_device_epoch = payload["target_device_epoch"]
                    enrolled_label = payload["label"]
                    enrollment_status = (
                        "approved"
                        if authority is not None and authority["status"] == "approved"
                        else "pending"
                    )
                enrollment_approved_at = (
                    event["created_at"] if enrollment_status == "approved" else ""
                )
                connection.execute(
                    "INSERT INTO causal_device_approvals"
                    "(owner_id, device_id, device_epoch, label, status, created_at, approved_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(owner_id, device_id, device_epoch) DO NOTHING",
                    (session.owner_id, enrolled_device_id, enrolled_device_epoch,
                     enrolled_label, enrollment_status, event["created_at"],
                     enrollment_approved_at),
                )
                if bootstrap:
                    _state_set(
                        connection, "pairing_bootstrap_anchor_device",
                        event["device_id"],
                    )
                    _state_set(
                        connection, "pairing_bootstrap_anchor_epoch",
                        event["device_epoch"],
                    )
                    _state_set(
                        connection, "pairing_bootstrap_anchor_sequence",
                        str(event["sequence"]),
                    )
                    _state_set(connection, "pairing_rotation_pending", "0")
                    _state_set(connection, "pairing_bootstrap_pending", "0")
                    _state_set(connection, "pairing_inviter_device_id", event["device_id"])
                    _state_set(connection, "pairing_inviter_device_epoch", event["device_epoch"])
                    local = connection.execute(
                        "SELECT device_id, device_epoch FROM causal_local_device "
                        "WHERE owner_id = ?", (session.owner_id,)
                    ).fetchone()
                    manifest_id = str(uuid.uuid4())
                    placeholder = {
                        "patient_event_count": 0, "patient_total_bytes": 0,
                        "document_count": 0, "document_total_bytes": 0,
                        "root_event_ids": [], "target_device_id": local["device_id"],
                        "target_device_epoch": local["device_epoch"],
                    }
                    connection.execute(
                        "INSERT INTO nostr_import_manifests"
                        "(manifest_id, owner_id, direction, source_device_id, "
                        "source_device_epoch, target_device_id, target_device_epoch, "
                        "payload, status, created_at, updated_at) "
                        "VALUES (?, ?, 'inbound', ?, ?, ?, ?, ?, 'request_sent', ?, ?)",
                        (
                            manifest_id, session.owner_id, event["device_id"],
                            event["device_epoch"], local["device_id"],
                            local["device_epoch"],
                            encrypt_json(
                                session.key, placeholder,
                                f"nostr_import_manifest:{manifest_id}".encode(),
                            ), _now(), _now(),
                        ),
                    )
                    queue_management(
                        connection, session, device_management_event.IMPORT_REQUEST, {
                            "manifest_id": manifest_id,
                            "source_device_id": event["device_id"],
                            "source_device_epoch": event["device_epoch"],
                        }
                    )
                    _state_set(connection, "sync_import_manifest_id", manifest_id)
                    _state_set(connection, "sync_import_status", "request_sent")
                    _state_set(connection, "sync_import_mode", "FULL")
                elif resume_anchor:
                    _state_set(connection, "pairing_rotation_pending", "0")
                    queue_management(
                        connection, session, device_management_event.CAPABILITY, {
                            **local_manifest(), "observed_at": _now(),
                        }
                    )
            elif event["kind"] == device_management_event.REVOCATION:
                target = connection.execute(
                    "SELECT status, revoked_at, approved_at "
                    "FROM causal_device_approvals "
                    "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                    (
                        session.owner_id,
                        payload["target_device_id"],
                        payload["target_device_epoch"],
                    ),
                ).fetchone()
                if (
                    target is not None
                    and target["status"] == "approved"
                    and target["revoked_at"] is None
                    and target["approved_at"]
                    and target["approved_at"] > event["created_at"]
                ):
                    connection.execute(
                        "INSERT OR IGNORE INTO nostr_management_seen"
                        "(event_id, event_hash, received_at) VALUES (?, ?, ?)",
                        (event["event_id"], digest, _now()),
                    )
                    return "ignored"
                now = _now()
                diagnostic(
                    "pairing.revocation.applied",
                    source_device_id=event["device_id"],
                    source_device_epoch=event["device_epoch"],
                    target_device_id=event["payload"]["target_device_id"],
                    target_device_epoch=event["payload"]["target_device_epoch"],
                    sequence=event["sequence"],
                )
                connection.execute(
                    "INSERT INTO causal_device_approvals"
                    "(owner_id, device_id, device_epoch, label, status, created_at, approved_at, "
                    "revoked_at) VALUES (?, ?, ?, 'Revoked device', 'revoked', ?, ?, ?) "
                    "ON CONFLICT(owner_id, device_id, device_epoch) DO UPDATE SET "
                    "status = 'revoked', revoked_at = excluded.revoked_at",
                    (session.owner_id, payload["target_device_id"],
                     payload["target_device_epoch"], now, now, now),
                )
                connection.execute(
                    "INSERT INTO causal_authorization_tombstones"
                    "(owner_id, device_id, device_epoch, status, event_id, revoked_at) "
                    "VALUES (?, ?, ?, 'REVOKED', ?, ?) "
                    "ON CONFLICT(owner_id, device_id, device_epoch) DO UPDATE SET "
                    "event_id = excluded.event_id, revoked_at = excluded.revoked_at",
                    (session.owner_id, payload["target_device_id"],
                     payload["target_device_epoch"], event["event_id"], now),
                )
                local = connection.execute(
                    "SELECT device_id, device_epoch FROM causal_local_device "
                    "WHERE owner_id = ?", (session.owner_id,)
                ).fetchone()
                if (
                    local
                    and local["device_id"] == payload["target_device_id"]
                    and local["device_epoch"] == payload["target_device_epoch"]
                ):
                    persist_revocation_marker(
                        db_path, session.owner_id, local["device_id"],
                        local["device_epoch"], event["event_id"], digest, now,
                    )
            elif event["kind"] == device_management_event.RESTORATION:
                local = connection.execute(
                    "SELECT device_id, device_epoch FROM causal_local_device "
                    "WHERE owner_id = ?", (session.owner_id,)
                ).fetchone()
                connection.execute(
                    "UPDATE causal_device_approvals SET status = 'approved', "
                    "revoked_at = NULL, approved_at = ? WHERE owner_id = ? "
                    "AND device_id = ? AND device_epoch = ?",
                    (event["created_at"], session.owner_id,
                     payload["target_device_id"], payload["target_device_epoch"]),
                )
                connection.execute(
                    "DELETE FROM causal_authorization_tombstones "
                    "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                    (session.owner_id, payload["target_device_id"],
                     payload["target_device_epoch"]),
                )
                if (
                    local
                    and local["device_id"] == payload["target_device_id"]
                    and local["device_epoch"] == payload["target_device_epoch"]
                ):
                    revocation_marker_path(db_path).unlink(missing_ok=True)
                    _state_set(connection, "pairing_rotation_pending", "0")
                    _state_delete(connection, "pairing_resumed_invite")
                    diagnostic(
                        "pairing.restore.applied_local",
                        target_device_id=payload["target_device_id"],
                        target_device_epoch=payload["target_device_epoch"],
                    )
            elif event["kind"] == device_management_event.CAPABILITY:
                connection.execute(
                    "UPDATE causal_device_approvals SET capabilities = ?, last_seen_at = ? "
                    "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                    (json.dumps(payload, sort_keys=True), event["created_at"],
                     session.owner_id, event["device_id"], event["device_epoch"]),
                )
                followup_key = (
                    f"pairing_post_accept_followup:{event['device_id']}:"
                    f"{event['device_epoch']}"
                )
                if (
                    authority
                    and authority["status"] == "approved"
                    and not authority["revoked_at"]
                    and _state_get(connection, "sync_mode") == "create"
                    and (
                        event["device_id"],
                        event["device_epoch"],
                    ) != (
                        _state_get(connection, "pairing_inviter_device_id"),
                        _state_get(connection, "pairing_inviter_device_epoch"),
                    )
                    and _state_get(connection, followup_key) != "1"
                ):
                    queue_pairing_material(
                        connection, session,
                        target_device_id=event["device_id"],
                        target_device_epoch=event["device_epoch"],
                        label=authority["label"],
                    )
                    _state_set(connection, followup_key, "1")
                    recovery_order = connection.execute(
                        "SELECT MIN(insert_order) AS n FROM nostr_sync_rejections "
                        "WHERE owner_id = ? AND group_id = ?",
                        (session.owner_id, _state_get(connection, "sync_group")),
                    ).fetchone()["n"]
                    if recovery_order:
                        _state_set(
                            connection, "pairing_replay_from",
                            str(max(0, recovery_order - 1)),
                        )
            elif event["kind"] == device_management_event.IMPORT_MANIFEST:
                local = connection.execute(
                    "SELECT device_id, device_epoch FROM causal_local_device "
                    "WHERE owner_id = ?", (session.owner_id,)
                ).fetchone()
                addressed = (
                    local is not None
                    and payload["target_device_id"] == local["device_id"]
                    and payload["target_device_epoch"] == local["device_epoch"]
                )
                ignore_initial_manifest = (
                    _state_get(connection, "sync_import_status")
                    in {"request_sent", "queued", "completed"}
                    and "authorized_event_ids" not in payload
                )
                if addressed and not ignore_initial_manifest:
                    manifest_status = (
                        "completed"
                        if payload.get("authorized_event_ids") == []
                        else (
                            "request_sent"
                            if "authorized_event_ids" in payload
                            else "confirmation_required"
                        )
                    )
                    connection.execute(
                        "INSERT INTO nostr_import_manifests"
                        "(manifest_id, owner_id, direction, source_device_id, "
                        "source_device_epoch, target_device_id, target_device_epoch, "
                        "payload, status, created_at, updated_at) "
                        "VALUES (?, ?, 'inbound', ?, ?, ?, ?, ?, ?, ?, ?) "
                        "ON CONFLICT(manifest_id) DO UPDATE SET "
                        "source_device_id = excluded.source_device_id, "
                        "source_device_epoch = excluded.source_device_epoch, "
                        "target_device_id = excluded.target_device_id, "
                        "target_device_epoch = excluded.target_device_epoch, "
                        "payload = excluded.payload, "
                        "status = excluded.status, updated_at = excluded.updated_at",
                        (event["event_id"], session.owner_id, event["device_id"],
                         event["device_epoch"], payload["target_device_id"],
                         payload["target_device_epoch"],
                         encrypt_json(
                             session.key, payload,
                             f"nostr_import_manifest:{event['event_id']}".encode(),
                         ), manifest_status, _now(), _now()),
                    )
                    _state_set(connection, "sync_import_manifest_id", event["event_id"])
                    _state_set(connection, "sync_import_status", manifest_status)
                    _state_set(connection, "sync_import_mode", "")
            elif event["kind"] == device_management_event.IMPORT_DECISION:
                manifest = connection.execute(
                    "SELECT direction, target_device_id, target_device_epoch, status "
                    "FROM nostr_import_manifests WHERE owner_id = ? AND manifest_id = ?",
                    (session.owner_id, payload["manifest_id"]),
                ).fetchone()
                if manifest is None or manifest["direction"] != "outbound":
                    raise ValueError("import_decision_unknown_manifest")
                if (
                    event["device_id"] != manifest["target_device_id"]
                    or event["device_epoch"] != manifest["target_device_epoch"]
                    or not causal_device_approval.is_approved(connection, session.owner_id, event)
                ):
                    raise PermissionError("import_decision_device_not_approved")
                if manifest["status"] not in {"awaiting_decision", "decision_queued"}:
                    raise ValueError("import_decision_replay")
                connection.execute(
                    "UPDATE nostr_import_manifests SET decision_mode = ?, "
                    "status = 'decided', updated_at = ? WHERE manifest_id = ?",
                    (payload["mode"], _now(), payload["manifest_id"]),
                )
                if payload["mode"] == "FULL":
                    queue_full_import(connection, session, payload["manifest_id"])
                _state_set(connection, "sync_import_mode", payload["mode"])
                _state_set(connection, "sync_import_status", "queued")
            elif event["kind"] == device_management_event.IMPORT_REQUEST:
                local = connection.execute(
                    "SELECT device_id, device_epoch FROM causal_local_device "
                    "WHERE owner_id = ?", (session.owner_id,)
                ).fetchone()
                if (
                    local is None
                    or payload["source_device_id"] != local["device_id"]
                    or payload["source_device_epoch"] != local["device_epoch"]
                ):
                    return "ignored"
                manifest = connection.execute(
                    "SELECT direction, target_device_id, target_device_epoch "
                    "FROM nostr_import_manifests WHERE owner_id = ? AND manifest_id = ?",
                    (session.owner_id, payload["manifest_id"]),
                ).fetchone()
                if manifest is None:
                    events, roots, document_count, document_bytes = import_summary(
                        connection, session
                    )
                    summary_payload = {
                        "patient_event_count": len(events),
                        "patient_total_bytes": sum(
                            len(row["payload"]) for row in events
                        ),
                        "document_count": document_count,
                        "document_total_bytes": document_bytes,
                        "root_event_ids": roots,
                        "target_device_id": event["device_id"],
                        "target_device_epoch": event["device_epoch"],
                    }
                    connection.execute(
                        "INSERT INTO nostr_import_manifests"
                        "(manifest_id, owner_id, direction, source_device_id, "
                        "source_device_epoch, target_device_id, target_device_epoch, "
                        "payload, status, created_at, updated_at) "
                        "VALUES (?, ?, 'outbound', ?, ?, ?, ?, ?, 'request_pending', ?, ?)",
                        (
                            payload["manifest_id"], session.owner_id,
                            local["device_id"], local["device_epoch"],
                            event["device_id"], event["device_epoch"],
                            encrypt_json(
                                session.key, summary_payload,
                                f"nostr_import_manifest:{payload['manifest_id']}".encode(),
                            ), _now(), _now(),
                        ),
                    )
                    manifest = {"direction": "outbound"}
                elif (
                    manifest is None
                    or manifest["direction"] != "outbound"
                    or event["device_id"] != manifest["target_device_id"]
                    or event["device_epoch"] != manifest["target_device_epoch"]
                    or not causal_device_approval.is_approved(
                        connection, session.owner_id, event
                    )
                ):
                    raise PermissionError("import_request_device_not_approved")
                connection.execute(
                    "UPDATE nostr_import_manifests SET status = 'request_pending', "
                    "decision_mode = 'FULL', updated_at = ? WHERE manifest_id = ?",
                    (_now(), payload["manifest_id"]),
                )
                _state_set(connection, "sync_import_manifest_id", payload["manifest_id"])
                _state_set(connection, "sync_import_status", "request_pending")
                _state_set(connection, "sync_import_mode", "FULL")
                if causal_device_approval.is_approved(
                    connection, session.owner_id, event
                ):
                    queued_patients, queued_documents = queue_full_import(
                        connection, session, payload["manifest_id"],
                        include_resources=False,
                    )
                    events_for_manifest, roots, document_count, document_bytes = (
                        import_summary(connection, session)
                    )
                    authorized_payload = {
                        "patient_event_count": len(events_for_manifest),
                        "patient_total_bytes": sum(
                            len(row["payload"]) for row in events_for_manifest
                        ),
                        "document_count": document_count,
                        "document_total_bytes": document_bytes,
                        "root_event_ids": roots,
                        "authorized_event_ids": [
                            row["event_id"] for row in connection.execute(
                                "SELECT event_id FROM causal_patient_events "
                                "WHERE state = 'accepted'"
                            )
                        ],
                        "target_device_id": event["device_id"],
                        "target_device_epoch": event["device_epoch"],
                    }
                    authorized_payload["authorized_event_ids"].extend(
                        row["event_id"] for row in connection.execute(
                            "SELECT event_id FROM nostr_document_outbox "
                            "WHERE owner_id = ?", (session.owner_id,)
                        )
                    )
                    authorized_payload["authorized_event_ids"] = sorted(
                        set(authorized_payload["authorized_event_ids"])
                    )
                    queue_management(
                        connection, session, device_management_event.IMPORT_MANIFEST,
                        authorized_payload, event_id=payload["manifest_id"],
                    )
                    queue_import_resources(
                        connection, session, payload["manifest_id"], {
                            "target_device_id": event["device_id"],
                            "target_device_epoch": event["device_epoch"],
                        },
                    )
                    connection.execute(
                        "UPDATE nostr_import_manifests SET payload = ?, "
                        "status = 'decided', updated_at = ? WHERE manifest_id = ?",
                        (
                            encrypt_json(
                                session.key, authorized_payload,
                                f"nostr_import_manifest:{payload['manifest_id']}".encode(),
                            ), _now(), payload["manifest_id"],
                        ),
                    )
                    _state_set(connection, "sync_import_status", "queued")
            elif event["kind"] == device_management_event.IMPORT_RESOURCE:
                local = connection.execute(
                    "SELECT device_id, device_epoch FROM causal_local_device "
                    "WHERE owner_id = ?", (session.owner_id,)
                ).fetchone()
                manifest = connection.execute(
                    "SELECT 1 FROM nostr_import_manifests WHERE owner_id = ? "
                    "AND manifest_id = ? AND direction = 'inbound' "
                    "AND status IN ('request_sent', 'decision_queued', 'decided')",
                    (session.owner_id, payload["manifest_id"]),
                ).fetchone()
                addressed = (
                    local is not None
                    and payload["target_device_id"] == local["device_id"]
                    and payload["target_device_epoch"] == local["device_epoch"]
                )
                if manifest is not None and addressed:
                    connection.execute(
                        "INSERT OR IGNORE INTO nostr_import_resource_inbox"
                        "(event_id, owner_id, manifest_id, resource_type, resource_id, "
                        "patient_id, created_at, received_at, payload) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            event["event_id"], session.owner_id, payload["manifest_id"],
                            payload["resource_type"], payload["resource_id"],
                            payload["patient_id"],
                            payload.get("created_at") or event["created_at"], _now(),
                            encrypt_json(
                                session.key, payload["resource"],
                                f"nostr_import_resource:{event['event_id']}".encode(),
                            ),
                        ),
                    )
            connection.execute(
                "INSERT INTO nostr_management_seen(event_id, event_hash, received_at) "
                "VALUES (?, ?, ?)", (event["event_id"], digest, _now())
            )
            connection.execute(
                "INSERT INTO nostr_management_chain"
                "(owner_id, device_id, device_epoch, last_sequence, last_hash) "
                "VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(owner_id, device_id, device_epoch) "
                "DO UPDATE SET last_sequence = excluded.last_sequence, "
                "last_hash = excluded.last_hash",
                (session.owner_id, event["device_id"], event["device_epoch"],
                 event["sequence"], digest),
            )
            connection.execute(
                "UPDATE causal_device_approvals SET last_seen_at = ? "
                "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                (event["created_at"], session.owner_id, event["device_id"],
                 event["device_epoch"]),
            )
            deps.audit(connection, session.owner_id, session.key, "NOSTR_DEVICE_MANAGEMENT_APPLIED", {
                "event_id": event["event_id"], "kind": event["kind"],
            })
            diagnostic(
                "sync.management.applied",
                event_kind=event["kind"],
                event_id=event["event_id"],
                device_id=event["device_id"],
                device_epoch=event["device_epoch"],
                sequence=event["sequence"],
            )
        return "accepted"

    def remember_resumed_pairing_invite(
        session: Any, envelope: dict[str, Any], *,
        marmot_sender: str | None, group_id_hex: str, insert_order: int,
    ) -> dict[str, Any] | None:
        try:
            event = device_management_event.verify(envelope)
        except (ValueError, KeyError, TypeError):
            return None
        if event["kind"] != device_management_event.ENROLLMENT:
            return None
        with transaction(db_path) as connection:
            ensure_tables(connection)
            if _state_get(connection, "pairing_rotation_pending") != "1":
                return None
            local = connection.execute(
                "SELECT device_id, device_epoch FROM causal_local_device "
                "WHERE owner_id = ?", (session.owner_id,)
            ).fetchone()
            payload = event["payload"]
            active_nonce = _state_get(
                connection, "pairing_active_offer_nonce"
            )
            expires_at = _state_get(
                connection, "pairing_active_offer_expires_at"
            )
            authority = connection.execute(
                "SELECT status, revoked_at FROM causal_device_approvals "
                "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                (session.owner_id, event["device_id"], event["device_epoch"]),
            ).fetchone()
            welcomer_id = _state_get(
                connection, "pairing_welcomer_account_id_hex"
            )
            welcomer_npub = _state_get(connection, "pairing_welcomer_npub")
            if (
                local is None
                or payload.get("target_device_id") != local["device_id"]
                or payload.get("target_device_epoch") != local["device_epoch"]
                or not active_nonce
                or payload.get("pairing_nonce") != active_nonce
                or expires_at is None
                or datetime.fromisoformat(expires_at) <= datetime.now(timezone.utc)
                or authority is None
                or authority["status"] != "approved"
                or authority["revoked_at"]
                or marmot_sender not in {
                    value for value in (welcomer_id, welcomer_npub) if value
                }
                or welcomer_id is None
                or welcomer_npub is None
            ):
                return None
            existing_raw = _state_get(connection, "pairing_resumed_invite")
            first_seen_at = _now()
            if existing_raw:
                try:
                    existing = json.loads(existing_raw)
                    if (
                        existing.get("group_id_hex") == group_id_hex
                        and existing.get("welcomer_account_id_hex") == welcomer_id
                    ):
                        first_seen_at = existing.get("first_seen_at", first_seen_at)
                except (AttributeError, TypeError, ValueError):
                    pass
            resumed = {
                "group_id_hex": group_id_hex,
                "welcomer_account_id_hex": welcomer_id,
                "welcomer_npub": welcomer_npub,
                "verification_code": pairing_verification_code(welcomer_npub),
                "first_seen_at": first_seen_at,
                "last_seen_at": _now(),
                "insert_order": insert_order,
                "resumed": True,
            }
            _state_set(
                connection, "pairing_resumed_invite",
                json.dumps(resumed, sort_keys=True, separators=(",", ":")),
            )
            return resumed

    def _sync_once(session: Any) -> dict[str, Any]:
        correlation_id = uuid.uuid4().hex
        started_at = time.monotonic()
        diagnostic("sync.run.started", correlation_id=correlation_id)
        with transaction(db_path) as connection:
            ensure_tables(connection)
            if _state_get(connection, "sync_enabled") != "1":
                raise HTTPException(status.HTTP_409_CONFLICT, "sync_not_enabled")
            authorization = management_gate(connection, session.owner_id)
            if authorization != "AUTHORIZED":
                group = _state_get(connection, "sync_group")
                cursor = int(_state_get(connection, "sync_cursor") or 0)
                if group is None:
                    raise HTTPException(
                        status.HTTP_403_FORBIDDEN,
                        "device_authorization_revoked",
                    )
                recovery_group = group
                recovery_cursor = cursor
                recovery_only = True
            else:
                recovery_only = False
            if not recovery_only:
                import_ready = _state_get(connection, "sync_import_status") in {
                    "queued", "completed"
                }
                compatible_active_devices(connection, session.owner_id)
                group = _state_get(connection, "sync_group")
                cursor = int(_state_get(connection, "sync_cursor") or 0)
                pairing_replay_from = _state_get(connection, "pairing_replay_from")
                if pairing_replay_from:
                    cursor = min(cursor, int(pairing_replay_from))
                consumed_pairing_replay = bool(pairing_replay_from)
                if _state_get(connection, "pairing_bootstrap_pending") == "1":
                    replay_from = _state_get(connection, "pairing_bootstrap_replay_from")
                    if replay_from is None:
                        first_rejection = connection.execute(
                            "SELECT MIN(insert_order) AS n FROM nostr_sync_rejections "
                            "WHERE owner_id = ? AND group_id = ?",
                            (session.owner_id, group),
                        ).fetchone()["n"]
                        if first_rejection:
                            replay_from = str(first_rejection - 1)
                            _state_set(
                                connection, "pairing_bootstrap_replay_from", replay_from
                            )
                    if replay_from:
                        cursor = min(cursor, int(replay_from))
        if recovery_only:
            messages = host(
                "sync.poll",
                {"group_id_hex": recovery_group, "after": recovery_cursor},
            )["messages"]
            newest = recovery_cursor
            applied = 0
            for message in messages:
                message_order = int(message.get("insert_order", 0))
                newest = max(newest, message_order)
                if message.get("direction") == "sent":
                    continue
                try:
                    envelope = json.loads(message["plaintext"])
                    if (
                        not isinstance(envelope, dict)
                        or envelope.get("event", {}).get("kind") not in {
                            device_management_event.RESTORATION,
                            device_management_event.ENROLLMENT,
                        }
                    ):
                        continue
                    if (
                        envelope.get("event", {}).get("kind")
                        == device_management_event.ENROLLMENT
                    ):
                        remember_resumed_pairing_invite(
                            session,
                            envelope,
                            marmot_sender=str(message.get("sender") or ""),
                            group_id_hex=recovery_group,
                            insert_order=message_order,
                        )
                        continue
                    if apply_management(
                        session, envelope,
                        marmot_sender=str(message.get("sender") or ""),
                    ) == "accepted":
                        applied += 1
                except (ValueError, KeyError, TypeError, PermissionError):
                    continue
            with transaction(db_path) as recovery_connection:
                _state_set(recovery_connection, "sync_cursor", str(newest))
                restored = management_gate(
                    recovery_connection, session.owner_id
                )
                import_status = _state_get(
                    recovery_connection, "sync_import_status"
                )
            return {
                "sent": 0,
                "applied": 0,
                "conflicts": 0,
                "ignored": len(messages) - applied,
                "rejected": 0,
                "rejected_total": 0,
                "management_sent": 0,
                "management_applied": applied,
                "authorization": restored,
                "import_status": import_status,
            }
        summary = {
            "sent": 0, "applied": 0, "conflicts": 0, "ignored": 0, "rejected": 0,
            "rejected_total": 0, "management_sent": 0, "management_applied": 0,
            "authorization": "AUTHORIZED",
        }

        def import_targets(connection: Any, item_type: str, item_id: str) -> list[tuple[str, str]]:
            rows = connection.execute(
                "SELECT i.manifest_id, m.target_device_id FROM nostr_full_import_items i "
                "JOIN nostr_import_manifests m ON m.manifest_id = i.manifest_id "
                "WHERE i.item_type = ? AND i.item_id = ? "
                "AND i.status IN ('queued', 'sent') ORDER BY i.rowid",
                (item_type, item_id),
            ).fetchall()
            return [(row["manifest_id"], row["target_device_id"]) for row in rows]

        try:
            if group is None:
                raise HTTPException(status.HTTP_409_CONFLICT, "sync_group_not_ready")
            with transaction(db_path) as connection:
                pending_management = connection.execute(
                    "SELECT event_id, payload FROM nostr_management_outbox "
                    "WHERE owner_id = ? AND sent_at IS NULL "
                    "ORDER BY rowid",
                    (session.owner_id,),
                ).fetchall()
            for row in pending_management:
                with transaction(db_path) as connection:
                    envelope = decrypt_json(
                        session.key, row["payload"],
                        f"nostr_management_outbox:{row['event_id']}".encode(),
                    )
                message = json.dumps(envelope, separators=(",", ":"), sort_keys=True)
                sent = host("sync.send", {"group_id_hex": group, "payload": message})
                if not sent.get("published"):
                    raise HTTPException(
                        status.HTTP_503_SERVICE_UNAVAILABLE, "sync_publish_failed"
                    )
                with transaction(db_path) as connection:
                    connection.execute(
                        "UPDATE nostr_management_outbox SET sent_at = ? WHERE event_id = ?",
                        (_now(), row["event_id"]),
                    )
                    sent_event = envelope.get("event", {})
                    if (
                        sent_event.get("kind")
                        == device_management_event.RESTORATION
                    ):
                        sent_payload = sent_event["payload"]
                        connection.execute(
                            "UPDATE causal_device_approvals "
                            "SET status = 'approved', revoked_at = NULL, "
                            "approved_at = ? WHERE owner_id = ? "
                            "AND device_id = ? AND device_epoch = ?",
                            (
                                _now(), session.owner_id,
                                sent_payload["target_device_id"],
                                sent_payload["target_device_epoch"],
                            ),
                        )
                summary["management_sent"] += 1
            with transaction(db_path) as connection:
                pending_removals = connection.execute(
                    "SELECT slot_id_hex FROM nostr_pending_host_removals "
                    "WHERE completed_at IS NULL ORDER BY rowid"
                ).fetchall()
            for pending in pending_removals:
                try:
                    host("device.remove", {"slot_id_hex": pending["slot_id_hex"]})
                except HTTPException:
                    with transaction(db_path) as connection:
                        connection.execute(
                            "UPDATE nostr_pending_host_removals SET attempts = attempts + 1 "
                            "WHERE slot_id_hex = ?", (pending["slot_id_hex"],)
                        )
                else:
                    with transaction(db_path) as connection:
                        connection.execute(
                            "UPDATE nostr_pending_host_removals SET completed_at = ? "
                            "WHERE slot_id_hex = ?", (_now(), pending["slot_id_hex"])
                        )
            with transaction(db_path) as connection:
                pending = connection.execute(
                    "SELECT o.event_id FROM causal_patient_outbox o "
                    "LEFT JOIN causal_patient_sent s ON s.event_id = o.event_id "
                    "WHERE s.event_id IS NULL ORDER BY o.rowid"
                ).fetchall() if import_ready else []
                if pending:
                    deps.authorize_resource(connection, session, "Patient", "read")
            for row in pending:
                with transaction(db_path) as connection:
                    event = event_envelope(connection, session.key, row["event_id"])
                device_event = event["event"]
                with transaction(db_path) as connection:
                    if not causal_device_approval.is_approved(
                        connection, session.owner_id, device_event
                    ) and not import_targets(
                        connection, "patient_event", row["event_id"]
                    ):
                        raise HTTPException(
                            status.HTTP_409_CONFLICT, "local_causal_device_not_approved"
                        )
                with transaction(db_path) as connection:
                    targets = import_targets(connection, "patient_event", row["event_id"])
                payload = {
                    "kind": CAUSAL_KIND, "event": event["event"],
                    "signature": event["signature"],
                }
                if targets:
                    payload = {
                        "kind": CAUSAL_IMPORT_KIND,
                        "manifests": [manifest_id for manifest_id, _ in targets],
                        "target_device_ids": [device_id for _, device_id in targets],
                        "payload": payload,
                    }
                text = json.dumps(payload, separators=(",", ":"), sort_keys=True)
                if len(text.encode()) > MAX_SYNC_BYTES:
                    raise HTTPException(status.HTTP_409_CONFLICT, "sync_event_too_large")
                with transaction(db_path) as connection:
                    deps.authorize_resource(connection, session, "Patient", "read")
                sent = host("sync.send", {"group_id_hex": group, "payload": text})
                if not sent.get("published"):
                    raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "sync_publish_failed")
                with transaction(db_path) as connection:
                    connection.execute(
                        "INSERT OR IGNORE INTO causal_patient_sent(event_id, sent_at) VALUES (?, ?)",
                        (row["event_id"], _now()),
                    )
                    if targets:
                        connection.execute(
                            "UPDATE nostr_full_import_items SET status = 'sent' "
                            "WHERE item_type = 'patient_event' AND item_id = ? "
                            "AND status = 'queued'", (row["event_id"],),
                        )
                summary["sent"] += 1
            with transaction(db_path) as connection:
                pending_documents = connection.execute(
                    "SELECT event_id, payload FROM nostr_document_outbox WHERE sent_at IS NULL "
                    "AND owner_id = ? ORDER BY created_at, rowid", (session.owner_id,)
                ).fetchall() if import_ready else []
                document_max_bytes = (
                    int(_state_get(connection, "document_sync_max_mib") or DEFAULT_DOCUMENT_MAX_MIB)
                    * 1024 * 1024
                )
                document_enabled = _state_get(connection, "document_sync_enabled") == "1"
            if pending_documents and not document_enabled:
                raise HTTPException(status.HTTP_409_CONFLICT, "document_sync_not_enabled")
            for row in pending_documents:
                with transaction(db_path) as connection:
                    deps.authorize_resource(connection, session, "DocumentReference", "read")
                envelope = decrypt_json(
                    session.key, row["payload"],
                    f"nostr_document_outbox:{row['event_id']}".encode(),
                )
                event = verify_document_event(envelope)
                if event["size"] > document_max_bytes:
                    raise HTTPException(
                        status.HTTP_409_CONFLICT, "document_exceeds_configured_limit"
                    )
                with transaction(db_path) as connection:
                    targets = import_targets(
                        connection, "document", event["document_id"]
                    )
                document_message: dict[str, Any] = envelope
                if targets:
                    document_message = {
                        "kind": DOCUMENT_IMPORT_KIND,
                        "manifests": [manifest_id for manifest_id, _ in targets],
                        "target_device_ids": [device_id for _, device_id in targets],
                        "payload": envelope,
                    }
                message = json.dumps(document_message, separators=(",", ":"), sort_keys=True)
                sent = host("sync.send", {"group_id_hex": group, "payload": message})
                if not sent.get("published"):
                    raise HTTPException(
                        status.HTTP_503_SERVICE_UNAVAILABLE, "sync_publish_failed"
                    )
                with transaction(db_path) as connection:
                    connection.execute(
                        "UPDATE nostr_document_outbox SET sent_at = ? WHERE event_id = ?",
                        (_now(), row["event_id"]),
                    )
                    if targets:
                        connection.execute(
                            "UPDATE nostr_full_import_items SET status = 'sent' "
                            "WHERE item_type = 'document' AND item_id = ? "
                            "AND status = 'queued'", (event["document_id"],),
                        )
                summary["sent"] += 1
            with transaction(db_path) as connection:
                pending_resources = connection.execute(
                    "SELECT event_id, payload FROM nostr_fhir_resource_outbox "
                    "WHERE owner_id = ? AND sent_at IS NULL ORDER BY rowid",
                    (session.owner_id,),
                ).fetchall()
            for row in pending_resources:
                envelope = decrypt_json(
                    session.key, row["payload"],
                    f"nostr_fhir_resource:{row['event_id']}".encode(),
                )
                sent = host(
                    "sync.send", {
                        "group_id_hex": group,
                        "payload": json.dumps(
                            envelope, separators=(",", ":"), sort_keys=True
                        ),
                    },
                )
                if not sent.get("published"):
                    raise HTTPException(
                        status.HTTP_503_SERVICE_UNAVAILABLE,
                        "sync_publish_failed",
                    )
                with transaction(db_path) as connection:
                    connection.execute(
                        "UPDATE nostr_fhir_resource_outbox SET sent_at = ? "
                        "WHERE event_id = ?", (_now(), row["event_id"])
                    )
                summary["sent"] += 1
            with transaction(db_path) as connection:
                pending_chat = connection.execute(
                    "SELECT event_id, payload FROM nostr_chat_messages WHERE owner_id = ? "
                    "AND direction = 'sent' AND sent_at IS NULL ORDER BY rowid",
                    (session.owner_id,),
                ).fetchall()
            for row in pending_chat:
                envelope = decrypt_json(
                    session.key, row["payload"], f"nostr_chat:{row['event_id']}".encode()
                )
                sent = host(
                    "sync.send", {"group_id_hex": group, "payload": json.dumps(envelope)}
                )
                if not sent.get("published"):
                    raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "sync_publish_failed")
                with transaction(db_path) as connection:
                    connection.execute(
                        "UPDATE nostr_chat_messages SET sent_at = ? WHERE event_id = ?",
                        (_now(), row["event_id"]),
                    )
                summary["sent"] += 1
            polled = host("sync.poll", {"group_id_hex": group, "after": cursor})["messages"]
            with transaction(db_path) as connection:
                bootstrap_ordering = (
                    _state_get(connection, "pairing_bootstrap_pending") == "1"
                )
            if bootstrap_ordering:
                def bootstrap_priority(
                    message: dict[str, Any],
                ) -> tuple[str, str, int, int]:
                    try:
                        candidate = json.loads(message["plaintext"])
                        payload = candidate.get("event", {})
                    except (KeyError, TypeError, ValueError):
                        return ("", "", 2**63 - 1, 2**63 - 1)
                    return (
                        str(payload.get("device_id") or ""),
                        str(payload.get("device_epoch") or ""),
                        int(payload.get("sequence") or 2**63 - 1),
                        int(message.get("insert_order", 0)),
                    )

                polled = sorted(
                    polled,
                    key=bootstrap_priority,
                )
            newest = cursor
            deferred_before_order: int | None = None
            for message in polled:
                message_order = int(message.get("insert_order", 0))
                newest = max(newest, message_order)
                if message.get("direction") == "sent":
                    continue
                event: Any = None
                authorized_import_event = False
                try:
                    text = message["plaintext"]
                    event = json.loads(text)
                    if (
                        not isinstance(event, dict)
                        or (
                            "kind" not in event
                            and "v" not in event
                            and "event" not in event
                            and "payload" not in event
                        )
                    ):
                        diagnostic(
                            "sync.event.ignored_unrecognized",
                            message_order=message_order,
                            keys=sorted(event) if isinstance(event, dict) else [],
                        )
                        summary["ignored"] += 1
                        continue
                    top_level_kind = (
                        event.get("kind") if isinstance(event, dict) else None
                    )
                    nested_kind = (
                        event.get("event", {}).get("kind")
                        if isinstance(event, dict)
                        and isinstance(event.get("event"), dict)
                        else None
                    )
                    known_top_level_kinds = {
                        SYNC_KIND,
                        CAUSAL_KIND,
                        CAUSAL_IMPORT_KIND,
                        CHAT_KIND,
                        DOCUMENT_IMPORT_KIND,
                        DOCUMENT_KIND,
                        fhir_resource_event.KIND,
                    }
                    if (
                        (
                            top_level_kind is not None
                            and "event" not in event
                            and top_level_kind not in known_top_level_kinds
                            and (
                                not isinstance(top_level_kind, str)
                                or not top_level_kind.startswith("lifeledger.")
                            )
                        )
                        or (
                            nested_kind is not None
                            and nested_kind not in device_management_event.KINDS
                            and (
                                not isinstance(nested_kind, str)
                                or not nested_kind.startswith("lifeledger.")
                            )
                        )
                    ):
                        diagnostic(
                            "sync.event.ignored_unrecognized",
                            message_order=message_order,
                            keys=sorted(event),
                            kind=top_level_kind,
                            nested_kind=nested_kind,
                        )
                        summary["ignored"] += 1
                        continue
                    management_event = (
                        isinstance(event, dict)
                        and isinstance(event.get("event"), dict)
                        and event["event"].get("kind") in device_management_event.KINDS
                    )
                    top_level_recognized = (
                        top_level_kind in known_top_level_kinds
                        and top_level_kind != SYNC_KIND
                    )
                    if (
                        not management_event
                        and nested_kind is None
                        and not top_level_recognized
                        and top_level_kind != SYNC_KIND
                    ):
                        diagnostic(
                            "sync.event.ignored_unrecognized",
                            message_order=message_order,
                            keys=sorted(event),
                            kind=top_level_kind,
                            nested_kind=nested_kind,
                        )
                        summary["ignored"] += 1
                        continue
                    with transaction(db_path) as connection:
                        bootstrap_pending = (
                            _state_get(connection, "pairing_bootstrap_pending")
                            == "1"
                        )
                    if (
                        bootstrap_pending
                        and management_event
                        and event["event"].get("kind")
                        != device_management_event.ENROLLMENT
                    ):
                        deferred_before_order = (
                            message_order
                            if deferred_before_order is None
                            else min(deferred_before_order, message_order)
                        )
                        continue
                    if event_already_applied(session, event_id_of(event)):
                        clear_rejection_for_event(session, event_id_of(event))
                        summary["ignored"] += 1
                        continue
                    if isinstance(event, dict) and event.get("kind") in {
                        CAUSAL_IMPORT_KIND, DOCUMENT_IMPORT_KIND,
                    }:
                        wrapper = event
                        if (
                            not isinstance(wrapper.get("manifests"), list)
                            or not isinstance(wrapper.get("target_device_ids"), list)
                            or len(wrapper["manifests"]) != len(wrapper["target_device_ids"])
                            or not all(isinstance(item, str) for item in wrapper["manifests"])
                            or not all(isinstance(item, str) for item in wrapper["target_device_ids"])
                            or not wrapper["manifests"]
                            or not isinstance(wrapper.get("payload"), dict)
                        ):
                            raise ValueError("invalid_import_transport")
                        with transaction(db_path) as connection:
                            local = connection.execute(
                                "SELECT device_id FROM causal_local_device "
                                "WHERE owner_id = ?", (session.owner_id,)
                            ).fetchone()
                            manifest = connection.execute(
                                "SELECT m.manifest_id, m.status, m.source_device_id, "
                                "m.source_device_epoch, m.payload, EXISTS("
                                "SELECT 1 FROM causal_device_approvals a "
                                "WHERE a.owner_id = m.owner_id "
                                "AND a.device_id = m.source_device_id "
                                "AND a.device_epoch = m.source_device_epoch "
                                "AND a.status = 'approved' AND a.revoked_at IS NULL"
                                ") AS source_approved FROM nostr_import_manifests m "
                                "WHERE m.owner_id = ? AND m.direction = 'inbound' "
                                "AND target_device_id = ? AND manifest_id IN ({})"
                                .format(",".join("?" for _ in wrapper["manifests"])),
                                (session.owner_id, (
                                    local["device_id"] if local else ""
                                ), *wrapper["manifests"]),
                            ).fetchall()
                        if (
                            local is None
                            or local["device_id"] not in wrapper["target_device_ids"]
                            or not manifest
                            or not all(
                                row["status"] in {
                                    "decision_queued", "request_sent", "decided"
                                }
                                for row in manifest
                            )
                        ):
                            summary["ignored"] += 1
                            continue
                        event = wrapper["payload"]
                        if isinstance(event, dict) and isinstance(event.get("event"), dict):
                            imported_event_id = event["event"].get("event_id")
                            for manifest_row in manifest:
                                payload_row = decrypt_json(
                                    session.key, manifest_row["payload"],
                                    (
                                        f"nostr_import_manifest:{manifest_row['manifest_id']}"
                                    ).encode(),
                                )
                                if (
                                    imported_event_id in payload_row.get(
                                        "authorized_event_ids", []
                                    )
                                    and manifest_row["source_approved"]
                                ):
                                    authorized_import_event = True
                                    break
                    if management_event:
                        if len(text.encode()) > 32_768:
                            raise ValueError("too_large")
                        outcome = apply_management(
                            session, event,
                            marmot_sender=str(message.get("sender") or ""),
                        )
                        if outcome == "accepted":
                            summary["management_applied"] += 1
                        else:
                            summary["ignored"] += 1
                        clear_rejection(session, group, message_order)
                        clear_rejection_for_event(
                            session, event.get("event", {}).get("event_id")
                        )
                        continue
                    if isinstance(event, dict) and event.get("event", {}).get("kind") == DOCUMENT_KIND:
                        with transaction(db_path) as connection:
                            max_bytes = int(
                                _state_get(connection, "document_sync_max_mib")
                                or DEFAULT_DOCUMENT_MAX_MIB
                            ) * 1024 * 1024
                            enabled = _state_get(connection, "document_sync_enabled") == "1"
                        if not enabled:
                            raise ValueError("document_sync_not_enabled")
                        if len(text.encode()) > (max_bytes * 4 // 3) + 32_768:
                            raise ValueError("too_large")
                        document_event = verify_document_event(event)
                        if document_event["size"] > max_bytes:
                            raise ValueError("document_exceeds_configured_limit")
                        with transaction(db_path) as connection:
                            deps.authorize_resource(connection, session, "DocumentReference", "write")
                            if management_gate(connection, session.owner_id) != "AUTHORIZED":
                                raise PermissionError("device_authorization_revoked")
                            if not causal_device_approval.is_approved(
                                connection, session.owner_id, document_event
                            ) and not authorized_import_event:
                                raise PermissionError("document_device_not_approved")
                            if not source_is_compatible(
                                connection, session.owner_id, document_event["device_id"]
                            ):
                                raise PermissionError("incompatible_peer_protocol")
                            seen = connection.execute(
                                "SELECT 1 FROM nostr_document_seen WHERE event_id = ?",
                                (document_event["event_id"],),
                            ).fetchone()
                            if seen:
                                continue
                            connection.execute(
                                "INSERT INTO nostr_document_seen(event_id) VALUES (?)",
                                (document_event["event_id"],),
                            )
                            connection.execute(
                                "INSERT INTO nostr_document_inbox"
                                "(event_id, owner_id, document_id, received_at, payload, "
                                "authorized_for_import) VALUES (?, ?, ?, ?, ?, ?)",
                                (document_event["event_id"], session.owner_id,
                                 document_event["document_id"], _now(),
                                 encrypt_json(
                                     session.key, event,
                                     f"nostr_document_inbox:{document_event['event_id']}".encode(),
                                 ), int(authorized_import_event)),
                            )
                        summary["applied"] += apply_pending_documents(session)
                        clear_rejection_for_event(session, document_event["event_id"])
                        continue
                    if (
                        isinstance(event, dict)
                        and isinstance(event.get("event"), dict)
                        and event["event"].get("kind") == fhir_resource_event.KIND
                    ):
                        resource_event = fhir_resource_event.verify(event)
                        with transaction(db_path) as connection:
                            if not causal_device_approval.is_approved(
                                connection, session.owner_id, {
                                    "device_id": resource_event["device_id"],
                                    "device_epoch": resource_event["device_epoch"],
                                }
                            ):
                                raise PermissionError("resource_device_not_approved")
                            seen = connection.execute(
                                "SELECT 1 FROM nostr_fhir_resource_seen "
                                "WHERE event_id = ?", (resource_event["event_id"],)
                            ).fetchone()
                            if not seen:
                                connection.execute(
                                    "INSERT INTO nostr_fhir_resource_seen"
                                    "(event_id, owner_id, received_at) VALUES (?, ?, ?)",
                                    (
                                        resource_event["event_id"], session.owner_id,
                                        _now(),
                                    ),
                                )
                                apply_fhir_resource_event(
                                    connection, session, resource_event
                                )
                        summary["applied"] += 1 if not seen else 0
                        clear_rejection_for_event(
                            session, resource_event["event_id"]
                        )
                        continue
                    if isinstance(event, dict) and event.get("kind") == CAUSAL_KIND:
                        if len(text.encode()) > MAX_SYNC_BYTES:
                            raise ValueError("too_large")
                        envelope = {"event": event["event"], "signature": event["signature"]}
                        with transaction(db_path) as connection:
                            deps.authorize_resource(connection, session, "Patient", "write")
                            if management_gate(connection, session.owner_id) != "AUTHORIZED":
                                raise PermissionError("device_authorization_revoked")
                            if not source_is_compatible(
                                connection, session.owner_id,
                                envelope["event"]["device_id"],
                            ):
                                raise PermissionError("incompatible_peer_protocol")
                            outcome = receive_causal(
                                connection, session.key, envelope,
                                authorize=lambda item: causal_device_approval.is_approved(
                                    connection, session.owner_id, item
                                ) or authorized_import_event,
                                project=_project_patient(session),
                            )
                            if outcome == "accepted":
                                deps.audit(
                                    connection, session.owner_id, session.key,
                                    "CAUSAL_SYNC_APPLIED", {
                                        "resource_type": "Patient",
                                        "resource_id": envelope["event"]["resource_id"],
                                        "event_id": envelope["event"]["event_id"],
                                    },
                                )
                        if outcome == "accepted":
                            summary["applied"] += 1
                            clear_rejection_for_event(
                                session, envelope["event"].get("event_id")
                            )
                        else:
                            summary["ignored"] += 1
                        continue
                    if len(text.encode()) > MAX_SYNC_BYTES:
                        raise ValueError("too_large")
                    if (
                        isinstance(event, dict)
                        and isinstance(event.get("event"), dict)
                        and event["event"].get("kind") == CHAT_KIND
                    ):
                        chat_event = targeted_chat_event.verify(event)
                        with transaction(db_path) as connection:
                            if management_gate(connection, session.owner_id) != "AUTHORIZED":
                                raise PermissionError("device_authorization_revoked")
                            if not causal_device_approval.is_approved(
                                connection, session.owner_id, {
                                    "device_id": chat_event["origin"],
                                    "device_epoch": chat_event["device_epoch"],
                                }
                            ):
                                raise PermissionError("chat_device_not_approved")
                            if not source_is_compatible(
                                connection, session.owner_id, chat_event["origin"]
                            ):
                                raise PermissionError("incompatible_peer_protocol")
                            local = connection.execute(
                                "SELECT device_id FROM causal_local_device WHERE owner_id = ?",
                                (session.owner_id,),
                            ).fetchone()
                            local_id = None if local is None else local["device_id"]
                            if (
                                local_id in chat_event["recipient_device_ids"]
                                and chat_event["origin"] != local_id
                            ):
                                connection.execute(
                                    "INSERT OR IGNORE INTO nostr_chat_messages"
                                    "(event_id, owner_id, direction, created_at, payload) "
                                    "VALUES (?, ?, 'received', ?, ?)",
                                    (chat_event["event_id"], session.owner_id,
                                     chat_event["created_at"],
                                     encrypt_json(
                                         session.key, event,
                                         f"nostr_chat:{chat_event['event_id']}".encode(),
                                     )),
                                )
                        continue
                    event = _validate_event(event)
                    with transaction(db_path) as connection:
                        deps.authorize_resource(connection, session, "Patient", "write")
                        if management_gate(connection, session.owner_id) != "AUTHORIZED":
                            raise PermissionError("device_authorization_revoked")
                        outcome = apply_event(connection, session, event)
                except HTTPException as exc:
                    if exc.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN):
                        raise
                    record_rejection(session, group, message_order, exc, event)
                    summary["rejected"] += 1
                    continue
                except (ValueError, KeyError, TypeError, PermissionError) as exc:
                    record_rejection(session, group, message_order, exc, event)
                    summary["rejected"] += 1
                    continue
                if outcome == "applied":
                    summary["applied"] += 1
                elif outcome == "conflict":
                    summary["conflicts"] += 1
                else:
                    summary["ignored"] += 1
            summary["applied"] += apply_pending_documents(session)
            summary["applied"] += apply_pending_import_resources(session)
            if finish_import_manifests(session):
                summary["ignored"] += 1
            if deferred_before_order is not None:
                newest = min(newest, deferred_before_order - 1)
            with transaction(db_path) as connection:
                _state_set(connection, "sync_cursor", str(newest))
                _state_set(connection, "sync_last_run", _now())
                _state_set(connection, "sync_last_error", "")
                if _state_get(connection, "pairing_bootstrap_pending") != "1":
                    _state_set(connection, "pairing_bootstrap_replay_from", "")
                if consumed_pairing_replay:
                    _state_set(connection, "pairing_replay_from", "")
                summary["rejected_total"] = connection.execute(
                    "SELECT COUNT(*) AS n FROM nostr_sync_rejections WHERE owner_id = ?",
                    (session.owner_id,),
                ).fetchone()["n"]
                summary["authorization"] = management_gate(
                    connection, session.owner_id
                )
                summary["import_status"] = _state_get(
                    connection, "sync_import_status"
                )
        except HTTPException as exc:
            with transaction(db_path) as connection:
                _state_set(connection, "sync_last_error", str(exc.detail))
            raise
        diagnostic(
            "sync.run.completed",
            correlation_id=correlation_id,
            duration_ms=round((time.monotonic() - started_at) * 1000),
            applied=summary["applied"],
            sent=summary["sent"],
            rejected=summary["rejected"],
            management_applied=summary["management_applied"],
            management_sent=summary["management_sent"],
            authorization=summary.get("authorization"),
            import_status=summary.get("import_status"),
        )
        return summary

    def publish_local_revocation(session: Any) -> bool:
        with transaction(db_path) as connection:
            ensure_tables(connection)
            deps.check_session(connection, session)
            local = connection.execute(
                "SELECT device_id, device_epoch FROM causal_local_device "
                "WHERE owner_id = ?", (session.owner_id,)
            ).fetchone()
            group = _state_get(connection, "sync_group")
            if local is None or group is None:
                return False
            if management_gate(connection, session.owner_id) != "AUTHORIZED":
                return False
            queue_management(
                connection, session, device_management_event.REVOCATION, {
                    "target_device_id": local["device_id"],
                    "target_device_epoch": local["device_epoch"],
                    "reason": "local_factory_reset",
                },
            )
        result = _sync_once(session)
        if result["management_sent"] < 1:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "local_revocation_publish_failed",
            )
        return True

    app.state.publish_local_revocation = publish_local_revocation

    @app.get("/api/v1/nostr/sync/conflicts", tags=["NOSTR"])
    def sync_conflicts(session: SessionDependency, response: Response) -> list[dict[str, Any]]:
        authorize(session)
        no_store(response)
        with transaction(db_path) as connection:
            ensure_tables(connection)
            result = []
            resource_ids = [
                row[0] for row in connection.execute(
                    "SELECT DISTINCT resource_id FROM causal_patient_events WHERE state = 'accepted'"
                )
            ]
            for resource_id in resource_ids:
                projection = read_patient_projection(connection, session.key, resource_id)
                if not projection["conflicts"]:
                    continue
                differences = [
                    {
                        "field": field,
                        "local": projection["values"].get(field),
                        "incoming": variants,
                    }
                    for field, variants in projection["conflicts"].items()
                ]
                result.append({
                    "conflict_id": resource_id, "patient_id": resource_id,
                    "created_at": _now(), "op": "update", "rev": 0, "base_rev": 0,
                    "differences": differences,
                })
            return result
