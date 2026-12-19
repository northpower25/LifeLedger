import os
import uuid

import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import lifeledger.causal_device_identity as identity
from lifeledger.causal_patient_event import public_device_id


@pytest.fixture
def protected_store(monkeypatch, tmp_path):
    key = AESGCM.generate_key(bit_length=256)

    def transform(value, entropy, *, protect):
        if protect:
            nonce = os.urandom(12)
            return nonce + AESGCM(key).encrypt(nonce, value, entropy)
        return AESGCM(key).decrypt(value[:12], value[12:], entropy)

    monkeypatch.setattr(identity, "_transform", transform)
    return identity.CausalDeviceIdentityStore(tmp_path / "device.key", str(uuid.uuid4()))


def test_device_identity_persists_without_plaintext_secret(protected_store):
    created = protected_store.create()
    loaded = protected_store.load()
    assert loaded.device_id == created.device_id
    assert loaded.device_epoch == created.device_epoch
    assert public_device_id(loaded.private_key) == created.device_id
    assert len(protected_store.path.read_bytes()) > 32
    assert created.device_id.encode() not in protected_store.path.read_bytes()
    assert uuid.UUID(loaded.device_epoch).version == 4
    with pytest.raises(FileExistsError):
        protected_store.create()
    assert protected_store.load().device_id == created.device_id


def test_missing_corrupt_or_other_owner_does_not_regenerate_identity(protected_store):
    with pytest.raises(FileNotFoundError):
        protected_store.load()
    created = protected_store.create()
    other_owner = identity.CausalDeviceIdentityStore(protected_store.path, str(uuid.uuid4()))
    with pytest.raises(InvalidTag):
        other_owner.load()
    with pytest.raises(FileExistsError):
        other_owner.create()
    assert protected_store.load().device_id == created.device_id
    protected_store.path.write_bytes(b"damaged")
    with pytest.raises((InvalidTag, ValueError)):
        protected_store.load()
    with pytest.raises(FileExistsError):
        protected_store.create()


@pytest.mark.skipif(os.name != "nt", reason="requires real Windows DPAPI")
def test_identity_round_trips_with_real_windows_protection(tmp_path):
    store = identity.CausalDeviceIdentityStore(tmp_path / "device.key", str(uuid.uuid4()))
    created = store.create()
    loaded = store.load()
    assert loaded.device_id == created.device_id
    assert loaded.device_epoch == created.device_epoch
