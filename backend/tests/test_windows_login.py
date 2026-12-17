import os
import uuid
import base64

import pyotp
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi.testclient import TestClient

import lifeledger.app as app_module
import lifeledger.identity_store as identity_module
import lifeledger.totp as totp_module
import lifeledger.windows_key_wrapper as wrapper_module
from lifeledger.app import create_app
from lifeledger.database import connect, unlock_database_key, verify_integrity
from lifeledger.hello_challenge import HelloChallenges
from lifeledger.identity_store import IdentityStore
from lifeledger.windows_key_wrapper import create_windows_dek_envelope
from lifeledger.windows_login import WindowsAuthenticationError, WindowsLogin
from lifeledger.passkey_verification import PasskeyCeremonies, verify_registration
from test_passkey_verification import ORIGIN, RP_ID, assertion, registration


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


def test_windows_login_uses_selected_totp_after_initial_is_removed(configured_login):
    login, private, original_secret, dek = configured_login
    now = 1_800_000_000
    first_id = login.identity.totps()[0]["id"]
    replacement_secret = pyotp.random_base32()
    second_id = login.identity.add_totp(
        replacement_secret, "Replacement authenticator"
    )
    login.identity.remove_totp(first_id)
    _, challenge = login.challenge()
    issued = []
    result = login.authenticate(
        challenge,
        _sign(private, challenge),
        pyotp.TOTP(replacement_secret).at(now),
        lambda owner, data_key: issued.append((owner, data_key)) or "session",
        now=now,
        totp_credential_id=second_id,
    )
    assert result == "session"
    assert issued == [(login.identity.owner_id, dek)]
    assert login.identity.totps()[0]["id"] == second_id


def test_windows_login_requires_passkey_when_selected(configured_login):
    login, private, secret, dek = configured_login
    key = ec.generate_private_key(ec.SECP256R1())
    registration_challenge = os.urandom(32)
    login.identity.install_passkey(
        verify_registration(
            registration(key, registration_challenge),
            challenge=registration_challenge,
            rp_id=RP_ID,
            origin=ORIGIN,
        ),
        "passkey",
    )
    ceremonies = PasskeyCeremonies(rp_id=RP_ID, origin=ORIGIN)
    _, hello_challenge = login.challenge()
    passkey_challenge = ceremonies.issue(
        login.identity.owner_id, "login", b"credential"
    )
    issued = []
    result = login.authenticate(
        hello_challenge,
        _sign(private, hello_challenge),
        None,
        lambda owner, key: issued.append((owner, key)) or "session",
        passkey_response=assertion(key, passkey_challenge, counter=1),
        passkey_challenge=passkey_challenge,
        passkey_ceremonies=ceremonies,
    )
    assert result == "session"
    assert issued == [(login.identity.owner_id, dek)]


def test_windows_login_passkey_or_totp_accepts_totp_alone(configured_login):
    login, private, secret, dek = configured_login
    key = ec.generate_private_key(ec.SECP256R1())
    registration_challenge = os.urandom(32)
    login.identity.install_passkey(
        verify_registration(
            registration(key, registration_challenge),
            challenge=registration_challenge,
            rp_id=RP_ID,
            origin=ORIGIN,
        ),
        "passkey_totp_any",
    )
    now = 1_800_000_000
    _, challenge = login.challenge()
    issued = []
    result = login.authenticate(
        challenge,
        _sign(private, challenge),
        pyotp.TOTP(secret).at(now),
        lambda owner, value: issued.append((owner, value)) or "session",
        now=now,
    )
    assert result == "session"
    assert issued == [(login.identity.owner_id, dek)]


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


@pytest.mark.parametrize("windows_first", [False, True])
def test_windows_api_registration_login_and_logout_end_to_end(
    tmp_path, monkeypatch, windows_first
):
    protection_key = AESGCM.generate_key(bit_length=256)

    def transform(value, entropy, *, protect):
        if protect:
            nonce = os.urandom(12)
            return nonce + AESGCM(protection_key).encrypt(nonce, value, entropy)
        return AESGCM(protection_key).decrypt(value[:12], value[12:], entropy)

    monkeypatch.setattr(identity_module, "_transform", transform)
    monkeypatch.setattr(wrapper_module, "_transform", transform)
    fixed_now = 1_800_000_000
    verify_totp = lambda secret, code, last_step, *, now=None: totp_module.totp_step(
        secret, code, last_step, now=fixed_now
    )
    monkeypatch.setattr(app_module, "_totp_step", verify_totp)
    monkeypatch.setattr(identity_module, "totp_step", verify_totp)

    database = tmp_path / "lifeledger.sqlite3"
    password = "synthetic-owner-password-1"
    app = create_app(database, dev_api=True)
    with TestClient(app) as client:
        setup_response = client.post(
            "/api/v1/owner/setup/windows" if windows_first else "/api/v1/owner/setup",
            json={"display_name": "Synthetic Owner"} if windows_first else {
                "display_name": "Synthetic Owner", "password": password,
            },
        )
        assert setup_response.status_code == 201
        setup = setup_response.json()
        if windows_first:
            password = setup["recovery_secret"]
        expected_kind = "recovery" if windows_first else "password"
        assert client.get("/api/v1/owner/status").json()["credential_kind"] == expected_kind
        secret = setup["totp_secret"]
        session = client.post("/api/v1/owner/setup/confirm", json={
            "password": password,
            "code": pyotp.TOTP(secret).at(fixed_now - 30),
        })
        assert session.status_code == 200
        assert client.get("/api/v1/owner/status").json()["credential_kind"] == expected_kind
        token = session.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        patient = client.post("/api/v1/patients", headers=headers, json={
            "current_name": "Synthetic patient", "previous_names": [],
            "birth_date": "1985-03-10", "gender": "unknown", "telecom": [],
            "addresses": [], "synthetic": True,
        })
        assert patient.status_code == 201

        credential_id = str(uuid.uuid4())
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public = private.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        encode = lambda value: base64.b64encode(value).decode("ascii")
        registration_challenge = client.post(
            "/api/v1/owner/windows/register/challenge",
            headers=headers,
            json={
                "credential_id": credential_id,
                "public_key": encode(public),
            },
        )
        assert registration_challenge.status_code == 200
        challenge = base64.b64decode(registration_challenge.json()["challenge"])
        registered = client.post("/api/v1/owner/windows/register", headers=headers, json={
            "credential_id": credential_id,
            "public_key": encode(public),
            "challenge": encode(challenge),
            "signature": encode(_sign(private, challenge)),
            "code": pyotp.TOTP(secret).at(fixed_now),
        })
        assert registered.status_code == 200
        assert registered.json()["security_warning"] is None
        promoted = client.post(
            "/api/v1/owner/security/reauth/challenge",
            headers=headers,
            json={},
        )
        assert promoted.status_code == 200
        assert promoted.json()["windows_credential_id"] == credential_id
        assert promoted.json()["windows_challenge"]
        assert client.get("/api/v1/owner/status").json()["windows_registered"] is True
        assert client.post("/api/v1/owner/lock", headers=headers).status_code == 204
        assert client.get("/api/v1/owner/status").json()["windows_registered"] is True

        replayed_password_login = client.post("/api/v1/owner/unlock", json={
            "password": password,
            "code": pyotp.TOTP(secret).at(fixed_now),
        })
        assert replayed_password_login.status_code == 401

        def reject_health_store_access(*_args, **_kwargs):
            raise AssertionError("health database opened before TOTP verification")

        with monkeypatch.context() as patch:
            patch.setattr(
                app_module, "encrypted_transaction", reject_health_store_access
            )
            invalid_totp_login = client.post("/api/v1/owner/unlock", json={
                "password": password,
                "code": "000000",
            })
        assert invalid_totp_login.status_code == 401

        login_challenge = client.post("/api/v1/owner/windows/login/challenge")
        assert login_challenge.status_code == 200
        challenge = base64.b64decode(login_challenge.json()["challenge"])
        windows_session = client.post("/api/v1/owner/windows/login", json={
            "challenge": encode(challenge),
            "signature": encode(_sign(private, challenge)),
            "code": pyotp.TOTP(secret).at(fixed_now + 30),
        })
        assert windows_session.status_code == 200
        windows_headers = {
            "Authorization": f"Bearer {windows_session.json()['access_token']}",
        }
        protected_data = client.get("/api/v1/patients", headers=windows_headers)
        assert protected_data.status_code == 200
        assert protected_data.json()[0]["id"] == patient.json()["id"]
        backup = client.post("/api/v1/backup", headers=windows_headers, json={
            "passphrase": "synthetic-backup-passphrase-1",
            "recovery_secret_confirmed": True,
        })
        assert backup.status_code == 200
        payload = {
            "passphrase": "synthetic-backup-passphrase-1",
            "backup_base64": backup.json()["backup_base64"],
            "code": pyotp.TOTP(secret).at(fixed_now + 30),
        }
        assert client.post("/api/v1/backup/restore", headers=windows_headers, json={
            **payload, "password": password,
        }).status_code == 400
        restore_challenge = client.post("/api/v1/backup/windows/challenge", headers=windows_headers)
        assert restore_challenge.status_code == 200
        challenge = base64.b64decode(restore_challenge.json()["challenge"])
        proof = {"challenge": encode(challenge), "signature": encode(_sign(private, challenge))}
        assert client.post("/api/v1/backup/restore", headers=windows_headers, json={
            **payload, **proof,
        }).status_code == 401
        assert client.post("/api/v1/backup/restore", headers=windows_headers, json={
            **payload, **proof, "code": pyotp.TOTP(secret).at(fixed_now + 60),
        }).status_code == 401
        fixed_now += 30
        restore_challenge = client.post("/api/v1/backup/windows/challenge", headers=windows_headers)
        challenge = base64.b64decode(restore_challenge.json()["challenge"])
        result = client.post("/api/v1/backup/restore", headers=windows_headers, json={
            **payload, "code": pyotp.TOTP(secret).at(fixed_now + 30),
            "challenge": encode(challenge), "signature": encode(_sign(private, challenge)),
        })
        assert result.status_code == 204, result.text
        assert client.get("/api/v1/patients", headers=windows_headers).status_code == 401
    with TestClient(create_app(database, dev_api=True)) as restarted:
        restarted_status = restarted.get("/api/v1/owner/status")
        assert restarted_status.status_code == 200
        assert restarted_status.json()["windows_registered"] is True
        assert restarted_status.json()["credential_kind"] == expected_kind


def test_add_password_preserves_windows_and_recovery_and_backup(tmp_path, monkeypatch):
    protection_key = AESGCM.generate_key(bit_length=256)

    def transform(value, entropy, *, protect):
        if protect:
            nonce = os.urandom(12)
            return nonce + AESGCM(protection_key).encrypt(nonce, value, entropy)
        return AESGCM(protection_key).decrypt(value[:12], value[12:], entropy)

    monkeypatch.setattr(identity_module, "_transform", transform)
    monkeypatch.setattr(wrapper_module, "_transform", transform)
    clock = [1_800_000_000]
    verify_totp = lambda secret, code, last_step, *, now=None: totp_module.totp_step(
        secret, code, last_step, now=clock[0]
    )
    monkeypatch.setattr(app_module, "_totp_step", verify_totp)
    monkeypatch.setattr(identity_module, "totp_step", verify_totp)
    database = tmp_path / "source.sqlite3"
    client = TestClient(create_app(database, dev_api=True))
    setup = client.post("/api/v1/owner/setup/windows", json={"display_name": "Test"}).json()
    recovery, seed = setup["recovery_secret"], setup["totp_secret"]
    code = lambda: pyotp.TOTP(seed).at(clock[0])
    confirmed = client.post("/api/v1/owner/setup/confirm", json={"password": recovery, "code": code()})
    assert confirmed.status_code == 200
    headers = {"Authorization": f"Bearer {confirmed.json()['access_token']}"}
    patient = client.post("/api/v1/patients", headers=headers, json={
        "current_name": "Synthetic", "previous_names": [], "birth_date": "1985-03-10",
        "gender": "unknown", "telecom": [], "addresses": [], "synthetic": True,
    }).json()
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = private.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    encode = lambda value: base64.b64encode(value).decode("ascii")
    credential = {"credential_id": str(uuid.uuid4()), "public_key": encode(public)}
    challenge = client.post("/api/v1/owner/windows/register/challenge", headers=headers, json=credential).json()["challenge"]
    clock[0] += 30
    registration = client.post("/api/v1/owner/windows/register", headers=headers, json={
        **credential, "challenge": challenge,
        "signature": encode(_sign(private, base64.b64decode(challenge))), "code": code(),
    })
    assert registration.status_code == 200
    new_password = "Synthetic-Password-42!"
    challenge = client.post("/api/v1/owner/password/challenge", headers=headers).json()["challenge"]
    payload = {
        "password": new_password, "challenge": challenge,
        "signature": encode(_sign(private, base64.b64decode(challenge))), "code": code(),
    }
    assert client.post("/api/v1/owner/password", json=payload).status_code == 401
    assert client.post("/api/v1/owner/password", headers=headers, json={**payload, "password": "12345678901112"}).status_code == 400
    assert client.post("/api/v1/owner/password", headers=headers, json=payload).status_code == 401
    assert client.get("/api/v1/owner/status").json()["additional_password_registered"] is False
    challenge = client.post("/api/v1/owner/password/challenge", headers=headers).json()["challenge"]
    clock[0] += 30
    payload.update(challenge=challenge, signature=encode(_sign(private, b"wrong challenge")), code=code())
    assert client.post("/api/v1/owner/password", headers=headers, json=payload).status_code == 401
    assert client.get("/api/v1/owner/status").json()["additional_password_registered"] is False
    challenge = client.post("/api/v1/owner/password/challenge", headers=headers).json()["challenge"]
    payload.update(challenge=challenge, signature=encode(_sign(private, base64.b64decode(challenge))), code=code())
    with monkeypatch.context() as patch:
        def fail_write(*args, **kwargs):
            raise OSError("simulated write failure")
        patch.setattr(app_module, "write_bootstrap", fail_write)
        assert client.post("/api/v1/owner/password", headers=headers, json=payload).status_code == 503
    assert client.get("/api/v1/owner/status").json()["additional_password_registered"] is False
    assert unlock_database_key(database, new_password) is None
    assert unlock_database_key(database, recovery) is not None
    challenge = client.post("/api/v1/owner/password/challenge", headers=headers).json()["challenge"]
    clock[0] += 30
    payload.update(challenge=challenge, signature=encode(_sign(private, base64.b64decode(challenge))), code=code())
    added = client.post("/api/v1/owner/password", headers=headers, json=payload)
    assert added.status_code == 200, added.text
    assert client.get("/api/v1/owner/status").json()["additional_password_registered"] is True
    assert client.post("/api/v1/owner/password", headers=headers, json=payload).status_code == 401
    backup_password = "Synthetic-backup-42!"
    backup = client.post("/api/v1/backup", headers=headers, json={"passphrase": backup_password})
    assert backup.status_code == 200
    file_path = tmp_path / "backup.llbackup"
    file_backup = client.post("/api/v1/backup/file", headers=headers, json={"passphrase": backup_password, "path": str(file_path)})
    assert file_backup.status_code == 204, file_backup.text
    assert client.post("/api/v1/owner/lock", headers=headers).status_code == 204
    clock[0] += 30
    local = client.post("/api/v1/owner/unlock", json={"password": new_password, "code": code()})
    assert local.status_code == 200, local.text
    local_headers = {"Authorization": f"Bearer {local.json()['access_token']}"}
    assert client.get("/api/v1/patients", headers=local_headers).json()[0]["id"] == patient["id"]
    assert client.post("/api/v1/owner/lock", headers=local_headers).status_code == 204
    clock[0] += 30
    recovered_login = client.post("/api/v1/owner/unlock", json={"password": recovery, "code": code()})
    assert recovered_login.status_code == 200
    client.post("/api/v1/owner/lock", headers={"Authorization": f"Bearer {recovered_login.json()['access_token']}"})
    restarted = TestClient(create_app(database, dev_api=True))
    clock[0] += 30
    wrong = restarted.post("/api/v1/owner/unlock", json={"password": "Wrong-password-42!", "code": code()})
    assert wrong.status_code == 401
    login_challenge = restarted.post("/api/v1/owner/windows/login/challenge").json()["challenge"]
    hello = restarted.post("/api/v1/owner/windows/login", json={
        "challenge": login_challenge,
        "signature": encode(_sign(private, base64.b64decode(login_challenge))),
        "code": code(),
    })
    assert hello.status_code == 200, hello.text
    assert restarted.get("/api/v1/patients", headers={
        "Authorization": f"Bearer {hello.json()['access_token']}"
    }).json()[0]["id"] == patient["id"]

    for mode in ("inline", "file"):
        restored = TestClient(create_app(tmp_path / f"restored-{mode}.sqlite3", dev_api=True))
        if mode == "inline":
            result = restored.post("/api/v1/backup/recover", json={
                "passphrase": backup_password, "backup_base64": backup.json()["backup_base64"],
            })
        else:
            result = restored.post("/api/v1/backup/file/recover", json={
                "passphrase": backup_password, "path": str(file_path),
            })
        assert result.status_code == 204, result.text
        restored_status = restored.get("/api/v1/owner/status").json()
        assert restored_status["additional_password_registered"] is True
        assert restored_status["windows_registered"] is True
        assert restored_status["credential_kind"] == "recovery"
        clock[0] += 30
        login = restored.post("/api/v1/owner/unlock", json={"password": new_password, "code": code()})
        assert login.status_code == 200, login.text
        restored_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        assert restored.get("/api/v1/patients", headers=restored_headers).json()[0]["id"] == patient["id"]
        restored.post("/api/v1/owner/lock", headers=restored_headers)
        clock[0] += 30
        recovery_login = restored.post(
            "/api/v1/owner/unlock",
            json={"password": recovery, "code": code()},
        )
        assert recovery_login.status_code == 200, recovery_login.text
        restored.post(
            "/api/v1/owner/lock",
            headers={"Authorization": f"Bearer {recovery_login.json()['access_token']}"},
        )
        clock[0] += 30
        restored_challenge = restored.post(
            "/api/v1/owner/windows/login/challenge"
        ).json()["challenge"]
        windows_login = restored.post("/api/v1/owner/windows/login", json={
            "challenge": restored_challenge,
            "signature": encode(_sign(private, base64.b64decode(restored_challenge))),
            "code": code(),
        })
        assert windows_login.status_code == 200, windows_login.text
