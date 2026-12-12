import json
import os
import sys
import uuid
import base64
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
from test_api import patient_request, PASSWORD

FAKE_HOST = Path(__file__).with_name("fake_marmot_host.py")
GOOD = {"password": PASSWORD, "code": "123456"}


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
    remote = b.post("/api/v1/nostr/causal/identity", json=GOOD)
    assert local.status_code == remote.status_code == 200
    remote_identity = remote.json()
    assert remote_identity["fingerprint"] == fingerprint(remote_identity["device_id"], remote_identity["device_epoch"])
    assert a.post("/api/v1/nostr/causal/identity", json=GOOD).status_code == 409
    request = {**GOOD, **remote_identity, "label": "Laptop"}
    assert a.post("/api/v1/nostr/causal/devices/approve", json={**request, "code": "000000"}).status_code == 401
    assert a.post("/api/v1/nostr/causal/devices/approve", json={**request, "fingerprint": "0" * 64}).status_code == 409
    assert len(a.get("/api/v1/nostr/causal/devices").json()["devices"]) == 1
    assert a.post("/api/v1/nostr/causal/devices/approve", json=request).status_code == 200
    assert a.post("/api/v1/nostr/causal/devices/approve", json=request).status_code == 409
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
    assert a.post("/api/v1/nostr/sync/enable", json={"mode": "create"}).status_code == 200
    assert b.post("/api/v1/nostr/sync/enable", json={"mode": "join"}).status_code == 200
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
    assert a.post("/api/v1/nostr/sync/enable", json={"mode": "create"}).status_code == 200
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
    assert a.post("/api/v1/nostr/sync/enable", json={"mode": "create"}).status_code == 200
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
    assert a.post("/api/v1/nostr/sync/enable", json={"mode": "create"}).status_code == 200
    assert a.post("/api/v1/patients", json=patient_request("First")).status_code == 201
    assert a.post("/api/v1/patients", json=patient_request("Second")).status_code == 201
    bridge = a.app.state.marmot_bridge
    original = bridge.call
    published = []

    def revoke_after_first(command, *args, **kwargs):
        result = original(command, *args, **kwargs)
        if command == "sync.send":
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
    assert a.post("/api/v1/nostr/sync/enable", json={"mode": "create"}).status_code == 200
    assert a.post("/api/v1/patients", json=patient_request("Synthetic")).status_code == 201
    assert a.post("/api/v1/consent/revoke").status_code == 204
    result = a.post("/api/v1/nostr/sync/run")
    assert result.status_code == 403
    sync = a.get("/api/v1/nostr/status").json()["sync"]
    assert sync["pending_outbound"] == 1
    assert sync["last_error"] == "consent_or_capability_denied"
    bus = Path(os.environ["FAKE_MARMOT_BUS"])
    assert not any("plaintext" in json.loads(line) for line in bus.read_text().splitlines())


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
    assert a.post("/api/v1/nostr/sync/enable", json={"mode": "create"}).status_code == 200
    assert a.post("/api/v1/patients", json=patient_request("Synthetic")).status_code == 201
    with transaction(a.app.state.database_path, a.app.state.sessions.active_key()) as connection:
        connection.execute("UPDATE capability_grants SET status = 'REVOKED'")
    assert a.post("/api/v1/nostr/sync/run").status_code == 403
    assert a.get("/api/v1/nostr/status").json()["sync"]["pending_outbound"] == 1
    bus = Path(os.environ["FAKE_MARMOT_BUS"])
    assert not any("plaintext" in json.loads(line) for line in bus.read_text().splitlines())


def test_revoked_patient_consent_does_not_consume_incoming_event(tmp_path):
    a, b = make_device(tmp_path, "a"), make_device(tmp_path, "b")
    assert a.post("/api/v1/nostr/identity/create", json=GOOD).status_code == 200
    enable_causal_devices(a, b)
    assert a.post("/api/v1/nostr/sync/enable", json={"mode": "create"}).status_code == 200
    assert b.post("/api/v1/nostr/sync/enable", json={"mode": "join"}).status_code == 200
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
    a.post("/api/v1/nostr/sync/enable", json={"mode": "create"})
    b.post("/api/v1/nostr/sync/enable", json={"mode": "join"})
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
        nostr_sync._state_set(connection, "sync_cursor", "0")
    replay = b.post("/api/v1/nostr/sync/run").json()
    assert replay["rejected"] == 3
    assert replay["rejected_total"] == 3
    assert b.get("/api/v1/patients").json() == []


def test_synthetic_chat_is_queued_and_received_once(tmp_path):
    a = make_device(tmp_path, "a")
    b = make_device(tmp_path, "b")
    assert a.post("/api/v1/nostr/chat/messages", json={"text": "test"}).status_code == 409
    a.post("/api/v1/nostr/identity/create", json=GOOD)
    enable_causal_devices(a, b)
    a.post("/api/v1/nostr/sync/enable", json={"mode": "create"})
    b.post("/api/v1/nostr/sync/enable", json={"mode": "join"})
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
    assert a.post("/api/v1/nostr/sync/enable", json={"mode": "create"}).status_code == 200
    assert b.post("/api/v1/nostr/sync/enable", json={"mode": "join"}).status_code == 200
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
    assert client.post("/api/v1/nostr/sync/enable", json={"mode": "create"}).status_code == 200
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
    assert a.post("/api/v1/nostr/sync/enable", json={"mode": "create"}).status_code == 200
    assert b.post("/api/v1/nostr/sync/enable", json={"mode": "join"}).status_code == 200
    remote = identities[0]
    assert b.post("/api/v1/nostr/causal/devices/revoke", json={
        **GOOD, "device_id": remote["device_id"], "device_epoch": remote["device_epoch"],
    }).status_code == 200
    assert a.post("/api/v1/patients", json=patient_request("Unapproved")).status_code == 201
    assert a.post("/api/v1/nostr/sync/run").json()["sent"] == 1
    received = b.post("/api/v1/nostr/sync/run")
    assert received.status_code == 200
    assert received.json()["applied"] == 0 and received.json()["rejected"] == 1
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
