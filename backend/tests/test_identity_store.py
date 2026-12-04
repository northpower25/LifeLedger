import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pyotp
import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import lifeledger.identity_store as module
from lifeledger.identity_store import IdentityStore
from lifeledger.windows_key_wrapper import WindowsKeyWrapperError


@pytest.fixture
def local_protection(monkeypatch):
    key = AESGCM.generate_key(bit_length=256)

    def transform(value, entropy, *, protect):
        if protect:
            nonce = os.urandom(12)
            return nonce + AESGCM(key).encrypt(nonce, value, entropy)
        return AESGCM(key).decrypt(value[:12], value[12:], entropy)

    monkeypatch.setattr(module, "_transform", transform)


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
