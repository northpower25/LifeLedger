import os

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


@pytest.fixture(autouse=True)
def use_test_identity_protection_on_non_windows(monkeypatch, request):
    if os.name == "nt" or request.path.name not in {"test_api.py", "test_nostr_sync.py"}:
        return

    import lifeledger.identity_store as identity_store

    protection_key = AESGCM.generate_key(bit_length=256)

    def transform(value, entropy, *, protect):
        if protect:
            nonce = os.urandom(12)
            return nonce + AESGCM(protection_key).encrypt(nonce, value, entropy)
        return AESGCM(protection_key).decrypt(value[:12], value[12:], entropy)

    monkeypatch.setattr(identity_store, "_transform", transform)
