"""Cryptographic primitives and versioned encrypted payloads for the local slice."""

from __future__ import annotations

import base64
import json
import os
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from argon2.low_level import Type, hash_secret_raw
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

ARGON2_TIME_COST = 3
ARGON2_MEMORY_KIB = 65_536
ARGON2_PARALLELISM = 1
ARGON2_HASH_LENGTH = 32
NONCE_LENGTH = 12
OBJECT_ENVELOPE_FORMAT = "lifeledger-object-envelope"
OBJECT_ENVELOPE_VERSION = 1
OBJECT_ENVELOPE_ALGORITHM = "AES-256-GCM"
_password_hasher = PasswordHasher(
    time_cost=ARGON2_TIME_COST,
    memory_cost=ARGON2_MEMORY_KIB,
    parallelism=ARGON2_PARALLELISM,
    hash_len=ARGON2_HASH_LENGTH,
    salt_len=16,
)


def new_data_key() -> bytes:
    return AESGCM.generate_key(bit_length=256)


def new_salt() -> bytes:
    return os.urandom(16)


def derive_backup_object_key(data_key: bytes) -> bytes:
    if len(data_key) != 32:
        raise ValueError("Backup key derivation requires a 256-bit data key")
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"LifeLedger backup object v2",
    ).derive(data_key)


def derive_key(password: str, salt: bytes) -> bytes:
    return hash_secret_raw(
        secret=password.encode("utf-8"),
        salt=salt,
        time_cost=ARGON2_TIME_COST,
        memory_cost=ARGON2_MEMORY_KIB,
        parallelism=ARGON2_PARALLELISM,
        hash_len=ARGON2_HASH_LENGTH,
        type=Type.ID,
    )


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def encrypt_bytes(key: bytes, plaintext: bytes, associated_data: bytes) -> bytes:
    nonce = os.urandom(NONCE_LENGTH)
    return nonce + AESGCM(key).encrypt(nonce, plaintext, associated_data)


def decrypt_bytes(key: bytes, ciphertext: bytes, associated_data: bytes) -> bytes:
    if len(ciphertext) < NONCE_LENGTH + 16:
        raise ValueError("Invalid encrypted payload")
    nonce = ciphertext[:NONCE_LENGTH]
    return AESGCM(key).decrypt(nonce, ciphertext[NONCE_LENGTH:], associated_data)


def encrypt_json(key: bytes, value: Any, associated_data: bytes) -> bytes:
    plaintext = json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode("utf-8")
    return encrypt_bytes(key, plaintext, associated_data)


def decrypt_json(key: bytes, ciphertext: bytes, associated_data: bytes) -> Any:
    return json.loads(decrypt_bytes(key, ciphertext, associated_data))


def seal_object_envelope(
    key: bytes,
    plaintext: bytes,
    *,
    object_id: str,
    object_type: str,
    object_version: str,
    key_version: int,
) -> dict[str, Any]:
    metadata = {
        "object_id": object_id,
        "object_type": object_type,
        "object_version": object_version,
        "key_version": key_version,
    }
    aad_bytes = _object_envelope_aad(metadata)
    if len(key) != 32:
        raise ValueError("Object envelope requires a 256-bit key")
    nonce = os.urandom(NONCE_LENGTH)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, aad_bytes)
    return {
        "format": OBJECT_ENVELOPE_FORMAT,
        "version": OBJECT_ENVELOPE_VERSION,
        "algorithm": OBJECT_ENVELOPE_ALGORITHM,
        "nonce": b64encode(nonce),
        "ciphertext": b64encode(ciphertext),
        "aad": metadata,
    }


def _object_envelope_aad(metadata: Any) -> bytes:
    if not isinstance(metadata, dict) or set(metadata) != {
        "object_id",
        "object_type",
        "object_version",
        "key_version",
    }:
        raise ValueError("Invalid object envelope metadata")
    if not all(
        isinstance(metadata[name], str) and metadata[name]
        for name in ("object_id", "object_type", "object_version")
    ):
        raise ValueError("Invalid object envelope identity")
    key_version = metadata["key_version"]
    if type(key_version) is not int or key_version < 1:
        raise ValueError("Invalid object envelope key version")
    return json.dumps(
        {"format": OBJECT_ENVELOPE_FORMAT, "version": OBJECT_ENVELOPE_VERSION, **metadata},
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def open_object_envelope(
    key: bytes,
    envelope: dict[str, Any],
) -> bytes:
    if not isinstance(envelope, dict) or set(envelope) != {
        "format",
        "version",
        "algorithm",
        "nonce",
        "ciphertext",
        "aad",
    }:
        raise ValueError("Invalid object envelope fields")
    if envelope["format"] != OBJECT_ENVELOPE_FORMAT:
        raise ValueError("Unsupported object envelope format")
    if type(envelope["version"]) is not int or envelope["version"] != OBJECT_ENVELOPE_VERSION:
        raise ValueError("Unsupported object envelope version")
    if envelope["algorithm"] != OBJECT_ENVELOPE_ALGORITHM:
        raise ValueError("Unsupported object envelope algorithm")
    if len(key) != 32:
        raise ValueError("Object envelope requires a 256-bit key")
    aad_bytes = _object_envelope_aad(envelope["aad"])
    if not isinstance(envelope["nonce"], str) or not isinstance(envelope["ciphertext"], str):
        raise ValueError("Invalid object envelope encoding")
    nonce = b64decode(envelope["nonce"])
    ciphertext = b64decode(envelope["ciphertext"])
    if len(nonce) != NONCE_LENGTH or len(ciphertext) < 16:
        raise ValueError("Invalid object envelope payload")
    return AESGCM(key).decrypt(nonce, ciphertext, aad_bytes)


def b64encode(value: bytes) -> str:
    return base64.b64encode(value).decode("ascii")


def b64decode(value: str) -> bytes:
    return base64.b64decode(value, validate=True)
