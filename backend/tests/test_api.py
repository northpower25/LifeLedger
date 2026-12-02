import base64
import ipaddress
import json
import os
import socket
import ssl
import sqlite3
import subprocess
import sys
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
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.x509.oid import NameOID
from fastapi.testclient import TestClient
from fastapi import HTTPException

from lifeledger.app import BACKUP_AAD, BackupRestore, create_app, decrypt_backup, parse_ipc_bootstrap
from lifeledger.crypto import b64decode, b64encode, derive_key
from lifeledger.database import transaction
import lifeledger.app as app_module


PASSWORD = "synthetic-owner-password-1"
BACKUP_PASSWORD = "synthetic-backup-password-1"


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
    client.headers["Authorization"] = (
        f"Bearer {confirmation.json()['access_token']}"
    )
    return client, database, secret, confirmation_code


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
    with sqlite3.connect(database) as db:
        assert db.execute(
            "SELECT COUNT(*) FROM event_outbox WHERE event_type = 'fhir.deleted.v1'"
        ).fetchone()[0] == 1


def test_coverage_crud_export_and_soft_delete(tmp_path):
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
        json={"passphrase": BACKUP_PASSWORD, "backup_base64": backup},
    ).status_code == 204
    unlocked = client.post("/api/v1/owner/unlock", json={
        "password": PASSWORD,
        "code": pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30),
    })
    assert unlocked.status_code == 200
    client.headers["Authorization"] = f"Bearer {unlocked.json()['access_token']}"
    assert client.get(f"/api/v1/coverages/{coverage_id}").json()["status"] == "cancelled"
    assert client.get(f"/api/v1/patients/{patient['id']}/coverage-dates").json() == dates_before_backup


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
        connect(database)
    with sqlite3.connect(database) as db:
        assert db.execute(
            "SELECT value FROM metadata WHERE key = 'schema_version'"
        ).fetchone()[0] == "1"
        assert db.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'coverages'"
        ).fetchone() is None

    fresh = connect(tmp_path / "fresh.sqlite3")
    try:
        assert fresh.execute(
            "SELECT value FROM metadata WHERE key = 'schema_version'"
        ).fetchone()["value"] == "2"
        assert fresh.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'coverages'"
        ).fetchone() is not None
    finally:
        fresh.close()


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
    path = r"C:\SyntheticPrivatePath\first.llbackup"
    saved = client.post("/api/v1/backup/saved", json={"path": path})
    assert saved.status_code == 200
    assert saved.json()["path"] == path
    assert client.get("/api/v1/backup/history").json() == [saved.json()]
    with sqlite3.connect(database) as db:
        payload = db.execute("SELECT payload FROM audit WHERE event_type = 'BACKUP_SAVED'").fetchone()[0]
        assert path.encode() not in payload
    assert path.encode() not in database.read_bytes()
    assert client.post("/api/v1/backup/saved", json={"path": ""}).status_code == 400

    second = client.post("/api/v1/backup/saved", json={"path": "second.llbackup"}).json()
    assert client.get("/api/v1/backup/history").json() == [second, saved.json()]
    backup = client.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD}).json()["backup_base64"]
    client.post("/api/v1/backup/saved", json={"path": "third.llbackup"})

    recovered = TestClient(create_app(tmp_path / "recovered.sqlite3", dev_api=True))
    assert recovered.get("/api/v1/backup/history").status_code == 401
    assert recovered.post("/api/v1/backup/saved", json={"path": path}).status_code == 401
    assert recovered.post("/api/v1/backup/recover", json={
        "passphrase": BACKUP_PASSWORD, "backup_base64": backup,
    }).status_code == 204
    unlocked = recovered.post("/api/v1/owner/unlock", json={
        "password": PASSWORD,
        "code": pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30),
    })
    assert unlocked.status_code == 200
    recovered.headers["Authorization"] = f"Bearer {unlocked.json()['access_token']}"
    assert recovered.get("/api/v1/backup/history").json() == [second, saved.json()]
    assert recovered.post("/api/v1/consent/revoke").status_code == 204
    assert recovered.get("/api/v1/backup/history").status_code == 403
    assert recovered.post("/api/v1/backup/saved", json={"path": path}).status_code == 403


def test_offline_health_record_journey_and_encrypted_backup_restore(tmp_path):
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

    backup_response = client.post(
        "/api/v1/backup", json={"passphrase": BACKUP_PASSWORD}
    )
    assert backup_response.status_code == 200
    backup = backup_response.json()["backup_base64"]
    assert b"Synthetic Patient Marker" not in base64.b64decode(backup)

    later_patient = client.post(
        "/api/v1/patients",
        json=patient_request("Must disappear after restore"),
    )
    assert later_patient.status_code == 201
    wrong_passphrase = client.post(
        "/api/v1/backup/restore",
        json={"passphrase": "wrong-backup-passphrase", "backup_base64": backup},
    )
    assert wrong_passphrase.status_code == 400
    assert len(client.get("/api/v1/patients").json()) == 2

    restore = client.post(
        "/api/v1/backup/restore",
        json={"passphrase": BACKUP_PASSWORD, "backup_base64": backup},
    )
    assert restore.status_code == 204, restore.text
    assert client.get("/api/v1/patients").status_code == 401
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
    assert client.get(
        f"/api/v1/patients/{patient_id}/medication-statements"
    ).json()[0]["id"] == medication["id"]
    assert database.exists()
    assert b"Synthetic Patient Marker" not in database.read_bytes()
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM event_outbox").fetchone()[0] == 6
        assert connection.execute("SELECT COUNT(*) FROM audit").fetchone()[0] >= 5
    assert client.post("/api/v1/owner/lock").status_code == 204
    assert client.get("/api/v1/patients").status_code == 401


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
        "owner_exists": True, "owner_confirmed": True,
    }
    assert recovered.get("/api/v1/patients").status_code == 401
    unlock = recovered.post("/api/v1/owner/unlock", json={
        "password": PASSWORD,
        "code": pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30),
    })
    assert unlock.status_code == 200
    recovered.headers["Authorization"] = f"Bearer {unlock.json()['access_token']}"
    assert recovered.get("/api/v1/patients").json()[0]["id"] == patient["id"]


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
        raise sqlite3.OperationalError("synthetic write failure")

    monkeypatch.setattr(app_module, "copy_backup_tables", fail_copy)
    response = current.post("/api/v1/backup/replace", json={
        "passphrase": BACKUP_PASSWORD,
        "backup_base64": backup,
        "password": PASSWORD,
        "code": pyotp.TOTP(secret).at((int(time.time() // 30) + 1) * 30),
    })
    assert response.status_code == 400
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
    with transaction(tmp_path / "lifeledger.sqlite3") as db:
        with pytest.raises(HTTPException) as error:
            app_module._authorize(db, already_resolved, "Patient", "read")
        assert error.value.status_code == 401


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

def test_recovery_rejects_authenticated_invalid_schema_without_partial_data(tmp_path):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    source, _, _, _ = create_client(source_dir)
    backup = source.post("/api/v1/backup", json={"passphrase": BACKUP_PASSWORD}).json()["backup_base64"]
    raw = decrypt_backup(BackupRestore(passphrase=BACKUP_PASSWORD, backup_base64=backup))
    with sqlite3.connect(":memory:") as db:
        db.deserialize(raw)
        db.execute("ALTER TABLE patients ADD COLUMN unexpected TEXT")
        raw = db.serialize()
    envelope = json.loads(b64decode(backup))
    key = derive_key(BACKUP_PASSWORD, b64decode(envelope["kdf"]["salt"]))
    envelope["ciphertext"] = b64encode(AESGCM(key).encrypt(
        b64decode(envelope["cipher"]["nonce"]), raw, BACKUP_AAD,
    ))
    invalid = b64encode(json.dumps(envelope).encode())
    target = tmp_path / "empty.sqlite3"
    client = TestClient(create_app(target, dev_api=True))
    response = client.post("/api/v1/backup/recover", json={
        "passphrase": BACKUP_PASSWORD, "backup_base64": invalid,
    })
    assert response.status_code == 400
    assert client.get("/api/v1/owner/status").json()["owner_exists"] is False
    with sqlite3.connect(target) as db:
        assert db.execute("SELECT COUNT(*) FROM patients").fetchone()[0] == 0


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
    with sqlite3.connect(tmp_path / "race.sqlite3") as db:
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
        },
    )
    assert bad_restore.status_code == 400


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
