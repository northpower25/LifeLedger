import json
import hashlib
import os
import sys
import uuid
import base64
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pyotp
import pytest
from fastapi.testclient import TestClient
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import lifeledger.causal_device_identity as causal_identity
from lifeledger.causal_device_approval import fingerprint, is_approved
from lifeledger.causal_patient_event import public_device_id
import lifeledger.identity_store as identity_module
import lifeledger.nostr_sync as nostr_sync
from lifeledger.app import create_app
from lifeledger.database import initialize, transaction
from lifeledger.marmot_bridge import MarmotHostError
from test_api import patient_request, PASSWORD

FAKE_HOST = Path(__file__).with_name("fake_marmot_host.py")
GOOD = {"password": PASSWORD, "code": "123456"}
SYNC_GROUP = "ab" * 16


def test_local_patient_change_is_rolled_back_if_sync_outbox_fails(tmp_path, monkeypatch):
    database = tmp_path / "lifeledger.sqlite3"
    key = os.urandom(32)
    initialized = initialize(database, key)
    initialized.close()
    with transaction(database, key) as connection:
        nostr_sync.ensure_tables(connection)
        nostr_sync._state_set(connection, "sync_enabled", "1")
        connection.execute("CREATE TABLE patient_change_probe(value TEXT NOT NULL)")
        connection.execute(
            "INSERT INTO causal_local_device(owner_id, device_id, device_epoch) VALUES (?, ?, ?)",
            (str(uuid.uuid4()), "a" * 64, str(uuid.uuid4())),
        )

    def fail_projection(session):
        def fail(connection, event):
            raise ValueError("simulated outbox encryption failure")
        return fail

    monkeypatch.setattr(nostr_sync, "_project_patient", fail_projection)
    owner_id = str(uuid.uuid4())
    signing_key = Ed25519PrivateKey.generate()
    identity = SimpleNamespace(
        private_key=signing_key, device_id=public_device_id(signing_key),
        device_epoch=str(uuid.uuid4()),
    )
    monkeypatch.setattr(nostr_sync, "_local_causal_identity", lambda *args: identity)
    monkeypatch.setattr(nostr_sync.causal_device_approval, "is_approved", lambda *args: True)
    with pytest.raises(ValueError, match="simulated outbox"):
        with transaction(database, key) as connection:
            connection.execute("INSERT INTO patient_change_probe VALUES ('patient')")
            nostr_sync.record_local_change(
                connection,
                SimpleNamespace(owner_id=owner_id, key=key),
                str(uuid.uuid4()),
                "upsert",
                {
                    "name": [{"use": "official", "text": "Synthetic"}],
                    "birthDate": "2000-01-01", "gender": "unknown",
                    "telecom": [], "address": [],
                },
            )

    with transaction(database, key) as connection:
        assert connection.execute("SELECT COUNT(*) FROM patient_change_probe").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM causal_patient_events").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM causal_patient_outbox").fetchone()[0] == 0
        assert nostr_sync._state_get(connection, "device_id") is None


@pytest.fixture(autouse=True)
def fake_host(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "LIFELEDGER_MARMOT_HOST", json.dumps([sys.executable, str(FAKE_HOST)])
    )
    monkeypatch.setenv("FAKE_MARMOT_BUS", str(tmp_path / "bus.jsonl"))
    original = identity_module.IdentityStore.verify_and_consume_totp

    def accept_test_code(self, code, *args, **kwargs):
        return code == "123456" or original(self, code, *args, **kwargs)

    monkeypatch.setattr(identity_module.IdentityStore, "verify_and_consume_totp", accept_test_code)
    wrapper_key = AESGCM.generate_key(bit_length=256)

    def transform(value, entropy, *, protect):
        if protect:
            nonce = os.urandom(12)
            return nonce + AESGCM(wrapper_key).encrypt(nonce, value, entropy)
        return AESGCM(wrapper_key).decrypt(value[:12], value[12:], entropy)

    monkeypatch.setattr(causal_identity, "_transform", transform)


def make_device(tmp_path, name):
    directory = tmp_path / name
    directory.mkdir()
    client = TestClient(create_app(directory / "lifeledger.sqlite3", dev_api=True))
    setup = client.post(
        "/api/v1/owner/setup", json={"display_name": "Synthetic Owner", "password": PASSWORD}
    )
    assert setup.status_code == 201
    confirmation = client.post("/api/v1/owner/setup/confirm", json={
        "password": PASSWORD, "code": pyotp.TOTP(setup.json()["totp_secret"]).now()})
    assert confirmation.status_code == 200
    client.headers["Authorization"] = f"Bearer {confirmation.json()['access_token']}"
    return client


def enable_causal_devices(*clients):
    identities = []
    for client in clients:
        identity = client.post("/api/v1/nostr/causal/identity", json=GOOD)
        assert identity.status_code == 200, identity.text
        identities.append(identity.json())
    for receiver in clients:
        for remote in identities:
            local = receiver.get("/api/v1/nostr/causal/devices").json()["local"]
            if local["device_id"] == remote["device_id"]:
                continue
            approved = receiver.post("/api/v1/nostr/causal/devices/approve", json={
                **GOOD, **remote, "label": remote["device_id"][:8],
            })
            assert approved.status_code == 200, approved.text
    return identities


def enable_sync(client, mode="create", import_mode="NEW_ONLY"):
    body = {"mode": mode}
    if mode == "join":
        body["group_id_hex"] = SYNC_GROUP
    enabled = client.post("/api/v1/nostr/sync/enable", json=body)
    assert enabled.status_code == 200, enabled.text
    if mode == "join" and enabled.json().get("manifest_id") is None:
        with transaction(
            client.app.state.database_path, client.app.state.sessions.active_key()
        ) as connection:
            nostr_sync._state_set(connection, "sync_import_status", "completed")
            nostr_sync._state_set(connection, "sync_import_mode", import_mode)
        return enabled
    confirmed = client.post("/api/v1/nostr/sync/import/confirm", json={
        **GOOD, "manifest_id": enabled.json()["manifest_id"], "mode": import_mode,
    })
    assert confirmed.status_code == 200, confirmed.text
    return enabled


def test_identity_actions_require_reauthentication_and_hide_secrets(tmp_path):
    client = make_device(tmp_path, "a")
    denied = client.post("/api/v1/nostr/identity/create", json={"password": PASSWORD, "code": "000000"})
    assert denied.status_code == 401
    assert client.post("/api/v1/nostr/identity/create", json={}).status_code in {400, 401}

    created = client.post("/api/v1/nostr/identity/create", json=GOOD)
    assert created.status_code == 200, created.text
    hint = created.json()["npub_hint"]
    status_body = client.get("/api/v1/nostr/status").json()
    assert status_body["identity_configured"] is True
    assert status_body["npub_hint"] == hint and "nsec" not in str(status_body)

    assert client.post("/api/v1/nostr/identity/reveal", json={"password": PASSWORD}).status_code in {400, 401}
    revealed = client.post("/api/v1/nostr/identity/reveal", json=GOOD)
    assert revealed.status_code == 200
    assert revealed.headers["cache-control"] == "no-store"
    assert revealed.json()["nsec"].startswith("nsec1")
    assert client.post("/api/v1/nostr/identity/create", json=GOOD).status_code == 409


def test_causal_fingerprint_approval_requires_reauth_and_cannot_reapprove_revoked_epoch(tmp_path, monkeypatch):
    wrapper_key = AESGCM.generate_key(bit_length=256)

    def transform(value, entropy, *, protect):
        if protect:
            nonce = os.urandom(12)
            return nonce + AESGCM(wrapper_key).encrypt(nonce, value, entropy)
        return AESGCM(wrapper_key).decrypt(value[:12], value[12:], entropy)

    monkeypatch.setattr(causal_identity, "_transform", transform)
    a = make_device(tmp_path, "a")
    b = make_device(tmp_path, "b")
    assert a.get("/api/v1/nostr/causal/devices").json()["local"] is None
    assert a.post("/api/v1/nostr/causal/identity", json={"password": PASSWORD, "code": "000000"}).status_code == 401
    local = a.post("/api/v1/nostr/causal/identity", json=GOOD)
    local_identity = local.json()
    remote = b.post("/api/v1/nostr/causal/identity", json=GOOD)
    assert local.status_code == remote.status_code == 200
    remote_identity = remote.json()
    assert remote_identity["fingerprint"] == fingerprint(remote_identity["device_id"], remote_identity["device_epoch"])
    repeated = a.post("/api/v1/nostr/causal/identity", json=GOOD)
    assert repeated.status_code == 200
    assert repeated.json()["device_id"] == local_identity["device_id"]
    request = {**GOOD, **remote_identity, "label": "Laptop"}
    assert a.post("/api/v1/nostr/causal/devices/approve", json={**request, "code": "000000"}).status_code == 401
    assert a.post("/api/v1/nostr/causal/devices/approve", json={**request, "fingerprint": "0" * 64}).status_code == 409
    assert len(a.get("/api/v1/nostr/causal/devices").json()["devices"]) == 1
    assert a.post("/api/v1/nostr/causal/devices/approve", json=request).status_code == 200
    assert a.post("/api/v1/nostr/causal/devices/approve", json=request).status_code == 409

    renamed = a.post("/api/v1/nostr/causal/devices/rename", json={
        **GOOD, "device_id": local_identity["device_id"],
        "device_epoch": local_identity["device_epoch"], "label": "Mein Laptop",
    })
    assert renamed.status_code == 200
    assert next(
        item for item in a.get("/api/v1/nostr/causal/devices").json()["devices"]
        if item["device_id"] == local_identity["device_id"]
    )["label"] == "Mein Laptop"
    with transaction(a.app.state.database_path, a.app.state.sessions.active_key()) as connection:
        owner_id = connection.execute("SELECT owner_id FROM causal_local_device").fetchone()[0]
        assert is_approved(connection, owner_id, remote_identity)
        assert not is_approved(connection, owner_id, {**remote_identity, "device_epoch": local.json()["device_epoch"]})
    revoke = {**GOOD, "device_id": remote_identity["device_id"], "device_epoch": remote_identity["device_epoch"]}
    assert a.post("/api/v1/nostr/causal/devices/revoke", json=revoke).status_code == 200
    with transaction(a.app.state.database_path, a.app.state.sessions.active_key()) as connection:
        assert not is_approved(connection, owner_id, remote_identity)
    devices = a.get("/api/v1/nostr/causal/devices")
    assert devices.headers["cache-control"] == "no-store"
    assert next(item for item in devices.json()["devices"] if item["device_id"] == remote_identity["device_id"])["revoked_at"]
    assert a.post("/api/v1/nostr/causal/devices/approve", json=request).status_code == 409
    identity_file = Path(f"{a.app.state.database_path}.causal-device")
    identity_file.unlink()
    unavailable = a.get("/api/v1/nostr/causal/devices")
    assert unavailable.status_code == 409
    assert unavailable.json()["detail"] == "causal_identity_unavailable"
    assert a.post("/api/v1/nostr/causal/identity", json=GOOD).status_code == 409


def test_relay_list_is_extensible_reducible_and_checked(tmp_path):
    client = make_device(tmp_path, "a")
    relays = client.get("/api/v1/nostr/relays").json()
    assert len(relays) >= 3 and all(r["url"].startswith("wss://") for r in relays)

    assert client.post("/api/v1/nostr/relays", json={**GOOD, "url": "ws://insecure.example"}).status_code in {400, 422}
    assert client.post("/api/v1/nostr/relays", json={"password": PASSWORD, "code": "000000", "url": "wss://x.example"}).status_code == 401
    added = client.post("/api/v1/nostr/relays", json={**GOOD, "url": "wss://down.example"})
    assert added.status_code == 201
    checked = {r["url"]: r for r in client.post("/api/v1/nostr/relays/check").json()}
    assert checked["wss://down.example"]["status"] == "offline"
    assert any(r["status"] == "connected" for r in checked.values())

    removed = client.post("/api/v1/nostr/relays/remove", json={**GOOD, "url": "wss://down.example"})
    assert removed.status_code == 200
    assert all(r["url"] != "wss://down.example" for r in removed.json())
    for relay in removed.json()[:-1]:
        client.post("/api/v1/nostr/relays/remove", json={**GOOD, "url": relay["url"]})
    last = client.get("/api/v1/nostr/relays").json()
    assert len(last) == 1
    assert client.post("/api/v1/nostr/relays/remove", json={**GOOD, "url": last[0]["url"]}).status_code == 409


def test_patient_changes_sync_between_two_devices(tmp_path):
    a = make_device(tmp_path, "a")
    b = make_device(tmp_path, "b")
    assert a.post("/api/v1/nostr/identity/create", json=GOOD).status_code == 200
    exported = a.post("/api/v1/nostr/identity/export", json={**GOOD, "export_passphrase": "correct horse battery"})
    assert exported.status_code == 200
    wrong = b.post("/api/v1/nostr/identity/import", json={
        **GOOD, "ncryptsec": exported.json()["ncryptsec"], "export_passphrase": "wrong passphrase!!"})
    assert wrong.status_code == 409
    imported = b.post("/api/v1/nostr/identity/import", json={
        **GOOD, "ncryptsec": exported.json()["ncryptsec"], "export_passphrase": "correct horse battery"})
    assert imported.status_code == 200
    assert imported.json()["npub_hint"] == a.get("/api/v1/nostr/status").json()["npub_hint"]
    enable_causal_devices(a, b)

    existing = a.post("/api/v1/patients", json=patient_request("Existing")).json()["id"]
    enable_sync(a, import_mode="FULL")
    enable_sync(b, "join")
    created = a.post("/api/v1/patients", json=patient_request("Sync Alice")).json()["id"]

    assert a.post("/api/v1/nostr/sync/run").json()["sent"] == 2
    received = b.post("/api/v1/nostr/sync/run").json()
    assert received["applied"] == 2
    names = {p["id"]: p["current_name"] for p in b.get("/api/v1/patients").json()}
    assert names == {existing: "Existing", created: "Sync Alice"}
    assert b.post("/api/v1/nostr/sync/run").json()["applied"] == 0  # idempotent

    assert a.put(f"/api/v1/patients/{created}", json=patient_request("Sync Alice")).status_code == 200
    assert a.post("/api/v1/nostr/sync/run").json()["sent"] == 0

    assert a.put(f"/api/v1/patients/{created}", json=patient_request("Sync Alice Renamed")).status_code == 200
    a.post("/api/v1/nostr/sync/run")
    assert b.post("/api/v1/nostr/sync/run").json()["applied"] == 1
    assert b.get(f"/api/v1/patients/{created}").json()["current_name"] == "Sync Alice Renamed"

    same_update = {**patient_request("Sync Alice Renamed"), "gender": "female"}
    assert a.put(f"/api/v1/patients/{created}", json=same_update).status_code == 200
    assert b.put(f"/api/v1/patients/{created}", json=same_update).status_code == 200
    a.post("/api/v1/nostr/sync/run")
    b.post("/api/v1/nostr/sync/run")
    b.post("/api/v1/nostr/sync/run")
    a.post("/api/v1/nostr/sync/run")
    assert a.get("/api/v1/nostr/sync/conflicts").json() == []
    assert b.get("/api/v1/nostr/sync/conflicts").json() == []
    assert a.get("/api/v1/nostr/status").json()["sync"]["conflicts"] == 0
    assert b.get("/api/v1/nostr/status").json()["sync"]["conflicts"] == 0

    # Concurrent edits are kept as conflict variants, never silently overwritten.
    a.put(f"/api/v1/patients/{created}", json=patient_request("From A"))
    b.put(f"/api/v1/patients/{created}", json=patient_request("From B"))
    a.post("/api/v1/nostr/sync/run")
    b.post("/api/v1/nostr/sync/run")
    result = b.post("/api/v1/nostr/sync/run")
    assert b.get(f"/api/v1/patients/{created}").json()["current_name"] == "From B"
    response = b.get("/api/v1/nostr/sync/conflicts")
    assert response.headers["cache-control"] == "no-store"
    conflicts = response.json()
    assert len(conflicts) == 1
    names = next(diff for diff in conflicts[0]["differences"] if diff["field"] == "current_name")
    assert {item["value"] for item in names["incoming"]} == {"From A", "From B"}
    assert b.get("/api/v1/nostr/status").json()["sync"]["conflicts"] == 1

    assert a.delete(f"/api/v1/patients/{existing}").status_code == 204
    a.post("/api/v1/nostr/sync/run")
    b.post("/api/v1/nostr/sync/run")
    assert b.get(f"/api/v1/patients/{existing}").json()["active"] is False


def test_oversized_outbox_event_is_visible_and_remains_pending(tmp_path, monkeypatch):
    a = make_device(tmp_path, "a")
    assert a.post("/api/v1/nostr/identity/create", json=GOOD).status_code == 200
    enable_causal_devices(a)
    enable_sync(a)
    assert a.post("/api/v1/patients", json=patient_request("Synthetic")).status_code == 201

    original_limit = nostr_sync.MAX_SYNC_BYTES
    monkeypatch.setattr(nostr_sync, "MAX_SYNC_BYTES", 1)
    for _ in range(2):
        response = a.post("/api/v1/nostr/sync/run")
        assert response.status_code == 409
        assert response.json()["detail"] == "sync_event_too_large"
        sync = a.get("/api/v1/nostr/status").json()["sync"]
        assert sync["pending_outbound"] == 1
        assert sync["last_error"] == "sync_event_too_large"

    monkeypatch.setattr(nostr_sync, "MAX_SYNC_BYTES", original_limit)
    assert a.post("/api/v1/nostr/sync/run").json()["sent"] == 1
    sync = a.get("/api/v1/nostr/status").json()["sync"]
    assert sync["pending_outbound"] == 0
    assert not sync["last_error"]


def test_unpublished_patient_event_is_reported_and_retried(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_MARMOT_FAIL_SEND", "1")
    a = make_device(tmp_path, "a")
    assert a.post("/api/v1/nostr/identity/create", json=GOOD).status_code == 200
    enable_causal_devices(a)
    enable_sync(a)
    assert a.post("/api/v1/patients", json=patient_request("Synthetic")).status_code == 201
    response = a.post("/api/v1/nostr/sync/run")
    assert response.status_code == 503
    assert response.json()["detail"] == "sync_publish_failed"
    sync = a.get("/api/v1/nostr/status").json()["sync"]
    assert sync["pending_outbound"] == 1
    assert sync["last_error"] == "sync_publish_failed"
    monkeypatch.delenv("FAKE_MARMOT_FAIL_SEND")
    a.app.state.marmot_bridge.stop()
    assert a.post("/api/v1/nostr/sync/run").json()["sent"] == 1
    assert a.get("/api/v1/nostr/status").json()["sync"]["pending_outbound"] == 0


def test_revocation_between_publications_stops_the_remaining_outbox(tmp_path, monkeypatch):
    a = make_device(tmp_path, "a")
    assert a.post("/api/v1/nostr/identity/create", json=GOOD).status_code == 200
    enable_causal_devices(a)
    enable_sync(a)
    assert a.post("/api/v1/patients", json=patient_request("First")).status_code == 201
    assert a.post("/api/v1/patients", json=patient_request("Second")).status_code == 201
    bridge = a.app.state.marmot_bridge
    original = bridge.call
    published = []

    def revoke_after_first(command, *args, **kwargs):
        result = original(command, *args, **kwargs)
        call_payload = json.loads(args[0]["payload"]) if command == "sync.send" else {}
        if command == "sync.send" and call_payload.get("kind") == nostr_sync.CAUSAL_KIND:
            published.append(result)
            assert a.post("/api/v1/consent/revoke").status_code == 204
        return result

    monkeypatch.setattr(bridge, "call", revoke_after_first)
    response = a.post("/api/v1/nostr/sync/run")
    assert response.status_code == 403
    assert len(published) == 1
    assert a.get("/api/v1/nostr/status").json()["sync"]["pending_outbound"] == 1


def test_revoked_patient_consent_stops_outgoing_sync_and_keeps_outbox(tmp_path):
    a = make_device(tmp_path, "a")
    assert a.post("/api/v1/nostr/identity/create", json=GOOD).status_code == 200
    enable_causal_devices(a)
    enable_sync(a)
    assert a.post("/api/v1/patients", json=patient_request("Synthetic")).status_code == 201
    assert a.post("/api/v1/consent/revoke").status_code == 204
    result = a.post("/api/v1/nostr/sync/run")
    assert result.status_code == 403
    sync = a.get("/api/v1/nostr/status").json()["sync"]
    assert sync["pending_outbound"] == 1
    assert sync["last_error"] == "consent_or_capability_denied"
    bus = Path(os.environ["FAKE_MARMOT_BUS"])
    assert not any(
        "plaintext" in (line := json.loads(raw))
        and json.loads(line["plaintext"]).get("kind") == nostr_sync.CAUSAL_KIND
        for raw in bus.read_text().splitlines()
    )


def test_sync_cannot_be_enabled_when_patient_consent_is_revoked(tmp_path):
    a = make_device(tmp_path, "a")
    assert a.post("/api/v1/nostr/identity/create", json=GOOD).status_code == 200
    enable_causal_devices(a)
    assert a.post("/api/v1/patients", json=patient_request("Synthetic")).status_code == 201
    assert a.post("/api/v1/consent/revoke").status_code == 204
    assert a.post("/api/v1/nostr/sync/enable", json={"mode": "create"}).status_code == 403
    sync = a.get("/api/v1/nostr/status").json()["sync"]
    assert sync["enabled"] is False
    assert sync["pending_outbound"] == 0
    assert not Path(os.environ["FAKE_MARMOT_BUS"]).exists()


def test_revoked_patient_capability_stops_outgoing_sync(tmp_path):
    a = make_device(tmp_path, "a")
    assert a.post("/api/v1/nostr/identity/create", json=GOOD).status_code == 200
    enable_causal_devices(a)
    enable_sync(a)
    assert a.post("/api/v1/patients", json=patient_request("Synthetic")).status_code == 201
    with transaction(a.app.state.database_path, a.app.state.sessions.active_key()) as connection:
        connection.execute("UPDATE capability_grants SET status = 'REVOKED'")
    assert a.post("/api/v1/nostr/sync/run").status_code == 403
    assert a.get("/api/v1/nostr/status").json()["sync"]["pending_outbound"] == 1
    bus = Path(os.environ["FAKE_MARMOT_BUS"])
    assert not any(
        "plaintext" in (line := json.loads(raw))
        and json.loads(line["plaintext"]).get("kind") == nostr_sync.CAUSAL_KIND
        for raw in bus.read_text().splitlines()
    )


def test_revoked_patient_consent_does_not_consume_incoming_event(tmp_path):
    a, b = make_device(tmp_path, "a"), make_device(tmp_path, "b")
    assert a.post("/api/v1/nostr/identity/create", json=GOOD).status_code == 200
    enable_causal_devices(a, b)
    enable_sync(a)
    enable_sync(b, "join")
    assert a.post("/api/v1/patients", json=patient_request("Synthetic")).status_code == 201
    assert a.post("/api/v1/nostr/sync/run").json()["sent"] == 1
    assert b.post("/api/v1/consent/revoke").status_code == 204
    assert b.post("/api/v1/nostr/sync/run").status_code == 403
    sync = b.get("/api/v1/nostr/status").json()["sync"]
    assert sync["last_error"] == "consent_or_capability_denied"

    db_path = b.app.state.database_path
    key = b.app.state.sessions.active_key()
    with transaction(db_path, key) as connection:
        assert connection.execute("SELECT COUNT(*) FROM nostr_sync_inbox").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM patients").fetchone()[0] == 0
        connection.execute("UPDATE consent SET status = 'ACTIVE'")
    assert b.post("/api/v1/nostr/sync/run").json()["applied"] == 1
    assert b.get("/api/v1/patients").json()[0]["current_name"] == "Synthetic"


def test_invalid_or_non_synthetic_events_are_rejected(tmp_path):
    a = make_device(tmp_path, "a")
    b = make_device(tmp_path, "b")
    a.post("/api/v1/nostr/identity/create", json=GOOD)
    enable_causal_devices(a, b)
    enable_sync(a)
    enable_sync(b, "join")
    bus = Path(__import__("os").environ["FAKE_MARMOT_BUS"])
    import json

    base = {"v": 1, "kind": "lifeledger.patient.v1", "origin": "other-device", "op": "upsert",
            "patient_id": "11111111-1111-1111-1111-111111111111", "rev": 1, "base_rev": 0,
            "resource": {"resourceType": "Patient", "name": [{"use": "official", "text": "X"}],
                         "birthDate": "1990-01-01", "gender": "other"}}
    lines = [
        {**base, "event_id": "evt-non-synthetic-1", "synthetic": False},
        {**base, "event_id": "evt-bad-revision-1", "synthetic": True, "rev": 5, "base_rev": 0},
        {**base, "event_id": "evt-future-birth-1", "synthetic": True,
         "resource": {**base["resource"], "birthDate": "2999-01-01"}},
    ]
    with bus.open("a") as handle:
        for event in lines:
            handle.write(json.dumps({"from": "elsewhere", "plaintext": json.dumps(event)}) + "\n")
    summary = b.post("/api/v1/nostr/sync/run").json()
    assert summary["rejected"] == 3 and summary["applied"] == 0
    assert b.get("/api/v1/nostr/status").json()["sync"]["rejected"] == 3
    assert b.post("/api/v1/nostr/sync/run").json()["rejected"] == 0
    assert b.get("/api/v1/nostr/status").json()["sync"]["rejected"] == 3
    with transaction(b.app.state.database_path, b.app.state.sessions.active_key()) as connection:
        rows = connection.execute("SELECT * FROM nostr_sync_rejections").fetchall()
        assert len(rows) == 3
        assert all("plaintext" not in row.keys() and "payload" not in row.keys() for row in rows)
        assert all(row["reason"] for row in rows)
        nostr_sync._state_set(connection, "sync_cursor", "0")
    details = b.get("/api/v1/nostr/sync/rejections")
    assert details.status_code == 200
    assert len(details.json()) == 3
    assert all(item["reason"] for item in details.json())
    replay = b.post("/api/v1/nostr/sync/run").json()
    assert replay["rejected"] == 3
    assert replay["rejected_total"] == 3
    assert b.get("/api/v1/patients").json() == []


def test_duplicate_import_event_does_not_remain_rejected(tmp_path):
    a = make_device(tmp_path, "duplicate-source")
    b = make_device(tmp_path, "duplicate-target")
    a.post("/api/v1/nostr/identity/create", json=GOOD)
    enable_causal_devices(a, b)
    enable_sync(a, import_mode="FULL")
    enable_sync(b, "join")
    patient_id = a.post(
        "/api/v1/patients", json=patient_request("Duplicate import")
    ).json()["id"]
    a.post("/api/v1/nostr/sync/run")
    received = b.post("/api/v1/nostr/sync/run")
    assert received.json()["applied"] == 1
    event_id = None
    with transaction(
        b.app.state.database_path, b.app.state.sessions.active_key()
    ) as connection:
        event_id = connection.execute(
            "SELECT event_id FROM causal_patient_events WHERE resource_id = ?",
            (patient_id,),
        ).fetchone()["event_id"]
        connection.execute(
            "INSERT INTO nostr_sync_rejections"
            "(owner_id, group_id, insert_order, recorded_at, reason, event_id) "
            "VALUES (?, ?, 999, ?, 'invalid_sync_event', ?)",
            (
                connection.execute(
                    "SELECT owner_id FROM causal_local_device"
                ).fetchone()["owner_id"],
                SYNC_GROUP, nostr_sync._now(), event_id,
            ),
        )
        nostr_sync._state_set(connection, "sync_cursor", "0")
    repeated = b.post("/api/v1/nostr/sync/run")
    assert repeated.json()["applied"] == 0
    assert repeated.json()["rejected"] == 0
    assert b.get("/api/v1/nostr/sync/rejections").json() == []


def test_sync_errors_and_revoked_devices_can_be_hidden(tmp_path):
    owner, peer = make_device(tmp_path, "hide-owner"), make_device(
        tmp_path, "hide-peer"
    )
    identities = enable_causal_devices(owner, peer)
    with transaction(
        owner.app.state.database_path, owner.app.state.sessions.active_key()
    ) as connection:
        connection.execute(
            "INSERT INTO nostr_sync_rejections"
            "(owner_id, group_id, insert_order, recorded_at, reason) "
            "VALUES (?, ?, 999, ?, 'diagnostic')",
            (
                connection.execute(
                    "SELECT owner_id FROM causal_local_device"
                ).fetchone()["owner_id"],
                SYNC_GROUP, nostr_sync._now(),
            ),
        )
    assert owner.delete("/api/v1/nostr/sync/rejections").json()["cleared"] == 1
    assert owner.get("/api/v1/nostr/sync/rejections").json() == []
    assert owner.post("/api/v1/nostr/causal/devices/revoke", json={
        **GOOD, "device_id": identities[1]["device_id"],
        "device_epoch": identities[1]["device_epoch"],
    }).status_code == 200
    hidden = owner.post("/api/v1/nostr/causal/devices/hide", json={
        **GOOD, "device_id": identities[1]["device_id"],
        "device_epoch": identities[1]["device_epoch"],
    })
    assert hidden.status_code == 200
    assert all(
        item["device_id"] != identities[1]["device_id"]
        for item in owner.get("/api/v1/nostr/causal/devices").json()["devices"]
    )


def test_synthetic_chat_is_queued_and_received_once(tmp_path):
    a = make_device(tmp_path, "a")
    b = make_device(tmp_path, "b")
    assert a.post("/api/v1/nostr/chat/messages", json={"text": "test"}).status_code == 409
    a.post("/api/v1/nostr/identity/create", json=GOOD)
    enable_causal_devices(a, b)
    enable_sync(a)
    enable_sync(b, "join")
    assert a.post("/api/v1/nostr/chat/messages", json={"text": "  "}).status_code in {400, 422}
    assert a.post("/api/v1/nostr/chat/messages", json={"text": "ü" * 2049}).status_code in {400, 422}
    sent = a.post("/api/v1/nostr/chat/messages", json={"text": "Hallo vom Testgerät"})
    assert sent.status_code == 201
    assert a.get("/api/v1/nostr/chat/messages").json()[0]["sent_at"] is None
    assert a.post("/api/v1/nostr/sync/run").json()["sent"] == 1
    assert b.post("/api/v1/nostr/sync/run").status_code == 200
    received = b.get("/api/v1/nostr/chat/messages")
    assert received.headers["cache-control"] == "no-store"
    assert [(item["direction"], item["text"]) for item in received.json()] == [
        ("received", "Hallo vom Testgerät")
    ]
    assert b.post("/api/v1/nostr/sync/run").status_code == 200
    assert len(b.get("/api/v1/nostr/chat/messages").json()) == 1
    assert a.get("/api/v1/nostr/chat/messages").json()[0]["sent_at"] is not None


def test_coverage_and_medication_changes_sync_live(tmp_path):
    a, b = make_device(tmp_path, "resource-a"), make_device(tmp_path, "resource-b")
    a.post("/api/v1/nostr/identity/create", json=GOOD)
    enable_causal_devices(a, b)
    enable_sync(a)
    enable_sync(b, "join")
    patient_id = a.post(
        "/api/v1/patients", json=patient_request("Resource live sync")
    ).json()["id"]
    with transaction(
        a.app.state.database_path, a.app.state.sessions.active_key()
    ) as connection:
        patient_created_at = connection.execute(
            "SELECT created_at FROM patients WHERE resource_id = ?",
            (patient_id,),
        ).fetchone()["created_at"]
    a.post("/api/v1/nostr/sync/run")
    b.post("/api/v1/nostr/sync/run")
    coverage = a.post("/api/v1/coverages", json={
        "synthetic": True,
        "resource": {
            "resourceType": "Coverage", "status": "active",
            "beneficiary": {"reference": f"Patient/{patient_id}"},
            "payor": [{"display": "Live insurer"}],
            "identifier": [{
                "system": "urn:lifeledger:coverage:insurance-number",
                "value": "LIVE-1",
            }],
            "extension": [{
                "url": "urn:lifeledger:fhir:StructureDefinition:coverage-country",
                "valueString": "DE",
            }],
        },
    }).json()
    medication = a.post(
        f"/api/v1/patients/{patient_id}/medication-statements", json={
            "patient_id": patient_id, "medication_text": "Live medication",
            "effective_datetime": datetime.now(timezone.utc).isoformat(),
            "synthetic": True,
        }
    ).json()
    sent = a.post("/api/v1/nostr/sync/run")
    assert sent.status_code == 200 and sent.json()["sent"] >= 2
    received = b.post("/api/v1/nostr/sync/run")
    assert received.status_code == 200 and received.json()["applied"] >= 2
    target_timeline = b.get(
        f"/api/v1/patients/{patient_id}/timeline"
    ).json()
    assert datetime.fromisoformat(next(
        item["occurred_at"] for item in target_timeline
        if item["resource_type"] == "Patient"
    )) == datetime.fromisoformat(patient_created_at)
    assert b.get(f"/api/v1/coverages/{coverage['id']}").json() == coverage
    assert any(
        item["id"] == medication["id"]
        for item in b.get(
            f"/api/v1/patients/{patient_id}/medication-statements"
        ).json()
    )


def test_encrypted_document_syncs_between_approved_causal_devices(tmp_path):
    a, b = make_device(tmp_path, "a"), make_device(tmp_path, "b")
    assert a.post("/api/v1/nostr/identity/create", json=GOOD).status_code == 200
    exported = a.post("/api/v1/nostr/identity/export", json={
        **GOOD, "export_passphrase": "correct horse battery",
    }).json()["ncryptsec"]
    assert b.post("/api/v1/nostr/identity/import", json={
        **GOOD, "ncryptsec": exported, "export_passphrase": "correct horse battery",
    }).status_code == 200
    enable_causal_devices(a, b)
    enable_sync(a)
    enable_sync(b, "join")
    for client in (a, b):
        settings = client.post("/api/v1/nostr/documents/settings", json={
            **GOOD, "enabled": True, "max_mib": 4,
        })
        assert settings.status_code == 200, settings.text
    patient_id = a.post("/api/v1/patients", json=patient_request("Document Patient")).json()["id"]
    content = b"synthetic encrypted document marker\n" * 2000
    document = a.post(f"/api/v1/patients/{patient_id}/documents", json={
        "patient_id": patient_id, "title": "Synthetic attachment",
        "content_type": "text/plain",
        "content_base64": base64.b64encode(content).decode(), "synthetic": True,
    })
    assert document.status_code == 201, document.text
    sent = a.post("/api/v1/nostr/sync/run")
    assert sent.status_code == 200 and sent.json()["sent"] == 2, sent.text
    received = b.post("/api/v1/nostr/sync/run")
    assert received.status_code == 200 and received.json()["applied"] == 2, received.text
    remote = b.get(f"/api/v1/documents/{document.json()['id']}")
    assert remote.status_code == 200
    assert base64.b64decode(remote.json()["content"][0]["attachment"]["data"]) == content
    assert b.get("/api/v1/nostr/status").json()["documents"] == {
        "enabled": True, "max_mib": 4, "pending": 0, "last_error": None,
    }


def test_document_over_configured_limit_stays_local_and_is_reported(tmp_path):
    client = make_device(tmp_path, "a")
    assert client.post("/api/v1/nostr/identity/create", json=GOOD).status_code == 200
    enable_causal_devices(client)
    enable_sync(client)
    assert client.post("/api/v1/nostr/documents/settings", json={
        **GOOD, "enabled": True, "max_mib": 1,
    }).status_code == 200
    patient_id = client.post("/api/v1/patients", json=patient_request("Large Document")).json()["id"]
    content = b"x" * (1024 * 1024 + 1)
    created = client.post(f"/api/v1/patients/{patient_id}/documents", json={
        "patient_id": patient_id, "title": "Too large for Nostr",
        "content_type": "text/plain",
        "content_base64": base64.b64encode(content).decode(), "synthetic": True,
    })
    assert created.status_code == 201
    status = client.get("/api/v1/nostr/status").json()["documents"]
    assert status["pending"] == 0
    assert status["last_error"] == "document_exceeds_configured_limit"


def test_revoked_causal_device_cannot_apply_patient_event(tmp_path):
    a, b = make_device(tmp_path, "a"), make_device(tmp_path, "b")
    assert a.post("/api/v1/nostr/identity/create", json=GOOD).status_code == 200
    identities = enable_causal_devices(a, b)
    enable_sync(a)
    enable_sync(b, "join")
    remote = identities[0]
    assert b.post("/api/v1/nostr/causal/devices/revoke", json={
        **GOOD, "device_id": remote["device_id"], "device_epoch": remote["device_epoch"],
    }).status_code == 200
    assert a.post("/api/v1/patients", json=patient_request("Unapproved")).status_code == 201
    assert a.post("/api/v1/nostr/sync/run").json()["sent"] == 1
    received = b.post("/api/v1/nostr/sync/run")
    assert received.status_code == 200
    assert received.json()["applied"] == 0 and received.json()["rejected"] >= 1
    assert b.get("/api/v1/patients").json() == []


def test_removing_device_requires_fresh_mfa(tmp_path):
    client = make_device(tmp_path, "a")
    client.post("/api/v1/nostr/identity/create", json=GOOD)
    slot = "a" * 64
    assert client.post("/api/v1/nostr/devices/remove", json={
        "password": PASSWORD, "code": "000000", "slot_id_hex": slot,
    }).status_code == 401
    assert client.post("/api/v1/nostr/devices/remove", json={
        **GOOD, "slot_id_hex": slot,
    }).status_code == 200


def test_join_requires_explicit_persisted_group_reference(tmp_path):
    a, b = make_device(tmp_path, "a"), make_device(tmp_path, "b")
    enable_causal_devices(a, b)
    enable_sync(a)
    assert b.post("/api/v1/nostr/sync/enable", json={"mode": "join"}).status_code in {400, 422}
    unknown = b.post("/api/v1/nostr/sync/enable", json={
        "mode": "join", "group_id_hex": "cd" * 16,
    })
    assert unknown.status_code == 404
    assert b.get("/api/v1/nostr/status").json()["sync"]["group_id"] is None


def test_new_only_does_not_queue_preexisting_state_and_confirmation_is_idempotent(tmp_path):
    client = make_device(tmp_path, "a")
    enable_causal_devices(client)
    existing = client.post("/api/v1/patients", json=patient_request("Pre-existing")).json()["id"]
    enabled = client.post("/api/v1/nostr/sync/enable", json={"mode": "create"})
    assert enabled.status_code == 200
    assert client.get("/api/v1/nostr/status").json()["sync"]["pending_outbound"] == 0
    assert client.post("/api/v1/nostr/sync/run").status_code == 200
    request = {
        **GOOD, "manifest_id": enabled.json()["manifest_id"], "mode": "NEW_ONLY",
    }
    first = client.post("/api/v1/nostr/sync/import/confirm", json=request)
    second = client.post("/api/v1/nostr/sync/import/confirm", json=request)
    assert first.status_code == second.status_code == 200
    assert client.post("/api/v1/nostr/sync/run").json()["sent"] == 0
    with transaction(
        client.app.state.database_path, client.app.state.sessions.active_key()
    ) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM causal_patient_outbox"
        ).fetchone()[0] == 0
        assert connection.execute(
            "SELECT event_id FROM causal_patient_events WHERE state = 'accepted'"
        ).fetchone() is not None
    assert client.get(f"/api/v1/patients/{existing}").status_code == 200


def test_pending_device_can_be_promoted_without_reenrollment(tmp_path):
    a, b = make_device(tmp_path, "a"), make_device(tmp_path, "b")
    identities = []
    for client in (a, b):
        identities.append(client.post("/api/v1/nostr/causal/identity", json=GOOD).json())
    pending = {**GOOD, **identities[1], "label": "Laptop", "status": "pending"}
    assert a.post("/api/v1/nostr/causal/devices/approve", json=pending).json()["status"] == "pending"
    device = next(
        item for item in a.get("/api/v1/nostr/causal/devices").json()["devices"]
        if item["device_id"] == identities[1]["device_id"]
    )
    assert device["status"] == "pending" and device["approved_at"] is None
    approved = a.post("/api/v1/nostr/causal/devices/approve", json={
        **pending, "status": "approved",
    })
    assert approved.status_code == 200
    assert next(
        item for item in a.get("/api/v1/nostr/causal/devices").json()["devices"]
        if item["device_id"] == identities[1]["device_id"]
    )["status"] == "approved"


def test_full_import_includes_historical_documents(tmp_path):
    a, b = make_device(tmp_path, "a"), make_device(tmp_path, "b")
    a.post("/api/v1/nostr/identity/create", json=GOOD)
    exported = a.post("/api/v1/nostr/identity/export", json={
        **GOOD, "export_passphrase": "correct horse battery",
    }).json()["ncryptsec"]
    b.post("/api/v1/nostr/identity/import", json={
        **GOOD, "ncryptsec": exported, "export_passphrase": "correct horse battery",
    })
    enable_causal_devices(a, b)
    patient_id = a.post("/api/v1/patients", json=patient_request("Historical")).json()["id"]
    content = b"historical synthetic document"
    document_id = a.post(f"/api/v1/patients/{patient_id}/documents", json={
        "patient_id": patient_id, "title": "Historical", "content_type": "text/plain",
        "content_base64": base64.b64encode(content).decode(), "synthetic": True,
    }).json()["id"]
    enable_sync(a, import_mode="FULL")
    enable_sync(b, "join")
    assert a.post("/api/v1/nostr/sync/run").json()["sent"] == 2
    received = b.post("/api/v1/nostr/sync/run").json()
    assert received["applied"] == 2
    remote = b.get(f"/api/v1/documents/{document_id}")
    assert base64.b64decode(remote.json()["content"][0]["attachment"]["data"]) == content


def test_signed_chat_is_only_applied_to_selected_recipient(tmp_path):
    a, b, c = [make_device(tmp_path, name) for name in ("a", "b", "c")]
    identities = enable_causal_devices(a, b, c)
    enable_sync(a)
    enable_sync(b, "join")
    enable_sync(c, "join")
    target = identities[1]["device_id"]
    sent = a.post("/api/v1/nostr/chat/messages", json={
        "text": "targeted", "target_device_ids": [target],
    })
    assert sent.status_code == 201
    assert a.post("/api/v1/nostr/sync/run").json()["sent"] == 1
    b.post("/api/v1/nostr/sync/run")
    c.post("/api/v1/nostr/sync/run")
    assert [item["text"] for item in b.get("/api/v1/nostr/chat/messages").json()] == ["targeted"]
    assert c.get("/api/v1/nostr/chat/messages").json() == []


def test_revocation_replicates_and_incompatible_capability_fails_closed(tmp_path):
    a, b = make_device(tmp_path, "a"), make_device(tmp_path, "b")
    identities = enable_causal_devices(a, b)
    enable_sync(a)
    enable_sync(b, "join")
    assert a.post("/api/v1/nostr/causal/devices/revoke", json={
        **GOOD, "device_id": identities[1]["device_id"],
        "device_epoch": identities[1]["device_epoch"],
    }).status_code == 200
    a.post("/api/v1/nostr/sync/run")
    b.post("/api/v1/nostr/sync/run")
    with transaction(
        b.app.state.database_path, b.app.state.sessions.active_key()
    ) as connection:
        chains = [
            dict(row) for row in connection.execute(
                "SELECT device_id, last_sequence, last_hash "
                "FROM nostr_management_chain"
            ).fetchall()
        ]
    assert b.get("/api/v1/nostr/causal/management-gate").json()["status"] == "REVOKED", (
        [(item["reason"], item["event_kind"])
         for item in b.get("/api/v1/nostr/sync/rejections").json()], chains,
    )
    recovery_poll = b.post("/api/v1/nostr/sync/run")
    assert recovery_poll.status_code == 200
    assert recovery_poll.json()["authorization"] == "REVOKED"

    compatible = a.get("/api/v1/nostr/capabilities").json()
    assert compatible["local"]["app_version"]
    assert compatible["local"]["compatibility"] == "compatible"
    with transaction(a.app.state.database_path, a.app.state.sessions.active_key()) as connection:
        connection.execute(
            "UPDATE causal_device_approvals SET capabilities = ? "
            "WHERE device_id = ?",
            (json.dumps({
                "app_version": "future", "protocol_min": 99, "protocol_max": 99,
                "features": [], "observed_at": nostr_sync._now(),
            }), identities[1]["device_id"]),
        )
        connection.execute(
            "UPDATE causal_device_approvals SET status = 'approved', revoked_at = NULL "
            "WHERE device_id = ?", (identities[1]["device_id"],)
        )
    peer = next(
        item for item in a.get("/api/v1/nostr/capabilities").json()["peers"]
        if item["device_id"] == identities[1]["device_id"]
    )
    assert peer["compatibility"] == "incompatible"
    assert a.post("/api/v1/nostr/sync/run").status_code == 409


def test_owner_session_reports_fixed_expiry_without_refresh(tmp_path):
    client = make_device(tmp_path, "a")
    first = client.get("/api/v1/owner/session/status").json()
    second = client.get("/api/v1/owner/session/status").json()
    assert first["active"] is True
    assert first["refresh_token_supported"] is False
    assert first["reauthentication_supported"] is True
    assert second["expires_at"] == first["expires_at"]
    assert second["expires_in"] <= first["expires_in"]


def test_pairing_offer_invite_accept_bootstraps_only_pending_authority(tmp_path):
    a, b = make_device(tmp_path, "a"), make_device(tmp_path, "b")
    assert a.post("/api/v1/nostr/identity/create", json=GOOD).status_code == 200
    assert b.post("/api/v1/nostr/identity/create", json=GOOD).status_code == 200
    a_identity = a.post("/api/v1/nostr/causal/identity", json=GOOD).json()
    b_identity = b.post("/api/v1/nostr/causal/identity", json=GOOD).json()

    creator_offer = a.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": True}
    ).json()
    joiner_offer = b.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": False}
    ).json()
    assert "nsec" not in json.dumps(creator_offer)
    assert "passphrase" not in json.dumps(joiner_offer)
    assert creator_offer["group_id_hex"]
    assert joiner_offer["group_id_hex"] is None
    assert datetime.fromisoformat(joiner_offer["expires_at"]) > datetime.fromisoformat(
        joiner_offer["created_at"]
    )

    invited = a.post("/api/v1/nostr/pairing/invite", json={
        **GOOD, "offer": joiner_offer, "fingerprint": joiner_offer["fingerprint"],
        "label": "Laptop B", "approval": "approved",
    })
    assert invited.status_code == 200, invited.text
    assert invited.json()["group_id_hex"] == creator_offer["group_id_hex"]
    assert next(
        item for item in a.get("/api/v1/nostr/causal/devices").json()["devices"]
        if item["device_id"] == b_identity["device_id"]
    )["status"] == "approved"

    pending = b.get("/api/v1/nostr/pairing/invites").json()["invites"]
    assert pending, (
        repr(creator_offer["group_id_hex"]),
        len(creator_offer["group_id_hex"]),
        invited.json(),
    )
    assert pending[0]["group_id_hex"] == creator_offer["group_id_hex"]
    assert pending[0]["welcomer_npub"] == creator_offer["npub"]
    assert pending[0]["verification_code"] == creator_offer["verification_code"]
    assert pending[0]["first_seen_at"] == pending[0]["last_seen_at"]
    rejected_code = b.post("/api/v1/nostr/pairing/accept", json={
        **GOOD, "group_id_hex": creator_offer["group_id_hex"],
        "expected_welcomer": creator_offer["npub"],
        "verification_code": "000000",
    })
    assert rejected_code.status_code == 409
    assert rejected_code.json()["detail"] == "pairing_verification_code_mismatch"
    accepted = b.post("/api/v1/nostr/pairing/accept", json={
        **GOOD, "group_id_hex": creator_offer["group_id_hex"],
        "expected_welcomer": creator_offer["npub"],
        "verification_code": creator_offer["verification_code"],
    })
    assert accepted.status_code == 200, accepted.text
    assert b.get("/api/v1/nostr/pairing/invites").json()["invites"] == []

    enabled_a = a.post("/api/v1/nostr/sync/enable", json={"mode": "create"})
    assert enabled_a.status_code == 200
    enabled_b = b.post("/api/v1/nostr/sync/enable", json={
        "mode": "join", "group_id_hex": creator_offer["group_id_hex"],
    })
    assert enabled_b.status_code == 200 and enabled_b.json()["manifest_id"] is None
    assert a.post("/api/v1/nostr/sync/run").status_code == 200
    bus_path = Path(os.environ["FAKE_MARMOT_BUS"])
    lines = [json.loads(line) for line in bus_path.read_text().splitlines()]
    management = []
    other = []
    for line in lines:
        try:
            kind = json.loads(line["plaintext"])["event"]["kind"]
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            other.append(line)
            continue
        if kind in {
            nostr_sync.device_management_event.ENROLLMENT,
            nostr_sync.device_management_event.CAPABILITY,
            nostr_sync.device_management_event.IMPORT_MANIFEST,
        }:
            management.append((kind, line))
        else:
            other.append(line)
    by_kind = {kind: line for kind, line in management[-3:]}
    reordered = [
        by_kind[nostr_sync.device_management_event.CAPABILITY],
        by_kind[nostr_sync.device_management_event.IMPORT_MANIFEST],
        by_kind[nostr_sync.device_management_event.ENROLLMENT],
    ]
    bus_path.write_text(
        "".join(json.dumps(line) + "\n" for line in [*other, *reordered])
    )
    bootstrap = b.post("/api/v1/nostr/sync/run")
    assert bootstrap.status_code == 200
    assert bootstrap.json()["rejected"] == 0
    inviter = next(
        item for item in b.get("/api/v1/nostr/causal/devices").json()["devices"]
        if item["device_id"] == a_identity["device_id"]
    )
    assert inviter["status"] == "approved"
    assert inviter["fingerprint"] == a_identity["fingerprint"]
    manifest = b.get("/api/v1/nostr/sync/import/status").json()
    assert manifest["status"] == "request_sent"
    b.post("/api/v1/nostr/sync/run")
    a.post("/api/v1/nostr/sync/run")
    a.post("/api/v1/nostr/sync/run")
    b.post("/api/v1/nostr/sync/run")
    assert a.get("/api/v1/nostr/sync/import/status").json()["status"] == "completed"
    status_b = b.get("/api/v1/nostr/sync/import/status").json()
    assert status_b["status"] == "completed", (
        status_b,
        b.get("/api/v1/nostr/sync/rejections").json(),
    )

    patient_id = a.post("/api/v1/patients", json=patient_request("Future after pairing")).json()["id"]
    a.post("/api/v1/nostr/sync/run")
    blocked = b.post("/api/v1/nostr/sync/run")
    assert blocked.json()["applied"] == 1 and blocked.json()["rejected"] == 0
    assert b.get(f"/api/v1/patients/{patient_id}").json()["current_name"] == "Future after pairing"

    assert a.put(
        f"/api/v1/patients/{patient_id}", json=patient_request("Now approved")
    ).status_code == 200
    a.post("/api/v1/nostr/sync/run")
    assert b.post("/api/v1/nostr/sync/run").status_code == 200


def test_pairing_bootstrap_defers_capability_until_fresh_enrollment_arrives(
    tmp_path,
):
    a, b = make_device(tmp_path, "bootstrap-a"), make_device(
        tmp_path, "bootstrap-b"
    )
    a.post("/api/v1/nostr/identity/create", json=GOOD)
    b.post("/api/v1/nostr/identity/create", json=GOOD)
    a.post("/api/v1/nostr/causal/identity", json=GOOD)
    b.post("/api/v1/nostr/causal/identity", json=GOOD)
    source_offer = a.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": True}
    ).json()
    joiner_offer = b.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": False}
    ).json()
    assert a.post("/api/v1/nostr/pairing/invite", json={
        **GOOD, "offer": joiner_offer,
        "fingerprint": joiner_offer["fingerprint"],
        "label": "Laptop B",
    }).status_code == 200
    invitation = b.get("/api/v1/nostr/pairing/invites").json()["invites"][0]
    assert b.post("/api/v1/nostr/pairing/accept", json={
        **GOOD,
        "group_id_hex": source_offer["group_id_hex"],
        "expected_welcomer": invitation["welcomer_npub"],
        "verification_code": invitation["verification_code"],
    }).status_code == 200
    a.post("/api/v1/nostr/sync/enable", json={"mode": "create"})
    b.post("/api/v1/nostr/sync/enable", json={
        "mode": "join", "group_id_hex": source_offer["group_id_hex"],
    })
    a.post("/api/v1/nostr/sync/run")

    bus_path = Path(os.environ["FAKE_MARMOT_BUS"])
    lines = [json.loads(line) for line in bus_path.read_text().splitlines()]
    held_enrollment = None
    visible = []
    for line in reversed(lines):
        if held_enrollment is None and "plaintext" in line:
            try:
                kind = json.loads(line["plaintext"])["event"]["kind"]
            except (KeyError, TypeError, ValueError):
                kind = None
            if kind == nostr_sync.device_management_event.ENROLLMENT:
                held_enrollment = line
                continue
        visible.append(line)
    assert held_enrollment is not None
    bus_path.write_text(
        "".join(json.dumps(line) + "\n" for line in reversed(visible))
    )

    deferred = b.post("/api/v1/nostr/sync/run")
    assert deferred.status_code == 200, deferred.text
    assert deferred.json()["rejected"] == 0
    assert b.get("/api/v1/nostr/sync/rejections").json() == []
    with transaction(
        b.app.state.database_path, b.app.state.sessions.active_key()
    ) as connection:
        assert int(nostr_sync._state_get(connection, "sync_cursor") or 0) < 5

    with bus_path.open("a") as handle:
        handle.write(json.dumps(held_enrollment) + "\n")
    recovered = b.post("/api/v1/nostr/sync/run")
    assert recovered.status_code == 200, recovered.text
    assert recovered.json()["rejected"] == 0
    assert b.get("/api/v1/nostr/sync/rejections").json() == []


def test_received_revocation_persists_marker_and_only_then_allows_wipe(tmp_path):
    owner, revoked = make_device(tmp_path, "owner"), make_device(tmp_path, "revoked")
    assert owner.post("/api/v1/nostr/identity/create", json=GOOD).status_code == 200
    identities = enable_causal_devices(owner, revoked)
    enabled = owner.post("/api/v1/nostr/sync/enable", json={"mode": "create"})
    assert enabled.status_code == 200
    group_id = owner.get("/api/v1/nostr/status").json()["sync"]["group_id"]
    assert revoked.post("/api/v1/nostr/sync/enable", json={
        "mode": "join", "group_id_hex": group_id,
    }).status_code == 200
    revoked_identity = identities[1]
    assert owner.post("/api/v1/nostr/causal/devices/revoke", json={
        **GOOD, "device_id": revoked_identity["device_id"],
        "device_epoch": revoked_identity["device_epoch"],
    }).status_code == 200
    assert owner.post("/api/v1/nostr/sync/run").status_code == 200
    received = revoked.post("/api/v1/nostr/sync/run")
    assert received.status_code == 200
    assert received.json()["authorization"] == "REVOKED"
    assert revoked.get(
        "/api/v1/nostr/causal/management-gate"
    ).json()["status"] == "REVOKED"
    marker = Path(f"{revoked.app.state.database_path}.revocation.json")
    assert marker.is_file()
    assert json.loads(marker.read_text())["device_id"] == revoked_identity["device_id"]
    wiped = revoked.post("/api/v1/system/reset-revoked-device", json={
        "confirmation": "ERASE_REVOKED_DEVICE",
    })
    assert wiped.status_code == 204, wiped.text
    assert marker.is_file()
    assert json.loads(marker.read_text())["wipe_complete"] is True
    assert not Path(revoked.app.state.database_path).exists()
    assert not Path(f"{revoked.app.state.database_path}.blobs").exists()
    assert not Path(f"{revoked.app.state.database_path}.marmot").exists()


def test_revoked_device_restores_when_owner_revokes_the_revocation(tmp_path):
    owner, revoked = make_device(tmp_path, "restore-owner"), make_device(
        tmp_path, "restore-target"
    )
    owner.post("/api/v1/nostr/identity/create", json=GOOD)
    identities = enable_causal_devices(owner, revoked)
    target = identities[1]
    owner.post("/api/v1/nostr/sync/enable", json={"mode": "create"})
    group_id = owner.get("/api/v1/nostr/status").json()["sync"]["group_id"]
    revoked.post("/api/v1/nostr/sync/enable", json={
        "mode": "join", "group_id_hex": group_id,
    })
    assert owner.post("/api/v1/nostr/causal/devices/revoke", json={
        **GOOD, "device_id": target["device_id"],
        "device_epoch": target["device_epoch"],
    }).status_code == 200
    owner.post("/api/v1/nostr/sync/run")
    assert revoked.post(
        "/api/v1/nostr/sync/run"
    ).json()["authorization"] == "REVOKED"
    assert revoked.get("/api/v1/patients").status_code == 403

    restored = owner.post("/api/v1/nostr/causal/devices/restore", json={
        **GOOD, "device_id": target["device_id"],
        "device_epoch": target["device_epoch"],
    })
    assert restored.status_code == 200, restored.text
    assert owner.post("/api/v1/nostr/sync/run").status_code == 200
    received = revoked.post("/api/v1/nostr/sync/run")
    assert received.status_code == 200, received.text
    assert received.json()["authorization"] == "AUTHORIZED"
    assert received.json()["management_applied"] == 1
    assert revoked.get("/api/v1/patients").status_code == 200
    assert not Path(
        f"{revoked.app.state.database_path}.revocation.json"
    ).exists()


def test_historical_self_revocation_does_not_override_recent_reapproval(tmp_path):
    owner, target = make_device(tmp_path, "history-owner"), make_device(
        tmp_path, "history-target"
    )
    owner.post("/api/v1/nostr/identity/create", json=GOOD)
    target_identity = enable_causal_devices(owner, target)[1]
    owner.post("/api/v1/nostr/sync/enable", json={"mode": "create"})
    group_id = owner.get("/api/v1/nostr/status").json()["sync"]["group_id"]
    target.post("/api/v1/nostr/sync/enable", json={
        "mode": "join", "group_id_hex": group_id,
    })
    owner.post("/api/v1/nostr/sync/run")
    target.post("/api/v1/nostr/sync/run")
    owner.post("/api/v1/nostr/sync/run")

    rotated = target.post("/api/v1/nostr/pairing/rotate", json=GOOD)
    assert rotated.status_code == 200, rotated.text
    with transaction(
        owner.app.state.database_path, owner.app.state.sessions.active_key()
    ) as connection:
        connection.execute(
            "UPDATE causal_device_approvals "
            "SET status = 'revoked', revoked_at = ? "
            "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
            (
                nostr_sync._now(),
                connection.execute(
                    "SELECT owner_id FROM causal_local_device"
                ).fetchone()["owner_id"],
                target_identity["device_id"],
                target_identity["device_epoch"],
            ),
        )
    received = owner.post("/api/v1/nostr/sync/run")
    assert received.status_code == 200, received.text
    assert received.json()["rejected"] == 0

    with transaction(
        owner.app.state.database_path, owner.app.state.sessions.active_key()
    ) as connection:
        owner_id = connection.execute(
            "SELECT owner_id FROM causal_local_device"
        ).fetchone()["owner_id"]
        connection.execute(
            "UPDATE causal_device_approvals "
            "SET status = 'approved', revoked_at = NULL, approved_at = ? "
            "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
            (
                "9999-12-31T23:59:59+00:00",
                owner_id,
                target_identity["device_id"],
                target_identity["device_epoch"],
            ),
        )
        connection.execute(
            "DELETE FROM causal_authorization_tombstones "
            "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
            (
                owner_id,
                target_identity["device_id"],
                target_identity["device_epoch"],
            ),
        )
        chain = connection.execute(
            "SELECT last_sequence, last_hash FROM nostr_management_chain "
            "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
            (
                owner_id,
                target_identity["device_id"],
                target_identity["device_epoch"],
            ),
        ).fetchone()
    with transaction(
        target.app.state.database_path, target.app.state.sessions.active_key()
    ) as connection:
        target_owner_id = connection.execute(
            "SELECT owner_id FROM causal_local_device"
        ).fetchone()["owner_id"]
    archived = causal_identity.CausalDeviceIdentityStore(
        Path(
            f"{target.app.state.database_path}.causal-device.revoked."
            f"{target_identity['device_epoch']}"
        ),
        target_owner_id,
    ).load()
    stale_event = {
        "version": 1,
        "kind": nostr_sync.device_management_event.REVOCATION,
        "event_id": str(uuid.uuid4()),
        "device_id": target_identity["device_id"],
        "device_epoch": target_identity["device_epoch"],
        "sequence": chain["last_sequence"] + 1,
        "previous_hash": chain["last_hash"],
        "created_at": nostr_sync._now(),
        "payload": {
            "target_device_id": target_identity["device_id"],
            "target_device_epoch": target_identity["device_epoch"],
            "reason": "historical_self_revocation",
        },
    }
    stale_envelope = nostr_sync.device_management_event.sign(
        stale_event, archived.private_key
    )
    with Path(os.environ["FAKE_MARMOT_BUS"]).open("a") as handle:
        handle.write(json.dumps({
            "from": "historical-target",
            "sender": "historical-target",
            "plaintext": json.dumps(stale_envelope),
        }) + "\n")

    replayed = owner.post("/api/v1/nostr/sync/run")
    assert replayed.status_code == 200, replayed.text
    approval = next(
        item for item in owner.get(
            "/api/v1/nostr/causal/devices"
        ).json()["devices"]
        if item["device_id"] == target_identity["device_id"]
    )
    assert approval["status"] == "approved"
    assert approval["revoked_at"] is None
    rejections = owner.get("/api/v1/nostr/sync/rejections").json()
    assert not any(
        rejection["event_kind"] == nostr_sync.device_management_event.REVOCATION
        for rejection in rejections
    ), rejections


def test_unrecognized_transport_container_is_ignored_not_rejected(tmp_path):
    client = make_device(tmp_path, "transport-only")
    client.post("/api/v1/nostr/identity/create", json=GOOD)
    enable_causal_devices(client)
    enable_sync(client)
    bus = Path(os.environ["FAKE_MARMOT_BUS"])
    with bus.open("a") as handle:
        handle.write(json.dumps({
            "from": "transport",
            "plaintext": json.dumps({"transport_state": "internal"}),
        }) + "\n")
    result = client.post("/api/v1/nostr/sync/run")
    assert result.status_code == 200, result.text
    assert result.json()["rejected"] == 0
    assert result.json()["ignored"] == 1
    assert client.get("/api/v1/nostr/sync/rejections").json() == []


def test_non_lifeledger_transport_kind_is_ignored_not_rejected(tmp_path):
    client = make_device(tmp_path, "transport-kind")
    client.post("/api/v1/nostr/identity/create", json=GOOD)
    enable_causal_devices(client)
    enable_sync(client)
    with Path(os.environ["FAKE_MARMOT_BUS"]).open("a") as handle:
        handle.write(json.dumps({
            "from": "transport",
            "plaintext": json.dumps({
                "kind": "marmot.application-control",
                "sequence": 617,
            }),
        }) + "\n")
    result = client.post("/api/v1/nostr/sync/run")
    assert result.status_code == 200, result.text
    assert result.json()["rejected"] == 0
    assert result.json()["ignored"] == 1
    assert client.get("/api/v1/nostr/sync/rejections").json() == []


def test_unknown_lifeledger_transport_kind_is_ignored_not_rejected(tmp_path):
    client = make_device(tmp_path, "transport-lifeledger-kind")
    client.post("/api/v1/nostr/identity/create", json=GOOD)
    enable_causal_devices(client)
    enable_sync(client)
    with Path(os.environ["FAKE_MARMOT_BUS"]).open("a") as handle:
        handle.write(json.dumps({
            "from": "transport",
            "plaintext": json.dumps({
                "v": 1,
                "kind": "lifeledger.transport.membership-changed.v1",
                "message": "opaque",
            }),
        }) + "\n")
    result = client.post("/api/v1/nostr/sync/run")
    assert result.status_code == 200, result.text
    assert result.json()["rejected"] == 0
    assert result.json()["ignored"] == 1
    assert client.get("/api/v1/nostr/sync/rejections").json() == []


def test_local_client_reset_publishes_revocation_before_wipe(tmp_path):
    owner, local = make_device(tmp_path, "reset-owner"), make_device(
        tmp_path, "reset-local"
    )
    owner.post("/api/v1/nostr/identity/create", json=GOOD)
    local_identity = enable_causal_devices(owner, local)[1]
    assert owner.post(
        "/api/v1/nostr/sync/enable", json={"mode": "create"}
    ).status_code == 200
    group_id = owner.get("/api/v1/nostr/status").json()["sync"]["group_id"]
    assert local.post("/api/v1/nostr/sync/enable", json={
        "mode": "join", "group_id_hex": group_id,
    }).status_code == 200
    local.post("/api/v1/nostr/sync/run")

    reset = local.post("/api/v1/system/reset-local-device", json={
        **GOOD, "confirmation": "RESET_LOCAL_CLIENT",
    })
    assert reset.status_code == 204, reset.text
    assert not Path(local.app.state.database_path).exists()
    assert not Path(f"{local.app.state.database_path}.marmot").exists()

    assert owner.post("/api/v1/nostr/sync/run").status_code == 200
    owner_device = next(
        item for item in owner.get(
            "/api/v1/nostr/causal/devices"
        ).json()["devices"]
        if item["device_id"] == local_identity["device_id"]
    )
    assert owner_device["status"] == "revoked"


def test_local_client_reset_keeps_data_when_revocation_cannot_publish(
    tmp_path, monkeypatch
):
    local = make_device(tmp_path, "reset-publish-failure")
    local.post("/api/v1/nostr/identity/create", json=GOOD)
    local.post("/api/v1/nostr/causal/identity", json=GOOD)
    assert local.post(
        "/api/v1/nostr/sync/enable", json={"mode": "create"}
    ).status_code == 200
    original_call = local.app.state.marmot_bridge.call

    def fail_send(command, arguments=None, **kwargs):
        if command == "sync.send":
            raise MarmotHostError("sync_publish_failed", "simulated failure")
        return original_call(command, arguments, **kwargs)

    monkeypatch.setattr(local.app.state.marmot_bridge, "call", fail_send)
    response = local.post("/api/v1/system/reset-local-device", json={
        **GOOD, "confirmation": "RESET_LOCAL_CLIENT",
    })
    assert response.status_code == 503
    assert response.json()["detail"] == "local_revocation_publish_failed"
    assert Path(local.app.state.database_path).exists()


def test_revoked_device_can_issue_fresh_pairing_epoch_after_explicit_rotation(tmp_path):
    owner, device = make_device(tmp_path, "owner"), make_device(tmp_path, "device")
    identities = enable_causal_devices(owner, device)
    local = identities[1]
    assert owner.post("/api/v1/nostr/causal/devices/revoke", json={
        **GOOD, "device_id": local["device_id"], "device_epoch": local["device_epoch"],
    }).status_code == 200
    owner.post("/api/v1/nostr/sync/enable", json={"mode": "create"})
    owner.post("/api/v1/nostr/sync/run")
    with transaction(
        device.app.state.database_path, device.app.state.sessions.active_key()
    ) as connection:
        owner_id = connection.execute(
            "SELECT owner_id FROM causal_local_device"
        ).fetchone()[0]
        connection.execute(
            "INSERT OR IGNORE INTO causal_authorization_tombstones"
            "(owner_id, device_id, device_epoch, status, event_id, revoked_at) "
            "VALUES (?, ?, ?, 'REVOKED', ?, ?)",
            (owner_id, local["device_id"], local["device_epoch"],
             str(uuid.uuid4()), nostr_sync._now()),
        )
    rotated = device.post("/api/v1/nostr/pairing/rotate", json=GOOD)
    assert rotated.status_code == 200, rotated.text
    assert rotated.json()["device_id"] != local["device_id"]
    assert rotated.json()["device_epoch"] != local["device_epoch"]
    repeated = device.post("/api/v1/nostr/pairing/rotate", json=GOOD)
    assert repeated.status_code == 200, repeated.text
    assert repeated.json() == rotated.json()
    assert device.get("/api/v1/nostr/status").status_code == 403
    assert device.get(
        "/api/v1/nostr/causal/management-gate"
    ).json()["status"] == "REVOKED"
    with transaction(
        device.app.state.database_path, device.app.state.sessions.active_key()
    ) as connection:
        assert nostr_sync._state_get(
            connection, "pairing_rotation_pending"
        ) == "1"
    offer = device.post("/api/v1/nostr/pairing/offer", json={
        **GOOD, "creator": False,
    })
    assert offer.status_code == 200
    owner_offer = owner.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": True}
    ).json()
    alternate_group = "cd" * 16
    with Path(os.environ["FAKE_MARMOT_BUS"]).open("a") as handle:
        handle.write(json.dumps({
            "invite": True,
            "group_id_hex": alternate_group,
            "member_npub": offer.json()["npub"],
            "welcomer_account_id_hex": hashlib.sha256(
                owner_offer["npub"].encode()
            ).hexdigest(),
            "welcomer_npub": owner_offer["npub"],
        }) + "\n")
    accepted = device.post("/api/v1/nostr/pairing/accept", json={
        **GOOD,
        "group_id_hex": alternate_group,
        "expected_welcomer": owner_offer["npub"],
        "verification_code": owner_offer["verification_code"],
    })
    assert accepted.status_code == 200, accepted.text
    assert device.get(
        "/api/v1/nostr/status"
    ).json()["sync"]["group_id"] == alternate_group
    assert device.get(
        "/api/v1/nostr/status"
    ).json()["sync"]["authorization"] == "AUTHORIZED"


def test_active_device_rotation_publishes_revocation_before_archiving_epoch(tmp_path):
    active = make_device(tmp_path, "active-rotation")
    identity = active.post("/api/v1/nostr/causal/identity", json=GOOD).json()
    assert active.post(
        "/api/v1/nostr/sync/enable", json={"mode": "create"}
    ).status_code == 200

    rotated = active.post("/api/v1/nostr/pairing/rotate", json=GOOD)
    assert rotated.status_code == 200, rotated.text
    assert rotated.json()["device_id"] != identity["device_id"]
    assert rotated.json()["device_epoch"] != identity["device_epoch"]
    assert Path(
        f"{active.app.state.database_path}.causal-device.revoked."
        f"{identity['device_epoch']}"
    ).is_file()
    with transaction(
        active.app.state.database_path, active.app.state.sessions.active_key()
    ) as connection:
        approval = connection.execute(
            "SELECT status, revoked_at FROM causal_device_approvals "
            "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
            (
                connection.execute(
                    "SELECT owner_id FROM causal_local_device"
                ).fetchone()["owner_id"],
                identity["device_id"],
                identity["device_epoch"],
            ),
        ).fetchone()
        sent = connection.execute(
            "SELECT event_id FROM nostr_management_outbox "
            "WHERE owner_id = ? AND kind = ? AND sent_at IS NOT NULL",
            (
                connection.execute(
                    "SELECT owner_id FROM causal_local_device"
                ).fetchone()["owner_id"],
                nostr_sync.device_management_event.REVOCATION,
            ),
        ).fetchone()
        assert nostr_sync._state_get(
            connection, "pairing_rotation_revocation_event_id"
        ) is None
        assert approval["status"] == "revoked"
        assert approval["revoked_at"]
        assert sent is not None
        nostr_sync._state_set(connection, "pairing_rotation_pending", "0")
        connection.execute(
            "UPDATE causal_device_approvals "
            "SET status = 'approved', revoked_at = NULL, approved_at = ? "
            "WHERE owner_id = ? AND device_id = ? "
            "AND device_epoch != ?",
            (
                nostr_sync._now(),
                connection.execute(
                    "SELECT owner_id FROM causal_local_device"
                ).fetchone()["owner_id"],
                rotated.json()["device_id"],
                identity["device_epoch"],
            ),
        )
    old_epoch = next(
        item for item in active.get(
            "/api/v1/nostr/causal/devices"
        ).json()["devices"]
        if item["device_id"] == identity["device_id"]
    )
    assert old_epoch["superseded"] is True
    refused = active.post("/api/v1/nostr/causal/devices/restore", json={
        **GOOD,
        "device_id": identity["device_id"],
        "device_epoch": identity["device_epoch"],
    })
    assert refused.status_code == 409, refused.text
    assert refused.json()["detail"] == "superseded_local_device_epoch"


def test_pairing_offer_creates_both_local_identities_in_one_reauthentication(tmp_path):
    client = make_device(tmp_path, "new")
    offered = client.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": False}
    )
    assert offered.status_code == 200, offered.text
    assert offered.json()["npub"].startswith("npub")
    status = client.get("/api/v1/nostr/status").json()
    devices = client.get("/api/v1/nostr/causal/devices").json()
    assert status["identity_configured"] is True
    assert devices["local"]["device_id"] == offered.json()["device_id"]
    assert devices["local"]["device_epoch"] == offered.json()["device_epoch"]
    state = json.loads(
        client.app.state.marmot_bridge._home.joinpath(
            "identity.json"
        ).read_text()
    )
    assert state["key_package_published"] is True


def test_pairing_invite_waits_for_joiner_key_package_publication(tmp_path):
    inviter, joiner = make_device(tmp_path, "invite-key-inviter"), make_device(
        tmp_path, "invite-key-joiner"
    )
    inviter.post("/api/v1/nostr/identity/create", json=GOOD)
    inviter.post("/api/v1/nostr/causal/identity", json=GOOD)
    joiner_offer = joiner.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": False}
    ).json()
    assert inviter.post("/api/v1/nostr/pairing/invite", json={
        **GOOD,
        "offer": joiner_offer,
        "fingerprint": joiner_offer["fingerprint"],
        "label": "Laptop B",
        "approval": "approved",
    }).status_code == 200


def test_pairing_invite_can_confirm_undelivered_group_change(
    tmp_path, monkeypatch
):
    inviter, joiner = make_device(tmp_path, "lagging-inviter"), make_device(
        tmp_path, "lagging-joiner"
    )
    inviter.post("/api/v1/nostr/identity/create", json=GOOD)
    inviter.post("/api/v1/nostr/causal/identity", json=GOOD)
    joiner_offer = joiner.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": False}
    ).json()
    body = {
        **GOOD,
        "offer": joiner_offer,
        "fingerprint": joiner_offer["fingerprint"],
        "label": "Laptop B",
        "approval": "approved",
    }
    original_call = inviter.app.state.marmot_bridge.call
    undelivered = True

    def simulate_undelivered(command, arguments=None, **kwargs):
        nonlocal undelivered
        if command == "sync.invite_member":
            if undelivered and not arguments.get("accept_undelivered"):
                raise MarmotHostError(
                    "pairing_invite_relay_undelivered",
                    "the group's last change has not reached every relay yet",
                )
            undelivered = False
        return original_call(command, arguments, **kwargs)

    monkeypatch.setattr(
        inviter.app.state.marmot_bridge, "call", simulate_undelivered
    )
    refused = inviter.post("/api/v1/nostr/pairing/invite", json=body)
    assert refused.status_code == 409
    assert refused.json()["detail"] == "pairing_invite_relay_undelivered"
    accepted = inviter.post(
        "/api/v1/nostr/pairing/invite",
        json={**body, "accept_undelivered": True},
    )
    assert accepted.status_code == 200, accepted.text


def test_diagnostics_toggle_logs_host_calls_without_secrets(tmp_path):
    client = make_device(tmp_path, "diagnostics")
    enabled = client.post("/api/v1/nostr/diagnostics/settings", json={
        **GOOD, "enabled": True,
    })
    assert enabled.status_code == 200, enabled.text
    secret = "nsec1" + "x" * 40
    client.app.state.marmot_bridge.diagnostics.write(
        "diagnostics.test",
        payload=secret,
        password="synthetic-password",
        group_id_hex="ab" * 16,
    )
    status = client.get("/api/v1/nostr/diagnostics").json()
    assert status["enabled"] is True
    contents = Path(status["path"]).read_text(encoding="utf-8")
    assert secret not in contents
    assert "synthetic-password" not in contents
    assert "diagnostics.test" in contents
    assert client.post("/api/v1/nostr/diagnostics/settings", json={
        **GOOD, "enabled": False,
    }).status_code == 200
    assert client.get("/api/v1/nostr/diagnostics").json()["enabled"] is False


def test_pairing_accepts_real_marmot_group_id_and_declines_stale_invites(tmp_path):
    existing = make_device(tmp_path, "existing")
    joining = make_device(tmp_path, "joining")
    existing.post("/api/v1/nostr/identity/create", json=GOOD)
    existing.post("/api/v1/nostr/causal/identity", json=GOOD)
    joining.post("/api/v1/nostr/causal/identity", json=GOOD)
    offer = existing.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": True}
    ).json()
    assert len(offer["group_id_hex"]) == 32
    joiner_offer = joining.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": False}
    ).json()
    invited = existing.post("/api/v1/nostr/pairing/invite", json={
        **GOOD, "offer": joiner_offer, "fingerprint": joiner_offer["fingerprint"],
        "label": "Joining", "approval": "approved",
    })
    assert invited.status_code == 200, invited.text
    assert len(invited.json()["group_id_hex"]) == 32
    invitations = joining.get("/api/v1/nostr/pairing/invites").json()["invites"]
    assert len(invitations) == 1
    assert invitations[0]["first_seen_at"]
    group_id = invitations[0]["group_id_hex"]
    accepted = joining.post("/api/v1/nostr/pairing/accept", json={
        **GOOD, "group_id_hex": group_id,
        "expected_welcomer": invitations[0]["welcomer_npub"],
        "verification_code": invitations[0]["verification_code"],
    })
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["sync_enabled"] is True
    assert joining.get("/api/v1/nostr/status").json()["sync"]["enabled"] is True
    assert joining.get("/api/v1/nostr/pairing/invites").json()["invites"] == []

    stale_device = make_device(tmp_path, "stale-device")
    stale_device.post("/api/v1/nostr/causal/identity", json=GOOD)
    stale_offer = stale_device.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": False}
    ).json()
    existing.post("/api/v1/nostr/pairing/invite", json={
        **GOOD, "offer": stale_offer, "fingerprint": stale_offer["fingerprint"],
        "label": "Joining", "approval": "approved",
    })
    stale = stale_device.get("/api/v1/nostr/pairing/invites").json()["invites"][0]
    declined = stale_device.post("/api/v1/nostr/pairing/decline", json={
        **GOOD, "group_id_hex": stale["group_id_hex"],
    })
    assert declined.status_code == 200
    assert stale_device.get("/api/v1/nostr/pairing/invites").json()["invites"] == []


def test_pairing_resumes_when_marmot_already_has_member(tmp_path):
    existing = make_device(tmp_path, "resume-existing")
    joining = make_device(tmp_path, "resume-joining")
    existing.post("/api/v1/nostr/identity/create", json=GOOD)
    existing.post("/api/v1/nostr/causal/identity", json=GOOD)
    joining.post("/api/v1/nostr/causal/identity", json=GOOD)
    offer = existing.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": True}
    ).json()
    joiner_offer = joining.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": False}
    ).json()
    assert existing.post("/api/v1/nostr/pairing/invite", json={
        **GOOD, "offer": joiner_offer,
        "fingerprint": joiner_offer["fingerprint"],
        "label": "Joining",
    }).status_code == 200
    invitation = joining.get("/api/v1/nostr/pairing/invites").json()["invites"][0]
    assert joining.post("/api/v1/nostr/pairing/accept", json={
        **GOOD, "group_id_hex": offer["group_id_hex"],
        "expected_welcomer": invitation["welcomer_npub"],
        "verification_code": invitation["verification_code"],
    }).status_code == 200
    with transaction(
        existing.app.state.database_path,
        existing.app.state.sessions.active_key(),
    ) as connection:
        owner_id = connection.execute(
            "SELECT owner_id FROM causal_local_device"
        ).fetchone()["owner_id"]
        connection.execute(
            "INSERT OR IGNORE INTO nostr_sync_rejections"
            "(owner_id, group_id, insert_order, recorded_at, reason, event_kind) "
            "VALUES (?, ?, 1, ?, 'management_device_not_approved', ?)",
            (
                owner_id, offer["group_id_hex"], nostr_sync._now(),
                nostr_sync.device_management_event.CAPABILITY,
            ),
        )
        nostr_sync._state_set(connection, "sync_cursor", "10")

    resumed_offer = joining.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": False}
    ).json()
    resumed = existing.post("/api/v1/nostr/pairing/invite", json={
        **GOOD, "offer": resumed_offer,
        "fingerprint": resumed_offer["fingerprint"],
        "label": "Joining",
    })
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["invite"]["resumed"] is True
    with transaction(
        existing.app.state.database_path,
        existing.app.state.sessions.active_key(),
    ) as connection:
        assert nostr_sync._state_get(
            connection, "pairing_replay_from"
        ) == "0"
    joining.post("/api/v1/nostr/sync/enable", json={
        "mode": "join", "group_id_hex": offer["group_id_hex"],
    })
    existing.post("/api/v1/nostr/sync/enable", json={"mode": "create"})
    joining.post("/api/v1/nostr/sync/run")
    existing.post("/api/v1/nostr/sync/run")
    joining_identity = joining.get(
        "/api/v1/nostr/causal/devices"
    ).json()["local"]
    with transaction(
        existing.app.state.database_path,
        existing.app.state.sessions.active_key(),
    ) as connection:
        assert nostr_sync._state_get(
            connection,
            f"pairing_post_accept_followup:{joining_identity['device_id']}:"
            f"{joining_identity['device_epoch']}",
        ) == "1"
    assert joining.post("/api/v1/nostr/sync/run").status_code == 200
    source_identity = existing.get(
        "/api/v1/nostr/causal/devices"
    ).json()["local"]
    with transaction(
        joining.app.state.database_path,
        joining.app.state.sessions.active_key(),
    ) as connection:
        connection.execute(
            "UPDATE nostr_management_chain SET last_sequence = 1, last_hash = ? "
            "WHERE device_id = ? AND device_epoch = ?",
            (
                "0" * 64, source_identity["device_id"],
                source_identity["device_epoch"],
            ),
        )
    followup = existing.post("/api/v1/nostr/sync/run")
    assert followup.status_code == 200
    assert followup.json()["management_sent"] >= 3
    recovered = joining.post("/api/v1/nostr/sync/run")
    assert recovered.status_code == 200, recovered.text
    assert recovered.json()["rejected"] == 0


def test_pairing_reinvites_existing_epoch_reapproves_and_replays(tmp_path):
    existing = make_device(tmp_path, "reinvite-existing")
    joining = make_device(tmp_path, "reinvite-joining")
    existing.post("/api/v1/nostr/identity/create", json=GOOD)
    existing.post("/api/v1/nostr/causal/identity", json=GOOD)
    joining.post("/api/v1/nostr/causal/identity", json=GOOD)
    existing_offer = existing.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": True}
    ).json()
    joining_offer = joining.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": False}
    ).json()
    invited = existing.post("/api/v1/nostr/pairing/invite", json={
        **GOOD,
        "offer": joining_offer,
        "fingerprint": joining_offer["fingerprint"],
        "label": "Joining",
    })
    assert invited.status_code == 200, invited.text
    invitation = joining.get(
        "/api/v1/nostr/pairing/invites"
    ).json()["invites"][0]
    assert joining.post("/api/v1/nostr/pairing/accept", json={
        **GOOD,
        "group_id_hex": existing_offer["group_id_hex"],
        "expected_welcomer": invitation["welcomer_npub"],
        "verification_code": invitation["verification_code"],
    }).status_code == 200
    with transaction(
        existing.app.state.database_path,
        existing.app.state.sessions.active_key(),
    ) as connection:
        owner_id = connection.execute(
            "SELECT owner_id FROM causal_local_device"
        ).fetchone()["owner_id"]
        now = nostr_sync._now()
        connection.execute(
            "UPDATE causal_device_approvals "
            "SET status = 'revoked', revoked_at = ?, hidden_at = ? "
            "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
            (
                now,
                now,
                owner_id,
                joining_offer["device_id"],
                joining_offer["device_epoch"],
            ),
        )
        connection.execute(
            "INSERT OR REPLACE INTO causal_authorization_tombstones"
            "(owner_id, device_id, device_epoch, status, event_id, revoked_at) "
            "VALUES (?, ?, ?, 'REVOKED', ?, ?)",
            (
                owner_id,
                joining_offer["device_id"],
                joining_offer["device_epoch"],
                str(uuid.uuid4()),
                now,
            ),
        )
        connection.execute(
            "INSERT OR IGNORE INTO nostr_sync_rejections"
            "(owner_id, group_id, insert_order, recorded_at, reason, event_kind, event_id) "
            "VALUES (?, ?, 612, ?, 'management_device_not_approved', ?, ?)",
            (
                owner_id,
                existing_offer["group_id_hex"],
                now,
                nostr_sync.device_management_event.CAPABILITY,
                str(uuid.uuid4()),
            ),
        )

    repeated_offer = joining.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": False}
    ).json()
    reinvited = existing.post("/api/v1/nostr/pairing/invite", json={
        **GOOD,
        "offer": repeated_offer,
        "fingerprint": repeated_offer["fingerprint"],
        "label": "Joining reconnected",
    })
    assert reinvited.status_code == 200, reinvited.text
    assert reinvited.json()["invite"]["resumed"] is True
    with transaction(
        existing.app.state.database_path,
        existing.app.state.sessions.active_key(),
    ) as connection:
        row = connection.execute(
            "SELECT label, status, revoked_at, hidden_at "
            "FROM causal_device_approvals "
            "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
            (
                owner_id,
                joining_offer["device_id"],
                joining_offer["device_epoch"],
            ),
        ).fetchone()
        assert row["label"] == "Joining reconnected"
        assert row["status"] == "approved"
        assert row["revoked_at"] is None
        assert row["hidden_at"] is None
        assert connection.execute(
            "SELECT 1 FROM causal_authorization_tombstones "
            "WHERE owner_id = ? AND device_id = ? AND device_epoch = ?",
            (
                owner_id,
                joining_offer["device_id"],
                joining_offer["device_epoch"],
            ),
        ).fetchone() is None
        assert nostr_sync._state_get(
            connection, "pairing_replay_from"
        ) == "611"
    visible = existing.get("/api/v1/nostr/causal/devices").json()["devices"]
    assert any(
        item["device_id"] == joining_offer["device_id"]
        and item["device_epoch"] == joining_offer["device_epoch"]
        and item["status"] == "approved"
        for item in visible
    )


def test_rotated_epoch_exposes_resumed_invite_without_new_marmot_leaf(tmp_path):
    existing = make_device(tmp_path, "resume-epoch-existing")
    joining = make_device(tmp_path, "resume-epoch-joining")
    existing.post("/api/v1/nostr/identity/create", json=GOOD)
    existing.post("/api/v1/nostr/causal/identity", json=GOOD)
    joining.post("/api/v1/nostr/causal/identity", json=GOOD)
    existing_offer = existing.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": True}
    ).json()
    initial_offer = joining.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": False}
    ).json()
    invited = existing.post("/api/v1/nostr/pairing/invite", json={
        **GOOD,
        "offer": initial_offer,
        "fingerprint": initial_offer["fingerprint"],
        "label": "Joining",
    })
    assert invited.status_code == 200, invited.text
    invitation = joining.get(
        "/api/v1/nostr/pairing/invites"
    ).json()["invites"][0]
    accepted = joining.post("/api/v1/nostr/pairing/accept", json={
        **GOOD,
        "group_id_hex": existing_offer["group_id_hex"],
        "expected_welcomer": invitation["welcomer_npub"],
        "verification_code": invitation["verification_code"],
    })
    assert accepted.status_code == 200, accepted.text
    existing.post("/api/v1/nostr/sync/enable", json={"mode": "create"})
    joining.post("/api/v1/nostr/sync/enable", json={
        "mode": "join", "group_id_hex": existing_offer["group_id_hex"],
    })
    existing.post("/api/v1/nostr/sync/run")
    joining.post("/api/v1/nostr/sync/run")

    joining_identity = joining.get(
        "/api/v1/nostr/causal/devices"
    ).json()["local"]
    assert existing.post("/api/v1/nostr/causal/devices/revoke", json={
        **GOOD,
        "device_id": joining_identity["device_id"],
        "device_epoch": joining_identity["device_epoch"],
    }).status_code == 200
    existing.post("/api/v1/nostr/sync/run")
    revoked = joining.post("/api/v1/nostr/sync/run")
    assert revoked.json()["authorization"] == "REVOKED"
    rotated = joining.post("/api/v1/nostr/pairing/rotate", json=GOOD)
    assert rotated.status_code == 200, rotated.text
    rotated_offer = joining.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": False}
    ).json()
    assert rotated_offer["replaces_device_id"] == joining_identity["device_id"]
    assert rotated_offer["replaces_device_epoch"] == joining_identity["device_epoch"]
    assert len(rotated_offer["replaces_signature"]) == 128
    forged = dict(rotated_offer)
    forged["replaces_signature"] = "0" * 128
    forged.pop("signature")
    with transaction(
        joining.app.state.database_path, joining.app.state.sessions.active_key()
    ) as connection:
        joining_owner_id = connection.execute(
            "SELECT owner_id FROM causal_local_device"
        ).fetchone()["owner_id"]
    current_identity = causal_identity.CausalDeviceIdentityStore(
        Path(f"{joining.app.state.database_path}.causal-device"),
        joining_owner_id,
    ).load()
    forged["signature"] = current_identity.private_key.sign(
        nostr_sync.PAIRING_OFFER_DOMAIN
        + json.dumps(
            forged, sort_keys=True, separators=(",", ":"),
            ensure_ascii=True,
        ).encode("ascii")
    ).hex()
    rejected = existing.post("/api/v1/nostr/pairing/invite", json={
        **GOOD,
        "offer": forged,
        "fingerprint": forged["fingerprint"],
        "label": "Forged replacement",
    })
    assert rejected.status_code == 400, rejected.text
    assert rejected.json()["detail"] == "invalid_pairing_offer"
    resumed = existing.post("/api/v1/nostr/pairing/invite", json={
        **GOOD,
        "offer": rotated_offer,
        "fingerprint": rotated_offer["fingerprint"],
        "label": "Joining (new epoch)",
    })
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["invite"]["resumed"] is True
    old_epoch = next(
        item for item in existing.get(
            "/api/v1/nostr/causal/devices"
        ).json()["devices"]
        if item["device_id"] == joining_identity["device_id"]
        and item["device_epoch"] == joining_identity["device_epoch"]
    )
    assert old_epoch["status"] == "revoked"
    assert old_epoch["superseded"] is True
    refusal = existing.post("/api/v1/nostr/causal/devices/restore", json={
        **GOOD,
        "device_id": joining_identity["device_id"],
        "device_epoch": joining_identity["device_epoch"],
    })
    assert refusal.status_code == 409, refusal.text
    assert refusal.json()["detail"] == "superseded_device_epoch"
    existing.post("/api/v1/nostr/sync/run")

    invitations = joining.get(
        "/api/v1/nostr/pairing/invites"
    ).json()["invites"]
    assert len(invitations) == 1
    assert invitations[0]["resumed"] is True
    assert invitations[0]["welcomer_npub"] == existing_offer["npub"]
    resumed_accept = joining.post("/api/v1/nostr/pairing/accept", json={
        **GOOD,
        "group_id_hex": invitations[0]["group_id_hex"],
        "expected_welcomer": invitations[0]["welcomer_npub"],
        "verification_code": invitations[0]["verification_code"],
    })
    assert resumed_accept.status_code == 200, resumed_accept.text
    assert resumed_accept.json()["bootstrap_pending"] is False
    assert joining.get(
        "/api/v1/nostr/status"
    ).json()["sync"]["authorization"] == "AUTHORIZED"
    completed = joining.post("/api/v1/nostr/sync/run")
    assert completed.status_code == 200, completed.text
    assert completed.json()["authorization"] == "AUTHORIZED"
    assert completed.json()["rejected"] == 0
    assert joining.get("/api/v1/nostr/pairing/invites").json()["invites"] == []


def test_causal_device_listing_repairs_orphaned_identity_rows(tmp_path):
    client = make_device(tmp_path, "repair")
    identity = client.post("/api/v1/nostr/causal/identity", json=GOOD).json()
    with transaction(client.app.state.database_path, client.app.state.sessions.active_key()) as connection:
        connection.execute("DELETE FROM causal_device_approvals")
        connection.execute("DELETE FROM causal_local_device")
    repaired = client.get("/api/v1/nostr/causal/devices")
    assert repaired.status_code == 200
    assert repaired.json()["local"]["device_id"] == identity["device_id"]
    assert next(
        item for item in repaired.json()["devices"]
        if item["device_id"] == identity["device_id"]
    )["status"] == "approved"


def test_bootstrap_first_device_without_existing_nostr_identity(tmp_path):
    client = make_device(tmp_path, "first")
    assert client.get("/api/v1/nostr/status").json()["identity_configured"] is False
    result = client.post("/api/v1/nostr/pairing/bootstrap", json=GOOD)
    assert result.status_code == 200, result.text
    assert result.json()["npub"].startswith("npub")
    status = client.get("/api/v1/nostr/status").json()
    assert status["identity_configured"] is True
    assert status["sync"]["enabled"] is True
    assert status["sync"]["group_id"] == result.json()["group_id_hex"]
    assert status["documents"]["enabled"] is True


def test_existing_device_can_scan_joiner_without_preexisting_nostr_identity(tmp_path):
    existing = make_device(tmp_path, "existing")
    joiner = make_device(tmp_path, "joiner")
    offer = joiner.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": False}
    ).json()
    assert existing.get("/api/v1/nostr/status").json()["identity_configured"] is False
    invited = existing.post("/api/v1/nostr/pairing/invite", json={
        **GOOD, "offer": offer, "fingerprint": offer["fingerprint"],
        "label": "New device", "approval": "approved",
    })
    assert invited.status_code == 200, invited.text
    assert existing.get("/api/v1/nostr/status").json()["identity_configured"] is True


def test_pairing_invite_rejects_tampered_or_stale_signed_offer(tmp_path):
    a, b = make_device(tmp_path, "a"), make_device(tmp_path, "b")
    a.post("/api/v1/nostr/identity/create", json=GOOD)
    b.post("/api/v1/nostr/identity/create", json=GOOD)
    a.post("/api/v1/nostr/causal/identity", json=GOOD)
    b.post("/api/v1/nostr/causal/identity", json=GOOD)
    offer = b.post("/api/v1/nostr/pairing/offer", json={**GOOD, "creator": False}).json()
    tampered = {**offer, "app_version": "0.0.0-tampered"}
    rejected = a.post("/api/v1/nostr/pairing/invite", json={
        **GOOD, "offer": tampered, "fingerprint": offer["fingerprint"], "label": "Laptop B",
    })
    assert rejected.status_code == 400 and rejected.json()["detail"] == "invalid_pairing_offer"
    stale = {**offer, "created_at": "2020-01-01T00:00:00+00:00",
             "expires_at": "2020-01-01T00:05:00+00:00"}
    assert a.post("/api/v1/nostr/pairing/invite", json={
        **GOOD, "offer": stale, "fingerprint": offer["fingerprint"], "label": "Laptop B",
    }).status_code == 400
    first = a.post("/api/v1/nostr/pairing/invite", json={
        **GOOD, "offer": offer, "fingerprint": offer["fingerprint"],
        "label": "Laptop B", "approval": "approved",
    })
    assert first.status_code == 200
    replay = a.post("/api/v1/nostr/pairing/invite", json={
        **GOOD, "offer": offer, "fingerprint": offer["fingerprint"],
        "label": "Laptop B", "approval": "approved",
    })
    assert replay.status_code == 409
    assert replay.json()["detail"] == "pairing_offer_already_used"
    reported_payload = {
        "version": 1, "nonce": "b47919130780455b939ab79bde424eea",
        "npub": "npub1ku5jvdak5gucsytflqveu5vca6zfxammjwqham6s96qd7yl67ysqcjwya6",
        "group_id_hex": None,
        "device_id": "b59095513bd73aa7e6e11da3a8e4da95a11e2e23541ef4c778c16d8e391b6e3a",
        "device_epoch": "fdf067f3-3c81-4221-9e54-565b00252f8b",
        "fingerprint": "8e45703d2e7ec837e588c7321f480293a04c1f8d6272708e6ead94e8933b12b6",
        "app_version": "0.1.2", "protocol_min": 1, "protocol_max": 1,
        "created_at": "2026-12-13T12:32:43+00:00",
        "expires_at": "2026-12-13T12:37:43+00:00",
        "signature": "642e907ad60cd56c3bef45ec67159e764498aee6e6458cc7531510b2ce1b8645a237f813d7ab3965bb6752937320d0813249268b75662f585073622041c1c700",
    }
    parsed = a.post("/api/v1/nostr/pairing/invite", json={
        **GOOD, "offer": reported_payload,
        "fingerprint": reported_payload["fingerprint"],
        "label": "Reported device", "approval": "approved",
    })
    assert parsed.status_code == 400
    assert parsed.json()["detail"] == "invalid_pairing_offer"


def test_pairing_directional_full_import_transfers_history_only_after_decision(tmp_path):
    source, target = make_device(tmp_path, "source"), make_device(tmp_path, "target")
    for client in (source, target):
        client.post("/api/v1/nostr/identity/create", json=GOOD)
        client.post("/api/v1/nostr/causal/identity", json=GOOD)
    patient_id = source.post(
        "/api/v1/patients", json=patient_request("Historical Directional")
    ).json()["id"]
    content = b"directional historical document"
    document_id = source.post(f"/api/v1/patients/{patient_id}/documents", json={
        "patient_id": patient_id, "title": "Historical", "content_type": "text/plain",
        "content_base64": base64.b64encode(content).decode(), "synthetic": True,
    }).json()["id"]
    offer = source.post("/api/v1/nostr/pairing/offer", json={**GOOD, "creator": True}).json()
    target_offer = target.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": False}
    ).json()
    invited = source.post("/api/v1/nostr/pairing/invite", json={
        **GOOD, "offer": target_offer, "fingerprint": target_offer["fingerprint"],
        "label": "Target", "approval": "approved",
    })
    assert invited.status_code == 200
    target.post("/api/v1/nostr/pairing/accept", json={
        **GOOD, "group_id_hex": offer["group_id_hex"],
        "expected_welcomer": offer["npub"],
        "verification_code": offer["verification_code"],
    })
    source.post("/api/v1/nostr/sync/enable", json={"mode": "create"})
    target.post("/api/v1/nostr/sync/enable", json={
        "mode": "join", "group_id_hex": offer["group_id_hex"],
    })
    source.post("/api/v1/nostr/sync/run")
    target.post("/api/v1/nostr/sync/run")
    status_before = target.get("/api/v1/nostr/sync/import/status").json()
    assert status_before["status"] == "request_sent"
    assert target.get("/api/v1/patients").json() == []
    assert source.post(
        "/api/v1/nostr/chat/messages", json={"text": "PC1 vor Import"}
    ).status_code == 201
    assert target.post(
        "/api/v1/nostr/chat/messages", json={"text": "PC2 vor Import"}
    ).status_code == 201
    source_chat = source.post("/api/v1/nostr/sync/run")
    target_chat = target.post("/api/v1/nostr/sync/run")
    assert source_chat.json()["sent"] >= 1
    assert target_chat.json()["sent"] >= 1
    assert source.get("/api/v1/nostr/chat/messages").json()[0]["sent_at"] is not None
    assert target.get("/api/v1/nostr/chat/messages").json()[0]["sent_at"] is not None
    source.post("/api/v1/nostr/sync/run")
    target.post("/api/v1/nostr/sync/run")
    assert any(
        item["direction"] == "received" and item["text"] == "PC2 vor Import"
        for item in source.get("/api/v1/nostr/chat/messages").json()
    )
    assert any(
        item["direction"] == "received" and item["text"] == "PC1 vor Import"
        for item in target.get("/api/v1/nostr/chat/messages").json()
    )
    target.post("/api/v1/nostr/sync/run")
    source_decision = source.post("/api/v1/nostr/sync/run")
    source_decision = source.post("/api/v1/nostr/sync/run")
    target_data = target.post("/api/v1/nostr/sync/run")
    assert source_decision.status_code == target_data.status_code == 200
    assert target_data.json()["applied"] > 0, target_data.json()
    assert target.get(f"/api/v1/patients/{patient_id}").status_code == 200
    transferred = target.get(f"/api/v1/documents/{document_id}")
    assert base64.b64decode(
        transferred.json()["content"][0]["attachment"]["data"]
    ) == content


def test_pairing_bootstrap_accepts_inviter_with_existing_management_chain(tmp_path):
    source, target = make_device(tmp_path, "source-chain"), make_device(
        tmp_path, "target-chain"
    )
    for client in (source, target):
        assert client.post("/api/v1/nostr/identity/create", json=GOOD).status_code == 200
        assert client.post("/api/v1/nostr/causal/identity", json=GOOD).status_code == 200
    assert source.post(
        "/api/v1/nostr/sync/enable", json={"mode": "create"}
    ).status_code == 200
    assert source.post("/api/v1/nostr/sync/run").status_code == 200

    source_offer = source.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": True}
    ).json()
    target_offer = target.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": False}
    ).json()
    assert source.post("/api/v1/nostr/pairing/invite", json={
        **GOOD, "offer": target_offer, "fingerprint": target_offer["fingerprint"],
        "label": "Target", "approval": "approved",
    }).status_code == 200
    assert target.post("/api/v1/nostr/pairing/accept", json={
        **GOOD, "group_id_hex": source_offer["group_id_hex"],
        "expected_welcomer": source_offer["npub"],
        "verification_code": source_offer["verification_code"],
    }).status_code == 200
    assert target.post("/api/v1/nostr/sync/enable", json={
        "mode": "join", "group_id_hex": source_offer["group_id_hex"],
    }).status_code == 200
    assert source.post("/api/v1/nostr/sync/run").status_code == 200
    bus_path = Path(os.environ["FAKE_MARMOT_BUS"])
    bus_lines = [
        json.loads(line)
        for line in bus_path.read_text().splitlines()
    ]
    for item in bus_lines:
        envelope = json.loads(item["plaintext"]) if "plaintext" in item else {}
        if envelope.get("event", {}).get("kind") in {
            nostr_sync.device_management_event.ENROLLMENT,
            nostr_sync.device_management_event.CAPABILITY,
            nostr_sync.device_management_event.IMPORT_MANIFEST,
        }:
            item["sender"] = source_offer["npub"]
    bus_path.write_text(
        "".join(f"{json.dumps(item)}\n" for item in bus_lines)
    )
    pending_orders = [
        index for index, item in enumerate(bus_lines, start=1)
        if "plaintext" in item and json.loads(item["plaintext"])["event"]["kind"]
        in {
            nostr_sync.device_management_event.ENROLLMENT,
            nostr_sync.device_management_event.CAPABILITY,
            nostr_sync.device_management_event.IMPORT_MANIFEST,
        }
    ][-3:]
    with transaction(
        target.app.state.database_path, target.app.state.sessions.active_key()
    ) as connection:
        owner_id = connection.execute(
            "SELECT owner_id FROM causal_local_device"
        ).fetchone()["owner_id"]
        for insert_order in pending_orders:
            connection.execute(
                "INSERT INTO nostr_sync_rejections"
                "(owner_id, group_id, insert_order, recorded_at, reason) "
                "VALUES (?, ?, ?, ?, 'sync_event_rejected')",
                (owner_id, source_offer["group_id_hex"],
                 insert_order, nostr_sync._now()),
            )
        nostr_sync._state_set(
            connection, "sync_cursor", str(max(pending_orders))
        )
    synced = target.post("/api/v1/nostr/sync/run")
    assert synced.status_code == 200, synced.text
    assert synced.json()["management_applied"] == 3
    assert synced.json()["rejected"] == 0
    assert synced.json()["rejected_total"] == 0
    source_identity = source.get("/api/v1/nostr/causal/devices").json()["local"]
    source_on_target = next(
        item for item in target.get("/api/v1/nostr/causal/devices").json()["devices"]
        if item["device_id"] == source_identity["device_id"]
    )
    assert source_on_target["status"] == "approved"
    manifest = target.get("/api/v1/nostr/sync/import/status").json()
    assert manifest["status"] == "request_sent"
    assert target.get("/api/v1/nostr/sync/rejections").json() == []
    target.post("/api/v1/nostr/sync/run")
    source.post("/api/v1/nostr/sync/run")
    assert source.post(
        "/api/v1/nostr/chat/messages", json={"text": "Nach vorhandenem Sync"}
    ).status_code == 201
    source.post("/api/v1/nostr/sync/run")
    target.post("/api/v1/nostr/sync/run")
    assert [item["text"] for item in target.get(
        "/api/v1/nostr/chat/messages"
    ).json()] == ["Nach vorhandenem Sync"]


def test_joiner_can_request_and_source_can_approve_full_inventory(tmp_path):
    source, target = make_device(tmp_path, "manual-source"), make_device(
        tmp_path, "manual-target"
    )
    for client in (source, target):
        client.post("/api/v1/nostr/identity/create", json=GOOD)
        client.post("/api/v1/nostr/causal/identity", json=GOOD)
    patient_id = source.post(
        "/api/v1/patients", json=patient_request("Requested historical patient")
    ).json()["id"]
    document_id = source.post(f"/api/v1/patients/{patient_id}/documents", json={
        "patient_id": patient_id, "title": "Requested document",
        "content_type": "text/plain",
        "content_base64": base64.b64encode(b"requested document").decode(),
        "synthetic": True,
    }).json()["id"]
    coverage_id = source.post("/api/v1/coverages", json={
        "synthetic": True,
        "resource": {
            "resourceType": "Coverage", "status": "active",
            "beneficiary": {"reference": f"Patient/{patient_id}"},
            "payor": [{"display": "Requested insurer"}],
            "identifier": [{
                "system": "urn:lifeledger:coverage:insurance-number",
                "value": "REQUESTED-1",
            }],
            "extension": [{
                "url": "urn:lifeledger:fhir:StructureDefinition:coverage-country",
                "valueString": "DE",
            }],
        },
    }).json()["id"]
    medication_id = source.post(
        f"/api/v1/patients/{patient_id}/medication-statements", json={
            "patient_id": patient_id,
            "medication_text": "Requested medication",
            "effective_datetime": datetime.now(timezone.utc).isoformat(),
            "synthetic": True,
        }
    ).json()["id"]
    with transaction(
        source.app.state.database_path, source.app.state.sessions.active_key()
    ) as connection:
        original_times = {
            "Patient": connection.execute(
                "SELECT created_at FROM patients WHERE resource_id = ?",
                (patient_id,),
            ).fetchone()["created_at"],
            "DocumentReference": connection.execute(
                "SELECT created_at FROM document_references WHERE resource_id = ?",
                (document_id,),
            ).fetchone()["created_at"],
            "MedicationStatement": connection.execute(
                "SELECT created_at FROM medication_statements WHERE resource_id = ?",
                (medication_id,),
            ).fetchone()["created_at"],
            "Coverage": connection.execute(
                "SELECT created_at FROM coverages WHERE resource_id = ?",
                (coverage_id,),
            ).fetchone()["created_at"],
        }
    offer = source.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": True}
    ).json()
    target_offer = target.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": False}
    ).json()
    assert source.post("/api/v1/nostr/pairing/invite", json={
        **GOOD, "offer": target_offer, "fingerprint": target_offer["fingerprint"],
        "label": "Manual target", "approval": "approved",
    }).status_code == 200
    assert target.post("/api/v1/nostr/pairing/accept", json={
        **GOOD, "group_id_hex": offer["group_id_hex"],
        "expected_welcomer": offer["npub"],
        "verification_code": offer["verification_code"],
    }).status_code == 200
    source.post("/api/v1/nostr/sync/enable", json={"mode": "create"})
    target.post("/api/v1/nostr/sync/enable", json={
        "mode": "join", "group_id_hex": offer["group_id_hex"],
    })
    source.post("/api/v1/nostr/sync/run")
    target.post("/api/v1/nostr/sync/run")
    manifest = target.get("/api/v1/nostr/sync/import/status").json()
    source_identity = source.get("/api/v1/nostr/causal/devices").json()["local"]
    assert manifest["status"] == "request_sent"
    assert next(
        item for item in target.get("/api/v1/nostr/causal/devices").json()["devices"]
        if item["device_id"] == source_identity["device_id"]
    )["status"] == "approved"
    fresh_manifest_id = manifest["manifest_id"]
    assert target.post("/api/v1/nostr/sync/run").json()["management_sent"] >= 1
    assert source.post("/api/v1/nostr/sync/run").json()["management_applied"] >= 1
    with transaction(
        target.app.state.database_path, target.app.state.sessions.active_key()
    ) as connection:
        target_owner = connection.execute(
            "SELECT owner_id FROM causal_local_device"
        ).fetchone()["owner_id"]
        connection.execute(
            "INSERT INTO nostr_sync_rejections"
            "(owner_id, group_id, insert_order, recorded_at, reason, event_kind) "
            "VALUES (?, ?, 999, ?, 'management_sequence_invalid', ?)",
            (
                target_owner, offer["group_id_hex"], nostr_sync._now(),
                nostr_sync.device_management_event.IMPORT_RESOURCE,
            ),
        )
    source_request = source.get("/api/v1/nostr/sync/import/status").json()
    assert source.get(
        "/api/v1/nostr/sync/import/status"
    ).json()["request_status"] == "decided"
    with transaction(
        target.app.state.database_path, target.app.state.sessions.active_key()
    ) as connection:
        connection.execute(
            "UPDATE nostr_management_chain SET last_sequence = 0, "
            "last_hash = ? WHERE device_id = ? AND device_epoch = ?",
            ("0" * 64, source_identity["device_id"], source_identity["device_epoch"]),
        )

    with transaction(
        source.app.state.database_path, source.app.state.sessions.active_key()
    ) as connection:
        local = connection.execute(
            "SELECT device_id, device_epoch FROM causal_local_device"
        ).fetchone()
        imported_events = connection.execute(
            "SELECT c.device_id, c.device_epoch FROM nostr_full_import_items i "
            "JOIN causal_patient_events c ON c.event_id = i.item_id "
            "WHERE i.manifest_id = ? AND i.item_type = 'patient_event'",
            (fresh_manifest_id,),
        ).fetchall()
        assert imported_events
        assert all(
            row["device_id"] == local["device_id"]
            and row["device_epoch"] == local["device_epoch"]
            for row in imported_events
        )
    source.post("/api/v1/nostr/sync/run")
    batch_messages = [
        json.loads(item["plaintext"])["event"]
        for item in (
            json.loads(line)
            for line in Path(os.environ["FAKE_MARMOT_BUS"]).read_text().splitlines()
        )
        if "plaintext" in item
        and json.loads(item["plaintext"]).get("event", {}).get("kind")
        in {
            nostr_sync.device_management_event.IMPORT_MANIFEST,
            nostr_sync.device_management_event.IMPORT_RESOURCE,
        }
        and json.loads(item["plaintext"])["event"].get("payload", {}).get(
            "manifest_id", json.loads(item["plaintext"])["event"].get("event_id")
        ) == fresh_manifest_id
    ]
    assert batch_messages[0]["kind"] == nostr_sync.device_management_event.IMPORT_MANIFEST
    received = target.post("/api/v1/nostr/sync/run")
    assert received.status_code == 200 and received.json()["applied"] >= 2
    assert target.get(f"/api/v1/patients/{patient_id}").status_code == 200
    transferred = target.get(f"/api/v1/documents/{document_id}")
    assert base64.b64decode(
        transferred.json()["content"][0]["attachment"]["data"]
    ) == b"requested document"
    coverage = target.get(f"/api/v1/coverages/{coverage_id}")
    assert coverage.status_code == 200, (
        received.json(),
        [
            item["reason"]
            for item in target.get("/api/v1/nostr/sync/rejections").json()
        ],
    )
    medications = target.get(
        f"/api/v1/patients/{patient_id}/medication-statements"
    )
    assert medications.status_code == 200
    assert any(item["id"] == medication_id for item in medications.json())
    final_status = target.get("/api/v1/nostr/sync/import/status").json()
    assert final_status["status"] == "completed"
    assert final_status["manifest_id"] == fresh_manifest_id
    timeline = target.get(
        f"/api/v1/patients/{patient_id}/timeline"
    ).json()
    assert {
        item["resource_type"]: datetime.fromisoformat(item["occurred_at"].replace("Z", "+00:00"))
        for item in timeline
        if item["resource_type"] in {"Patient", "DocumentReference", "MedicationStatement"}
    } == {
        key: datetime.fromisoformat(original_times[key])
        for key in ("Patient", "DocumentReference", "MedicationStatement")
    }
    coverage_dates = target.get(
        f"/api/v1/patients/{patient_id}/coverage-dates"
    ).json()
    assert datetime.fromisoformat(next(
        item["created_at"] for item in coverage_dates if item["id"] == coverage_id
    )) == datetime.fromisoformat(original_times["Coverage"])


def test_full_import_targets_only_the_device_that_confirmed_it(tmp_path):
    source, first, second = (
        make_device(tmp_path, "source"),
        make_device(tmp_path, "first"),
        make_device(tmp_path, "second"),
    )
    for client in (source, first, second):
        client.post("/api/v1/nostr/identity/create", json=GOOD)
        client.post("/api/v1/nostr/causal/identity", json=GOOD)
    patient_id = source.post(
        "/api/v1/patients", json=patient_request("One target only")
    ).json()["id"]
    creator_offer = source.post(
        "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": True}
    ).json()
    for target in (first, second):
        target_offer = target.post(
            "/api/v1/nostr/pairing/offer", json={**GOOD, "creator": False}
        ).json()
        assert source.post("/api/v1/nostr/pairing/invite", json={
            **GOOD, "offer": target_offer, "fingerprint": target_offer["fingerprint"],
            "label": "Target", "approval": "approved",
        }).status_code == 200
        assert target.post("/api/v1/nostr/pairing/accept", json={
            **GOOD, "group_id_hex": creator_offer["group_id_hex"],
            "expected_welcomer": creator_offer["npub"],
            "verification_code": creator_offer["verification_code"],
        }).status_code == 200
        assert target.post("/api/v1/nostr/sync/enable", json={
            "mode": "join", "group_id_hex": creator_offer["group_id_hex"],
        }).status_code == 200
    source.post("/api/v1/nostr/sync/enable", json={"mode": "create"})
    source.post("/api/v1/nostr/sync/run")
    for target in (first, second):
        target_run = target.post("/api/v1/nostr/sync/run")
        manifest = target.get("/api/v1/nostr/sync/import/status").json()
        assert manifest["manifest_id"] is not None, (
            target.app.state.database_path, manifest,
            json.dumps(target_run.json(), sort_keys=True),
        )
        target.post("/api/v1/nostr/sync/run")
    source.post("/api/v1/nostr/sync/run")
    source.post("/api/v1/nostr/sync/run")
    first.post("/api/v1/nostr/sync/run")
    second.post("/api/v1/nostr/sync/run")
    assert first.get(f"/api/v1/patients/{patient_id}").status_code == 200
    assert second.get(f"/api/v1/patients/{patient_id}").status_code == 200
