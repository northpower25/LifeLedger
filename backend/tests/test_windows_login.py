import os
import uuid

import pyotp
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi.testclient import TestClient

import lifeledger.identity_store as identity_module
import lifeledger.windows_key_wrapper as wrapper_module
from lifeledger.app import create_app
from lifeledger.database import connect, unlock_database_key, verify_integrity
from lifeledger.hello_challenge import HelloChallenges
from lifeledger.identity_store import IdentityStore
from lifeledger.windows_key_wrapper import create_windows_dek_envelope
from lifeledger.windows_login import WindowsAuthenticationError, WindowsLogin


@pytest.fixture
def configured_login(tmp_path, monkeypatch):
    protection_key = AESGCM.generate_key(bit_length=256)

    def transform(value, entropy, *, protect):
        if protect:
            nonce = os.urandom(12)
            return nonce + AESGCM(protection_key).encrypt(nonce, value, entropy)
        return AESGCM(protection_key).decrypt(value[:12], value[12:], entropy)

    monkeypatch.setattr(identity_module, "_transform", transform)
    monkeypatch.setattr(wrapper_module, "_transform", transform)
    owner, credential = str(uuid.uuid4()), str(uuid.uuid4())
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = private.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    secret, dek = pyotp.random_base32(), os.urandom(32)
    identity = IdentityStore(tmp_path / "identity", owner)
    identity.create(secret)
    protected_key, wrapped_dek = create_windows_dek_envelope(dek, owner, credential)
    identity.install_windows_binding(
        credential, public, "rsa-pkcs1-sha256", protected_key, wrapped_dek
    )
    return WindowsLogin(identity, HelloChallenges()), private, secret, dek


def _sign(private, challenge):
    return private.sign(challenge, padding.PKCS1v15(), hashes.SHA256())


def test_windows_login_requires_hello_totp_and_wrapped_dek(configured_login):
    login, private, secret, dek = configured_login
    now = 1_800_000_000
    code = pyotp.TOTP(secret).at(now)
    _, challenge = login.challenge()
    issued = []

    def issue(owner, data_key):
        issued.append((owner, data_key))
        return "session"

    assert login.authenticate(challenge, _sign(private, challenge), code, issue, now=now) == "session"
    assert issued == [(login.identity.owner_id, dek)]
    with pytest.raises(WindowsAuthenticationError):
        login.authenticate(challenge, _sign(private, challenge), code, issue, now=now)
    _, next_challenge = login.challenge()
    with pytest.raises(WindowsAuthenticationError):
        login.authenticate(next_challenge, _sign(private, next_challenge), code, issue, now=now)
    assert len(issued) == 1


def test_wrong_hello_or_totp_never_issue_session(configured_login):
    login, private, secret, _ = configured_login
    now = 1_800_000_000
    issued = []
    _, challenge = login.challenge()
    with pytest.raises(WindowsAuthenticationError):
        login.authenticate(challenge, bytes(256), pyotp.TOTP(secret).at(now), issued.append, now=now)
    _, challenge = login.challenge()
    code = pyotp.TOTP(secret).at(now)
    wrong_code = "000000" if code != "000000" else "000001"
    with pytest.raises(WindowsAuthenticationError):
        login.authenticate(challenge, _sign(private, challenge), wrong_code, issued.append, now=now)
    assert not issued


def test_windows_login_fails_closed_when_replay_state_cannot_be_saved(
    configured_login, monkeypatch
):
    login, private, secret, _ = configured_login
    now = 1_800_000_000
    _, challenge = login.challenge()
    issued = []

    def fail_write(record):
        raise OSError("identity state write failed")

    monkeypatch.setattr(login.identity, "_write", fail_write)
    with pytest.raises(OSError, match="identity state write failed"):
        login.authenticate(
            challenge, _sign(private, challenge), pyotp.TOTP(secret).at(now),
            lambda owner, key: issued.append((owner, key)), now=now,
        )
    assert not issued


def test_windows_binding_creation_is_atomic(tmp_path, monkeypatch):
    key = AESGCM.generate_key(bit_length=256)

    def transform(value, entropy, *, protect):
        if protect:
            nonce = os.urandom(12)
            return nonce + AESGCM(key).encrypt(nonce, value, entropy)
        return AESGCM(key).decrypt(value[:12], value[12:], entropy)

    monkeypatch.setattr(identity_module, "_transform", transform)
    monkeypatch.setattr(wrapper_module, "_transform", transform)
    owner, credential = str(uuid.uuid4()), str(uuid.uuid4())
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = private.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    dek = os.urandom(32)
    protected, envelope = create_windows_dek_envelope(dek, owner, credential)
    identity = IdentityStore(tmp_path / "identity", owner)
    identity.create(pyotp.random_base32(), windows={
        "credential_id": credential, "public_key": public,
        "algorithm": "rsa-pkcs1-sha256", "protected_key": protected,
        "wrapped_dek": envelope,
    })
    assert identity.windows_binding()["credential_id"] == credential
    with pytest.raises(FileExistsError):
        identity.install_windows_binding(
            credential, public, "rsa-pkcs1-sha256", protected, envelope
        )


def test_internal_windows_login_can_access_same_owner_data_and_logout(
    tmp_path, monkeypatch
):
    protection_key = AESGCM.generate_key(bit_length=256)

    def transform(value, entropy, *, protect):
        if protect:
            nonce = os.urandom(12)
            return nonce + AESGCM(protection_key).encrypt(nonce, value, entropy)
        return AESGCM(protection_key).decrypt(value[:12], value[12:], entropy)

    monkeypatch.setattr(identity_module, "_transform", transform)
    monkeypatch.setattr(wrapper_module, "_transform", transform)
    database = tmp_path / "lifeledger.sqlite3"
    password = "synthetic-owner-password-1"
    app = create_app(database, dev_api=True)
    with TestClient(app) as client:
        setup = client.post("/api/v1/owner/setup", json={
            "display_name": "Synthetic Owner", "password": password,
        }).json()
        secret, owner = setup["totp_secret"], setup["owner_id"]
        now = 1_800_000_000
        confirmation = client.post("/api/v1/owner/setup/confirm", json={
            "password": password, "code": pyotp.TOTP(secret).now(),
        })
        assert confirmation.status_code == 200
        original_token = confirmation.json()["access_token"]
        patient = client.post("/api/v1/patients", headers={
            "Authorization": f"Bearer {original_token}",
        }, json={
            "current_name": "Synthetic patient", "previous_names": [],
            "birth_date": "1985-03-10", "gender": "unknown", "telecom": [],
            "addresses": [], "synthetic": True,
        })
        assert patient.status_code == 201
        assert client.post("/api/v1/owner/lock", headers={
            "Authorization": f"Bearer {original_token}",
        }).status_code == 204
        _, dek = unlock_database_key(database, password)
        credential = str(uuid.uuid4())
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public = private.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        identity = IdentityStore(tmp_path / "identity", owner)
        identity.create(secret)
        protected, envelope = create_windows_dek_envelope(dek, owner, credential)
        identity.install_windows_binding(
            credential, public, "rsa-pkcs1-sha256", protected, envelope
        )
        login = WindowsLogin(identity, HelloChallenges())
        _, challenge = login.challenge()

        def issue_session(owner_id, key):
            db = connect(database, key)
            try:
                verify_integrity(db)
                assert db.execute("SELECT owner_id FROM identity_owner").fetchone()[0] == owner_id
            finally:
                db.close()
            return app.state.sessions.issue(owner_id, key)

        token = login.authenticate(
            challenge, _sign(private, challenge), pyotp.TOTP(secret).at(now),
            issue_session, now=now,
        )
        headers = {"Authorization": f"Bearer {token}"}
        patients = client.get("/api/v1/patients", headers=headers)
        assert patients.status_code == 200
        assert patients.json()[0]["id"] == patient.json()["id"]
        assert client.post("/api/v1/owner/lock", headers=headers).status_code == 204
        assert client.get("/api/v1/patients", headers=headers).status_code == 401
