import base64

import pytest
from cryptography.exceptions import InvalidTag

from lifeledger.crypto import (
    decrypt_bytes,
    derive_key,
    encrypt_bytes,
    new_data_key,
    new_salt,
    open_object_envelope,
    seal_object_envelope,
)


def test_argon2id_and_aes_gcm_are_salted_and_authenticated():
    salt = new_salt()
    key = derive_key("synthetic-test-password", salt)
    assert key == derive_key("synthetic-test-password", salt)
    assert key != derive_key("synthetic-test-password", new_salt())

    ciphertext = encrypt_bytes(key, b"synthetic-payload", b"table:opaque-id")
    assert decrypt_bytes(key, ciphertext, b"table:opaque-id") == b"synthetic-payload"
    with pytest.raises(InvalidTag):
        decrypt_bytes(key, ciphertext, b"table:other-id")

    modified = ciphertext[:-1] + bytes([ciphertext[-1] ^ 1])
    with pytest.raises(InvalidTag):
        decrypt_bytes(key, modified, b"table:opaque-id")


def test_versioned_object_envelope_is_authenticated_and_fail_closed():
    key = new_data_key()
    envelope = seal_object_envelope(
        key,
        b"synthetic-health-payload",
        object_id="opaque-object-1",
        object_type="vita-fhir-resource",
        object_version="7",
        key_version=1,
    )

    assert open_object_envelope(key, envelope) == b"synthetic-health-payload"

    wrong_object = dict(envelope, object_id="opaque-object-2")
    with pytest.raises(InvalidTag):
        open_object_envelope(key, wrong_object)

    tampered = dict(envelope)
    ciphertext = bytearray(base64.b64decode(tampered["ciphertext"]))
    ciphertext[-1] ^= 1
    tampered["ciphertext"] = base64.b64encode(ciphertext).decode("ascii")
    with pytest.raises(InvalidTag):
        open_object_envelope(key, tampered)

    unsupported = dict(envelope, version=2)
    with pytest.raises(ValueError, match="Unsupported object envelope version"):
        open_object_envelope(key, unsupported)
