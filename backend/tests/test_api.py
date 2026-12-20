import base64
import hashlib
from contextlib import closing, contextmanager
import ipaddress
import json
import os
import socket
import ssl
import sqlite3
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

import pyotp
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.x509.oid import NameOID
from fastapi.testclient import TestClient
from fastapi import HTTPException

from lifeledger.app import (
    BackupRestore,
    create_app,
    decrypt_backup,
    parse_ipc_bootstrap,
    recover_interrupted_backup_replacement,
)
from lifeledger.app import _merge_import_fields
from lifeledger.crypto import b64decode, b64encode, derive_backup_object_key
from lifeledger.database import (
    DatabaseBootstrapError,
    bootstrap_path,
    connect as connect_encrypted,
    initialize as initialize_encrypted,
    transaction,
    unlock_database_key,
    read_bootstrap_status,
)
from lifeledger.database_lock import DatabaseStateLock
import lifeledger.app as app_module
import lifeledger.identity_store as identity_module
from lifeledger.passkey_verification import verify_registration
from test_passkey_verification import ORIGIN, RP_ID, assertion, registration


PASSWORD = "synthetic-owner-password-1"
BACKUP_PASSWORD = "synthetic-backup-password-1"


def database_key(database, password=PASSWORD):
    _, key = unlock_database_key(database, password)
    return key


def open_encrypted_database(database, password=PASSWORD):
    @contextmanager
    def opened():
        db = connect_encrypted(database, database_key(database, password))
        try:
            yield db
        finally:
            db.close()
    return opened()


def test_sqlcipher_diagnostic_requires_an_authenticated_session(tmp_path):
    client = TestClient(create_app(tmp_path / "lifeledger.sqlite3", dev_api=True))
    response = client.post("/api/v1/system/sqlcipher-test")
    assert response.status_code == 401


def test_sqlcipher_diagnostic_is_separate_from_the_product_database(
    tmp_path, monkeypatch
):
    database = tmp_path / "lifeledger.sqlite3"
    app = create_app(database, dev_api=True)
    token = app.state.sessions.issue("synthetic-owner", b"synthetic-key")
    result = {
        "engine_version": "4.17.0 community",
        "database_encrypted": True,
        "temp_storage_in_memory": True,
        "correct_key_accepted": True,
        "wrong_key_rejected": True,
        "tampering_rejected": True,
        "temporary_files_removed": True,
    }
    monkeypatch.setattr(app_module, "run_sqlcipher_test", lambda: result)

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/system/sqlcipher-test",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 200
    assert response.json() == result
    assert not database.exists()


def patient_request(name="Synthetic patient"):
    return {
        "current_name": name,
        "previous_names": [],
        "birth_date": "1985-03-10",
        "gender": "unknown",
        "telecom": [],
        "addresses": [],
        "synthetic": True,
    }


def coverage_request(patient_id, *, payor="Synthetic insurer", country="DE"):
    return {
        "synthetic": True,
        "resource": {
            "resourceType": "Coverage",
            "status": "active",
            "identifier": [{
                "system": "urn:lifeledger:coverage:insurance-number",
                "value": "SYNTHETIC-123",
            }],
            "beneficiary": {"reference": f"Patient/{patient_id}"},
            "payor": [{"display": payor}],
            "extension": [{
                "url": "urn:lifeledger:fhir:StructureDefinition:coverage-country",
                "valueString": country,
            }],
        },
    }


def create_client(tmp_path):
    database = tmp_path / "lifeledger.sqlite3"
    client = TestClient(create_app(database, dev_api=True))
    setup = client.post(
        "/api/v1/owner/setup",
        json={"display_name": "Synthetic Owner", "password": PASSWORD},
    )
    assert setup.status_code == 201
    secret = setup.json()["totp_secret"]
    confirmation_code = pyotp.TOTP(secret).now()
    confirmation = client.post(
        "/api/v1/owner/setup/confirm",
        json={"password": PASSWORD, "code": confirmation_code},
    )
    assert confirmation.status_code == 200
    identity_path = Path(f"{database}.identity")
    identity_path.unlink(missing_ok=True)
    Path(f"{identity_path}.lock").unlink(missing_ok=True)
    client.headers["Authorization"] = (
        f"Bearer {confirmation.json()['access_token']}"
    )
    return client, database, secret, confirmation_code


@pytest.mark.parametrize("policy", ["passkey", "passkey_totp_any", "passkey_totp"])
def test_passkey_setup_and_password_login(tmp_path, policy):
    database = tmp_path / "lifeledger.sqlite3"
    client = TestClient(create_app(database, dev_api=True))
    setup = client.post("/api/v1/owner/setup", json={
        "display_name": "Synthetic Passkey Owner",
        "password": PASSWORD,
        "mfa_policy": policy,
    })
    assert setup.status_code == 201, setup.text
    secret = setup.json()["totp_secret"]
    challenge = client.post("/api/v1/owner/setup/passkey/challenge", json={
        "password": PASSWORD,
    })
    assert challenge.status_code == 200, challenge.text
    key = ec.generate_private_key(ec.SECP256R1())
    raw_challenge = b64decode(challenge.json()["challenge"])
    confirmation = client.post("/api/v1/owner/setup/passkey/confirm", json={
        "password": PASSWORD,
        "challenge": challenge.json()["challenge"],
        "response": registration(key, raw_challenge),
        **({"code": pyotp.TOTP(secret).now()} if policy != "passkey" else {}),
    })
    assert confirmation.status_code == 200, confirmation.text
    token = confirmation.json()["access_token"]
    status_result = client.get("/api/v1/owner/status")
    assert status_result.json()["passkey_registered"] is True
    assert status_result.json()["mfa_policy"] == policy
    client.post("/api/v1/owner/lock", headers={"Authorization": f"Bearer {token}"})
    login_challenge = client.post("/api/v1/owner/passkey/login/challenge")
    assert login_challenge.status_code == 200, login_challenge.text
    raw_login_challenge = b64decode(login_challenge.json()["challenge"])
    login_code = pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30)
    login = client.post("/api/v1/owner/passkey/login", json={
        "password": PASSWORD,
        "challenge": login_challenge.json()["challenge"],
        "response": assertion(key, raw_login_challenge, counter=1),
        **({"code": login_code} if policy == "passkey_totp" else {}),
    })
    assert login.status_code == 200, login.text
    assert client.post("/api/v1/owner/unlock", json={
        "password": PASSWORD,
        "code": pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30),
    }).status_code == (200 if policy == "passkey_totp_any" else 409)


def test_passkey_or_totp_allows_password_totp_without_passkey(tmp_path):
    database = tmp_path / "lifeledger.sqlite3"
    client = TestClient(create_app(database, dev_api=True))
    setup = client.post("/api/v1/owner/setup", json={
        "display_name": "Alternative MFA",
        "password": PASSWORD,
        "mfa_policy": "passkey_totp_any",
    })
    secret = setup.json()["totp_secret"]
    challenge = client.post(
        "/api/v1/owner/setup/passkey/challenge",
        json={"password": PASSWORD},
    ).json()
    key = ec.generate_private_key(ec.SECP256R1())
    registration_result = client.post(
        "/api/v1/owner/setup/passkey/confirm",
        json={
            "password": PASSWORD,
            "challenge": challenge["challenge"],
            "response": registration(
                key, b64decode(challenge["challenge"])
            ),
            "code": pyotp.TOTP(secret).now(),
        },
    )
    assert registration_result.status_code == 200
    client.post(
        "/api/v1/owner/lock",
        headers={"Authorization": f"Bearer {registration_result.json()['access_token']}"},
    )
    response = client.post(
        "/api/v1/owner/unlock",
        json={
            "password": PASSWORD,
            "code": pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30),
        },
    )
    assert response.status_code == 200, response.text


def test_or_policy_can_be_upgraded_but_not_downgraded(tmp_path):
    database = tmp_path / "lifeledger.sqlite3"
    client = TestClient(create_app(database, dev_api=True))
    setup = client.post("/api/v1/owner/setup", json={
        "display_name": "Upgrade MFA",
        "password": PASSWORD,
        "mfa_policy": "passkey_totp_any",
    })
    secret = setup.json()["totp_secret"]
    challenge = client.post(
        "/api/v1/owner/setup/passkey/challenge",
        json={"password": PASSWORD},
    ).json()
    key = ec.generate_private_key(ec.SECP256R1())
    confirmation = client.post(
        "/api/v1/owner/setup/passkey/confirm",
        json={
            "password": PASSWORD,
            "challenge": challenge["challenge"],
            "response": registration(key, b64decode(challenge["challenge"])),
            "code": pyotp.TOTP(secret).now(),
        },
    )
    assert confirmation.status_code == 200, confirmation.text
    headers = {"Authorization": f"Bearer {confirmation.json()['access_token']}"}
    status_result = client.get("/api/v1/owner/status").json()
    code = pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30)
    upgraded = client.post(
        "/api/v1/owner/security/mfa-policy",
        headers=headers,
        json={
            "password": PASSWORD,
            "new_policy": "passkey_totp",
            "totp_credential_id": status_result["totps"][0]["id"],
            "code": code,
        },
    )
    assert upgraded.status_code == 204, upgraded.text
    owner_id, _ = unlock_database_key(database, PASSWORD)
    identity = app_module.IdentityStore(
        Path(f"{database}.identity"), owner_id
    )
    assert identity.passkey_info()[0] == "passkey_totp"
    with pytest.raises(ValueError):
        identity.set_policy("passkey_totp_any")


def test_api_cannot_add_cross_factor_without_explicit_upgrade(tmp_path):
    client, database, secret, _ = create_client(tmp_path)
    owner_id, _ = unlock_database_key(database, PASSWORD)
    identity = app_module.IdentityStore(Path(f"{database}.identity"), owner_id)
    identity.create(secret)
    key = ec.generate_private_key(ec.SECP256R1())
    reauth_code = pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30)
    passkey_challenge = client.post(
        "/api/v1/owner/security/passkey/challenge"
    ).json()
    response = client.post(
        "/api/v1/owner/security/passkeys",
        json={
            "password": PASSWORD,
            "totp_credential_id": identity.totps()[0]["id"],
            "code": reauth_code,
            "label": "Bypass attempt",
            "challenge": passkey_challenge["challenge"],
            "response": registration(
                key, b64decode(passkey_challenge["challenge"])
            ),
        },
    )
    assert response.status_code == 400
    assert identity.passkeys() == []


def test_authenticated_totp_management_and_password_change_are_atomic(
    tmp_path, monkeypatch
):
    database = tmp_path / "lifeledger.sqlite3"
    client = TestClient(create_app(database, dev_api=True))
    setup = client.post("/api/v1/owner/setup", json={
        "display_name": "Managed Owner",
        "password": PASSWORD,
        "mfa_policy": "totp",
    })
    initial_secret = setup.json()["totp_secret"]
    clock = [1_800_000_000]
    real_totp_step = identity_module.totp_step
    monkeypatch.setattr(
        identity_module,
        "totp_step",
        lambda secret, code, last_step, *, now=None: real_totp_step(
            secret, code, last_step, now=clock[0]
        ),
    )
    monkeypatch.setattr(
        app_module,
        "_totp_step",
        lambda secret, code, last_step: real_totp_step(
            secret, code, last_step, now=clock[0]
        ),
    )
    confirmation = client.post("/api/v1/owner/setup/confirm", json={
        "password": PASSWORD,
        "code": pyotp.TOTP(initial_secret).at(clock[0]),
    })
    token = confirmation.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    status_result = client.get("/api/v1/owner/status").json()
    original_id = status_result["totps"][0]["id"]
    options = client.post(
        "/api/v1/owner/security/totp/options", headers=headers
    ).json()
    clock[0] += 30
    code = pyotp.TOTP(initial_secret).at(clock[0])
    invalid_new_code = client.post(
        "/api/v1/owner/security/totps",
        headers=headers,
        json={
            "password": PASSWORD,
            "totp_credential_id": original_id,
            "code": code,
            "label": "Replacement phone",
            "credential_id": options["credential_id"],
            "secret": options["secret"],
            "confirmation_code": "000000",
        },
    )
    assert invalid_new_code.status_code == 401
    assert invalid_new_code.json()["detail"] == "invalid_new_totp_code"
    added = client.post(
        "/api/v1/owner/security/totps",
        headers=headers,
        json={
            "password": PASSWORD,
            "totp_credential_id": original_id,
            "code": code,
            "label": "Replacement phone",
            "credential_id": options["credential_id"],
            "secret": options["secret"],
            "confirmation_code": pyotp.TOTP(options["secret"]).at(clock[0]),
        },
    )
    assert added.status_code == 200, added.text
    clock[0] += 30
    relogin = client.post(
        "/api/v1/owner/unlock",
        json={
            "password": PASSWORD,
            "totp_credential_id": original_id,
            "code": pyotp.TOTP(initial_secret).at(clock[0]),
        },
    )
    assert relogin.status_code == 200, relogin.text
    headers = {"Authorization": f"Bearer {relogin.json()['access_token']}"}
    clock[0] += 30
    restored_existing = client.post(
        "/api/v1/owner/security/totps",
        headers=headers,
        json={
            "password": PASSWORD,
            "totp_credential_id": original_id,
            "code": pyotp.TOTP(initial_secret).at(clock[0]),
            "label": "Restored replacement phone",
            "credential_id": "00000000-0000-0000-0000-000000000001",
            "secret": options["secret"],
            "confirmation_code": pyotp.TOTP(options["secret"]).at(clock[0]),
            "restore_existing": True,
        },
    )
    assert restored_existing.status_code == 200, restored_existing.text
    assert restored_existing.json()["credential_id"] == options["credential_id"]
    clock[0] += 30
    next_code = pyotp.TOTP(options["secret"]).at(clock[0])
    relogin = client.post(
        "/api/v1/owner/unlock",
        json={
            "password": PASSWORD,
            "totp_credential_id": options["credential_id"],
            "code": next_code,
        },
    )
    assert relogin.status_code == 200, relogin.text
    headers = {"Authorization": f"Bearer {relogin.json()['access_token']}"}
    clock[0] += 30
    next_code = pyotp.TOTP(options["secret"]).at(clock[0])
    removed = client.request(
        "DELETE",
        f"/api/v1/owner/security/totps/{original_id}",
        headers=headers,
        json={
            "credential_id": original_id,
            "password": PASSWORD,
            "totp_credential_id": options["credential_id"],
            "code": next_code,
        },
    )
    assert removed.status_code == 204, removed.text
    clock[0] += 30
    code = pyotp.TOTP(options["secret"]).at(clock[0])
    relogin = client.post(
        "/api/v1/owner/unlock",
        json={
            "password": PASSWORD,
            "totp_credential_id": options["credential_id"],
            "code": code,
        },
    )
    assert relogin.status_code == 200, relogin.text
    headers = {"Authorization": f"Bearer {relogin.json()['access_token']}"}
    clock[0] += 30
    code = pyotp.TOTP(options["secret"]).at(clock[0])
    changed = client.post(
        "/api/v1/owner/password/change",
        headers=headers,
        json={
            "password": PASSWORD,
            "current_password": PASSWORD,
            "new_password": "New-synthetic-password-42!",
            "totp_credential_id": options["credential_id"],
            "code": code,
        },
    )
    assert changed.status_code == 204, changed.text
    assert client.get("/api/v1/patients", headers=headers).status_code == 401
    assert unlock_database_key(database, PASSWORD) is None
    assert unlock_database_key(database, "New-synthetic-password-42!") is not None


def test_add_and_remove_passkey_without_lockout(tmp_path):
    database = tmp_path / "lifeledger.sqlite3"
    client = TestClient(create_app(database, dev_api=True))
    setup = client.post("/api/v1/owner/setup", json={
        "display_name": "Passkey Owner",
        "password": PASSWORD,
        "mfa_policy": "passkey",
    })
    first_key = ec.generate_private_key(ec.SECP256R1())
    setup_challenge = client.post(
        "/api/v1/owner/setup/passkey/challenge",
        json={"password": PASSWORD},
    ).json()
    confirmed = client.post(
        "/api/v1/owner/setup/passkey/confirm",
        json={
            "password": PASSWORD,
            "challenge": setup_challenge["challenge"],
            "response": registration(
                first_key, b64decode(setup_challenge["challenge"])
            ),
        },
    )
    token = confirmed.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    first = client.get("/api/v1/owner/status").json()["passkeys"][0]
    reauth = client.post(
        "/api/v1/owner/security/reauth/challenge",
        headers=headers,
        json={"passkey_credential_id": first["id"]},
    ).json()
    registration_challenge = client.post(
        "/api/v1/owner/security/passkey/challenge",
        headers=headers,
    ).json()
    second_key = ec.generate_private_key(ec.SECP256R1())
    added = client.post(
        "/api/v1/owner/security/passkeys",
        headers=headers,
        json={
            "password": PASSWORD,
            "passkey_credential_id": first["id"],
            "passkey_challenge": reauth["passkey_challenge"],
            "passkey_response": assertion(
                first_key, b64decode(reauth["passkey_challenge"]), counter=1
            ),
            "label": "Phone",
            "challenge": registration_challenge["challenge"],
            "response": registration(
                second_key,
                b64decode(registration_challenge["challenge"]),
                credential_id=b"credential-two",
                raw_id=b"credential-two",
            ),
        },
    )
    assert added.status_code == 200, added.text
    assert added.json()["recovery_key"]
    second_id = added.json()["credential_id"]
    login_challenge = client.post(
        "/api/v1/owner/passkey/login/challenge",
        json={"passkey_credential_id": first["id"]},
    ).json()
    relogin = client.post(
        "/api/v1/owner/passkey/login",
        json={
            "password": PASSWORD,
            "passkey_credential_id": first["id"],
            "challenge": login_challenge["challenge"],
            "response": assertion(
                first_key, b64decode(login_challenge["challenge"]), counter=2
            ),
        },
    )
    assert relogin.status_code == 200, relogin.text
    headers = {"Authorization": f"Bearer {relogin.json()['access_token']}"}
    second = next(
        item for item in client.get("/api/v1/owner/status").json()["passkeys"]
        if item["id"] == second_id
    )
    reauth = client.post(
        "/api/v1/owner/security/reauth/challenge",
        headers=headers,
        json={"passkey_credential_id": second["id"]},
    ).json()
    removed = client.request(
        "DELETE",
        f"/api/v1/owner/security/passkeys/{first['id']}",
        headers=headers,
        json={
            "credential_id": first["id"],
            "password": PASSWORD,
            "passkey_credential_id": second["id"],
            "passkey_challenge": reauth["passkey_challenge"],
            "passkey_response": assertion(
                second_key, b64decode(reauth["passkey_challenge"]), counter=1,
                raw_id=b"credential-two",
            ),
        },
    )
    assert removed.status_code == 204, removed.text
    assert [item["id"] for item in client.get(
        "/api/v1/owner/status"
    ).json()["passkeys"]] == [second_id]
    login_challenge = client.post(
        "/api/v1/owner/passkey/login/challenge",
        json={"passkey_credential_id": second_id},
    ).json()
    relogin = client.post(
        "/api/v1/owner/passkey/login",
        json={
            "password": PASSWORD,
            "passkey_credential_id": second_id,
            "challenge": login_challenge["challenge"],
            "response": assertion(
                second_key,
                b64decode(login_challenge["challenge"]),
                counter=2,
                raw_id=b"credential-two",
            ),
        },
    )
    assert relogin.status_code == 200, relogin.text
    headers = {"Authorization": f"Bearer {relogin.json()['access_token']}"}
    reauth = client.post(
        "/api/v1/owner/security/reauth/challenge",
        headers=headers,
        json={"passkey_credential_id": second_id},
    ).json()
    blocked = client.request(
        "DELETE",
        f"/api/v1/owner/security/passkeys/{second_id}",
        headers=headers,
        json={
            "credential_id": second_id,
            "password": PASSWORD,
            "passkey_credential_id": second_id,
            "passkey_challenge": reauth["passkey_challenge"],
            "passkey_response": assertion(
                second_key, b64decode(reauth["passkey_challenge"]), counter=3,
                raw_id=b"credential-two",
            ),
        },
    )
    assert blocked.status_code == 409


def test_delete_totp_uses_route_id_without_duplicate_body_id(tmp_path):
    client, database, secret, _ = create_client(tmp_path)
    owner_id, _ = unlock_database_key(database, PASSWORD)
    identity = app_module.IdentityStore(Path(f"{database}.identity"), owner_id)
    identity.create(secret)
    first_id = identity.totps()[0]["id"]
    second_secret = pyotp.random_base32()
    second_id = identity.add_totp(second_secret, "Replacement")
    code = pyotp.TOTP(second_secret).at((int(time.time() // 30) + 1) * 30)
    response = client.request(
        "DELETE",
        f"/api/v1/owner/security/totps/{first_id}",
        json={
            "password": PASSWORD,
            "totp_credential_id": second_id,
            "code": code,
        },
    )
    assert response.status_code == 204, response.text
    assert [item["id"] for item in identity.totps()] == [second_id]


def test_unlock_survives_isolated_audit_failure_without_allowing_totp_replay(
    tmp_path, monkeypatch, caplog
):
    client, database, secret, _ = create_client(tmp_path)
    original_audit = app_module._audit

    def failing_audit(connection, owner_id, key, event_type, details):
        if event_type == "OWNER_UNLOCKED":
            original_audit(connection, owner_id, key, event_type, details)
            raise app_module.sqlite.OperationalError("synthetic audit failure")
        return original_audit(connection, owner_id, key, event_type, details)

    monkeypatch.setattr(app_module, "_audit", failing_audit)
    code = pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30)
    response = client.post("/api/v1/owner/unlock", json={"password": PASSWORD, "code": code})
    assert response.status_code == 200
    assert response.json()["security_warning"] == "authentication_audit_unavailable"
    assert "SECURITY_EVENT authentication_audit_unavailable event=OWNER_UNLOCKED" in caplog.text
    assert code not in caplog.text and PASSWORD not in caplog.text
    assert client.post("/api/v1/owner/unlock", json={"password": PASSWORD, "code": code}).status_code == 401
    assert client.post("/api/v1/owner/unlock", json={"password": "wrong-password-123", "code": code}).status_code == 401
    with open_encrypted_database(database) as db:
        assert db.execute("SELECT COUNT(*) FROM audit WHERE event_type = 'OWNER_UNLOCKED'").fetchone()[0] == 0


def test_passkey_recovery_key_reconnects_existing_provider_credential(tmp_path):
    database = tmp_path / "lifeledger.sqlite3"
    client = TestClient(create_app(database, dev_api=True))
    setup = client.post(
        "/api/v1/owner/setup",
        json={"display_name": "Recovery Owner", "password": PASSWORD, "mfa_policy": "passkey"},
    )
    first_key = ec.generate_private_key(ec.SECP256R1())
    setup_challenge = client.post(
        "/api/v1/owner/setup/passkey/challenge", json={"password": PASSWORD}
    ).json()
    confirmed = client.post(
        "/api/v1/owner/setup/passkey/confirm",
        json={
            "password": PASSWORD,
            "challenge": setup_challenge["challenge"],
            "response": registration(
                first_key, b64decode(setup_challenge["challenge"])
            ),
        },
    )
    headers = {"Authorization": f"Bearer {confirmed.json()['access_token']}"}
    first_id = client.get("/api/v1/owner/status").json()["passkeys"][0]["id"]

    reauth = client.post(
        "/api/v1/owner/security/reauth/challenge",
        headers=headers,
        json={"passkey_credential_id": first_id},
    ).json()
    registration_challenge = client.post(
        "/api/v1/owner/security/passkey/challenge", headers=headers
    ).json()
    second_key = ec.generate_private_key(ec.SECP256R1())
    added = client.post(
        "/api/v1/owner/security/passkeys",
        headers=headers,
        json={
            "password": PASSWORD,
            "passkey_credential_id": first_id,
            "passkey_challenge": reauth["passkey_challenge"],
            "passkey_response": assertion(
                first_key, b64decode(reauth["passkey_challenge"]), counter=1
            ),
            "label": "Synced provider key",
            "challenge": registration_challenge["challenge"],
            "response": registration(
                second_key,
                b64decode(registration_challenge["challenge"]),
                credential_id=b"credential-two",
                raw_id=b"credential-two",
            ),
        },
    )
    assert added.status_code == 200, added.text
    second_id = added.json()["credential_id"]
    recovery_key = added.json()["recovery_key"]
    def login(counter):
        challenge = client.post(
            "/api/v1/owner/passkey/login/challenge",
            json={"passkey_credential_id": first_id},
        ).json()
        response = client.post(
            "/api/v1/owner/passkey/login",
            json={
                "password": PASSWORD,
                "passkey_credential_id": first_id,
                "challenge": challenge["challenge"],
                "response": assertion(
                    first_key, b64decode(challenge["challenge"]), counter=counter
                ),
            },
        )
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    headers = login(2)
    reauth = client.post(
        "/api/v1/owner/security/reauth/challenge",
        headers=headers,
        json={"passkey_credential_id": first_id},
    ).json()
    removed = client.request(
        "DELETE",
        f"/api/v1/owner/security/passkeys/{second_id}",
        headers=headers,
        json={
            "credential_id": second_id,
            "password": PASSWORD,
            "passkey_credential_id": first_id,
            "passkey_challenge": reauth["passkey_challenge"],
            "passkey_response": assertion(
                first_key, b64decode(reauth["passkey_challenge"]), counter=3
            ),
        },
    )
    assert removed.status_code == 204, removed.text

    headers = login(4)
    recovery = client.post(
        "/api/v1/owner/security/passkeys/restore/challenge",
        headers=headers,
        json={"recovery_key": recovery_key[:120] + "\n" + recovery_key[120:]},
    )
    assert recovery.status_code == 200, recovery.text
    recovery_proof = recovery.json()
    reauth = client.post(
        "/api/v1/owner/security/reauth/challenge",
        headers=headers,
        json={"passkey_credential_id": first_id},
    ).json()
    restored = client.post(
        "/api/v1/owner/security/passkeys/restore",
        headers=headers,
        json={
            "password": PASSWORD,
            "passkey_credential_id": first_id,
            "passkey_challenge": reauth["passkey_challenge"],
            "passkey_response": assertion(
                first_key, b64decode(reauth["passkey_challenge"]), counter=5
            ),
            "recovery_key": recovery_key,
            "challenge": recovery_proof["challenge"],
            "response": assertion(
                second_key,
                b64decode(recovery_proof["challenge"]),
                counter=1,
                raw_id=b"credential-two",
            ),
        },
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["recovery_key"]
    assert restored.json()["credential_id"] != second_id


def test_fresh_setup_can_restore_existing_totp_and_passkey(tmp_path, monkeypatch):
    source_database = tmp_path / "source.sqlite3"
    source = TestClient(create_app(source_database, dev_api=True))
    source_setup = source.post(
        "/api/v1/owner/setup",
        json={
            "display_name": "Source",
            "password": PASSWORD,
            "mfa_policy": "passkey_totp",
        },
    )
    source_secret = source_setup.json()["totp_secret"]
    source_key = ec.generate_private_key(ec.SECP256R1())
    source_challenge = source.post(
        "/api/v1/owner/setup/passkey/challenge",
        json={"password": PASSWORD},
    ).json()
    source_session = source.post(
        "/api/v1/owner/setup/passkey/confirm",
        json={
            "password": PASSWORD,
            "challenge": source_challenge["challenge"],
            "response": registration(
                source_key, b64decode(source_challenge["challenge"])
            ),
            "code": pyotp.TOTP(source_secret).now(),
            "passkey_label": "Synced passkey",
        },
    )
    source_headers = {
        "Authorization": f"Bearer {source_session.json()['access_token']}"
    }
    passkey_id = source.get(
        "/api/v1/owner/status", headers=source_headers
    ).json()["passkeys"][0]["id"]
    reauth = source.post(
        "/api/v1/owner/security/reauth/challenge",
        headers=source_headers,
        json={"passkey_credential_id": passkey_id},
    ).json()
    clock_step = (int(time.time() // 30) + 1) * 30
    recovery_key = source.post(
        f"/api/v1/owner/security/passkeys/{passkey_id}/recovery",
        headers=source_headers,
        json={
            "password": PASSWORD,
            "passkey_credential_id": passkey_id,
            "passkey_challenge": reauth["passkey_challenge"],
            "passkey_response": assertion(
                source_key, b64decode(reauth["passkey_challenge"]), counter=1
            ),
            "totp_credential_id": source.get(
                "/api/v1/owner/status", headers=source_headers
            ).json()["totps"][0]["id"],
            "code": pyotp.TOTP(source_secret).at(clock_step),
        },
    )
    assert recovery_key.status_code == 200, recovery_key.text

    target = TestClient(create_app(tmp_path / "target.sqlite3", dev_api=True))
    setup = target.post(
        "/api/v1/owner/setup",
        json={
            "display_name": "Recovered",
            "password": "Recovered-password-42!",
            "mfa_policy": "passkey_totp",
            "recovery_totp_secret": source_secret,
            "passkey_recovery_key": recovery_key.json()["recovery_key"],
        },
    )
    assert setup.status_code == 201, setup.text
    assert setup.json()["owner_id"] == source_setup.json()["owner_id"]
    challenge = target.post(
        "/api/v1/owner/setup/passkey/challenge",
        json={
            "password": "Recovered-password-42!",
            "recovery_key": recovery_key.json()["recovery_key"],
        },
    ).json()
    response = target.post(
        "/api/v1/owner/setup/passkey/confirm",
        json={
            "password": "Recovered-password-42!",
            "challenge": challenge["challenge"],
            "response": assertion(
                source_key,
                b64decode(challenge["challenge"]),
                counter=2,
            ),
            "recovery_key": recovery_key.json()["recovery_key"],
            "code": pyotp.TOTP(source_secret).now(),
        },
    )
    assert response.status_code == 200, response.text
    status = target.get("/api/v1/owner/status").json()
    assert status["passkey_registered"] is True
    assert len(status["totps"]) == 1


def test_unlock_reports_audit_failure_even_if_fallback_log_sink_fails(tmp_path, monkeypatch):
    client, _, secret, _ = create_client(tmp_path)

    def fail_audit(*args):
        raise app_module.sqlite.OperationalError("synthetic audit failure")

    def fail_log(*args):
        raise OSError("synthetic log failure")

    monkeypatch.setattr(app_module, "_audit", fail_audit)
    monkeypatch.setattr(app_module.LOGGER, "error", fail_log)
    code = pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30)
    response = client.post("/api/v1/owner/unlock", json={"password": PASSWORD, "code": code})
    assert response.status_code == 200
    assert response.json()["security_warning"] == "authentication_audit_unavailable"
    assert client.post("/api/v1/owner/unlock", json={"password": PASSWORD, "code": code}).status_code == 401


def test_setup_confirmation_reports_audit_failure_and_persists_replay_state(tmp_path, monkeypatch):
    database = tmp_path / "lifeledger.sqlite3"
    client = TestClient(create_app(database, dev_api=True))
    setup = client.post(
        "/api/v1/owner/setup",
        json={"display_name": "Synthetic Owner", "password": PASSWORD},
    )
    assert setup.status_code == 201
    code = pyotp.TOTP(setup.json()["totp_secret"]).now()

    def fail_audit(*args):
        raise app_module.sqlite.OperationalError("synthetic audit failure")

    monkeypatch.setattr(app_module, "_audit", fail_audit)
    response = client.post("/api/v1/owner/setup/confirm", json={"password": PASSWORD, "code": code})
    assert response.status_code == 200
    assert response.json()["security_warning"] == "authentication_audit_unavailable"
    assert client.post("/api/v1/owner/unlock", json={"password": PASSWORD, "code": code}).status_code == 401


def test_unlock_fails_when_totp_replay_state_cannot_be_persisted(tmp_path):
    _, database, secret, _ = create_client(tmp_path)
    with open_encrypted_database(database) as db:
        db.execute(
            "CREATE TRIGGER reject_totp_update BEFORE UPDATE OF last_totp_step ON identity_owner "
            "BEGIN SELECT RAISE(FAIL, 'synthetic write failure'); END"
        )
        db.commit()
    client = TestClient(create_app(database, dev_api=True), raise_server_exceptions=False)
    code = pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30)
    failed = client.post("/api/v1/owner/unlock", json={"password": PASSWORD, "code": code})
    assert failed.status_code == 500
    with open_encrypted_database(database) as db:
        db.execute("DROP TRIGGER reject_totp_update")
        db.commit()
    assert client.post("/api/v1/owner/unlock", json={"password": PASSWORD, "code": code}).status_code == 200


def test_patient_dto_validation_crud_and_soft_delete(tmp_path):
    client, database, _, _ = create_client(tmp_path)
    request = patient_request("Max Mustermann")
    request.update({
        "previous_names": ["Max Example"],
        "birth_date": "1985-03-10",
        "gender": "male",
        "telecom": [
            {"system": "phone", "value": "+49 (30) 123456", "use": "home"},
            {"system": "email", "value": "max@example.test"},
        ],
        "addresses": [{
            "line": ["Example Street 1"],
            "city": "Berlin",
            "postalCode": "10115",
            "country": "DE",
        }],
    })
    created = client.post("/api/v1/patients", json=request)
    assert created.status_code == 201, created.text
    patient = created.json()
    patient_id = patient["id"]
    assert patient["current_name"] == "Max Mustermann"
    assert patient["previous_names"] == ["Max Example"]
    assert patient["birth_date"] == "1985-03-10"
    assert patient["telecom"] == request["telecom"]
    assert patient["addresses"] == request["addresses"]
    assert client.get(f"/api/v1/patients/{patient_id}").json() == patient

    updated = {**request, "current_name": "Max M."}
    response = client.put(f"/api/v1/patients/{patient_id}", json=updated)
    assert response.status_code == 200
    assert response.json()["current_name"] == "Max M."
    assert client.post("/api/v1/patients", json={
        **patient_request(),
        "birth_date": "2999-01-01",
    }).status_code == 400
    assert client.post("/api/v1/patients", json={
        **patient_request(),
        "telecom": [{"system": "phone", "value": "not-a-phone"}],
    }).status_code == 400

    assert client.delete(f"/api/v1/patients/{patient_id}").status_code == 204
    assert client.delete(f"/api/v1/patients/{patient_id}").status_code == 204
    assert client.get(f"/api/v1/patients/{patient_id}").json()["active"] is False
    with open_encrypted_database(database) as db:
        assert db.execute(
            "SELECT COUNT(*) FROM event_outbox WHERE event_type = 'fhir.deleted.v1'"
        ).fetchone()[0] == 1


def test_owner_password_requires_fourteen_characters(tmp_path):
    database = tmp_path / "lifeledger.sqlite3"
    client = TestClient(create_app(database, dev_api=True))

    rejected = client.post(
        "/api/v1/owner/setup",
        json={"display_name": "Synthetic Owner", "password": "short-passwrd"},
    )
    assert rejected.status_code == 400

    accepted = client.post(
        "/api/v1/owner/setup",
        json={"display_name": "Synthetic Owner", "password": "Long-enough-pass1"},
    )
    assert accepted.status_code == 201


def test_password_normalization_applies_before_validation_and_unlock(tmp_path):
    client = TestClient(create_app(tmp_path / "lifeledger.sqlite3", dev_api=True))
    decomposed = "Ab1!" * 3 + "xe\u0301"
    setup = client.post(
        "/api/v1/owner/setup",
        json={"display_name": "Synthetic Owner", "password": decomposed},
    )
    assert setup.status_code == 201
    confirmation = client.post(
        "/api/v1/owner/setup/confirm",
        json={"password": "Ab1!" * 3 + "x\u00e9", "code": pyotp.TOTP(setup.json()["totp_secret"]).now()},
    )
    assert confirmation.status_code == 200


def test_password_length_is_checked_after_normalization_without_trimming(tmp_path):
    client = TestClient(create_app(tmp_path / "lifeledger.sqlite3", dev_api=True))
    too_short = client.post(
        "/api/v1/owner/setup",
        json={"display_name": "Synthetic Owner", "password": "Ab1!" * 3 + "e\u0301"},
    )
    assert too_short.status_code == 400
    setup = client.post(
        "/api/v1/owner/setup",
        json={"display_name": "Synthetic Owner", "password": " Ab1!" * 3 + "\U0001f600" * 2},
    )
    assert setup.status_code == 201


def test_backup_passphrase_requires_fourteen_characters(tmp_path):
    client, _, _, _ = create_client(tmp_path)
    assert client.post("/api/v1/backup", json={"passphrase": "Ab1!" * 3 + "x"}).status_code == 400
    backup = client.post("/api/v1/backup", json={"passphrase": "Ab1!" * 3 + "xy"})
    assert backup.status_code == 200, backup.text


@pytest.mark.parametrize(
    "weak", ["12345678901112", "aaaaaaaaaaaaaaaa", "abcdefghijklmnop", "alllowercasepassword", "ABCDEFGH123456"]
)
def test_weak_secrets_are_rejected_on_creation(tmp_path, weak):
    client = TestClient(create_app(tmp_path / "lifeledger.sqlite3", dev_api=True))
    setup = client.post("/api/v1/owner/setup", json={"display_name": "Synthetic Owner", "password": weak})
    assert setup.status_code == 400
    owner, _, _, _ = create_client(tmp_path / "backup")
    assert owner.post("/api/v1/backup", json={"passphrase": weak}).status_code == 400


def test_backup_rejects_oversized_snapshot_before_reading_it(tmp_path, monkeypatch):
    client, _, _, _ = create_client(tmp_path)
    monkeypatch.setattr(app_module, "MAX_BACKUP_DATABASE_BYTES", 1)
    original_read_bytes = Path.read_bytes

    def reject_snapshot_read(path):
        if path.name.startswith("lifeledger-backup-"):
            pytest.fail("Oversized encrypted snapshot was read into memory")
        return original_read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", reject_snapshot_read)
    response = client.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD})
    assert response.status_code == 413
    assert not list(tmp_path.glob("lifeledger-backup-*"))


def test_coverage_crud_export_and_soft_delete(tmp_path, monkeypatch):
    client, _, secret, _ = create_client(tmp_path)
    patient = client.post("/api/v1/patients", json=patient_request()).json()
    response = client.post(
        "/api/v1/coverages", json=coverage_request(patient["id"])
    )
    assert response.status_code == 201, response.text
    coverage = response.json()
    coverage_id = coverage["id"]
    assert client.get(f"/api/v1/coverages/{coverage_id}").json() == coverage
    assert client.get(
        "/api/v1/coverages", params={"beneficiary_id": patient["id"]}
    ).json() == [coverage]

    invalid_country = client.post(
        "/api/v1/coverages",
        json=coverage_request(patient["id"], country="ZZ"),
    )
    assert invalid_country.status_code == 400
    error = invalid_country.json()
    assert error["detail"] == "invalid_coverage_country"
    assert error["message_key"] == "invalid_coverage_country"
    assert error["correlation_id"]
    missing_patient = client.post(
        "/api/v1/coverages",
        json=coverage_request("missing-patient"),
    )
    assert missing_patient.status_code == 404

    replacement = coverage_request(patient["id"], payor="Replacement insurer")
    updated = client.put(f"/api/v1/coverages/{coverage_id}", json=replacement)
    assert updated.status_code == 200, updated.text
    assert updated.json()["payor"][0]["display"] == "Replacement insurer"
    assert client.delete(f"/api/v1/coverages/{coverage_id}").status_code == 204
    assert client.delete(f"/api/v1/coverages/{coverage_id}").status_code == 204
    assert client.get(f"/api/v1/coverages/{coverage_id}").json()["status"] == "cancelled"
    dates_before_backup = client.get(f"/api/v1/patients/{patient['id']}/coverage-dates").json()
    assert dates_before_backup[0]["id"] == coverage_id
    assert dates_before_backup[0]["cancelled_at"] is not None
    bundle = client.get("/api/v1/export/fhir")
    assert bundle.status_code == 200, bundle.text
    exported = bundle.json()
    assert exported["resourceType"] == "Bundle"
    assert exported["type"] == "collection"
    resources = [entry["resource"] for entry in exported["entry"]]
    assert {resource["resourceType"] for resource in resources} >= {"Patient", "Coverage"}
    exported_coverage = next(r for r in resources if r["resourceType"] == "Coverage")
    assert exported_coverage["status"] == "cancelled"

    backup = client.post(
        "/api/v1/backup", json={"passphrase": BACKUP_PASSWORD}
    ).json()["backup_base64"]
    assert client.post(
        "/api/v1/backup/restore",
        json={"passphrase": BACKUP_PASSWORD, "backup_base64": backup,
              "password": PASSWORD, "code": pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30)},
    ).status_code == 204
    real_time = time.time
    monkeypatch.setattr(time, "time", lambda: real_time() + 30)
    unlocked = client.post("/api/v1/owner/unlock", json={
        "password": PASSWORD,
        "code": pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30),
    })
    assert unlocked.status_code == 200
    client.headers["Authorization"] = f"Bearer {unlocked.json()['access_token']}"
    assert client.get(f"/api/v1/coverages/{coverage_id}").json()["status"] == "cancelled"
    assert client.get(f"/api/v1/patients/{patient['id']}/coverage-dates").json() == dates_before_backup


def test_fhir_import_bundle_resolves_full_url_and_accepts_external_coverage(tmp_path):
    client, _, _, _ = create_client(tmp_path)
    bundle = {
        "resourceType": "Bundle",
        "type": "collection",
        "entry": [
            {
                "fullUrl": "urn:uuid:external-patient",
                "resource": {
                    "resourceType": "Patient",
                    "name": [{"use": "official", "family": "Mustermann", "given": ["Max"]}],
                    "birthDate": "1985-03-10",
                    "gender": "male",
                },
            },
            {
                "fullUrl": "urn:uuid:external-coverage",
                "resource": {
                    "resourceType": "Coverage",
                    "status": "active",
                    "beneficiary": {"reference": "urn:uuid:external-patient"},
                    "payor": [{"reference": "Organization/external-insurer"}],
                },
            },
            {
                "resource": {
                    "resourceType": "Observation",
                    "status": "final",
                },
            },
        ],
    }
    preview_response = client.post(
        "/api/v1/import/fhir/preview",
        json={"content": json.dumps(bundle)},
    )
    assert preview_response.status_code == 200, preview_response.text
    preview = preview_response.json()
    assert preview["resource_count"] == 3
    assert preview["supported_count"] == 2
    assert preview["unsupported_count"] == 1
    patient_candidate, coverage_candidate = preview["resources"]
    assert coverage_candidate["patient_reference"] == "bundle-0"
    assert any("no VitaFabric country extension" in warning for warning in preview["warnings"])

    committed = client.post("/api/v1/import/fhir/commit", json={
        "preview_id": preview["preview_id"],
        "decisions": [
            {"candidate_key": patient_candidate["key"], "action": "new"},
            {"candidate_key": coverage_candidate["key"], "action": "new"},
        ],
    })
    assert committed.status_code == 200, committed.text
    assert committed.json()["resource_count"] == 2
    patients = client.get("/api/v1/patients").json()
    assert len(patients) == 1
    coverages = client.get(
        "/api/v1/coverages", params={"beneficiary_id": patients[0]["id"]}
    )
    assert coverages.status_code == 200, coverages.text
    assert coverages.json()[0]["payor"][0]["display"] == "Organization/external-insurer"
    assert coverages.json()[0]["identifier"] == []


@pytest.mark.parametrize(
    ("fields", "expected_gender"),
    [(["gender"], "female"), ([], "male")],
)
def test_fhir_import_patient_merge_applies_only_selected_gender(
    tmp_path, fields, expected_gender
):
    client, _, _, _ = create_client(tmp_path)
    existing_patient = patient_request("Max Mustermann")
    existing_patient["gender"] = "male"
    existing = client.post("/api/v1/patients", json=existing_patient).json()
    bundle = {
        "resourceType": "Bundle",
        "type": "collection",
        "entry": [{
            "resource": {
                "resourceType": "Patient",
                "name": [{"use": "official", "family": "Mustermann", "given": ["Max"]}],
                "birthDate": "1985-03-10",
                "gender": "female",
            },
        }],
    }

    preview_response = client.post(
        "/api/v1/import/fhir/preview",
        json={"content": json.dumps(bundle)},
    )
    assert preview_response.status_code == 200, preview_response.text
    candidate = preview_response.json()["resources"][0]
    match = candidate["matches"][0]
    gender_option = next(
        option for option in match["field_options"] if option["path"] == "gender"
    )
    assert gender_option["current"] == "male"
    assert gender_option["imported"] == "female"

    committed = client.post("/api/v1/import/fhir/commit", json={
        "preview_id": preview_response.json()["preview_id"],
        "decisions": [{
            "candidate_key": candidate["key"],
            "action": "merge",
            "target_id": existing["id"],
            "fields": fields,
        }],
    })
    assert committed.status_code == 200, committed.text
    assert client.get(f"/api/v1/patients/{existing['id']}").json()["gender"] == expected_gender


def test_fhir_import_export_with_shared_coverage_identifier(tmp_path):
    source, _, _, _ = create_client(tmp_path / "source")
    patient_id = source.post("/api/v1/patients", json=patient_request()).json()["id"]
    first = source.post("/api/v1/coverages", json=coverage_request(patient_id))
    second = source.post("/api/v1/coverages", json=coverage_request(patient_id))
    assert first.status_code == second.status_code == 201
    assert source.delete(f"/api/v1/coverages/{first.json()['id']}").status_code == 204
    exported = source.get("/api/v1/export/fhir").json()

    empty, _, _, _ = create_client(tmp_path / "empty")
    response = empty.post("/api/v1/import/fhir/preview", json={"content": json.dumps(exported)})
    assert response.status_code == 200, response.text
    preview = response.json()
    assert len(preview["resources"]) == 3
    assert any("share an identifier" in warning for warning in preview["warnings"])
    result = empty.post("/api/v1/import/fhir/commit", json={
        "preview_id": preview["preview_id"],
        "decisions": [{"candidate_key": item["key"], "action": "new"} for item in preview["resources"]],
    })
    assert result.status_code == 200, result.text
    imported_patient = empty.get("/api/v1/patients").json()[0]
    coverages = empty.get(
        "/api/v1/coverages", params={"beneficiary_id": imported_patient["id"]}
    ).json()
    assert len(coverages) == 2
    assert {coverage["status"] for coverage in coverages} == {"active", "cancelled"}
    assert len({coverage["id"] for coverage in coverages}) == 2
    assert all(coverage["beneficiary"]["reference"] == f"Patient/{imported_patient['id']}" for coverage in coverages)

    response = source.post("/api/v1/import/fhir/preview", json={"content": json.dumps(exported)})
    assert response.status_code == 200, response.text
    preview = response.json()
    decisions = []
    for item in preview["resources"]:
        matches = item["matches"]
        if item["resource_type"] == "Patient":
            assert len(matches) == 1
            target_id = matches[0]["id"]
        else:
            assert len(matches) == 2
            target_id = item["original_id"]
            assert target_id in {match["id"] for match in matches}
        decisions.append({
            "candidate_key": item["key"], "action": "merge",
            "target_id": target_id, "fields": [],
        })
    result = source.post("/api/v1/import/fhir/commit", json={
        "preview_id": preview["preview_id"], "decisions": decisions,
    })
    assert result.status_code == 200, result.text
    assert len(source.get("/api/v1/patients").json()) == 1
    assert len(source.get("/api/v1/coverages", params={"beneficiary_id": patient_id}).json()) == 2

    preview = source.post(
        "/api/v1/import/fhir/preview", json={"content": json.dumps(exported)}
    ).json()
    invalid_decisions = [{
        "candidate_key": item["key"],
        "action": "new" if item["resource_type"] == "Patient" else "merge",
        **({} if item["resource_type"] == "Patient" else {
            "target_id": item["original_id"], "fields": [],
        }),
    } for item in preview["resources"]]
    invalid = source.post("/api/v1/import/fhir/commit", json={
        "preview_id": preview["preview_id"], "decisions": invalid_decisions,
    })
    assert invalid.status_code == 409
    assert invalid.json()["detail"] == "import_patient_mismatch"
    assert len(source.get("/api/v1/patients").json()) == 1
    assert len(source.get("/api/v1/coverages", params={"beneficiary_id": patient_id}).json()) == 2

    preview = source.post(
        "/api/v1/import/fhir/preview", json={"content": json.dumps(exported)}
    ).json()
    assert all(item["matches"] for item in preview["resources"])
    result = source.post("/api/v1/import/fhir/commit", json={
        "preview_id": preview["preview_id"],
        "decisions": [{"candidate_key": item["key"], "action": "new"} for item in preview["resources"]],
    })
    assert result.status_code == 200, result.text
    patients = source.get("/api/v1/patients").json()
    assert len(patients) == 2
    new_patient_id = next(patient["id"] for patient in patients if patient["id"] != patient_id)
    new_coverages = source.get(
        "/api/v1/coverages", params={"beneficiary_id": new_patient_id}
    ).json()
    assert len(new_coverages) == 2
    assert {coverage["status"] for coverage in new_coverages} == {"active", "cancelled"}


def test_fhir_import_new_decision_rejects_matches_created_after_preview(tmp_path):
    client, _, _, _ = create_client(tmp_path)
    resource = {
        "resourceType": "Patient",
        "name": [{"use": "official", "text": "Synthetic patient"}],
        "birthDate": "1985-03-10",
        "gender": "unknown",
    }
    preview = client.post(
        "/api/v1/import/fhir/preview", json={"content": json.dumps(resource)}
    ).json()
    assert not preview["resources"][0]["matches"]
    assert client.post("/api/v1/patients", json=patient_request()).status_code == 201
    response = client.post("/api/v1/import/fhir/commit", json={
        "preview_id": preview["preview_id"],
        "decisions": [{"candidate_key": preview["resources"][0]["key"], "action": "new"}],
    })
    assert response.status_code == 409
    assert response.json()["detail"] == "import_target_changed"
    assert len(client.get("/api/v1/patients").json()) == 1


def test_fhir_import_round_trip_is_idempotent_for_document_hashes(tmp_path):
    client, _, _, _ = create_client(tmp_path)
    attachment = base64.b64encode(b"Synthetic import round trip").decode()
    bundle = {
        "resourceType": "Bundle",
        "type": "collection",
        "entry": [
            {
                "fullUrl": "urn:uuid:source-patient",
                "resource": {
                    "resourceType": "Patient",
                    "id": "source-patient",
                    "name": [{"use": "official", "text": "Round Trip Patient"}],
                    "birthDate": "1985-03-10",
                    "gender": "unknown",
                },
            },
            {
                "fullUrl": "urn:uuid:source-document",
                "resource": {
                    "resourceType": "DocumentReference",
                    "id": "source-document",
                    "status": "current",
                    "subject": {"reference": "urn:uuid:source-patient"},
                    "content": [{"attachment": {
                        "contentType": "text/plain",
                        "title": "Synthetic round trip",
                        "data": attachment,
                    }}],
                },
            },
        ],
    }
    first_preview = client.post(
        "/api/v1/import/fhir/preview", json={"content": json.dumps(bundle)}
    ).json()
    first_commit = client.post("/api/v1/import/fhir/commit", json={
        "preview_id": first_preview["preview_id"],
        "decisions": [
            {"candidate_key": item["key"], "action": "new"}
            for item in first_preview["resources"]
        ],
    })
    assert first_commit.status_code == 200, first_commit.text
    replayed_commit = client.post("/api/v1/import/fhir/commit", json={
        "preview_id": first_preview["preview_id"],
        "decisions": [
            {"candidate_key": item["key"], "action": "skip"}
            for item in first_preview["resources"]
        ],
    })
    assert replayed_commit.status_code == 409

    exported_before = client.get("/api/v1/export/fhir").json()
    second_preview = client.post(
        "/api/v1/import/fhir/preview", json={"content": json.dumps(exported_before)}
    )
    assert second_preview.status_code == 200, second_preview.text
    preview = second_preview.json()
    patient_candidate = next(item for item in preview["resources"] if item["resource_type"] == "Patient")
    document_candidate = next(item for item in preview["resources"] if item["resource_type"] == "DocumentReference")
    assert patient_candidate["matches"]
    assert document_candidate["deduplicate"] is True
    second_commit = client.post("/api/v1/import/fhir/commit", json={
        "preview_id": preview["preview_id"],
        "decisions": [
            {
                "candidate_key": patient_candidate["key"],
                "action": "merge",
                "target_id": patient_candidate["matches"][0]["id"],
                "fields": [],
            },
            {"candidate_key": document_candidate["key"], "action": "skip"},
        ],
    })
    assert second_commit.status_code == 200, second_commit.text
    assert second_commit.json()["resource_count"] == 1
    exported_after = client.get("/api/v1/export/fhir").json()
    assert len(exported_after["entry"]) == len(exported_before["entry"]) == 2


def test_document_title_extension_matches_uploaded_content(tmp_path):
    client, _, _, _ = create_client(tmp_path)
    patient_id = client.post(
        "/api/v1/patients", json=patient_request("PNG document patient")
    ).json()["id"]
    response = client.post(
        f"/api/v1/patients/{patient_id}/documents",
        json={
            "patient_id": patient_id,
            "title": "Radiology scan.pdf",
            "content_type": "image/png",
            "content_base64": base64.b64encode(
                b"\x89PNG\r\n\x1a\n"
            ).decode(),
            "synthetic": True,
        },
    )
    assert response.status_code == 201, response.text
    assert (
        response.json()["content"][0]["attachment"]["title"]
        == "Radiology scan.png"
    )


def test_fhir_import_preserves_remote_attachment_without_fetching_it(tmp_path, monkeypatch):
    client, _, _, _ = create_client(tmp_path)
    patient_id = client.post(
        "/api/v1/patients", json=patient_request("Remote attachment patient")
    ).json()["id"]
    existing_attachment = base64.b64encode(b"Existing local file").decode()
    existing_document = client.post(f"/api/v1/patients/{patient_id}/documents", json={
        "patient_id": patient_id,
        "title": "Existing local document",
        "content_type": "text/plain",
        "content_base64": existing_attachment,
        "synthetic": True,
    })
    assert existing_document.status_code == 201, existing_document.text
    resource = {
        "resourceType": "DocumentReference",
        "id": "external-document",
        "status": "current",
        "subject": {"reference": f"Patient/{patient_id}"},
        "content": [{"attachment": {
            "contentType": "application/pdf",
            "title": "Remote synthetic document",
            "url": "https://example.invalid/synthetic.pdf",
        }}],
    }

    def reject_network(*_args, **_kwargs):
        raise AssertionError("FHIR import must not fetch remote attachments")

    monkeypatch.setattr("urllib.request.urlopen", reject_network)
    preview = client.post(
        "/api/v1/import/fhir/preview",
        json={"content": json.dumps(resource)},
    )
    assert preview.status_code == 200, preview.text
    assert any("not downloaded" in warning for warning in preview.json()["warnings"])
    candidate = preview.json()["resources"][0]
    committed = client.post("/api/v1/import/fhir/commit", json={
        "preview_id": preview.json()["preview_id"],
        "decisions": [{"candidate_key": candidate["key"], "action": "new"}],
    })
    assert committed.status_code == 200, committed.text
    documents = client.get(f"/api/v1/patients/{patient_id}/documents")
    assert documents.status_code == 200, documents.text
    imported_document = next(
        item for item in documents.json()
        if item["content"][0]["attachment"]["title"] == "Remote synthetic document"
    )
    assert imported_document["content"][0]["attachment"]["url"] == "https://example.invalid/synthetic.pdf"


def test_fhir_import_field_merge_uses_repeated_element_identity_not_array_order():
    existing = {
        "resourceType": "Patient",
        "name": [
            {"use": "official", "text": "Max Mustermann"},
            {"use": "old", "text": "Max Example"},
        ],
    }
    incoming = {
        "resourceType": "Patient",
        "name": [
            {"use": "old", "text": "Max Former"},
            {"use": "official", "text": "Max Mustermann"},
        ],
    }
    merged = _merge_import_fields(existing, incoming, {"name[0].text"})
    assert merged["name"] == [
        {"use": "official", "text": "Max Mustermann"},
        {"use": "old", "text": "Max Former"},
    ]
    addresses = _merge_import_fields(
        {
            "resourceType": "Patient",
            "address": [{
                "line": ["Old Street 1", "Rear building"],
                "city": "Berlin",
                "postalCode": "10115",
                "country": "DE",
            }],
        },
        {
            "resourceType": "Patient",
            "address": [{
                "line": ["New Street 2", "Rear building"],
                "city": "Berlin",
                "postalCode": "10115",
                "country": "DE",
            }],
        },
        {"address[0].line[0]"},
    )
    assert addresses["address"][0]["line"] == ["New Street 2", "Rear building"]


def test_fhir_import_rolls_back_earlier_patient_merge_if_later_target_changed(tmp_path):
    client, _, _, _ = create_client(tmp_path)
    patient_input = patient_request("Synthetic patient")
    patient_input["addresses"] = [{
        "line": ["Synthetic Street 1"], "city": "Berlin", "postalCode": "10115", "country": "DE",
    }]
    patient = client.post("/api/v1/patients", json=patient_input).json()
    coverage = client.post(
        "/api/v1/coverages", json=coverage_request(patient["id"])
    ).json()
    bundle = {
        "resourceType": "Bundle",
        "type": "collection",
        "entry": [
            {
                "resource": {
                    "resourceType": "Patient",
                    "name": [{"use": "official", "text": "Synthetic patient"}],
                    "birthDate": "1985-03-10",
                    "gender": "unknown",
                    "address": [{
                        "line": ["Synthetic Street 1"], "city": "Bonn",
                        "postalCode": "10115", "country": "DE",
                    }],
                },
            },
            {
                "resource": {
                    **coverage,
                    "beneficiary": {"reference": f"Patient/{patient['id']}"},
                    "status": "cancelled",
                },
            },
        ],
    }
    preview = client.post(
        "/api/v1/import/fhir/preview",
        json={"content": json.dumps(bundle)},
    ).json()
    patient_candidate, coverage_candidate = preview["resources"]
    city_field = next(
        field["path"]
        for field in patient_candidate["matches"][0]["field_options"]
        if field["path"] == "address[0].city"
    )
    coverage_status_field = next(
        field["path"]
        for field in coverage_candidate["matches"][0]["field_options"]
        if field["path"] == "status"
    )
    assert client.delete(f"/api/v1/coverages/{coverage['id']}").status_code == 204
    failed = client.post("/api/v1/import/fhir/commit", json={
        "preview_id": preview["preview_id"],
        "decisions": [
            {
                "candidate_key": patient_candidate["key"],
                "action": "merge",
                "target_id": patient["id"],
                "fields": [city_field],
            },
            {
                "candidate_key": coverage_candidate["key"],
                "action": "merge",
                "target_id": coverage["id"],
                "fields": [coverage_status_field],
            },
        ],
    })
    assert failed.status_code == 409
    current_patient = client.get(f"/api/v1/patients/{patient['id']}").json()
    assert current_patient["addresses"][0]["city"] == "Berlin"


def test_coverage_dates_track_status_transitions_and_unknown_legacy_dates(tmp_path, monkeypatch):
    client, _, _, _ = create_client(tmp_path)
    patient_id = client.post("/api/v1/patients", json=patient_request()).json()["id"]
    now = ["2026-01-01T10:00:00+00:00"]
    monkeypatch.setattr(app_module, "utc_now", lambda: now[0])
    request = coverage_request(patient_id)
    coverage_id = client.post("/api/v1/coverages", json=request).json()["id"]
    url = f"/api/v1/patients/{patient_id}/coverage-dates"
    token = client.headers.pop("Authorization")
    assert client.get(url).status_code == 401
    client.headers["Authorization"] = token
    dates = client.get(url).json()[0]
    assert dates["created_at"].startswith("2026-01-01T10:00:00")
    assert dates["cancelled_at"] is None

    now[0] = "2026-02-01T10:00:00+00:00"
    request["resource"]["status"] = "cancelled"
    assert client.put(f"/api/v1/coverages/{coverage_id}", json=request).status_code == 200
    assert client.get(url).json()[0]["cancelled_at"].startswith("2026-02-01T10:00:00")
    now[0] = "2026-03-01T10:00:00+00:00"
    assert client.put(f"/api/v1/coverages/{coverage_id}", json=request).status_code == 200
    assert client.get(url).json()[0]["cancelled_at"].startswith("2026-02-01T10:00:00")
    request["resource"]["status"] = "active"
    assert client.put(f"/api/v1/coverages/{coverage_id}", json=request).status_code == 200
    assert client.get(url).json()[0]["cancelled_at"] is None
    now[0] = "2026-04-01T10:00:00+00:00"
    assert client.delete(f"/api/v1/coverages/{coverage_id}").status_code == 204
    assert client.get(url).json()[0]["cancelled_at"].startswith("2026-04-01T10:00:00")

    original_audit = app_module._audit
    def legacy_audit(connection, owner_id, key, event_type, details):
        details = {key: value for key, value in details.items() if not key.startswith("coverage_status")}
        return original_audit(connection, owner_id, key, event_type, details)

    monkeypatch.setattr(app_module, "_audit", legacy_audit)
    assert client.put(f"/api/v1/coverages/{coverage_id}", json=request).status_code == 200
    request["resource"]["status"] = "cancelled"
    assert client.put(f"/api/v1/coverages/{coverage_id}", json=request).status_code == 200
    monkeypatch.setattr(app_module, "_audit", original_audit)
    assert client.get(url).json()[0]["cancelled_at"] is None


def test_schema_v1_requires_explicit_discard_and_v2_is_initialized_fresh(tmp_path):
    database = tmp_path / "v1.sqlite3"
    with sqlite3.connect(database) as db:
        db.executescript(
            (Path(__file__).resolve().parents[1] / "lifeledger/schema.sql")
            .read_text(encoding="utf-8")
        )
        db.execute(
            "INSERT INTO metadata(key, value) VALUES('schema_version', '1')"
        )
    from lifeledger.database import connect

    with pytest.raises(RuntimeError, match="explicitly discard"):
        connect_encrypted(database, b"x" * 32)
    with sqlite3.connect(database) as db:
        assert db.execute(
            "SELECT value FROM metadata WHERE key = 'schema_version'"
        ).fetchone()[0] == "1"
        assert db.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'coverages'"
        ).fetchone() is None

    fresh_path = tmp_path / "fresh.sqlite3"
    fresh = initialize_encrypted(fresh_path, b"x" * 32)
    try:
        assert fresh.execute(
            "SELECT value FROM metadata WHERE key = 'schema_version'"
        ).fetchone()["value"] == "2"
        assert fresh.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'coverages'"
        ).fetchone() is not None
        versions = {
            row["key"]: row["value"]
            for row in fresh.execute(
                "SELECT key, value FROM metadata WHERE key IN (?, ?, ?, ?)",
                (
                    "schema_version",
                    "identity_version",
                    "crypto_version",
                    "backup_format_version",
                ),
            )
        }
        assert versions == {
            "schema_version": "2",
            "identity_version": "3",
            "crypto_version": "1",
            "backup_format_version": "3",
        }
    finally:
        fresh.close()

    with initialize_encrypted(tmp_path / "versioned.sqlite3", b"y" * 32) as versioned:
        versioned.execute(
            "UPDATE metadata SET value = '999' WHERE key = 'identity_version'"
        )
        versioned.commit()
    with pytest.raises(RuntimeError, match="identity_version"):
        connect_encrypted(tmp_path / "versioned.sqlite3", b"y" * 32)


def test_bootstrap_publishes_and_validates_all_client_version_markers(tmp_path):
    client, database, _, _ = create_client(tmp_path)
    status = client.get("/api/v1/owner/status").json()
    assert {
        key: status[key]
        for key in (
            "schema_version",
            "identity_version",
            "crypto_version",
            "backup_format_version",
        )
    } == {
        "schema_version": "2",
        "identity_version": "3",
        "crypto_version": "1",
        "backup_format_version": "3",
    }
    path = bootstrap_path(database)
    bootstrap = json.loads(path.read_text(encoding="utf-8"))
    assert bootstrap["identity_version"] == "3"
    assert bootstrap["crypto_version"] == "1"
    assert bootstrap["backup_format_version"] == "3"
    bootstrap["crypto_version"] = "999"
    path.write_text(json.dumps(bootstrap), encoding="utf-8")
    with pytest.raises(DatabaseBootstrapError):
        read_bootstrap_status(database)


def test_legacy_database_requires_explicit_reset_before_setup_or_recovery(tmp_path):
    database = tmp_path / "lifeledger.sqlite3"
    with closing(sqlite3.connect(database)) as db:
        with db:
            db.execute("CREATE TABLE synthetic_legacy_marker(value TEXT)")
            db.execute("INSERT INTO synthetic_legacy_marker VALUES ('keep-until-confirmed')")
    client = TestClient(create_app(database, dev_api=True))

    status_response = client.get("/api/v1/owner/status")
    assert status_response.json() == {
        "owner_exists": False,
        "owner_confirmed": False,
        "reset_required": True,
        "windows_registered": False,
        "credential_kind": "unknown",
        "additional_password_registered": False,
        "passkey_registered": False,
        "mfa_policy": "totp",
        "passkeys": [],
        "totps": [],
        "removable_passkey_ids": [],
        "removable_totp_ids": [],
        "schema_version": "2",
        "identity_version": "3",
        "crypto_version": "1",
        "backup_format_version": "3",
    }
    assert client.post("/api/v1/owner/setup", json={
        "display_name": "Synthetic Owner",
        "password": PASSWORD,
    }).status_code == 409
    assert client.post("/api/v1/system/reset-synthetic-database", json={
        "confirmation": "wrong",
    }).status_code == 400
    assert database.exists()

    reset = client.post("/api/v1/system/reset-synthetic-database", json={
        "confirmation": "DISCARD_SYNTHETIC_DATA",
    })
    assert reset.status_code == 204
    assert not database.exists()
    assert client.get("/api/v1/owner/status").json()["reset_required"] is False
    assert client.post("/api/v1/owner/setup", json={
        "display_name": "Synthetic Owner",
        "password": PASSWORD,
    }).status_code == 201


def test_interrupted_replacement_restores_the_previous_database_pair(tmp_path):
    database = tmp_path / "lifeledger.sqlite3"
    bootstrap = bootstrap_path(database)
    previous_database = Path(f"{database}.replace-old")
    previous_bootstrap = bootstrap_path(previous_database)
    staged_database = Path(f"{database}.replace")
    staged_bootstrap = bootstrap_path(staged_database)
    marker = Path(f"{database}.replace-in-progress")

    database.write_bytes(b"new-encrypted-database")
    bootstrap.write_bytes(b"new-bootstrap")
    previous_database.write_bytes(b"old-encrypted-database")
    previous_bootstrap.write_bytes(b"old-bootstrap")
    staged_database.write_bytes(b"staged-database")
    staged_bootstrap.write_bytes(b"staged-bootstrap")
    marker.write_text("replace", encoding="ascii")

    recover_interrupted_backup_replacement(database)

    assert database.read_bytes() == b"old-encrypted-database"
    assert bootstrap.read_bytes() == b"old-bootstrap"
    assert not marker.exists()
    assert not previous_database.exists()
    assert not previous_bootstrap.exists()
    assert not staged_database.exists()
    assert not staged_bootstrap.exists()


def test_second_process_waits_for_replacement_before_startup_recovery(tmp_path):
    database = tmp_path / "lifeledger.sqlite3"
    bootstrap = bootstrap_path(database)
    staged_database = Path(f"{database}.replace")
    staged_bootstrap = bootstrap_path(staged_database)
    previous_database = Path(f"{database}.replace-old")
    previous_bootstrap = bootstrap_path(previous_database)
    marker = Path(f"{database}.replace-in-progress")
    ready = tmp_path / "child-ready"
    database.write_bytes(b"old-database")
    bootstrap.write_bytes(b"old-bootstrap")
    staged_database.write_bytes(b"new-database")
    staged_bootstrap.write_bytes(b"new-bootstrap")
    script = (
        "import sys; from pathlib import Path; "
        "from fastapi.testclient import TestClient; "
        "from lifeledger.app import create_app; "
        "Path(sys.argv[2]).write_text('ready'); "
        "TestClient(create_app(Path(sys.argv[1]), dev_api=True)).get('/api/v1/owner/status')"
    )
    child_env = os.environ.copy()
    child_env["LIFELEDGER_DATABASE"] = str(tmp_path / "child-default.sqlite3")
    process = None
    try:
        with DatabaseStateLock(database):
            marker.write_text("replace", encoding="ascii")
            process = subprocess.Popen(
                [sys.executable, "-c", script, str(database), str(ready)],
                env=child_env,
            )
            deadline = time.monotonic() + 15
            while not ready.exists() and time.monotonic() < deadline:
                assert process.poll() is None
                time.sleep(0.05)
            assert ready.exists()
            time.sleep(0.3)
            assert process.poll() is None
            assert marker.exists()
            assert staged_database.exists()
            assert staged_bootstrap.exists()

            os.replace(database, previous_database)
            os.replace(bootstrap, previous_bootstrap)
            os.replace(staged_database, database)
            os.replace(staged_bootstrap, bootstrap)
            marker.unlink()
            previous_database.unlink()
            previous_bootstrap.unlink()
        assert process.wait(timeout=15) == 0
        assert database.read_bytes() == b"new-database"
        assert bootstrap.read_bytes() == b"new-bootstrap"
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            process.wait(timeout=5)


@pytest.mark.parametrize("crash_after", [1, 2, 3, 4])
def test_interrupted_replacement_preserves_previous_database(tmp_path, crash_after):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    source, _, _, _ = create_client(source_dir)
    source_patient = source.post("/api/v1/patients", json=patient_request()).json()
    assert source.post(f"/api/v1/patients/{source_patient['id']}/documents", json={
        "patient_id": source_patient["id"], "title": "Source document",
        "content_type": "text/plain", "content_base64": b64encode(b"source blob"), "synthetic": True,
    }).status_code == 201
    backup_path = tmp_path / "backup.llbackup"
    assert source.post(
        "/api/v1/backup/file", json={"passphrase": BACKUP_PASSWORD, "path": str(backup_path)}
    ).status_code == 204
    current, database, secret, _ = create_client(tmp_path)
    patient = current.post(
        "/api/v1/patients", json=patient_request("Previous synthetic generation")
    ).json()
    document = current.post(f"/api/v1/patients/{patient['id']}/documents", json={
        "patient_id": patient["id"], "title": "Previous document",
        "content_type": "text/plain", "content_base64": b64encode(b"previous blob"), "synthetic": True,
    }).json()
    original_owner, _ = unlock_database_key(database, PASSWORD)
    script = r"""
import os
import sys
import time
from pathlib import Path
import pyotp
from fastapi.testclient import TestClient
from lifeledger.app import create_app
from lifeledger.database import bootstrap_path, unlock_database_key

database = Path(sys.argv[1])
backup = sys.argv[2]
password, passphrase, secret = sys.argv[3:6]
code = pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30)
crash_after = int(sys.argv[6])
app = create_app(database, dev_api=True)
client = TestClient(app)
client.get("/api/v1/owner/status")
owner, key = unlock_database_key(database, password)
token = app.state.sessions.issue(owner, key)
original_replace = os.replace
destinations = {
    database,
    bootstrap_path(database),
    Path(f"{database}.replace-old"),
    bootstrap_path(Path(f"{database}.replace-old")),
}
count = 0

def crash_replace(source, destination):
    global count
    result = original_replace(source, destination)
    if Path(destination) in destinations:
        count += 1
        if count == crash_after:
            os._exit(77)
    return result

os.replace = crash_replace
response = client.post(
    "/api/v1/backup/file/replace",
    headers={"Authorization": f"Bearer {token}"},
    json={"passphrase": passphrase, "path": backup, "password": password, "code": code},
)
raise SystemExit(f"Replacement did not stop at publication point: {response.status_code}")
"""
    environment = os.environ.copy()
    environment["LIFELEDGER_DATABASE"] = str(database)
    result = subprocess.run(
        [
            sys.executable, "-c", script, str(database), str(backup_path),
            PASSWORD, BACKUP_PASSWORD, secret, str(crash_after),
        ],
        env=environment,
        timeout=45,
        check=False,
    )
    assert result.returncode == 77
    assert [item["id"] for item in current.get("/api/v1/patients").json()] == [patient["id"]]
    restored_document = current.get(f"/api/v1/documents/{document['id']}")
    assert b64decode(restored_document.json()["content"][0]["attachment"]["data"]) == b"previous blob"
    restarted = TestClient(create_app(database, dev_api=True))
    assert restarted.get("/api/v1/owner/status").json()["reset_required"] is False
    assert unlock_database_key(database, PASSWORD)[0] == original_owner


def test_sprint02_methods_are_allowed_by_desktop_cors_preflight(tmp_path):
    client, _, _, _ = create_client(tmp_path)
    for method in ("PUT", "DELETE"):
        response = client.options(
            "/api/v1/coverages/coverage-1",
            headers={
                "Origin": "http://localhost:1420",
                "Access-Control-Request-Method": method,
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        assert response.status_code == 200
        assert method in response.headers["access-control-allow-methods"]


def test_backup_history_is_authorized_encrypted_and_part_of_the_snapshot(tmp_path):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    client, database, secret, _ = create_client(source_dir)
    assert client.get("/api/v1/backup/history").json() == []
    assert client.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD}).status_code == 200
    assert client.get("/api/v1/backup/history").json() == []
    path = str(tmp_path / "first.llbackup")
    assert client.post("/api/v1/backup/file", json={
        "passphrase": BACKUP_PASSWORD, "path": path,
    }).status_code == 204
    verified = client.post("/api/v1/backup/file/verify", json={
        "passphrase": BACKUP_PASSWORD, "path": path,
    }).json()
    saved = client.post("/api/v1/backup/saved", json={
        "path": path, "passphrase": BACKUP_PASSWORD, "sha256": verified["sha256"],
    })
    assert saved.status_code == 200
    assert saved.json()["path"] == path
    assert client.get("/api/v1/backup/history").json() == [saved.json()]
    with open_encrypted_database(database) as db:
        payload = db.execute("SELECT payload FROM audit WHERE event_type = 'BACKUP_SAVED'").fetchone()[0]
        assert path.encode() not in payload
    assert path.encode() not in database.read_bytes()
    assert client.post(
        "/api/v1/backup/saved", json={"path": "", "passphrase": BACKUP_PASSWORD, "sha256": "0" * 64}
    ).status_code == 400

    second_path = str(tmp_path / "second.llbackup")
    assert client.post("/api/v1/backup/file", json={
        "passphrase": BACKUP_PASSWORD, "path": second_path,
    }).status_code == 204
    second_verified = client.post("/api/v1/backup/file/verify", json={
        "passphrase": BACKUP_PASSWORD, "path": second_path,
    }).json()
    second = client.post("/api/v1/backup/saved", json={
        "path": second_path, "passphrase": BACKUP_PASSWORD, "sha256": second_verified["sha256"],
    }).json()
    assert client.get("/api/v1/backup/history").json() == [second, saved.json()]
    owner_id, _ = unlock_database_key(database, PASSWORD)
    app_module.IdentityStore(Path(f"{database}.identity"), owner_id).create(secret)
    delete_time = (int(time.time() // 30)) * 30
    deleted = client.request("DELETE", "/api/v1/backup/history", json={
        "path": path,
        "password": PASSWORD,
        "code": pyotp.TOTP(secret).at(delete_time),
    })
    assert deleted.status_code == 204
    assert client.get("/api/v1/backup/history").json() == [second]
    backup = client.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD}).json()["backup_base64"]
    third_path = str(tmp_path / "third.llbackup")

    recovered = TestClient(create_app(tmp_path / "recovered.sqlite3", dev_api=True))
    assert recovered.get("/api/v1/backup/history").status_code == 401
    assert recovered.post("/api/v1/backup/saved", json={
        "path": path, "passphrase": BACKUP_PASSWORD, "sha256": verified["sha256"]
    }).status_code == 401
    assert recovered.post("/api/v1/backup/recover", json={
        "passphrase": BACKUP_PASSWORD, "backup_base64": backup,
    }).status_code == 204
    unlocked = recovered.post("/api/v1/owner/unlock", json={
        "password": PASSWORD,
        "code": pyotp.TOTP(secret).at(delete_time + 30),
    })
    assert unlocked.status_code == 200
    recovered.headers["Authorization"] = f"Bearer {unlocked.json()['access_token']}"
    assert recovered.get("/api/v1/backup/history").json() == [second]
    assert recovered.post("/api/v1/consent/revoke").status_code == 204
    assert recovered.get("/api/v1/backup/history").status_code == 403
    assert recovered.post("/api/v1/backup/saved", json={
        "path": path, "passphrase": BACKUP_PASSWORD, "sha256": verified["sha256"]
    }).status_code == 403


def test_created_file_backup_is_verified_and_unverifiable_file_fails(tmp_path):
    client, database, _, _ = create_client(tmp_path)
    path = tmp_path / "verified.llbackup"
    assert client.post("/api/v1/backup/file", json={
        "passphrase": BACKUP_PASSWORD,
        "path": str(path),
    }).status_code == 204
    verified = client.post("/api/v1/backup/file/verify", json={
        "passphrase": BACKUP_PASSWORD,
        "path": str(path),
    })
    assert verified.status_code == 200, verified.text
    assert verified.json()["size_bytes"] == path.stat().st_size
    assert len(verified.json()["sha256"]) == 64
    path.write_bytes(b"corrupt")
    assert client.post("/api/v1/backup/file/verify", json={
        "passphrase": BACKUP_PASSWORD,
        "path": str(path),
    }).status_code == 400


def test_backup_delete_requires_reauthentication_and_removes_recorded_file(
    tmp_path
):
    client, database, secret, _ = create_client(tmp_path)
    owner_id, _ = unlock_database_key(database, PASSWORD)
    app_module.IdentityStore(Path(f"{database}.identity"), owner_id).create(secret)
    path = tmp_path / "delete-me.llbackup"
    assert client.post("/api/v1/backup/file", json={
        "passphrase": BACKUP_PASSWORD,
        "path": str(path),
    }).status_code == 204
    verification = client.post("/api/v1/backup/file/verify", json={
        "passphrase": BACKUP_PASSWORD, "path": str(path),
    }).json()
    assert client.post("/api/v1/backup/saved", json={
        "path": str(path), "passphrase": BACKUP_PASSWORD, "sha256": verification["sha256"],
    }).status_code == 200
    step = int(time.time() // 30) * 30
    denied = client.request("DELETE", "/api/v1/backup/history", json={
        "path": str(path),
        "password": PASSWORD,
        "code": "000000",
    })
    assert denied.status_code in (400, 401)
    assert path.exists()
    accepted = client.request("DELETE", "/api/v1/backup/history", json={
        "path": str(path),
        "password": PASSWORD,
        "code": pyotp.TOTP(secret).at(step),
    })
    assert accepted.status_code == 204, accepted.text
    assert not path.exists()
    assert client.get("/api/v1/backup/history").json() == []
    assert client.request("DELETE", "/api/v1/backup/history", json={
        "path": str(path),
        "password": PASSWORD,
        "code": pyotp.TOTP(secret).at(step + 30),
    }).status_code == 409


def test_backup_history_refuses_arbitrary_paths_without_verified_backup(tmp_path):
    client, database, _, _ = create_client(tmp_path)
    arbitrary = tmp_path / "important.sqlite3"
    arbitrary.write_bytes(b"not a LifeLedger backup")
    digest = hashlib.sha256(arbitrary.read_bytes()).hexdigest()
    result = client.post("/api/v1/backup/saved", json={
        "path": str(arbitrary),
        "passphrase": BACKUP_PASSWORD,
        "sha256": digest,
    })
    assert result.status_code == 400
    assert arbitrary.exists()
    assert client.post("/api/v1/backup/saved", json={
        "path": str(database),
        "passphrase": BACKUP_PASSWORD,
        "sha256": hashlib.sha256(database.read_bytes()).hexdigest(),
    }).status_code == 400
    assert database.exists()


def test_backup_catalog_lists_only_compatible_files_after_restore(tmp_path):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    source, database, secret, _ = create_client(source_dir)
    first = source_dir / "first.llbackup"
    second = source_dir / "second.llbackup"
    invalid = source_dir / "invalid.llbackup"
    for path in (first, second):
        assert source.post("/api/v1/backup/file", json={
            "passphrase": BACKUP_PASSWORD,
            "path": str(path),
        }).status_code == 204
    invalid.write_bytes(b"not-a-backup")
    recovered = TestClient(create_app(tmp_path / "recovered.sqlite3", dev_api=True))
    assert recovered.post("/api/v1/backup/file/recover", json={
        "passphrase": BACKUP_PASSWORD,
        "path": str(second),
    }).status_code == 204
    login = recovered.post("/api/v1/owner/unlock", json={
        "password": PASSWORD,
        "code": pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30),
    })
    assert login.status_code == 200, login.text
    recovered.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
    catalog = recovered.post("/api/v1/backup/file/catalog", json={
        "passphrase": BACKUP_PASSWORD,
        "paths": [str(first), str(second), str(invalid)],
    })
    assert catalog.status_code == 200, catalog.text
    assert {Path(item["path"]).name for item in catalog.json()} == {
        "first.llbackup", "second.llbackup"
    }


def test_offline_health_record_journey_and_encrypted_backup_restore(tmp_path, monkeypatch):
    client, database, totp_secret, _ = create_client(tmp_path)

    patient_response = client.post(
        "/api/v1/patients",
        json=patient_request("Synthetic Patient Marker"),
    )
    assert patient_response.status_code == 201
    patient = patient_response.json()
    patient_id = patient["id"]

    pdf = b"%PDF-1.7\nsynthetic document marker\n"
    document_response = client.post(
        f"/api/v1/patients/{patient_id}/documents",
        json={
            "patient_id": patient_id,
            "title": "Synthetic document",
            "content_type": "application/pdf",
            "content_base64": base64.b64encode(pdf).decode(),
            "synthetic": True,
        },
    )
    assert document_response.status_code == 201
    document = document_response.json()

    medication_response = client.post(
        f"/api/v1/patients/{patient_id}/medication-statements",
        json={
            "patient_id": patient_id,
            "medication_text": "Synthetic medication",
            "effective_datetime": datetime.now(timezone.utc).isoformat(),
            "synthetic": True,
        },
    )
    assert medication_response.status_code == 201
    medication = medication_response.json()

    timeline = client.get(f"/api/v1/patients/{patient_id}/timeline")
    assert timeline.status_code == 200
    assert {item["resource_type"] for item in timeline.json()} == {
        "Patient",
        "DocumentReference",
        "MedicationStatement",
    }

    backup_path = tmp_path / "snapshot.llbackup"
    backup_response = client.post(
        "/api/v1/backup/file", json={"passphrase": BACKUP_PASSWORD, "path": str(backup_path)}
    )
    assert backup_response.status_code == 204, backup_response.text
    assert b"Synthetic Patient Marker" not in backup_path.read_bytes()

    later_patient = client.post(
        "/api/v1/patients",
        json=patient_request("Must disappear after restore"),
    )
    assert later_patient.status_code == 201
    wrong_passphrase = client.post(
        "/api/v1/backup/file/restore",
        json={"passphrase": "wrong-backup-passphrase", "path": str(backup_path),
              "password": PASSWORD, "code": pyotp.TOTP(totp_secret).at((int(time.time() // 30) + 1) * 30)},
    )
    assert wrong_passphrase.status_code == 400
    assert len(client.get("/api/v1/patients").json()) == 2

    restore = client.post(
        "/api/v1/backup/file/restore",
        json={"passphrase": BACKUP_PASSWORD, "path": str(backup_path),
              "password": PASSWORD, "code": pyotp.TOTP(totp_secret).at((int(time.time() // 30) + 1) * 30)},
    )
    assert restore.status_code == 204, restore.text
    assert client.get("/api/v1/patients").status_code == 401
    real_time = time.time
    monkeypatch.setattr(time, "time", lambda: real_time() + 30)
    unlocked = client.post(
        "/api/v1/owner/unlock",
        json={
            "password": PASSWORD,
            "code": pyotp.TOTP(totp_secret).at((int(time.time() // 30) + 1) * 30),
        },
    )
    assert unlocked.status_code == 200
    client.headers["Authorization"] = f"Bearer {unlocked.json()['access_token']}"
    listed = client.get("/api/v1/patients")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [patient_id]
    assert client.get(
        f"/api/v1/patients/{patient_id}/documents"
    ).json()[0]["id"] == document["id"]
    assert b64decode(client.get(f"/api/v1/documents/{document['id']}").json()["content"][0]["attachment"]["data"]) == pdf
    assert client.get(
        f"/api/v1/patients/{patient_id}/medication-statements"
    ).json()[0]["id"] == medication["id"]
    assert database.exists()
    assert b"Synthetic Patient Marker" not in database.read_bytes()
    with open_encrypted_database(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM event_outbox").fetchone()[0] == 6
        assert connection.execute("SELECT COUNT(*) FROM audit").fetchone()[0] >= 5
    assert client.post("/api/v1/owner/lock").status_code == 204
    assert client.get("/api/v1/patients").status_code == 401


def test_file_backup_recover_and_replace_with_separate_blobs(tmp_path):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    source, source_db, source_secret, _ = create_client(source_dir)
    patient = source.post("/api/v1/patients", json=patient_request()).json()
    content = b"synthetic recovery attachment"
    document = source.post(f"/api/v1/patients/{patient['id']}/documents", json={
        "patient_id": patient["id"], "title": "Synthetic document",
        "content_type": "text/plain", "content_base64": b64encode(content), "synthetic": True,
    }).json()
    blob_dir = Path(f"{source_db}.blobs")
    blobs = list(blob_dir.glob("*.blob"))
    assert len(blobs) == 1 and content not in blobs[0].read_bytes()
    with open_encrypted_database(source_db) as db:
        row = db.execute("SELECT payload FROM document_references").fetchone()
        stored = app_module._open_resource(database_key(source_db), "document_references", document["id"], row["payload"])
        attachment = stored["content"][0]["attachment"]
        assert "data" not in attachment and attachment["url"].startswith("urn:lifeledger:blob:")
    backup = tmp_path / "backup.llbackup"
    assert source.post("/api/v1/backup/file", json={"passphrase": BACKUP_PASSWORD, "path": str(backup)}).status_code == 204
    recovered = TestClient(create_app(tmp_path / "recovered.sqlite3", dev_api=True))
    assert recovered.post("/api/v1/backup/file/recover", json={"passphrase": BACKUP_PASSWORD, "path": str(backup)}).status_code == 204
    login = recovered.post("/api/v1/owner/unlock", json={
        "password": PASSWORD,
        "code": pyotp.TOTP(source_secret).at((int(time.time() // 30) + 1) * 30),
    })
    assert login.status_code == 200
    recovered.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
    assert b64decode(recovered.get(f"/api/v1/documents/{document['id']}").json()["content"][0]["attachment"]["data"]) == content
    target_dir = tmp_path / "target"
    target_dir.mkdir()
    target, _, target_secret, _ = create_client(target_dir)
    target.post("/api/v1/patients", json=patient_request("Replaced owner"))
    assert target.post("/api/v1/backup/file/validate", json={"passphrase": BACKUP_PASSWORD, "path": str(backup)}).status_code == 204
    replaced = target.post("/api/v1/backup/file/replace", json={
        "passphrase": BACKUP_PASSWORD, "path": str(backup), "password": PASSWORD,
        "code": pyotp.TOTP(target_secret).at((int(time.time() // 30) + 1) * 30),
    })
    assert replaced.status_code == 204, replaced.text
    assert target.get("/api/v1/patients").status_code == 401
    login = target.post("/api/v1/owner/unlock", json={
        "password": PASSWORD,
        "code": pyotp.TOTP(source_secret).at((int(time.time() // 30) + 1) * 30),
    })
    assert login.status_code == 200
    target.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
    assert b64decode(target.get(f"/api/v1/documents/{document['id']}").json()["content"][0]["attachment"]["data"]) == content


def test_blob_damage_fails_backup_and_open_without_changing_database(tmp_path):
    client, database, _, _ = create_client(tmp_path)
    patient = client.post("/api/v1/patients", json=patient_request()).json()
    document = client.post(f"/api/v1/patients/{patient['id']}/documents", json={
        "patient_id": patient["id"], "title": "Synthetic",
        "content_type": "text/plain", "content_base64": b64encode(b"synthetic"), "synthetic": True,
    }).json()
    blob = next(Path(f"{database}.blobs").glob("*.blob"))
    data = bytearray(blob.read_bytes())
    data[-1] ^= 1
    blob.write_bytes(data)
    assert client.get(f"/api/v1/documents/{document['id']}").status_code == 409
    backup = tmp_path / "must-not-exist.llbackup"
    assert client.post("/api/v1/backup/file", json={"passphrase": BACKUP_PASSWORD, "path": str(backup)}).status_code == 400
    assert not backup.exists()
    assert client.get("/api/v1/patients").status_code == 200


def test_recover_backup_into_empty_database_without_owner(tmp_path):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    original, _, secret, _ = create_client(source_dir)
    patient = original.post(
        "/api/v1/patients", json=patient_request("Recovery patient")
    ).json()
    backup = original.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD}).json()["backup_base64"]
    database = tmp_path / "recovered.sqlite3"
    recovered = TestClient(create_app(database, dev_api=True))
    assert recovered.get("/api/v1/owner/status").json()["owner_exists"] is False
    wrong = recovered.post(
        "/api/v1/backup/recover",
        json={"passphrase": "wrong-backup-passphrase", "backup_base64": backup},
    )
    assert wrong.status_code == 400
    assert recovered.get("/api/v1/owner/status").json()["owner_exists"] is False
    success = recovered.post(
        "/api/v1/backup/recover",
        json={"passphrase": BACKUP_PASSWORD, "backup_base64": backup},
    )
    assert success.status_code == 204
    assert recovered.get("/api/v1/owner/status").json() == {
        "owner_exists": True, "owner_confirmed": True, "reset_required": False,
        "windows_registered": False, "credential_kind": "password",
        "additional_password_registered": False,
        "passkey_registered": False, "mfa_policy": "totp",
        "passkeys": [], "totps": [],
        "removable_passkey_ids": [], "removable_totp_ids": [],
        "schema_version": "2",
        "identity_version": "3",
        "crypto_version": "1",
        "backup_format_version": "3",
    }
    assert recovered.get("/api/v1/patients").status_code == 401
    unlock = recovered.post("/api/v1/owner/unlock", json={
        "password": PASSWORD,
        "code": pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30),
    })
    assert unlock.status_code == 200
    recovered.headers["Authorization"] = f"Bearer {unlock.json()['access_token']}"
    assert recovered.get("/api/v1/patients").json()[0]["id"] == patient["id"]


def test_additional_totp_uses_owner_display_name(tmp_path):
    client, _, _, _ = create_client(tmp_path)
    result = client.post(
        "/api/v1/owner/security/totp/options", json={}
    )
    assert result.status_code == 200, result.text
    assert "LifeLedger:Synthetic%20Owner" in result.json()["uri"]


def test_recovery_refuses_existing_owner_without_changing_data(tmp_path):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    source, _, _, _ = create_client(source_dir)
    backup = source.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD}).json()["backup_base64"]
    current, _, _, _ = create_client(tmp_path)
    patient = current.post(
        "/api/v1/patients", json=patient_request("Existing patient")
    ).json()
    response = current.post(
        "/api/v1/backup/recover",
        json={"passphrase": BACKUP_PASSWORD, "backup_base64": backup},
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "recovery_database_not_empty"
    assert current.get("/api/v1/patients").json()[0]["id"] == patient["id"]


def test_replace_other_owner_requires_fresh_factors_and_invalidates_session(tmp_path):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    source, _, source_secret, _ = create_client(source_dir)
    original_patient = source.post(
        "/api/v1/patients", json=patient_request("Original owner patient")
    ).json()
    backup = source.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD}).json()["backup_base64"]
    current, _, current_secret, used_code = create_client(tmp_path)
    current_patient = current.post(
        "/api/v1/patients", json=patient_request("Temporary patient")
    ).json()
    payload = {"passphrase": BACKUP_PASSWORD, "backup_base64": backup}
    assert current.post("/api/v1/backup/validate", json=payload).status_code == 204
    assert current.post("/api/v1/backup/validate", json={**payload, "passphrase": "wrong-backup-passphrase"}).status_code == 400
    code = pyotp.TOTP(current_secret).at((int(time.time() // 30) + 1) * 30)
    assert current.post("/api/v1/backup/replace", json={
        **payload, "password": "wrong-owner-password", "code": code,
    }).status_code == 401
    assert current.post("/api/v1/backup/replace", json={
        **payload, "password": PASSWORD, "code": used_code,
    }).status_code == 401
    assert current.get("/api/v1/patients").json()[0]["id"] == current_patient["id"]
    result = current.post("/api/v1/backup/replace", json={
        **payload, "password": PASSWORD, "code": code,
    })
    assert result.status_code == 204, result.text
    assert current.get("/api/v1/patients").status_code == 401
    unlocked = current.post("/api/v1/owner/unlock", json={
        "password": PASSWORD,
        "code": pyotp.TOTP(source_secret).at((int(time.time() // 30) + 1) * 30),
    })
    assert unlocked.status_code == 200
    current.headers["Authorization"] = f"Bearer {unlocked.json()['access_token']}"
    assert current.get("/api/v1/patients").json()[0]["id"] == original_patient["id"]


def test_failed_replacement_rolls_back_current_database(tmp_path, monkeypatch):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    source, _, _, _ = create_client(source_dir)
    backup = source.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD}).json()["backup_base64"]
    current, _, secret, _ = create_client(tmp_path)
    patient = current.post(
        "/api/v1/patients", json=patient_request("Existing patient")
    ).json()

    def fail_copy(source_db, target_db):
        raise app_module.sqlite.OperationalError("synthetic write failure")

    monkeypatch.setattr(app_module, "copy_backup_tables", fail_copy)
    response = current.post("/api/v1/backup/replace", json={
        "passphrase": BACKUP_PASSWORD,
        "backup_base64": backup,
        "password": PASSWORD,
        "code": pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30),
    })
    assert response.status_code == 500
    assert current.get("/api/v1/patients").json()[0]["id"] == patient["id"]


def test_same_owner_replacement_rejects_reuse_of_confirmation_totp(tmp_path):
    client, _, secret, _ = create_client(tmp_path)
    old_token = client.headers["Authorization"].split()[1]
    already_resolved = client.app.state.sessions.resolve(old_token)
    backup = client.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD}).json()["backup_base64"]
    step = (int(time.time() // 30) + 1) * 30
    code = pyotp.TOTP(secret).at(step)
    assert client.post("/api/v1/backup/replace", json={
        "passphrase": BACKUP_PASSWORD, "backup_base64": backup,
        "password": PASSWORD, "code": code,
    }).status_code == 204
    assert client.post("/api/v1/owner/unlock", json={"password": PASSWORD, "code": code}).status_code == 401
    database = tmp_path / "lifeledger.sqlite3"
    with transaction(database, database_key(database)) as db:
        with pytest.raises(HTTPException) as error:
            app_module._authorize(db, already_resolved, "Patient", "read")
        assert error.value.status_code == 401


@pytest.mark.parametrize("file_backup", [False, True])
@pytest.mark.parametrize("operation", ["restore", "replace"])
def test_restore_and_replacement_check_identity_store_replay_state(tmp_path, file_backup, operation):
    client, database, secret, _ = create_client(tmp_path)
    owner_id, _ = unlock_database_key(database, PASSWORD)
    identity = app_module.IdentityStore(Path(f"{database}.identity"), owner_id)
    identity.create(secret)
    patient = client.post("/api/v1/patients", json=patient_request()).json()
    if file_backup:
        path = tmp_path / "snapshot.llbackup"
        assert client.post("/api/v1/backup/file", json={
            "passphrase": BACKUP_PASSWORD, "path": str(path),
        }).status_code == 204
        url = f"/api/v1/backup/file/{operation}"
        backup = {"path": str(path)}
    else:
        response = client.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD})
        assert response.status_code == 200
        url = f"/api/v1/backup/{operation}"
        backup = {"backup_base64": response.json()["backup_base64"]}
    step_time = (int(time.time() // 30) + 1) * 30
    code = pyotp.TOTP(secret).at(step_time)
    assert identity.verify_and_consume(code)
    response = client.post(url, json={
        **backup, "passphrase": BACKUP_PASSWORD, "password": PASSWORD, "code": code,
    })
    assert response.status_code == 401, response.text
    assert client.get("/api/v1/patients").json()[0]["id"] == patient["id"]
    response = client.post(url, json={
        **backup, "passphrase": BACKUP_PASSWORD, "password": PASSWORD,
    })
    assert response.status_code == 400
    assert client.get("/api/v1/patients").json()[0]["id"] == patient["id"]


@pytest.mark.parametrize("file_backup", [False, True])
@pytest.mark.parametrize("operation", ["restore", "replace"])
def test_passkey_policy_cannot_be_bypassed_by_totp_for_restore(tmp_path, file_backup, operation):
    client, database, secret, _ = create_client(tmp_path)
    owner_id, _ = unlock_database_key(database, PASSWORD)
    identity = app_module.IdentityStore(Path(f"{database}.identity"), owner_id)
    identity.create(secret)
    key = ec.generate_private_key(ec.SECP256R1())
    challenge = os.urandom(32)
    credential = verify_registration(
        registration(key, challenge), challenge=challenge, rp_id=RP_ID, origin=ORIGIN,
    )
    identity.install_passkey(credential, "passkey_totp")
    patient = client.post("/api/v1/patients", json=patient_request()).json()
    if file_backup:
        path = tmp_path / "snapshot.llbackup"
        assert client.post("/api/v1/backup/file", json={
            "passphrase": BACKUP_PASSWORD, "path": str(path),
        }).status_code == 204
        url, backup = f"/api/v1/backup/file/{operation}", {"path": str(path)}
    else:
        response = client.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD})
        assert response.status_code == 200
        url, backup = f"/api/v1/backup/{operation}", {"backup_base64": response.json()["backup_base64"]}
    response = client.post(url, json={
        **backup, "passphrase": BACKUP_PASSWORD, "password": PASSWORD,
        "code": pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30),
    })
    assert response.status_code == 503
    assert client.get("/api/v1/patients").json()[0]["id"] == patient["id"]


@pytest.mark.parametrize("file_backup", [False, True])
@pytest.mark.parametrize("policy", ["passkey", "passkey_totp"])
def test_backup_recovers_portable_passkey_identity(tmp_path, file_backup, policy):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    source, database, secret, _ = create_client(source_dir)
    owner_id, data_key = unlock_database_key(database, PASSWORD)
    identity = app_module.IdentityStore(Path(f"{database}.identity"), owner_id)
    identity.create(secret)
    key = ec.generate_private_key(ec.SECP256R1())
    challenge = os.urandom(32)
    identity.install_passkey(
        verify_registration(registration(key, challenge), challenge=challenge, rp_id=RP_ID, origin=ORIGIN),
        policy,
    )
    if file_backup:
        backup_path = tmp_path / "snapshot.llbackup"
        assert source.post("/api/v1/backup/file", json={
            "passphrase": BACKUP_PASSWORD, "path": str(backup_path),
        }).status_code == 204
        url, payload = "/api/v1/backup/file/recover", {"path": str(backup_path)}
    else:
        result = source.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD})
        assert result.status_code == 200
        url, payload = "/api/v1/backup/recover", {"backup_base64": result.json()["backup_base64"]}
    destination = tmp_path / "recovered.sqlite3"
    recovered = TestClient(create_app(destination, dev_api=True))
    result = recovered.post(url, json={"passphrase": BACKUP_PASSWORD, **payload})
    assert result.status_code == 204, result.text
    restored = app_module.IdentityStore(Path(f"{destination}.identity"), owner_id)
    assert restored.passkey_info() == (policy, b"credential")
    with pytest.raises(app_module.IdentityStoreError):
        restored.verify_and_consume(pyotp.TOTP(secret).now())
    with transaction(destination, data_key) as db:
        assert db.execute(
            "SELECT value FROM metadata WHERE key = ?", (app_module.BACKUP_IDENTITY_STATE_KEY,)
        ).fetchone() is None
    Path(f"{destination}.identity").unlink()
    result = recovered.post("/api/v1/owner/unlock", json={
        "password": PASSWORD,
        "code": pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30),
    })
    assert result.status_code == 503
    assert result.json()["detail"] == "passkey_authentication_required"


def test_interrupted_recovery_rolls_back_published_identity(tmp_path):
    database = tmp_path / "recovered.sqlite3"
    identity = Path(f"{database}.identity")
    database.write_bytes(b"partial database")
    identity.write_bytes(b"partial identity")
    Path(f"{database}.recovery-in-progress").write_text("recover-identity", encoding="ascii")
    recover_interrupted_backup_replacement(database)
    assert not database.exists()
    assert not identity.exists()


@pytest.mark.parametrize("file_backup", [False, True])
def test_recovery_rolls_back_identity_when_database_publication_fails(tmp_path, monkeypatch, file_backup):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    source, source_database, secret, _ = create_client(source_dir)
    owner_id, _ = unlock_database_key(source_database, PASSWORD)
    app_module.IdentityStore(Path(f"{source_database}.identity"), owner_id).create(secret)
    if file_backup:
        backup = tmp_path / "snapshot.llbackup"
        assert source.post("/api/v1/backup/file", json={
            "passphrase": BACKUP_PASSWORD, "path": str(backup),
        }).status_code == 204
        url, payload = "/api/v1/backup/file/recover", {"path": str(backup)}
    else:
        result = source.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD})
        url, payload = "/api/v1/backup/recover", {"backup_base64": result.json()["backup_base64"]}
    database = tmp_path / "recovered.sqlite3"
    recovered = TestClient(create_app(database, dev_api=True))
    original_replace = app_module.os.replace

    def fail_database_publication(src, dst):
        if Path(src) == Path(f"{database}.recovery") and Path(dst) == database:
            raise OSError("synthetic database publication failure")
        return original_replace(src, dst)

    monkeypatch.setattr(app_module.os, "replace", fail_database_publication)
    result = recovered.post(url, json={"passphrase": BACKUP_PASSWORD, **payload})
    assert result.status_code == 400
    assert not database.exists()
    assert not Path(f"{database}.identity").exists()
    assert not Path(f"{database}.recovery.identity").exists()
    assert not Path(f"{database}.recovery-in-progress").exists()


@pytest.mark.parametrize("file_backup", [False, True])
def test_recovery_refuses_to_overwrite_an_existing_identity(tmp_path, file_backup):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    source, _, _, _ = create_client(source_dir)
    if file_backup:
        backup = tmp_path / "snapshot.llbackup"
        assert source.post("/api/v1/backup/file", json={
            "passphrase": BACKUP_PASSWORD, "path": str(backup),
        }).status_code == 204
        url, payload = "/api/v1/backup/file/recover", {"path": str(backup)}
    else:
        result = source.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD})
        url, payload = "/api/v1/backup/recover", {"backup_base64": result.json()["backup_base64"]}
    database = tmp_path / "recovered.sqlite3"
    identity = Path(f"{database}.identity")
    identity.write_bytes(b"existing identity")
    recovered = TestClient(create_app(database, dev_api=True))
    result = recovered.post(url, json={"passphrase": BACKUP_PASSWORD, **payload})
    assert result.status_code == 409
    assert identity.read_bytes() == b"existing identity"
    assert not database.exists()


@pytest.mark.parametrize("file_backup", [False, True])
def test_replace_rejects_backup_with_a_different_mfa_policy(tmp_path, file_backup):
    client, database, secret, _ = create_client(tmp_path)
    owner_id, _ = unlock_database_key(database, PASSWORD)
    identity = app_module.IdentityStore(Path(f"{database}.identity"), owner_id)
    identity.create(secret)
    if file_backup:
        backup = tmp_path / "snapshot.llbackup"
        assert client.post("/api/v1/backup/file", json={
            "passphrase": BACKUP_PASSWORD, "path": str(backup),
        }).status_code == 204
        url, payload = "/api/v1/backup/file/replace", {"path": str(backup)}
    else:
        result = client.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD})
        url, payload = "/api/v1/backup/replace", {"backup_base64": result.json()["backup_base64"]}
    key = ec.generate_private_key(ec.SECP256R1())
    challenge = os.urandom(32)
    identity.install_passkey(
        verify_registration(registration(key, challenge), challenge=challenge, rp_id=RP_ID, origin=ORIGIN),
        "passkey",
    )
    result = client.post(url, json={
        **payload, "passphrase": BACKUP_PASSWORD, "password": PASSWORD,
        "code": pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30),
    })
    assert result.status_code == 400
    assert identity.passkey_info() == ("passkey", b"credential")


@pytest.mark.parametrize("file_backup", [False, True])
def test_missing_passkey_identity_cannot_back_up_or_restore_via_totp(tmp_path, file_backup):
    client, database, secret, _ = create_client(tmp_path)
    if file_backup:
        backup = tmp_path / "snapshot.llbackup"
        assert client.post("/api/v1/backup/file", json={
            "passphrase": BACKUP_PASSWORD, "path": str(backup),
        }).status_code == 204
        url, payload = "/api/v1/backup/file/restore", {"path": str(backup)}
        backup_url, backup_payload = "/api/v1/backup/file", {"path": str(tmp_path / "new.llbackup")}
    else:
        result = client.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD})
        url, payload = "/api/v1/backup/restore", {"backup_base64": result.json()["backup_base64"]}
        backup_url, backup_payload = "/api/v1/backup", {}
    with transaction(database, database_key(database)) as db:
        db.execute(
            "INSERT INTO metadata(key, value) VALUES (?, ?)",
            (app_module.IDENTITY_POLICY_KEY, "passkey"),
        )
    result = client.post(url, json={
        **payload, "passphrase": BACKUP_PASSWORD, "password": PASSWORD,
        "code": pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30),
    })
    assert result.status_code == 400
    result = client.post(backup_url, json={"passphrase": BACKUP_PASSWORD, **backup_payload})
    assert result.status_code in (400, 503)


@pytest.mark.parametrize("file_backup", [False, True])
def test_replacing_different_owner_with_identity_store_fails_before_changes(tmp_path, file_backup):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    source, _, _, _ = create_client(source_dir)
    target, database, secret, _ = create_client(tmp_path)
    owner_id, _ = unlock_database_key(database, PASSWORD)
    identity = app_module.IdentityStore(Path(f"{database}.identity"), owner_id)
    identity.create(secret)
    patient = target.post("/api/v1/patients", json=patient_request()).json()
    if file_backup:
        path = tmp_path / "snapshot.llbackup"
        assert source.post("/api/v1/backup/file", json={
            "passphrase": BACKUP_PASSWORD, "path": str(path),
        }).status_code == 204
        url, backup = "/api/v1/backup/file/replace", {"path": str(path)}
    else:
        response = source.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD})
        url, backup = "/api/v1/backup/replace", {"backup_base64": response.json()["backup_base64"]}
    result = target.post(url, json={
        **backup, "passphrase": BACKUP_PASSWORD, "password": PASSWORD,
        "code": pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30),
    })
    assert result.status_code == 409
    assert result.json()["detail"] == "identity_restore_not_supported"
    assert target.get("/api/v1/patients").json()[0]["id"] == patient["id"]
    assert identity.totp_seed() == secret


def test_replacement_refuses_revoked_consent(tmp_path):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    source, _, _, _ = create_client(source_dir)
    backup = source.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD}).json()["backup_base64"]
    current, _, secret, _ = create_client(tmp_path)
    assert current.post("/api/v1/consent/revoke").status_code == 204
    response = current.post("/api/v1/backup/replace", json={
        "passphrase": BACKUP_PASSWORD, "backup_base64": backup, "password": PASSWORD,
        "code": pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30),
    })
    assert response.status_code == 403
    assert current.get("/api/v1/owner/status").json()["owner_exists"] is True


def test_concurrent_replacements_cannot_both_use_the_same_session(tmp_path):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    source, _, _, _ = create_client(source_dir)
    backup = source.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD}).json()["backup_base64"]
    current, _, secret, _ = create_client(tmp_path)
    payload = {
        "passphrase": BACKUP_PASSWORD, "backup_base64": backup, "password": PASSWORD,
        "code": pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30),
    }
    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(
            lambda _: current.post("/api/v1/backup/replace", json=payload).status_code,
            range(2),
        ))
    assert sorted(responses) == [204, 401]


def test_resume_setup_cannot_overwrite_replaced_owner_bootstrap(tmp_path, monkeypatch):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    source, _, source_secret, _ = create_client(source_dir)
    backup = source.post(
        "/api/v1/backup", json={"passphrase": BACKUP_PASSWORD}
    ).json()["backup_base64"]
    current, database, current_secret, _ = create_client(tmp_path)
    original_write = app_module.write_bootstrap
    before_write = threading.Event()
    continue_write = threading.Event()

    def blocked_write(path, **kwargs):
        if Path(path) == database and kwargs["owner_confirmed"]:
            before_write.set()
            if not continue_write.wait(15):
                raise TimeoutError("The test did not release bootstrap publication")
        return original_write(path, **kwargs)

    monkeypatch.setattr(app_module, "write_bootstrap", blocked_write)
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            resume = executor.submit(
                current.post, "/api/v1/owner/setup/resume", json={"password": PASSWORD}
            )
            assert before_write.wait(15)
            replace = executor.submit(current.post, "/api/v1/backup/replace", json={
                "passphrase": BACKUP_PASSWORD,
                "backup_base64": backup,
                "password": PASSWORD,
                "code": pyotp.TOTP(current_secret).at((int(time.time() // 30) + 1) * 30),
            })
            try:
                time.sleep(0.3)
                assert not replace.done()
            finally:
                continue_write.set()
            assert resume.result().status_code == 200
            assert replace.result().status_code == 204
        unlock = current.post("/api/v1/owner/unlock", json={
            "password": PASSWORD,
            "code": pyotp.TOTP(source_secret).at((int(time.time() // 30) + 1) * 30),
        })
        assert unlock.status_code == 200, unlock.text
    finally:
        continue_write.set()


def test_recovery_rejects_authenticated_invalid_schema_without_partial_data(tmp_path):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    source, _, _, _ = create_client(source_dir)
    backup = source.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD}).json()["backup_base64"]
    raw, data_key = decrypt_backup(
        BackupRestore(passphrase=BACKUP_PASSWORD, backup_base64=backup)
    )
    corrupted_database = tmp_path / "mutated.sqlite3"
    corrupted_database.write_bytes(raw)
    db = connect_encrypted(corrupted_database, data_key)
    try:
        db.execute("ALTER TABLE patients ADD COLUMN unexpected TEXT")
        db.commit()
        raw = corrupted_database.read_bytes()
    finally:
        db.close()
    envelope = json.loads(b64decode(backup))
    envelope["ciphertext"] = b64encode(
        AESGCM(derive_backup_object_key(data_key)).encrypt(
            b64decode(envelope["cipher"]["nonce"]),
            raw,
            app_module._backup_payload_aad(envelope["backup_id"], 1),
        )
    )
    invalid = b64encode(json.dumps(envelope).encode())
    target = tmp_path / "empty.sqlite3"
    client = TestClient(create_app(target, dev_api=True))
    response = client.post("/api/v1/backup/recover", json={
        "passphrase": BACKUP_PASSWORD, "backup_base64": invalid,
    })
    assert response.status_code == 400
    assert client.get("/api/v1/owner/status").json()["owner_exists"] is False
    assert not target.exists()


def test_resumed_totp_setup_returns_matching_authenticator_uri(tmp_path):
    client = TestClient(create_app(tmp_path / "setup.sqlite3", dev_api=True))
    setup = client.post("/api/v1/owner/setup", json={
        "display_name": "Synthetic Owner", "password": PASSWORD,
    }).json()
    resumed = client.post("/api/v1/owner/setup/resume", json={"password": PASSWORD}).json()
    for data in (setup, resumed):
        totp = pyotp.parse_uri(data["totp_uri"])
        assert totp.secret == setup["totp_secret"]
        assert totp.issuer == "LifeLedger"


def test_recovery_and_setup_cannot_both_create_an_owner(tmp_path):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    source, _, _, _ = create_client(source_dir)
    backup = source.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD}).json()["backup_base64"]
    client = TestClient(create_app(tmp_path / "race.sqlite3", dev_api=True))
    client.get("/api/v1/owner/status")
    with ThreadPoolExecutor(max_workers=2) as executor:
        recovery = executor.submit(client.post, "/api/v1/backup/recover", json={
            "passphrase": BACKUP_PASSWORD, "backup_base64": backup,
        })
        setup = executor.submit(client.post, "/api/v1/owner/setup", json={
            "display_name": "Temporary Owner", "password": PASSWORD,
        })
        outcomes = (recovery.result().status_code, setup.result().status_code)
    assert outcomes in ((204, 409), (409, 201))
    with open_encrypted_database(tmp_path / "race.sqlite3") as db:
        assert db.execute("SELECT COUNT(*) FROM identity_owner").fetchone()[0] == 1

def test_wrong_mfa_consent_revocation_and_document_validation_fail_closed(tmp_path):
    client, _, _, _ = create_client(tmp_path)
    invalid_unlock = client.post(
        "/api/v1/owner/unlock",
        json={"password": PASSWORD, "code": "000000"},
    )
    assert invalid_unlock.status_code == 401

    patient = client.post(
        "/api/v1/patients",
        json=patient_request("Another synthetic patient"),
    ).json()
    bad_document = client.post(
        f"/api/v1/patients/{patient['id']}/documents",
        json={
            "patient_id": patient["id"],
            "title": "Mismatched PDF",
            "content_type": "application/pdf",
            "content_base64": base64.b64encode(b"not a PDF").decode(),
            "synthetic": True,
        },
    )
    assert bad_document.status_code == 400

    assert client.post("/api/v1/consent/revoke").status_code == 204
    denied = client.get("/api/v1/patients")
    assert denied.status_code == 403
    denied_backup = client.post(
        "/api/v1/backup", json={"passphrase": BACKUP_PASSWORD}
    )
    assert denied_backup.status_code == 403


def test_authorization_denial_rolls_back_work_and_persists_audit(tmp_path, monkeypatch):
    client, database, _, _ = create_client(tmp_path)
    assert client.post("/api/v1/consent/revoke").status_code == 204
    authorize = app_module._authorize

    def authorize_after_write(connection, session, resource_type, operation):
        connection.execute("INSERT INTO metadata(key, value) VALUES ('partial_write_probe', 'x')")
        authorize(connection, session, resource_type, operation)

    monkeypatch.setattr(app_module, "_authorize", authorize_after_write)
    response = client.post("/api/v1/patients", json=patient_request())
    assert response.status_code == 403
    assert response.json()["detail"] == "consent_or_capability_denied"
    with open_encrypted_database(database) as db:
        assert db.execute("SELECT COUNT(*) FROM metadata WHERE key = 'partial_write_probe'").fetchone()[0] == 0
        rows = db.execute("SELECT event_id, payload FROM audit WHERE event_type = 'ACCESS_DENIED'").fetchall()
        assert len(rows) == 1
        audit = app_module._open(database_key(database), "audit", rows[0]["event_id"], rows[0]["payload"])
        assert audit["result"] == "denied"
        assert (audit["resource_type"], audit["operation"]) == ("Patient", "write")


def test_setup_cannot_create_a_second_owner_and_bad_backup_is_rejected(tmp_path):
    client, _, _, setup_code = create_client(tmp_path)
    second_setup = client.post(
        "/api/v1/owner/setup",
        json={"display_name": "Another owner", "password": PASSWORD},
    )
    assert second_setup.status_code == 409
    replayed_code = client.post(
        "/api/v1/owner/unlock",
        json={"password": PASSWORD, "code": setup_code},
    )
    assert replayed_code.status_code == 401
    bad_restore = client.post(
        "/api/v1/backup/restore",
        json={
            "passphrase": BACKUP_PASSWORD,
            "backup_base64": base64.b64encode(b"not a backup").decode(),
            "password": PASSWORD,
            "code": "000000",
        },
    )
    assert bad_restore.status_code == 400


def test_recovery_only_owner_must_confirm_recovery_secret_before_backup(tmp_path):
    client = TestClient(create_app(tmp_path / "lifeledger.sqlite3", dev_api=True))
    setup = client.post(
        "/api/v1/owner/setup/windows",
        json={"display_name": "Recovery-only Owner"},
    )
    recovery = setup.json()["recovery_secret"]
    secret = setup.json()["totp_secret"]
    session = client.post(
        "/api/v1/owner/setup/confirm",
        json={"password": recovery, "code": pyotp.TOTP(secret).now()},
    )
    headers = {"Authorization": f"Bearer {session.json()['access_token']}"}
    denied = client.post(
        "/api/v1/backup",
        headers=headers,
        json={"passphrase": BACKUP_PASSWORD},
    )
    assert denied.status_code == 409
    assert denied.json()["detail"] == "recovery_secret_confirmation_required"
    accepted = client.post(
        "/api/v1/backup",
        headers=headers,
        json={
            "passphrase": BACKUP_PASSWORD,
            "recovery_secret_confirmed": True,
        },
    )
    assert accepted.status_code == 200


def test_packaged_api_requires_the_private_host_channel(tmp_path):
    protected = TestClient(
        create_app(tmp_path / "protected.sqlite3", ipc_secret=b"x" * 32)
    )
    assert protected.get("/api/v1/health").status_code == 403
    assert protected.get(
        "/api/v1/health", headers={"X-LifeLedger-IPC": "wrong"}
    ).status_code == 403
    assert protected.post("/api/v1/backup/recover", json={
        "passphrase": BACKUP_PASSWORD, "backup_base64": "x" * 64,
    }).status_code == 403
    authorized = protected.get(
        "/api/v1/health",
        headers={"X-LifeLedger-IPC": (b"x" * 32).hex()},
    )
    assert authorized.status_code == 200
    assert authorized.json()["pid"] > 0

    locked_down = TestClient(create_app())
    assert locked_down.get("/api/v1/health").status_code == 503


@pytest.mark.parametrize("packaged", [False, True], ids=["python", "packaged"])
@pytest.mark.skipif(os.name != "nt", reason="The protected Identity Store requires Windows DPAPI")
def test_sidecar_uses_pinned_tls_before_accepting_http(tmp_path, packaged):
    executable = os.environ.get("LIFELEDGER_TEST_SIDECAR")
    if packaged and not executable:
        pytest.skip("Set LIFELEDGER_TEST_SIDECAR to test the packaged sidecar")
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    now = datetime.now(timezone.utc)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before((now - timedelta(minutes=1)).replace(tzinfo=None))
        .not_valid_after((now + timedelta(days=365)).replace(tzinfo=None))
        .add_extension(
            x509.SubjectAlternativeName(
                [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
            ),
            critical=False,
        )
        .sign(private_key, hashes.SHA256())
    )
    certificate_pem = certificate.public_bytes(serialization.Encoding.PEM).decode()
    private_key_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    secret_hex = os.urandom(32).hex()
    bootstrap = json.dumps(
        {
            "ipc_secret": secret_hex,
            "certificate_pem": certificate_pem,
            "private_key_pem": private_key_pem,
        }
    ).encode()
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    repository = Path(__file__).resolve().parents[2]
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(repository / "backend")
    environment["LIFELEDGER_DATABASE"] = str(tmp_path / "sidecar.sqlite3")
    if packaged:
        runtime = environment.pop("LIFELEDGER_SQLCIPHER_CRYPTO_DLL", None)
        environment.pop("LIFELEDGER_SQLCIPHER_CLI", None)
        if runtime:
            runtime_directory = os.path.normcase(os.path.abspath(os.path.dirname(runtime)))
            environment["PATH"] = os.pathsep.join(
                item for item in environment.get("PATH", "").split(os.pathsep)
                if os.path.normcase(os.path.abspath(item)) != runtime_directory
            )
    command = [executable] if packaged else [sys.executable, "-m", "lifeledger.app"]
    process = subprocess.Popen(
        [*command, "--port", str(port), "--ipc-stdin"],
        cwd=repository,
        env=environment,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    assert process.stdin is not None
    process.stdin.write(bootstrap + b"\n")
    process.stdin.close()
    endpoint = f"https://127.0.0.1:{port}/api/v1/health"
    trusted_context = ssl.create_default_context(cadata=certificate_pem)
    untrusted_context = ssl.create_default_context()
    try:
        for _ in range(300 if packaged else 50):
            if process.poll() is not None:
                pytest.fail(f"Sidecar exited early with code {process.returncode}")
            try:
                urlopen(endpoint, context=untrusted_context, timeout=0.2)
            except URLError as error:
                if isinstance(error.reason, ssl.SSLCertVerificationError):
                    break
                time.sleep(0.1)
        else:
            pytest.fail("Sidecar did not reject an untrusted TLS client")

        request = Request(endpoint, headers={"X-LifeLedger-IPC": "wrong"})
        with pytest.raises(URLError):
            urlopen(request, context=trusted_context, timeout=2)
        request = Request(
            endpoint,
            headers={"X-LifeLedger-IPC": secret_hex},
        )
        with urlopen(request, context=trusted_context, timeout=2) as response:
            assert response.status == 200
            assert json.loads(response.read())["pid"] == process.pid

        def call_api(path, payload=None, token=None):
            headers = {"X-LifeLedger-IPC": secret_hex}
            if token:
                headers["Authorization"] = f"Bearer {token}"
            data = None
            if payload is not None:
                headers["Content-Type"] = "application/json"
                data = json.dumps(payload).encode()
            request = Request(
                f"https://127.0.0.1:{port}/api/v1{path}",
                data=data,
                headers=headers,
            )
            with urlopen(request, context=trusted_context, timeout=30) as response:
                content = response.read()
                return json.loads(content) if content else None

        setup = call_api("/owner/setup", {
            "display_name": "Synthetic Owner",
            "password": PASSWORD,
        })
        totp = pyotp.TOTP(setup["totp_secret"])
        session = call_api("/owner/setup/confirm", {
            "password": PASSWORD,
            "code": totp.now(),
        })
        token = session["access_token"]
        patient = call_api("/patients", patient_request("Synthetic Cipher Marker"), token)
        document_content = b"%PDF-1.7\nSynthetic encrypted document marker\n"
        document = call_api(f"/patients/{patient['id']}/documents", {
            "patient_id": patient["id"],
            "title": "Synthetic Cipher Document",
            "content_type": "application/pdf",
            "content_base64": b64encode(document_content),
            "synthetic": True,
        }, token)
        backup_path = tmp_path / "sidecar.llbackup"
        call_api("/backup/file", {"passphrase": BACKUP_PASSWORD, "path": str(backup_path)}, token)
        call_api("/patients", patient_request("After backup"), token)
        call_api("/backup/file/restore", {
            "passphrase": BACKUP_PASSWORD,
            "path": str(backup_path),
            "password": PASSWORD,
            "code": totp.at((int(time.time() // 30) + 1) * 30),
        }, token)
        time.sleep(30 - time.time() % 30 + 0.1)
        unlocked = call_api("/owner/unlock", {
            "password": PASSWORD,
            "code": totp.at((int(time.time() // 30) + 1) * 30),
        })
        token = unlocked["access_token"]
        patients = call_api("/patients", token=token)
        assert [item["id"] for item in patients] == [patient["id"]]
        documents = call_api(f"/patients/{patient['id']}/documents", token=token)
        assert documents[0]["id"] == document["id"]
        restored_document = call_api(f"/documents/{document['id']}", token=token)
        assert b64decode(restored_document["content"][0]["attachment"]["data"]) == document_content
        database_bytes = Path(environment["LIFELEDGER_DATABASE"]).read_bytes()
        assert not database_bytes.startswith(b"SQLite format 3\x00")
        assert b"Synthetic Cipher Marker" not in database_bytes
        assert document_content not in database_bytes
        assert document_content not in backup_path.read_bytes()
    finally:
        process.terminate()
        process.wait(timeout=5)


def test_ipc_bootstrap_rejects_missing_or_malformed_tls_material():
    certificate_pem = "-----BEGIN CERTIFICATE-----\nsynthetic\n"
    private_key_pem = "-----BEGIN PRIVATE KEY-----\nsynthetic\n"
    secret_hex = (b"x" * 32).hex()
    assert parse_ipc_bootstrap(
        json.dumps(
            {
                "ipc_secret": secret_hex,
                "certificate_pem": certificate_pem,
                "private_key_pem": private_key_pem,
            }
        ).encode()
    ) == (b"x" * 32, certificate_pem, private_key_pem)
    with pytest.raises(RuntimeError):
        parse_ipc_bootstrap(b'{"ipc_secret":"00"}')


def test_checked_in_openapi_contract_matches_fastapi():
    repository = Path(__file__).resolve().parents[2]
    saved_contract = json.loads(
        (repository / "docs/implementation/openapi.json").read_text(
            encoding="utf-8"
        )
    )
    generated_contract = create_app().openapi()
    assert saved_contract == generated_contract
    assert saved_contract["openapi"] == "3.1.0"
    assert "/api/v1/backup/restore" in saved_contract["paths"]
    assert "HTTPBearer" in saved_contract["components"]["securitySchemes"]


def test_unhandled_internal_errors_are_json_responses(tmp_path):
    app = create_app(tmp_path / "lifeledger.sqlite3", dev_api=True)

    @app.get("/api/v1/internal-error-probe")
    def internal_error_probe():
        raise RuntimeError("sensitive internal detail")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/v1/internal-error-probe")
    assert response.status_code == 500
    assert response.json()["detail"] == "internal_server_error"
    assert response.json()["correlation_id"]
    assert "sensitive internal detail" not in response.text


def test_session_touch_uses_inactivity_timeout_without_refresh_token(tmp_path):
    client, _, _, _ = create_client(tmp_path)
    token = client.headers["Authorization"].removeprefix("Bearer ")
    before = client.get("/api/v1/owner/session/status").json()
    touched = client.post(
        "/api/v1/owner/session/touch",
        json={"inactivity_minutes": 30},
    )
    assert touched.status_code == 200, touched.text
    assert touched.json()["expires_in"] >= 1790
    assert before["expires_at"]
    invalid = client.post(
        "/api/v1/owner/session/touch",
        json={"inactivity_minutes": 31},
    )
    assert invalid.status_code in {400, 422}
    assert token


def test_expired_session_is_rejected_and_removed_from_protected_routes(tmp_path):
    database = tmp_path / "lifeledger.sqlite3"
    app = create_app(database, dev_api=True)
    token = app.state.sessions.issue("synthetic-owner", b"synthetic-key")
    session = app.state.sessions._sessions[token]
    session.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)

    with TestClient(app) as client:
        client.headers["Authorization"] = f"Bearer {token}"
        status_response = client.get("/api/v1/owner/session/status")
        protected_response = client.post("/api/v1/system/sqlcipher-test")

    assert status_response.status_code == 401
    assert status_response.json()["detail"] == "session_expired"
    assert protected_response.status_code == 401
    assert token not in app.state.sessions._sessions


def test_windows_first_setup_uses_recovery_secret_as_wrapper(tmp_path):
    client = TestClient(create_app(tmp_path / "lifeledger.sqlite3", dev_api=True))
    setup = client.post("/api/v1/owner/setup/windows", json={"display_name": "Synthetic Owner"})
    assert setup.status_code == 201, setup.text
    body = setup.json()
    secret = body["recovery_secret"]
    assert len(secret.replace("-", "")) >= 26
    assert client.post("/api/v1/owner/setup/windows", json={"display_name": "x"}).status_code == 409
    confirmation = client.post(
        "/api/v1/owner/setup/confirm",
        json={"password": secret, "code": pyotp.TOTP(body["totp_secret"]).now()},
    )
    assert confirmation.status_code == 200, confirmation.text
    assert client.post("/api/v1/owner/lock", headers={
        "Authorization": f"Bearer {confirmation.json()['access_token']}"
    }).status_code == 204
