import os
import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pyotp
import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import lifeledger.identity_store as module
import lifeledger.windows_key_wrapper as wrapper_module
from lifeledger.identity_store import IdentityStore, IdentityStoreError
from lifeledger.passkey_verification import PasskeyCeremonies, verify_registration
from lifeledger.windows_key_wrapper import WindowsKeyWrapperError
from lifeledger.windows_key_wrapper import create_windows_dek_envelope
from test_passkey_verification import ORIGIN, RP_ID, assertion, registration


@pytest.fixture
def local_protection(monkeypatch):
    key = AESGCM.generate_key(bit_length=256)

    def transform(value, entropy, *, protect):
        if protect:
            nonce = os.urandom(12)
            return nonce + AESGCM(key).encrypt(nonce, value, entropy)
        return AESGCM(key).decrypt(value[:12], value[12:], entropy)

    monkeypatch.setattr(module, "_transform", transform)
    monkeypatch.setattr(wrapper_module, "_transform", transform)


def test_totp_state_is_independent_and_replay_protected(tmp_path, local_protection):
    path = tmp_path / "identity"
    owner = str(uuid.uuid4())
    secret = pyotp.random_base32()
    store = IdentityStore(path, owner)
    store.create(secret)
    now = 1_800_000_000
    code = pyotp.TOTP(secret).at(now)

    assert secret.encode() not in path.read_bytes()
    assert store.verify_and_consume("0000000", now=now) is False
    assert store.verify_and_consume(code, now=now) is True
    assert IdentityStore(path, owner).verify_and_consume(code, now=now) is False
    assert IdentityStore(path, owner).verify_and_consume(
        pyotp.TOTP(secret).at(now + 30), now=now + 30
    ) is True
    with pytest.raises(FileExistsError):
        store.create(secret)
    with pytest.raises(InvalidTag):
        IdentityStore(path, str(uuid.uuid4())).verify_and_consume(code, now=now)


def test_concurrent_totp_consumption_and_write_failure(tmp_path, local_protection, monkeypatch):
    path = tmp_path / "identity"
    owner = str(uuid.uuid4())
    store = IdentityStore(path, owner)
    other_store = IdentityStore(path, owner)
    secret = pyotp.random_base32()
    store.create(secret)
    now = 1_800_000_000
    code = pyotp.TOTP(secret).at(now)

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(
            lambda instance: instance.verify_and_consume(code, now=now),
            (store, other_store),
        ))
    assert sorted(results) == [False, True]

    next_code = pyotp.TOTP(secret).at(now + 30)
    original = module.os.replace

    def fail_replace(source, destination):
        raise OSError("synthetic write failure")

    monkeypatch.setattr(module.os, "replace", fail_replace)
    with pytest.raises(OSError, match="synthetic write failure"):
        store.verify_and_consume(next_code, now=now + 30)
    monkeypatch.setattr(module.os, "replace", original)
    assert store.verify_and_consume(next_code, now=now + 30)
    assert not list(tmp_path.glob("identity.*.tmp"))


@pytest.mark.skipif(os.name != "nt", reason="Requires Windows DPAPI")
def test_identity_state_uses_windows_user_protection(tmp_path):
    secret = pyotp.random_base32()
    owner = str(uuid.uuid4())
    path = tmp_path / "identity"
    store = IdentityStore(path, owner)
    store.create(secret)
    assert secret.encode() not in path.read_bytes()
    now = 1_800_000_000
    assert store.verify_and_consume(pyotp.TOTP(secret).at(now), now=now)
    tampered = bytearray(path.read_bytes())
    tampered[-1] ^= 1
    path.write_bytes(tampered)
    with pytest.raises(WindowsKeyWrapperError):
        store.verify_and_consume(pyotp.TOTP(secret).at(now + 30), now=now + 30)


@pytest.mark.parametrize("policy", ["passkey", "passkey_totp_any", "passkey_totp"])
def test_passkey_policy_is_persisted_and_totp_cannot_bypass_it(tmp_path, local_protection, policy):
    store = IdentityStore(tmp_path / "identity", str(uuid.uuid4()))
    secret = pyotp.random_base32()
    store.create(secret)
    key = ec.generate_private_key(ec.SECP256R1())
    challenge = os.urandom(32)
    credential = verify_registration(registration(key, challenge), challenge=challenge, rp_id=RP_ID, origin=ORIGIN)
    store.install_passkey(credential, policy)
    assert store.passkey_info() == (policy, b"credential")
    ceremonies = PasskeyCeremonies(rp_id=RP_ID, origin=ORIGIN)
    now = 1_800_000_000
    code = pyotp.TOTP(secret).at(now)
    with pytest.raises(IdentityStoreError):
        store.verify_and_consume(code, now=now)
    if policy == "passkey_totp":
        challenge = ceremonies.issue(store.owner_id, "login", b"credential")
        assert not store.verify_passkey_factors(
            assertion(key, challenge, counter=1), challenge=challenge,
            ceremonies=ceremonies, purpose="login", code="invalid", now=now,
        )
    challenge = ceremonies.issue(store.owner_id, "login", b"credential")
    assert store.verify_passkey_factors(
        assertion(key, challenge, counter=1), challenge=challenge,
        ceremonies=ceremonies, purpose="login", code=code, now=now,
    )
    reloaded = IdentityStore(store.path, store.owner_id)
    challenge = ceremonies.issue(store.owner_id, "login", b"credential")
    with pytest.raises(ValueError):
        reloaded.verify_passkey_factors(
            assertion(key, challenge, counter=1), challenge=challenge,
            ceremonies=ceremonies, purpose="login", code=code, now=now,
        )
    if policy == "passkey_totp":
        challenge = ceremonies.issue(store.owner_id, "login", b"credential")
        assert not reloaded.verify_passkey_factors(
            assertion(key, challenge, counter=2), challenge=challenge,
            ceremonies=ceremonies, purpose="login", code=code, now=now,
        )
    with pytest.raises(FileExistsError):
        store.install_passkey(replace(credential, sign_count=2), policy)


def test_passkey_or_totp_policy_accepts_either_factor(tmp_path, local_protection):
    store = IdentityStore(tmp_path / "identity", str(uuid.uuid4()))
    secret = pyotp.random_base32()
    store.create(secret)
    key = ec.generate_private_key(ec.SECP256R1())
    challenge = os.urandom(32)
    credential = verify_registration(
        registration(key, challenge), challenge=challenge, rp_id=RP_ID, origin=ORIGIN
    )
    store.install_passkey(credential, "passkey_totp_any")
    now = 1_800_000_000
    assert store.verify_totp_for_any_policy(pyotp.TOTP(secret).at(now), now=now)
    ceremonies = PasskeyCeremonies(rp_id=RP_ID, origin=ORIGIN)
    passkey_challenge = ceremonies.issue(store.owner_id, "login", b"credential")
    assert store.verify_passkey_factors(
        assertion(key, passkey_challenge, counter=1),
        challenge=passkey_challenge,
        ceremonies=ceremonies,
        purpose="login",
        now=now + 30,
    )


def test_passkey_only_does_not_expose_unregistered_totp(
    tmp_path, local_protection
):
    store = IdentityStore(tmp_path / "identity", str(uuid.uuid4()))
    store.create(pyotp.random_base32())
    key = ec.generate_private_key(ec.SECP256R1())
    challenge = os.urandom(32)
    store.install_passkey(
        verify_registration(
            registration(key, challenge),
            challenge=challenge, rp_id=RP_ID, origin=ORIGIN,
        ),
        "passkey",
    )
    assert store.totps() == []
    assert store.passkeys()


@pytest.mark.parametrize(
    ("start", "target"),
    [
        ("totp", "passkey_totp_any"),
        ("passkey", "passkey_totp_any"),
        ("passkey_totp_any", "passkey_totp"),
    ],
)
def test_policy_upgrade_can_increase_security_but_never_downgrade(
    tmp_path, local_protection, start, target
):
    store = IdentityStore(tmp_path / "identity", str(uuid.uuid4()))
    secret = pyotp.random_base32()
    store.create(secret)
    if start != "totp":
        key = ec.generate_private_key(ec.SECP256R1())
        challenge = os.urandom(32)
        credential = verify_registration(
            registration(key, challenge),
            challenge=challenge, rp_id=RP_ID, origin=ORIGIN,
        )
        store.install_passkey(credential, start)
    store.set_policy(target)
    with pytest.raises(ValueError):
        store.set_policy("totp" if start != "totp" else "passkey")


def test_passkey_and_totp_are_committed_together_on_write_failure(tmp_path, local_protection, monkeypatch):
    store = IdentityStore(tmp_path / "identity", str(uuid.uuid4()))
    secret = pyotp.random_base32()
    store.create(secret)
    key = ec.generate_private_key(ec.SECP256R1())
    challenge = os.urandom(32)
    credential = verify_registration(registration(key, challenge), challenge=challenge, rp_id=RP_ID, origin=ORIGIN)
    store.install_passkey(credential, "passkey_totp")
    ceremonies = PasskeyCeremonies(rp_id=RP_ID, origin=ORIGIN)
    now = 1_800_000_000
    code = pyotp.TOTP(secret).at(now)
    original = module.os.replace

    def fail_replace(source, destination):
        raise OSError("synthetic write failure")

    challenge = ceremonies.issue(store.owner_id, "login", b"credential")
    proof = assertion(key, challenge, counter=1)
    monkeypatch.setattr(module.os, "replace", fail_replace)
    with pytest.raises(OSError, match="synthetic write failure"):
        store.verify_passkey_factors(
            proof, challenge=challenge, ceremonies=ceremonies, purpose="login", code=code, now=now,
        )
    monkeypatch.setattr(module.os, "replace", original)
    with pytest.raises(ValueError):
        store.verify_passkey_factors(
            proof, challenge=challenge, ceremonies=ceremonies, purpose="login", code=code, now=now,
        )
    new_challenge = ceremonies.issue(store.owner_id, "login", b"credential")
    assert store.verify_passkey_factors(
        assertion(key, new_challenge, counter=1), challenge=new_challenge,
        ceremonies=ceremonies, purpose="login", code=code, now=now,
    )
    assert not list(tmp_path.glob("identity.*.tmp"))


def test_concurrent_passkey_totp_logins_consume_code_only_once(tmp_path, local_protection):
    store = IdentityStore(tmp_path / "identity", str(uuid.uuid4()))
    secret = pyotp.random_base32()
    store.create(secret)
    key = ec.generate_private_key(ec.SECP256R1())
    challenge = os.urandom(32)
    credential = verify_registration(registration(key, challenge), challenge=challenge, rp_id=RP_ID, origin=ORIGIN)
    store.install_passkey(credential, "passkey_totp")
    ceremonies = PasskeyCeremonies(rp_id=RP_ID, origin=ORIGIN)
    now = 1_800_000_000
    code = pyotp.TOTP(secret).at(now)
    challenges = [ceremonies.issue(store.owner_id, "login", b"credential") for _ in range(2)]

    def login(value):
        return IdentityStore(store.path, store.owner_id).verify_passkey_factors(
            assertion(key, value, counter=0), challenge=value, ceremonies=ceremonies,
            purpose="login", code=code, now=now,
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(login, challenges)) == [False, True]


@pytest.mark.parametrize("policy", ["passkey", "passkey_totp"])
def test_portable_identity_backup_preserves_policy_and_replay_counters(
    tmp_path, local_protection, policy,
):
    owner = str(uuid.uuid4())
    store = IdentityStore(tmp_path / "source", owner)
    secret = pyotp.random_base32()
    store.create(secret)
    key = ec.generate_private_key(ec.SECP256R1())
    challenge = os.urandom(32)
    credential = verify_registration(
        registration(key, challenge), challenge=challenge, rp_id=RP_ID, origin=ORIGIN
    )
    store.install_passkey(replace(credential, sign_count=2), policy)
    state = store.export_backup_state()
    assert state["identity_version"] == "3"
    restored = IdentityStore(tmp_path / "restored", owner)
    restored.restore_backup_state(state)
    assert restored.passkey_info() == (policy, b"credential")
    ceremonies = PasskeyCeremonies(rp_id=RP_ID, origin=ORIGIN)
    now = 1_800_000_000
    code = pyotp.TOTP(secret).at(now)
    fresh = ceremonies.issue(owner, "login", b"credential")
    assert restored.verify_passkey_factors(
        assertion(key, fresh, counter=3), challenge=fresh, ceremonies=ceremonies,
        purpose="login", code=code, now=now,
    )
    restored.restore_backup_state(state, merge_existing=True)
    fresh = ceremonies.issue(owner, "login", b"credential")
    with pytest.raises(ValueError):
        restored.verify_passkey_factors(
            assertion(key, fresh, counter=3), challenge=fresh, ceremonies=ceremonies,
            purpose="login", code=code, now=now,
        )
    with pytest.raises(FileExistsError):
        restored.restore_backup_state(state)


def test_portable_identity_backup_rejects_mismatched_owner_or_device_binding(tmp_path, local_protection):
    store = IdentityStore(tmp_path / "identity", str(uuid.uuid4()))
    store.create(pyotp.random_base32())
    state = store.export_backup_state()
    other = IdentityStore(tmp_path / "other", str(uuid.uuid4()))
    with pytest.raises(IdentityStoreError):
        other.restore_backup_state(state)
    with pytest.raises(IdentityStoreError):
        other.restore_backup_state({**state, "windows": {}})
    assert not other.path.exists()


def test_identity_backup_is_authenticated_and_bound_to_owner(tmp_path, local_protection):
    owner = str(uuid.uuid4())
    store = IdentityStore(tmp_path / "source", owner)
    seed = pyotp.random_base32()
    store.create(seed)
    data_key = os.urandom(32)
    ciphertext = store.seal_backup_state(data_key)
    assert seed.encode() not in ciphertext
    target = IdentityStore(tmp_path / "target", owner)
    state = target.open_backup_state(data_key, ciphertext)
    target.restore_backup_state(state)
    assert target.totp_seed() == seed
    with pytest.raises(InvalidTag):
        target.open_backup_state(os.urandom(32), ciphertext)
    with pytest.raises(InvalidTag):
        IdentityStore(tmp_path / "other", str(uuid.uuid4())).open_backup_state(data_key, ciphertext)
    altered = bytearray(ciphertext)
    altered[-1] ^= 1
    with pytest.raises(InvalidTag):
        target.open_backup_state(data_key, bytes(altered))


def test_identity_backup_restores_windows_binding_only_on_same_user_scope(
    tmp_path, local_protection,
):
    owner = str(uuid.uuid4())
    credential = str(uuid.uuid4())
    source = IdentityStore(tmp_path / "source", owner)
    source.create(pyotp.random_base32())
    data_key = os.urandom(32)
    protected_key, wrapped_dek = create_windows_dek_envelope(
        data_key, owner, credential
    )
    source.install_windows_binding(
        credential, b"public-key", "rsa-pkcs1-sha256",
        protected_key, wrapped_dek,
    )
    ciphertext = source.seal_backup_state(data_key)
    target = IdentityStore(tmp_path / "target", owner)
    state = target.open_backup_state(data_key, ciphertext)
    assert "windows" in state
    with pytest.raises(IdentityStoreError):
        target.restore_backup_state(state)
    target.restore_backup_state(state, allow_windows=True)
    assert target.has_windows_binding() is True
    assert target.windows_binding()["credential_id"] == credential

    target.path.unlink()
    invalid = json.loads(json.dumps(state))
    invalid["windows"]["protected_key"] = module.b64encode(b"invalid")
    target.restore_backup_state(invalid, allow_windows=True)
    assert target.has_windows_binding() is False
