"""NOSTR/Marmot integration: identity, relays, device linking and patient sync.

Security boundary: every identity, relay and pairing mutation requires a fresh
reauthentication with all configured MFA factors (``verify_reauth``). The
``nsec`` lives only in the Marmot host's platform credential store; it is never
written to the LifeLedger database, audit log, backups or event bus.
Sync objects are versioned, idempotent and carry synthetic patients only.
"""

import json
import hmac
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, StringConstraints

from .crypto import decrypt_json, encrypt_json
from . import causal_device_approval
from .causal_device_identity import CausalDeviceIdentityError, CausalDeviceIdentityStore
from .marmot_bridge import MarmotBridge, MarmotHostError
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
    recorded_at TEXT NOT NULL,
    PRIMARY KEY (owner_id, group_id, insert_order));
CREATE TABLE IF NOT EXISTS nostr_chat_messages (
    event_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, direction TEXT NOT NULL,
    created_at TEXT NOT NULL, sent_at TEXT, payload BLOB NOT NULL);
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
CHAT_KIND = "lifeledger.test-chat.v1"
MAX_SYNC_BYTES = 60_000
MAX_CHAT_BYTES = 4_096

_deps: SimpleNamespace | None = None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ensure_tables(connection: Any) -> None:
    for statement in DDL.split(";"):
        if statement.strip():
            connection.execute(statement)


def _state_get(connection: Any, key: str) -> str | None:
    row = connection.execute("SELECT value FROM nostr_state WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def _state_set(connection: Any, key: str, value: str) -> None:
    connection.execute(
        "INSERT INTO nostr_state(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def _device_id(connection: Any) -> str:
    value = _state_get(connection, "device_id")
    if value is None:
        value = str(uuid.uuid4())
        _state_set(connection, "device_id", value)
    return value


def record_local_change(
    connection: Any, session: Any, patient_id: str, op: str, resource: dict[str, Any] | None
) -> None:
    """Queue a local patient change for encrypted transmission (when sync is on)."""
    ensure_tables(connection)
    if _state_get(connection, "sync_enabled") != "1":
        return
    row = connection.execute(
        "SELECT rev FROM patient_sync WHERE owner_id = ? AND patient_id = ?",
        (session.owner_id, patient_id),
    ).fetchone()
    base_rev = row["rev"] if row else 0
    rev = base_rev + 1
    connection.execute(
        "INSERT INTO patient_sync(owner_id, patient_id, rev) VALUES (?, ?, ?) "
        "ON CONFLICT(owner_id, patient_id) DO UPDATE SET rev = excluded.rev",
        (session.owner_id, patient_id, rev),
    )
    event_id = str(uuid.uuid4())
    payload = {
        "v": 1,
        "kind": SYNC_KIND,
        "event_id": event_id,
        "origin": _device_id(connection),
        "patient_id": patient_id,
        "op": op,
        "rev": rev,
        "base_rev": base_rev,
        "resource": resource if op == "upsert" else None,
        "synthetic": True,
        "created_at": _now(),
    }
    connection.execute(
        "INSERT INTO nostr_sync_outbox(event_id, owner_id, patient_id, created_at, payload) "
        "VALUES (?, ?, ?, ?, ?)",
        (
            event_id,
            session.owner_id,
            patient_id,
            payload["created_at"],
            encrypt_json(session.key, payload, f"nostr_outbox:{event_id}".encode()),
        ),
    )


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

    class CausalDeviceApproval(ReauthBase):
        device_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
        device_epoch: Annotated[str, StringConstraints(min_length=36, max_length=36)]
        fingerprint: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
        label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]

    class CausalDeviceRevoke(ReauthBase):
        device_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
        device_epoch: Annotated[str, StringConstraints(min_length=36, max_length=36)]

    class SyncEnable(BaseModel):
        model_config = ConfigDict(extra="forbid")
        mode: Annotated[str, StringConstraints(pattern=r"^(create|join)$")]

    class ChatMessage(BaseModel):
        model_config = ConfigDict(extra="forbid")
        text: Annotated[str, StringConstraints(min_length=1, max_length=MAX_CHAT_BYTES)]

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

    def audit(session: Any, event: str, details: dict[str, Any] | None = None) -> None:
        with transaction(db_path) as connection:
            deps.audit(connection, session.owner_id, session.key, event, details or {})

    def reauth(session: Any, request: Any) -> None:
        identity = deps.IdentityStore(deps.identity_path, session.owner_id)
        deps.verify_session_reauthentication(session, request, identity)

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
            if local:
                try:
                    protected = causal_identity_store(session).load()
                except (OSError, ValueError, CausalDeviceIdentityError, WindowsKeyWrapperError) as exc:
                    raise HTTPException(
                        status.HTTP_409_CONFLICT, "causal_identity_unavailable"
                    ) from exc
                if protected.device_id != local["device_id"] or protected.device_epoch != local["device_epoch"]:
                    raise HTTPException(status.HTTP_409_CONFLICT, "causal_identity_mismatch")
            rows = connection.execute(
                "SELECT device_id, device_epoch, label, approved_at, revoked_at "
                "FROM causal_device_approvals WHERE owner_id = ? ORDER BY approved_at, device_id",
                (session.owner_id,),
            ).fetchall()
            devices = [
                {
                    "device_id": row["device_id"], "device_epoch": row["device_epoch"],
                    "fingerprint": causal_device_approval.fingerprint(row["device_id"], row["device_epoch"]),
                    "label": row["label"], "approved_at": row["approved_at"],
                    "revoked_at": row["revoked_at"],
                }
                for row in rows
            ]
            identity = None if local is None else {
                "device_id": local["device_id"], "device_epoch": local["device_epoch"],
                "fingerprint": causal_device_approval.fingerprint(local["device_id"], local["device_epoch"]),
            }
        return {"local": identity, "devices": devices}

    @app.post("/api/v1/nostr/causal/identity", tags=["NOSTR"])
    def causal_identity_create(request: ReauthBase, session: SessionDependency) -> dict[str, str]:
        reauth(session, request)
        with transaction(db_path) as connection:
            deps.check_session(connection, session)
            causal_device_approval.ensure_schema(connection)
            if connection.execute(
                "SELECT 1 FROM causal_local_device WHERE owner_id = ?", (session.owner_id,)
            ).fetchone():
                raise HTTPException(status.HTTP_409_CONFLICT, "causal_identity_already_exists")
            try:
                identity = causal_identity_store(session).create()
            except FileExistsError as exc:
                raise HTTPException(status.HTTP_409_CONFLICT, "causal_identity_file_exists") from exc
            connection.execute(
                "INSERT INTO causal_local_device(owner_id, device_id, device_epoch) VALUES (?, ?, ?)",
                (session.owner_id, identity.device_id, identity.device_epoch),
            )
            connection.execute(
                "INSERT INTO causal_device_approvals"
                "(owner_id, device_id, device_epoch, label, approved_at) VALUES (?, ?, ?, ?, ?)",
                (session.owner_id, identity.device_id, identity.device_epoch, "Local device", _now()),
            )
            deps.audit(connection, session.owner_id, session.key, "CAUSAL_DEVICE_CREATED", {
                "device_id": identity.device_id, "device_epoch": identity.device_epoch,
            })
        return {
            "device_id": identity.device_id, "device_epoch": identity.device_epoch,
            "fingerprint": causal_device_approval.fingerprint(identity.device_id, identity.device_epoch),
        }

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
                "SELECT revoked_at FROM causal_device_approvals "
                "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
                (session.owner_id, request.device_id, request.device_epoch),
            ).fetchone()
            if previous:
                raise HTTPException(status.HTTP_409_CONFLICT, "causal_device_already_registered")
            connection.execute(
                "INSERT INTO causal_device_approvals"
                "(owner_id, device_id, device_epoch, label, approved_at) VALUES (?, ?, ?, ?, ?)",
                (session.owner_id, request.device_id, request.device_epoch, request.label, _now()),
            )
            deps.audit(connection, session.owner_id, session.key, "CAUSAL_DEVICE_APPROVED", {
                "device_id": request.device_id, "device_epoch": request.device_epoch,
            })
        return {"fingerprint": expected}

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
            deps.audit(connection, session.owner_id, session.key, "CAUSAL_DEVICE_REVOKED", {
                "device_id": request.device_id, "device_epoch": request.device_epoch,
            })
        return {"status": "revoked"}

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
                "SELECT COUNT(*) AS n FROM nostr_sync_outbox WHERE sent_at IS NULL"
            ).fetchone()["n"]
            conflicts = connection.execute("SELECT COUNT(*) AS n FROM nostr_sync_conflicts").fetchone()["n"]
            rejected = connection.execute(
                "SELECT COUNT(*) AS n FROM nostr_sync_rejections WHERE owner_id = ?",
                (session.owner_id,),
            ).fetchone()["n"]
            last_error = _state_get(connection, "sync_last_error")
            last_run = _state_get(connection, "sync_last_run")
        return {
            "host_available": bridge.available(),
            "identity_configured": npub is not None,
            "npub_hint": mask_npub(npub),
            "sync": {
                "enabled": sync_enabled,
                "mode": mode,
                "group_ready": group is not None,
                "pending_outbound": pending,
                "conflicts": conflicts,
                "rejected": rejected,
                "last_run": last_run,
                "last_error": last_error,
            },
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
            return [
                {
                    "event_id": row["event_id"], "direction": row["direction"],
                    "created_at": row["created_at"], "sent_at": row["sent_at"],
                    "text": decrypt_json(session.key, row["payload"], f"nostr_chat:{row['event_id']}".encode())["text"],
                }
                for row in rows
            ]

    @app.post("/api/v1/nostr/chat/messages", status_code=status.HTTP_201_CREATED, tags=["NOSTR"])
    def queue_chat_message(request: ChatMessage, session: SessionDependency) -> dict[str, str]:
        authorize(session)
        if not request.text.strip() or len(request.text.encode("utf-8")) > MAX_CHAT_BYTES:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_chat_message")
        with transaction(db_path) as connection:
            ensure_tables(connection)
            if _state_get(connection, "sync_enabled") != "1":
                raise HTTPException(status.HTTP_409_CONFLICT, "sync_not_enabled")
            event = {
                "v": 1, "kind": CHAT_KIND, "event_id": str(uuid.uuid4()),
                "origin": _device_id(connection), "text": request.text,
                "synthetic": True, "created_at": _now(),
            }
            connection.execute(
                "INSERT INTO nostr_chat_messages(event_id, owner_id, direction, created_at, payload) "
                "VALUES (?, ?, 'sent', ?, ?)",
                (event["event_id"], session.owner_id, event["created_at"],
                 encrypt_json(session.key, event, f"nostr_chat:{event['event_id']}".encode())),
            )
        return {"event_id": event["event_id"]}

    @app.post("/api/v1/nostr/sync/enable", tags=["NOSTR"])
    def sync_enable(request: SyncEnable, session: SessionDependency) -> dict[str, Any]:
        authorize(session)
        with transaction(db_path) as connection:
            deps.authorize_resource(connection, session, "Patient", "read")
        if request.mode == "create":
            group = host("sync.ensure_group")["group_id_hex"]
        else:
            group = host("sync.find_group")["group_id_hex"]
        with transaction(db_path) as connection:
            deps.authorize_resource(connection, session, "Patient", "read")
            ensure_tables(connection)
            _device_id(connection)
            _state_set(connection, "sync_enabled", "1")
            _state_set(connection, "sync_mode", request.mode)
            if group:
                _state_set(connection, "sync_group", group)
            for row in connection.execute(
                "SELECT resource_id, payload FROM patients WHERE owner_id = ? AND resource_id NOT IN "
                "(SELECT patient_id FROM patient_sync WHERE owner_id = ?)",
                (session.owner_id, session.owner_id),
            ).fetchall():
                resource = deps.open_resource(session.key, "patients", row["resource_id"], row["payload"])
                record_local_change(connection, session, row["resource_id"], "upsert", resource)
            deps.audit(connection, session.owner_id, session.key, "NOSTR_SYNC_ENABLED", {"mode": request.mode})
        return {"enabled": True, "mode": request.mode, "group_ready": group is not None}

    @app.post("/api/v1/nostr/sync/run", tags=["NOSTR"])
    def sync_run(session: SessionDependency) -> dict[str, Any]:
        authorize(session)
        if not run_lock.acquire(blocking=False):
            raise HTTPException(status.HTTP_409_CONFLICT, "sync_in_progress")
        try:
            return _sync_once(session)
        finally:
            run_lock.release()

    def record_rejection(session: Any, group: str, message_order: int) -> None:
        with transaction(db_path) as connection:
            connection.execute(
                "INSERT OR IGNORE INTO nostr_sync_rejections"
                "(owner_id, group_id, insert_order, recorded_at) VALUES (?, ?, ?, ?)",
                (session.owner_id, group, message_order, _now()),
            )

    def _sync_once(session: Any) -> dict[str, Any]:
        with transaction(db_path) as connection:
            ensure_tables(connection)
            if _state_get(connection, "sync_enabled") != "1":
                raise HTTPException(status.HTTP_409_CONFLICT, "sync_not_enabled")
            group = _state_get(connection, "sync_group")
            cursor = int(_state_get(connection, "sync_cursor") or 0)
        summary = {"sent": 0, "applied": 0, "conflicts": 0, "ignored": 0, "rejected": 0, "rejected_total": 0}
        try:
            if group is None:
                group = host("sync.find_group")["group_id_hex"]
                if group is None:
                    raise HTTPException(status.HTTP_409_CONFLICT, "sync_group_not_ready")
                with transaction(db_path) as connection:
                    _state_set(connection, "sync_group", group)
            with transaction(db_path) as connection:
                pending = connection.execute(
                    "SELECT event_id, payload FROM nostr_sync_outbox WHERE sent_at IS NULL "
                    "AND owner_id = ? ORDER BY created_at, rowid", (session.owner_id,)
                ).fetchall()
                if pending:
                    deps.authorize_resource(connection, session, "Patient", "read")
            for row in pending:
                event = decrypt_json(session.key, row["payload"], f"nostr_outbox:{row['event_id']}".encode())
                text = json.dumps(event, separators=(",", ":"), sort_keys=True)
                if len(text.encode()) > MAX_SYNC_BYTES:
                    raise HTTPException(status.HTTP_409_CONFLICT, "sync_event_too_large")
                with transaction(db_path) as connection:
                    deps.authorize_resource(connection, session, "Patient", "read")
                sent = host("sync.send", {"group_id_hex": group, "payload": text})
                if not sent.get("published"):
                    raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "sync_publish_failed")
                with transaction(db_path) as connection:
                    connection.execute(
                        "UPDATE nostr_sync_outbox SET sent_at = ? WHERE event_id = ?",
                        (_now(), row["event_id"]),
                    )
                summary["sent"] += 1
            with transaction(db_path) as connection:
                pending_chat = connection.execute(
                    "SELECT event_id, payload FROM nostr_chat_messages WHERE owner_id = ? "
                    "AND direction = 'sent' AND sent_at IS NULL ORDER BY rowid",
                    (session.owner_id,),
                ).fetchall()
            for row in pending_chat:
                event = decrypt_json(session.key, row["payload"], f"nostr_chat:{row['event_id']}".encode())
                sent = host("sync.send", {"group_id_hex": group, "payload": json.dumps(event)})
                if not sent.get("published"):
                    raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "sync_publish_failed")
                with transaction(db_path) as connection:
                    connection.execute(
                        "UPDATE nostr_chat_messages SET sent_at = ? WHERE event_id = ?",
                        (_now(), row["event_id"]),
                    )
                summary["sent"] += 1
            polled = host("sync.poll", {"group_id_hex": group, "after": cursor})["messages"]
            newest = cursor
            for message in polled:
                message_order = int(message.get("insert_order", 0))
                newest = max(newest, message_order)
                if message.get("direction") == "sent":
                    continue
                try:
                    text = message["plaintext"]
                    if len(text.encode()) > MAX_SYNC_BYTES:
                        raise ValueError("too_large")
                    event = json.loads(text)
                    if isinstance(event, dict) and event.get("kind") == CHAT_KIND:
                        if (
                            event.get("v") != 1 or event.get("synthetic") is not True
                            or not isinstance(event.get("event_id"), str)
                            or not ID_PATTERN.fullmatch(event["event_id"])
                            or not isinstance(event.get("origin"), str)
                            or not ID_PATTERN.fullmatch(event["origin"])
                            or not isinstance(event.get("created_at"), str)
                            or len(event["created_at"]) > 64
                            or not isinstance(event.get("text"), str)
                            or not event["text"].strip()
                            or len(event["text"].encode("utf-8")) > MAX_CHAT_BYTES
                        ):
                            raise ValueError("invalid_chat_message")
                        with transaction(db_path) as connection:
                            if event["origin"] != _device_id(connection):
                                connection.execute(
                                    "INSERT OR IGNORE INTO nostr_chat_messages"
                                    "(event_id, owner_id, direction, created_at, payload) "
                                    "VALUES (?, ?, 'received', ?, ?)",
                                    (event["event_id"], session.owner_id, event["created_at"],
                                     encrypt_json(session.key, event, f"nostr_chat:{event['event_id']}".encode())),
                                )
                        continue
                    event = _validate_event(event)
                    with transaction(db_path) as connection:
                        deps.authorize_resource(connection, session, "Patient", "write")
                        outcome = apply_event(connection, session, event)
                except HTTPException as exc:
                    if exc.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN):
                        raise
                    record_rejection(session, group, message_order)
                    summary["rejected"] += 1
                    continue
                except (ValueError, KeyError, TypeError):
                    record_rejection(session, group, message_order)
                    summary["rejected"] += 1
                    continue
                if outcome == "applied":
                    summary["applied"] += 1
                elif outcome == "conflict":
                    summary["conflicts"] += 1
                else:
                    summary["ignored"] += 1
            with transaction(db_path) as connection:
                _state_set(connection, "sync_cursor", str(newest))
                _state_set(connection, "sync_last_run", _now())
                _state_set(connection, "sync_last_error", "")
                summary["rejected_total"] = connection.execute(
                    "SELECT COUNT(*) AS n FROM nostr_sync_rejections WHERE owner_id = ?",
                    (session.owner_id,),
                ).fetchone()["n"]
        except HTTPException as exc:
            with transaction(db_path) as connection:
                _state_set(connection, "sync_last_error", str(exc.detail))
            raise
        return summary

    @app.get("/api/v1/nostr/sync/conflicts", tags=["NOSTR"])
    def sync_conflicts(session: SessionDependency, response: Response) -> list[dict[str, Any]]:
        authorize(session)
        no_store(response)
        with transaction(db_path) as connection:
            ensure_tables(connection)
            rows = connection.execute(
                "SELECT conflict_id, patient_id, created_at, payload FROM nostr_sync_conflicts "
                "WHERE owner_id = ? ORDER BY created_at", (session.owner_id,)
            ).fetchall()
            result = []
            for row in rows:
                event = decrypt_json(session.key, row["payload"], f"nostr_conflict:{row['conflict_id']}".encode())
                patient = connection.execute(
                    "SELECT payload FROM patients WHERE owner_id = ? AND resource_id = ?",
                    (session.owner_id, row["patient_id"]),
                ).fetchone()
                local = (
                    deps.open_resource(session.key, "patients", row["patient_id"], patient["payload"])
                    if patient else {}
                )
                incoming = event["resource"] if event["op"] == "upsert" else {"active": False}
                fields = ("active",) if event["op"] == "tombstone" else (
                    "active", "name", "birthDate", "gender", "telecom", "address",
                )
                differences = [
                    {"field": field, "local": local.get(field), "incoming": incoming.get(field)}
                    for field in fields if local.get(field) != incoming.get(field)
                ]
                result.append({
                    "conflict_id": row["conflict_id"], "patient_id": row["patient_id"],
                    "created_at": row["created_at"], "op": event["op"], "rev": event["rev"],
                    "base_rev": event["base_rev"], "differences": differences,
                })
            return result
